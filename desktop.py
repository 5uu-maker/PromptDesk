"""Application-level Windows integration. No polling of the keyboard or clipboard."""

from words import tr
import ctypes
from ctypes import wintypes
import os
import hashlib
from PySide6.QtCore import QAbstractNativeEventFilter, QSettings, QTimer
from shortcuts import Expander
from preferences import Preferences, exclusions
from PySide6.QtWidgets import QMessageBox, QApplication, QMenu, QSystemTrayIcon
from PySide6.QtGui import QPalette, QColor
from PySide6.QtNetwork import QLocalServer, QLocalSocket

DARK = {
    "#202c30": "#e3eeec",
    "white": "#172321",
    "#f8f8f6": "#101c1b",
    "#e1e6e4": "#30413f",
    "#e3e8e6": "#30413f",
    "#647276": "#a6bbb7",
    "#226e60": "#a5ecdb",
    "#e6f5ef": "#25473f",
    "#006859": "#94ead8",
    "#e2f4ee": "#24463f",
    "#fff": "#1c2c2a",
    "#d8dfdf": "#415451",
    "#f0f6f4": "#28423c",
    "#006c5b": "#087664",
    "#e9eeeb": "#233632",
    "#dbf0e8": "#21463d",
    "#025c50": "#a7f4df",
    "#ac433c": "#ffc3bd",
    "#fff0ee": "#4d2423",
    "#cfd9d7": "#415451",
    "#cedad7": "#49615b",
    "#dae1df": "#3b524f",
    "#def2ea": "#294941",
    "#e6f5f0": "#20483e",
    "#f5f8f7": "#223833",
    "#ffffff": "#172321",
    "#ebefee": "#30443f",
    "#192d2c": "#edf7f3",
    "#526461": "#b5c8c5",
    "#576a66": "#a5bdb6",
    "#006c5b-text": "#7bdec8",
    "#354544": "#d4e6e0",
    "#31423f": "#d4e6e0",
    "#75817f": "#b7cbc6",
    "#869390": "#aec1bc",
}


def color(c):
    if not QApplication.instance().property("dark"):
        return c
    return DARK.get(c, c)


def theme(app, root, dark, settings):
    import re

    app.setProperty("dark", dark)
    style = (root / "theme.qss").read_text("utf8")
    pal = app.style().standardPalette()
    if dark:
        style = re.sub(
            r"#[0-9a-fA-F]{3,6}\b|background:white",
            lambda m: "background:#172321"
            if m[0] == "background:white"
            else color(m[0]),
            style,
        )
        for role, c in [
            (QPalette.Window, "#172321"),
            (QPalette.WindowText, "#e3eeec"),
            (QPalette.Base, "#172321"),
            (QPalette.Text, "#e3eeec"),
            (QPalette.Button, "#1c2c2a"),
            (QPalette.ButtonText, "#e3eeec"),
            (QPalette.PlaceholderText, "#9aafab"),
        ]:
            pal.setColor(role, QColor(c))
    face = settings.value("face", "Microsoft YaHei UI").replace('"', "")
    size = max(12, min(settings.value("size", 14, type=int), 19))
    style = style.replace("Microsoft YaHei UI", face).replace("14px", str(size) + "px")
    accent = settings.value("accent", 0, type=int)
    if 0 < accent <= 3:
        primary, hover = [
            ("#2162ad", "#154586"),
            ("#7448ad", "#563483"),
            ("#a54433", "#883727"),
        ][accent - 1]
        for old in ("#006c5b", "#087664"):
            style = style.replace(old, primary)
        for old in ("#005647", "#006859"):
            style = style.replace(old, hover)
    app.setPalette(pal)
    app.setStyleSheet(style)


def channel(home):
    return "PromptDesk-" + hashlib.sha256(str(home).encode()).hexdigest()[:16]


def wake_existing(home):
    sock = QLocalSocket()
    sock.connectToServer(channel(home))
    if not sock.waitForConnected(700):
        return False
    sock.disconnectFromServer()
    return True


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.name = ""
        if os.name == "nt":
            for ch in "PJK":
                if ctypes.windll.user32.RegisterHotKey(None, 0x4D31, 0x4003, ord(ch)):
                    self.name = "Ctrl+Alt+" + ch
                    QApplication.instance().installNativeEventFilter(self)
                    break

    def nativeEventFilter(self, event, message):
        if bytes(event) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            m = wintypes.MSG.from_address(int(message))
            if m.message == 0x0312 and m.wParam == 0x4D31:
                QTimer.singleShot(0, self.callback)
                return True, 0
        return False, 0

    def stop(self):
        if self.name:
            QApplication.instance().removeNativeEventFilter(self)
            ctypes.windll.user32.UnregisterHotKey(None, 0x4D31)
            self.name = ""


