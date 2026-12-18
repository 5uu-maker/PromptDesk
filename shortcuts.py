"""Opt-in Windows text expansion. Match only configured paths in memory."""

from words import tr
import ctypes as c
from ctypes import wintypes as w
import os
from time import monotonic
from PySide6.QtCore import QAbstractNativeEventFilter, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox


from quickmenu import QuickMenu
from dialogs import Parameters
from prompt_tools import parse
from clipguard import Clipboard, Unavailable
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor


class Matcher:
    """Store only suffixes of registered shortcuts and the match state."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.target = None
        self.paths = {}
        self.deadline = 0
        self.colon = False
        self.suggest = ""

    def step(self, target, key, rows, now):
        if not target or target != self.target or now > self.deadline:
            self.reset()
        self.suggest = ""
        if not target:
            return
        if key == ":":
            if self.colon:
                self.reset()
                return "::"
            self.paths = {r["code"][1:]: r["code"] for r in rows if r.get("code")}
            self.target = target
            self.colon = True
        elif key:
            self.colon = False
            self.paths = {
                s[1:]: code for s, code in self.paths.items() if s.startswith(key)
            }
            if len(self.paths) == 1 and "" in self.paths:
                code = self.paths[""]
                self.reset()
                return code
            if not self.paths:
                self.reset()
                return
            suffix, code = next(iter(self.paths.items()))
            prefix = code[: len(code) - len(suffix)]
            if len(prefix) >= 3:
                self.suggest = prefix
        else:
            self.reset()
            return
        self.deadline = now + 2


class Device(c.Structure):
    _fields_ = [
        ("page", w.USHORT),
        ("usage", w.USHORT),
        ("flags", w.DWORD),
        ("window", w.HWND),
    ]


class Header(c.Structure):
    _fields_ = [
        ("kind", w.DWORD),
        ("size", w.DWORD),
        ("device", w.HANDLE),
        ("param", c.c_size_t),
    ]


class Key(c.Structure):
    _fields_ = [
        ("scan", w.USHORT),
        ("flags", w.USHORT),
        ("reserved", w.USHORT),
        ("vk", w.USHORT),
        ("msg", w.UINT),
        ("extra", w.DWORD),
    ]


class Focus(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("flags", w.DWORD),
        ("active", w.HWND),
        ("focus", w.HWND),
        ("other", w.HWND * 4),
        ("rect", w.RECT),
    ]


class Input(c.Structure):
    # INPUT union has the size/alignment of MOUSEINPUT on Windows x64.
    _fields_ = [
        ("kind", w.DWORD),
        ("align", w.DWORD),
        ("vk", w.WORD),
        ("scan", w.WORD),
        ("flags", w.DWORD),
        ("stamp", w.DWORD),
        ("extra", c.c_size_t),
        ("pad", c.c_uint64),
    ]


def selection_paste(n):
    return ctrl_key(86, n)


def ctrl_key(vk, n=0):
    seq = ([(16, 0)] + [(37, 1), (37, 3)] * n + [(16, 2)] if n else []) + [
        (17, 0),
        (vk, 0),
        (vk, 2),
        (17, 2),
    ]
    return (Input * len(seq))(*(Input(1, 0, v, 0, f) for v, f in seq))


def blocked(kind, style):
    kind = kind.lower()
    return kind in {
        "consolewindowclass",
        "cascadia_hosting_window_class",
        "mintty",
        "virtualconsoleclass",
        "putty",
        "tapplication",
        "credential dialog xaml host",
        "credential dialog host",
        "credentialdialogxamlhost",
    } or (
        (kind == "edit" or "richedit" in kind or ".edit." in kind) and bool(style & 32)
    )


def register_combo(api, window, ident, vk, label):
    for flags, prefix in ((0x4003, "Ctrl+Alt+"), (0x4007, "Ctrl+Alt+Shift+")):
        if api.RegisterHotKey(w.HWND(window), ident, flags, vk):
            return prefix + label
    return ""


def interrupts_insert(flags):
    # Ignore the tail of a menu click (button up), not a fresh press or scroll.
    return bool(flags & (1 | 4 | 16 | 64 | 256 | 1024 | 2048))


class Expander(QAbstractNativeEventFilter):
    def __init__(self, db, owner=None):
        super().__init__()
        self.db = db
        self.owner = owner
        self.blocked = set()
        self.active = False
        self.match = Matcher()
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.tick)
        self.current = None
        self.dialog = None
        self.confirmed = False
        self.clip = None
        self.collect_key = self.menu_key = ""
        self.job = None
        self.recovery = QTimer()
        self.recovery.setSingleShot(True)
        self.recovery.timeout.connect(self.restore)

    def later(self, fn, ms):
        self.job = fn
        self.timer.start(ms)

    def tick(self):
        fn, self.job = self.job, None
        if self.active and fn:
            try:
                fn()
            except Unavailable:
                self.fail("剪贴板繁忙、受保护或已变化，本次操作已取消。")
            except Exception:
                self.cancel()
                raise

    def restore(self):
        self.recovery.stop()
        if self.clip:
            clip, self.clip = self.clip, None
            clip.restore()

    def notify(self, message):
        tray = getattr(getattr(self.owner, "shell", None), "tray", None)
        if tray:
            tray.showMessage("PromptDesk", message)
        elif self.owner:
            self.owner.toast(message)

    def fail(self, message):
        body = self.body if self.confirmed else None
        self.cancel()
        if not body:
            self.notify(message)
            return
        box = QMessageBox()
        box.setWindowTitle("PromptDesk · 插入未完成")
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        box.setText(message)
        box.setInformativeText(
            "可以复制所选提示词，再回到输入框选中短码，按 Ctrl+V 粘贴。复制将替换剪贴板。"
        )
        copy = box.addButton("复制提示词", QMessageBox.AcceptRole)
        box.addButton("取消", QMessageBox.RejectRole)
        self.show_dialog(box)
        if box.clickedButton() == copy:
            QApplication.clipboard().setText(body)

    def cancel(self):
        self.timer.stop()
        self.match.reset()
        self.job = None
        self.current = None
        self.item = None
        self.body = None
        self.confirmed = False
        if not self.recovery.isActive():
            self.restore()

    def start(self):
        if self.active:
            return True
        if os.name != "nt" or c.sizeof(Input) != 40:
            return False
        self.kernel = c.WinDLL("kernel32")
        self.kernel.OpenProcess.restype = w.HANDLE
        self.api = c.WinDLL("user32")
        self.api.GetForegroundWindow.restype = w.HWND
        self.api.GetClipboardOwner.restype = w.HWND
        self.api.GetClipboardSequenceNumber.restype = w.DWORD
        self.api.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
        self.api.GetRawInputData.argtypes = [
            w.HANDLE,
            w.UINT,
            c.c_void_p,
            c.POINTER(w.UINT),
            w.UINT,
        ]
        self.api.GetRawInputData.restype = w.UINT
        self.api.GetAsyncKeyState.restype = c.c_short
        self.api.GetKeyState.restype = c.c_short
        self.api.CreateWindowExW.restype = w.HWND
        self.window = self.api.CreateWindowExW(
            0, "STATIC", "", 0, 0, 0, 0, 0, w.HWND(-3), None, None, None
        )
        if not self.window:
            return False
        devices = (Device * 2)(
            Device(1, 6, 256, self.window), Device(1, 2, 256, self.window)
        )
        if not self.api.RegisterRawInputDevices(devices, 2, c.sizeof(Device)):
            self.api.DestroyWindow(w.HWND(self.window))
            return False
        self.collect_key = register_combo(self.api, self.window, 0x4D32, 83, "S")
        self.menu_key = register_combo(self.api, self.window, 0x4D33, 32, "Space")
        QApplication.instance().installNativeEventFilter(self)
        self.active = True
        return True

    def stop(self):
        if not self.active:
            return
        self.active = False
        if self.dialog:
            self.dialog.reject()
        self.cancel()
        self.restore()
        QApplication.instance().removeNativeEventFilter(self)
        for key in (0x4D32, 0x4D33):
            self.api.UnregisterHotKey(w.HWND(self.window), key)
        self.collect_key = self.menu_key = ""
        devices = (Device * 2)(Device(1, 6, 1, None), Device(1, 2, 1, None))
        self.api.RegisterRawInputDevices(devices, 2, c.sizeof(Device))
        self.api.DestroyWindow(w.HWND(self.window))

    def excluded(self, pid):
        if not self.blocked:
            return False
        handle = self.kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return True
        try:
            path = c.create_unicode_buffer(32768)
            n = w.DWORD(len(path))
            if not self.kernel.QueryFullProcessImageNameW(
                w.HANDLE(handle), 0, path, c.byref(n)
            ):
                return True
            return os.path.basename(path.value).lower() in self.blocked
        finally:
            self.kernel.CloseHandle(w.HANDLE(handle))

    def target(self):
        hwnd = self.api.GetForegroundWindow()
        pid = w.DWORD()
        tid = self.api.GetWindowThreadProcessId(hwnd, c.byref(pid))
        focus = Focus(c.sizeof(Focus))
        if (
            not tid
            or pid.value == os.getpid()
            or self.excluded(pid.value)
            or not self.api.GetGUIThreadInfo(tid, c.byref(focus))
            or not focus.focus
            or focus.active != hwnd
            or focus.flags & 30
        ):
            return
        for handle in (hwnd, focus.focus):
            name = c.create_unicode_buffer(256)
            if not self.api.GetClassNameW(w.HWND(handle), name, 256) or blocked(
                name.value, self.api.GetWindowLongW(w.HWND(handle), -16)
            ):
                return
        self.anchor = None
        if focus.other[3]:
            point = w.POINT(focus.rect.left, focus.rect.bottom)
            if self.api.ClientToScreen(w.HWND(focus.other[3]), c.byref(point)):
                screen = (
                    QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
                )
                origin = screen.geometry().topLeft()
                p = (
                    origin
                    + (QPoint(point.x, point.y) - origin) / screen.devicePixelRatio()
                )
                if screen.geometry().contains(p):
                    self.anchor = p
        return hwnd, focus.focus, pid.value

    def down(self, *keys):
        return any(self.api.GetAsyncKeyState(v) < 0 for v in keys)

    def nativeEventFilter(self, event, message):
        if (
            self.active
            and not self.dialog
            and bytes(event) in (b"windows_generic_MSG", b"windows_dispatcher_MSG")
        ):
            m = w.MSG.from_address(int(message))
            if m.hWnd == self.window:
                if m.message == 255:
                    self.handle(m.lParam)
                elif m.message == 0x312 and m.wParam in (0x4D32, 0x4D33):
                    self.cancel()
                    self.current = self.target()
                    if self.current:
                        self.trigger = ""
                        self.collect = m.wParam == 0x4D32
                        self.started = monotonic()
                        self.later(self.begin, 55)
        return False, 0

    def handle(self, handle):
        buf = c.create_string_buffer(80)
        n = w.UINT(len(buf))
        off = c.sizeof(Header)
        size = self.api.GetRawInputData(handle, 0x10000003, buf, c.byref(n), off)
        if size > len(buf) or size < off + c.sizeof(Key):
            self.cancel()
            return
        if Header.from_buffer(buf).kind == 0:
            if (self.current or self.match.target) and interrupts_insert(
                c.c_ushort.from_buffer(buf, off + 4).value
            ):
                self.cancel()
            return
        key = Key.from_buffer(buf, off)
        if key.flags & 1:
            return
        vk = key.vk
        if vk != 186 and not self.match.target and not self.current:
            return
        if self.current and not self.trigger and vk in (32, 83) and self.down(17, 18):
            return
        if self.down(17, 18, 91, 92):
            self.cancel()
            return
        if vk in (16, 160, 161) and self.match.colon:
            return
        token = None
        if vk == 186 and self.down(16):
            token = ":"
        elif (
            not self.down(16)
            and not self.api.GetKeyState(20) & 1
            and (65 <= vk <= 90 or 48 <= vk <= 57)
        ):
            token = chr(vk).lower()
        if not token:
            self.cancel()
            return
        self.timer.stop()
        self.job = None
        self.current = None
        if not self.recovery.isActive():
            self.restore()
        target = self.target()
        now = monotonic()
        code = self.match.step(target, token, self.db.d["rows"], now)
        if code or self.match.suggest:
            self.current = target
            self.trigger = code or self.match.suggest
            self.choose = not code or code == "::"
            self.collect = False
            self.started = now
            self.later(self.begin, 400 if not code else (30 if code == "::" else 105))

    def safe(self):
        return (
            self.active
            and self.current
            and self.current == self.target()
            and not self.down(16, 17, 18, 91, 92, 1, 2)
        )

    def begin(self):
        if (
            monotonic() - self.started > 1.5
            or self.current != self.target()
            or QApplication.activeModalWidget()
        ):
            self.cancel()
            return
        if not self.safe():
            self.later(self.begin, 40)
            return
        self.restore()
        self.match.reset()
        if self.collect:
            self.prepare()
            return
        popup = not self.trigger or self.choose
        if popup:
            picker = QuickMenu(
                self.db.d, "" if self.trigger == "::" else self.trigger, self.anchor
            )
            if not self.show_dialog(picker):
                self.cancel()
                return
            self.item = picker.choice
        else:
            self.item = next(
                (r for r in self.db.d["rows"] if r.get("code") == self.trigger), None
            )
        if not self.item:
            self.cancel()
            return
        self.body = self.item["body"]
        try:
            variables = parse(self.body)
        except ValueError as exc:
            self.fail(str(exc))
            return
        if variables:
            form = Parameters(None, self.body)
            form.ok.setText(tr("填好并插入"))
            form.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            if not self.show_dialog(form):
                self.cancel()
                return
            self.body = form.result
            popup = True
        if popup:
            self.confirmed = True
            self.started = monotonic()
            self.settled = None
            self.resume_input()
        else:
            self.prepare()

    def resume_input(self):
        if not self.current or not self.active:
            return
        now = monotonic()
        if now - self.started > 1.35:
            return self.fail("未能返回原输入框，已停止自动插入。")
        hwnd = self.api.GetForegroundWindow()
        if hwnd and hwnd != self.current[0]:
            pid = w.DWORD()
            self.api.GetWindowThreadProcessId(hwnd, c.byref(pid))
            if pid.value != os.getpid():
                return self.fail("输入窗口已改变，取消插入。")
        if hwnd != self.current[0]:
            self.api.SetForegroundWindow(w.HWND(self.current[0]))
        if self.safe() and not self.down(13):
            if self.settled is None:
                self.settled = now
            elif now - self.settled >= 0.09:
                return self.prepare()
        else:
            self.settled = None
        self.later(self.resume_input, 35)

    def show_dialog(self, d):
        self.dialog = d

        def focus():
            if self.dialog is d:
                d.raise_()
                d.activateWindow()

        QTimer.singleShot(0, focus)
        try:
            return d.exec() and self.active
        finally:
            self.dialog = None

    def send(self, keys):
        if not self.safe():
            self.fail("输入焦点变化，取消插入。")
            return False
        if self.api.SendInput(len(keys), keys, c.sizeof(Input)) != len(keys):
            for key in (16, 17):
                self.api.SendInput(1, c.byref(Input(1, 0, key, 0, 2)), c.sizeof(Input))
            self.fail("这个窗口不支持模拟快捷键，请手动复制。")
            return False
        return True

    def prepare(self):
        if not self.safe():
            self.fail("未能返回原输入框，请确认焦点后重试。")
            return
        self.clip = Clipboard(self.api)
        # A confirmed picker replaces both punctuation characters in one
        # batch. Rich editors can intercept Ctrl+C or change clipboard owners.
        if self.trigger == "::" and self.confirmed and not self.collect:
            self.paste(2)
        elif self.trigger or self.collect:
            if self.send(ctrl_key(67, len(self.trigger))):
                self.started = monotonic()
                self.later(self.check_copy, 65)
        else:
            self.paste()

    def check_copy(self):
        text = self.clip.copied(self.current[2])
        if text is None and monotonic() - self.started < 0.7:
            self.later(self.check_copy, 45)
            return
        if not self.safe() or not text or not text.strip():
            self.fail("请确认选中了可复制的文字，且目标支持 Ctrl+C。")
            return
        if self.collect:
            self.cancel()
            if self.owner:
                self.owner.shell.wake()
                self.owner.edit(text=text)
        elif text == self.trigger:
            self.paste()
        else:
            self.fail("未匹配原短码，已停止插入。")

    def paste(self, replace_count=0):
        self.clip.write(self.body)
        if not self.send(selection_paste(replace_count)):
            return
        self.recovery.start(700)
        ident = self.item["id"]
        self.body = None
        self.cancel()
        try:
            self.db.used(ident)
        except (ValueError, OSError):
            self.notify("已请求插入，但使用次数未保存，请刷新提示词库。")