class Shell:
    def __init__(self, w, root, home):
        self.w = w
        self.app = QApplication.instance()
        self.root = root
        self.settings = QSettings(str(home / "display.ini"), QSettings.IniFormat)
        self.server = QLocalServer(w)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self.receive)
        self.server.listen(channel(home))
        self.hot = Hotkey(self.wake)
        self.run_key = QSettings(
            r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run",
            QSettings.NativeFormat,
        )
        w.autorun.setChecked(self.run_key.contains("PromptDesk"))
        self.expand = Expander(w.db, w)
        self.expand.blocked = exclusions(self.settings.value("blocked", ""))
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.app.windowIcon(), w)
            self.menu = QMenu(w)
            self.menu.addAction(tr("打开提示词库    ") + self.hot.name, self.wake)
            self.menu.addAction(tr("新建提示词"), lambda: self.action(w.edit))
            self.menu.addAction(tr("从剪贴板收集"), lambda: self.action(w.collect))
            self.menu.addAction(tr("切换明暗主题"), lambda: self.action(self.toggle))
            self.expand_action = self.menu.addAction(tr("快捷输入"), self.toggle_expand)
            self.menu.addSeparator()
            self.menu.addAction(tr("退出 PromptDesk"), self.exit)
            self.tray.setContextMenu(self.menu)
            self.tray.setToolTip("PromptDesk 3.0.2   " + self.hot.name)
            self.tray.activated.connect(self.activate)
            self.tray.show()
            self.app.setQuitOnLastWindowClosed(False)
        self.app.aboutToQuit.connect(self.stop)
        self.set_expand(self.settings.value("expand", False, type=bool))
        self.apply(self.settings.value("dark", False, type=bool))

    def preferences(self):
        dlg = Preferences(self.w, self.settings)
        if dlg.exec():
            self.expand.blocked = exclusions(self.settings.value("blocked", ""))
            self.apply(self.app.property("dark"))
        dlg.deleteLater()

    def autorun(self, on):
        import sys
        from subprocess import list2cmdline

        if on:
            command = [sys.executable]
            if not getattr(sys, "frozen", False):
                command.append(os.path.abspath(sys.argv[0]))
            self.run_key.setValue("PromptDesk", list2cmdline(command + ["--tray"]))
        else:
            self.run_key.remove("PromptDesk")
        self.run_key.sync()
        actual = self.run_key.contains("PromptDesk")
        self.w.autorun.setChecked(actual)
        if actual != on or self.run_key.status() != QSettings.NoError:
            QMessageBox.warning(
                self.w, "登录启动", "无法修改当前 Windows 用户的登录启动项。"
            )

    def help_input(self):
        msg = tr("输入 :: 等菜单出现，再输入关键词。输入 :xh 后停顿可查看匹配项。\n")
        if self.expand.active:
            msg += tr("快速菜单  {}\n收集选中文字  {}").format(
                self.expand.menu_key or tr("快捷键被占用"),
                self.expand.collect_key or tr("快捷键被占用"),
            )
        else:
            msg += tr("开启快捷输入后可用。")
        QMessageBox.information(
            self.w,
            tr("快捷输入"),
            msg
            + tr(
                "\n请使用英文键位，避开密码框和终端。会临时使用剪贴板，特殊格式可能无法恢复。"
            ),
        )

    def set_expand(self, enable):
        if not enable:
            self.expand.stop()
        elif not self.expand.start():
            QMessageBox.warning(
                self.w, tr("快捷输入"), "Windows 未能开启快捷输入，请重试。"
            )
            enable = False
        self.settings.setValue("expand", enable)
        self.settings.sync()
        self.w.expand_btn.setText(
            tr("快捷输入 · ") + (tr("已开启") if enable else tr("已暂停"))
        )
        if self.tray:
            self.expand_action.setText(
                (tr("暂停") if enable else tr("开启")) + tr("快捷输入")
            )

    def toggle_expand(self):
        enable = not self.expand.active
        if (
            enable
            and QMessageBox.question(
                self.w,
                tr("开启全局快捷输入？"),
                tr(
                    "开启后将在其他应用中本地匹配英文短码，如 :xhs。不会保存按键。\n选中收集与展开会临时读取、使用剪贴板并尝试恢复，不自动发送。请避开终端和密码框，并停用其他工具的同名短码。"
                ),
            )
            != QMessageBox.Yes
        ):
            return
        self.set_expand(enable)

    def receive(self):
        while self.server.hasPendingConnections():
            self.server.nextPendingConnection().deleteLater()
        self.wake()

    def activate(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.wake()

    def wake(self):
        active = self.app.activeModalWidget()
        target = active or self.w
        if target.isMinimized():
            target.showNormal()
        else:
            target.show()
        target.raise_()
        target.activateWindow()
        if not active:
            self.w.render(self.w.row["id"] if self.w.row else None)
            self.w.find()

    def action(self, fn):
        self.wake()
        if not self.app.activeModalWidget():
            fn()

    def apply(self, dark):
        theme(self.app, self.root, dark, self.settings)
        self.w.setWindowOpacity(
            max(70, min(100, self.settings.value("opacity", 100, type=int))) / 100
        )
        self.w.theme_btn.setText(tr("浅色模式") if dark else tr("深色模式"))
        self.w.render(self.w.row["id"] if self.w.row else None)

    def toggle(self):
        dark = not self.app.property("dark")
        self.settings.setValue("dark", dark)
        self.settings.sync()
        self.apply(dark)

    def exit(self):
        if self.app.activeModalWidget():
            self.wake()
        else:
            self.app.quit()

    def stop(self):
        self.expand.stop()
        self.hot.stop()
        self.server.close()
        if self.tray:
            self.tray.hide()
