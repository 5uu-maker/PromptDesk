"""PromptDesk for Windows. No network or background clipboard watcher."""

from words import tr
import sys
import os
from datetime import datetime
import copy
import traceback
from pathlib import Path


from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QPushButton,
    QLabel,
    QLineEdit,
    QComboBox,
    QPlainTextEdit,
    QListWidget,
    QListWidgetItem,
    QHBoxLayout,
    QVBoxLayout,
    QDialog,
    QMenu,
    QScrollArea,
    QInputDialog,
    QFileDialog,
    QMessageBox,
    QStyledItemDelegate,
    QStyle,
    QSizePolicy,
)
from PySide6.QtCore import Qt, QSize, QRect, QTimer, QLockFile, QUrl
from PySide6.QtGui import (
    QDesktopServices,
    QFont,
    QColor,
    QShortcut,
    QIcon,
    QPainter,
    QPixmap,
    QKeySequence,
)
from PySide6.QtSvg import QSvgRenderer
from library import categories, filter_rows, atomic
from preferences import protect, read_backup, unlock
from market import Market, check_startup
from syncdesk import Sync
from words import set_language
from PySide6.QtCore import QSettings
from exchange import export_file, plan
from desktop import Shell, color, wake_existing
from dialogs import Parameters, Versions
from gallery import Gallery
from manage import Manager
from organize import folder_name, counts
import ai_tools
from prompt_tools import parse, TOKEN

ROOT = Path(__file__).resolve().parent
TEAL = "#006c5b"
COLORS = ["#57b596", "#aa94de", "#e4b358", "#79a5e5", "#e58c7c", "#75afbe"]
PATHS = {
    "all": "M2 7L12 2L22 7L12 12Z M2 12L12 17L22 12 M2 17L12 22L22 17",
    "stars": "M12 2L15 8.4L22 9.6L17 14.5L18.2 22L12 18.5L5.8 22L7 14.5L2 9.6L9 8.4Z",
    "recent": "M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12 M12 6V12L16 15",
    "trash": "M3 6H21 M9 6V3H15V6 M5 6L6 21H18L19 6 M10 10V17 M14 10V17",
    "copy": "M8 8H21V21H8Z M4 16H3V3H16V4",
    "edit": "M4 16L17 3L21 7L8 20L3 21Z M14 6L18 10",
    "clip": "M8 4H4V22H20V4H16 M8 2H16V7H8Z M8 12H16 M8 16H13",
    "add": "M12 4V20 M4 12H20",
    "sort": "M3 6H21 M3 12H16 M3 18H10",
    "back": "M3 10A9 9 0 1 1 4 17 M3 4V10H9 M12 7V12L15 15",
    "search": "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10 M15 15L21 21",
    "dot": "M19 12A7 7 0 1 1 5 12A7 7 0 1 1 19 12",
}


def icon(name, color="#354544", fill=False):
    if QApplication.instance().property("dark") and color in (
        "#354544",
        "#31423f",
        "#75817f",
    ):
        color = "#c8ded9"
    buf = QPixmap(48, 48)
    buf.fill(Qt.transparent)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" stroke="{color}" fill="{color if fill else "none"}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    paint = QPainter(buf)
    QSvgRenderer(svg.encode()).render(paint)
    paint.end()
    return QIcon(buf)


def panel(parent=None, name="", pad=0, gap=8, h=False):
    w = QWidget()
    w.setObjectName(name)
    w.setAttribute(Qt.WA_StyledBackground, True)
    layout = (QHBoxLayout if h else QVBoxLayout)(w)
    layout.setContentsMargins(*([pad] * 4 if isinstance(pad, int) else pad))
    layout.setSpacing(gap)
    if parent is not None:
        parent.addWidget(w)
    return w, layout


def line(layout):
    panel(layout, "divider")


def label(layout, text, name=""):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    w.setObjectName(name)
    layout.addWidget(w)
    return w


def button(layout, text, fn, name="", symbol=None):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setCursor(Qt.PointingHandCursor)
    if symbol:
        b.setIcon(icon(symbol, "white" if name == "primary" else "#31423f"))
    b.setIconSize(QSize(18, 18))
    b.clicked.connect(lambda: fn())
    b.setAutoDefault(False)
    layout.addWidget(b)
    return b


def clear(layout):
    while layout.count():
        w = layout.takeAt(0).widget()
        if w:
            w.hide()
            w.deleteLater()


def shortcut(owner, key, fn):
    s = QShortcut(QKeySequence(key), owner)
    s.activated.connect(fn)


def notice(owner, text):
    box = QMessageBox(owner)
    box.setTextFormat(Qt.PlainText)
    box.setWindowTitle("PromptDesk")
    box.setText(str(text))
    box.exec()


class Card(QStyledItemDelegate):
    def sizeHint(self, opt, index):
        return QSize(100, 124)

    def paint(self, p, opt, index):
        r, star, category_color = index.data(Qt.UserRole)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        rect = opt.rect.adjusted(1, 2, -2, -2)
        x = rect.left() + 17
        y = rect.top()
        selected = opt.state & QStyle.State_Selected
        p.setPen(Qt.NoPen)
        p.setBrush(
            QColor(
                color(
                    "#e6f5f0"
                    if selected
                    else "#f5f8f7"
                    if opt.state & QStyle.State_MouseOver
                    else "#ffffff"
                )
            )
        )
        p.drawRoundedRect(rect, 9, 9)
        if selected:
            p.setBrush(QColor(TEAL))
            p.drawRoundedRect(rect.left(), y + 6, 4, rect.height() - 12, 2, 2)
        else:
            p.fillRect(x, y + 119, rect.width() - 32, 1, QColor(color("#ebefee")))

        def write(s, left, top, width, size, col, bold=False, mono=False):
            font = QFont("Consolas" if mono else "Microsoft YaHei UI")
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(
                QColor(
                    color(
                        col + "-text"
                        if col == TEAL and QApplication.instance().property("dark")
                        else col
                    )
                )
            )
            p.drawText(
                QRect(left, y + top, width, 23),
                Qt.AlignLeft | Qt.AlignVCenter,
                p.fontMetrics().elidedText(s, Qt.ElideRight, width),
            )

        width = rect.width() - 34
        write(
            ("↑ " if r.get("pinned") else "") + r["title"],
            x,
            10,
            width - 23,
            16,
            "#192d2c",
            True,
        )
        write(
            "★" if star else "☆",
            rect.right() - 32,
            9,
            24,
            19,
            "#e39813" if star else "#869390",
        )
        body = " ".join(r["body"][:600].split())
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(13)
        p.setFont(font)
        fm = p.fontMetrics()
        cut = min(len(body), width)
        while cut and fm.horizontalAdvance(body[:cut]) > width:
            cut -= 1
        write(body[:cut], x, 39, width, 13, "#526461")
        write(body[cut:], x, 60, width, 13, "#526461")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(category_color))
        p.drawEllipse(x, y + 95, 8, 8)
        write(
            " · ".join(filter(None, [r.get("code"), r["cat"]])),
            x + 15,
            87,
            width - 87,
            12,
            "#576a66",
        )
        write(tr("{} 字").format(len(r["body"])), x + width - 58, 87, 62, 12, "#576a66")
        p.restore()


class Editor(QDialog):
    def __init__(self, parent, old=None, restore=False, text="", revision=None):
        super().__init__(parent)
        self.db = parent.db
        self.old = old
        self.restore = restore
        title = (
            tr("恢复提示词")
            if restore
            else tr("编辑提示词")
            if old
            else tr("从剪贴板收集")
            if text
            else tr("新建提示词")
        )
        self.setWindowTitle(title)
        self.resize(675, min(680, self.screen().availableGeometry().height() - 75))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(9)
        label(layout, title, "h1")
        base = (
            revision
            or old
            or dict(
                title="",
                cat=parent.group[4:]
                if parent.group.startswith("cat/")
                else tr("未分类"),
                body=text,
                tags="",
            )
        )
        self.fields = {}
        for pair in [
            [("title", tr("标题")), ("code", tr("快捷输入 · 可选"))],
            [("cat", tr("分类，可输入新名称")), ("tags", tr("标签，用空格分隔"))],
        ]:
            _, row = panel(layout, h=True, gap=16)
            for key, caption in pair:
                _, col = panel(row, gap=5)
                label(col, caption, "muted")
                if key == "cat":
                    w = QComboBox()
                    w.setEditable(True)
                    w.addItems(categories(self.db.d))
                    w.setCurrentText(base[key])
                    w.setSizeAdjustPolicy(
                        QComboBox.AdjustToMinimumContentsLengthWithIcon
                    )
                else:
                    w = QLineEdit(
                        (old or {}).get("code", "") if key == "code" else base[key]
                    )
                    if key == "code":
                        w.setPlaceholderText(tr("例如 :xhs，留空取消绑定"))
                        w.setToolTip(
                            "启用左下角快捷输入后，在其他应用用英文输入短码展开正文。"
                        )
                col.addWidget(w)
                self.fields[key] = w
        _, bar = panel(layout, h=True)
        label(bar, tr("提示词正文"))
        bar.addStretch()
        add = button(bar, tr("插入变量"), lambda: None)
        menu = QMenu(add)
        for sample in ["【主题】", "【字数=800】", "【风格|干货|轻松|专业】"]:
            menu.addAction(sample, lambda checked=False, s=sample: self.insert_var(s))
        menu.addAction(tr("自定义变量…"), self.custom_var)
        add.setMenu(menu)
        button(bar, tr("试填"), self.try_fill)
        button(bar, tr("AI 助手"), self.ai)
        self.images = list((old or {}).get("images", []))
        self.photos = button(
            bar, tr("参考图") + " " + str(len(self.images)), self.gallery
        )
        count = label(bar, "", "muted")
        self.body = QPlainTextEdit()
        self.body.setObjectName("input")
        self.body.setPlaceholderText(
            tr("贴入或输入提示词，使用【素材】标注要补充的内容…")
        )
        self.body.textChanged.connect(
            lambda: count.setText(tr("{} 字").format(len(self.body.toPlainText())))
        )
        self.body.setPlainText(base["body"])
        layout.addWidget(self.body, 1)
        self.initial = self.value() if revision is None else None
        _, bar = panel(layout, h=True)
        label(bar, tr("保存前自动备份"), "muted")
        bar.addStretch()
        button(bar, tr("取消"), self.reject)
        button(bar, tr("保存  Ctrl+S"), self.save, "primary")
        shortcut(self, "Ctrl+S", self.save)

    def insert_var(self, token):
        self.body.insertPlainText(token)
        self.body.setFocus()

    def custom_var(self):
        token, ok = QInputDialog.getText(
            self, tr("插入变量"), "输入名称，例如 产品、字数=800 或 风格|干货|轻松"
        )
        if ok and token.strip():
            self.insert_var("【" + token.strip().strip("【】") + "】")

    def try_fill(self):
        body = self.body.toPlainText()
        if not parse(body):
            return notice(self, "请先插入一个变量，例如【主题】。")
        dlg = Parameters(self, body)
        if dlg.exec():
            QApplication.clipboard().setText(dlg.result)
        dlg.deleteLater()

    def gallery(self):
        dlg = Gallery(self, self.images, True)
        if dlg.exec():
            self.images = dlg.images
            self.photos.setText(tr("参考图") + " " + str(len(self.images)))
        dlg.deleteLater()

    def ai(self):
        if not self.body.toPlainText().strip():
            return notice(self, tr("请先输入提示词正文或要反推的成品。"))
        row = self.value()
        result = ai_tools.assist(
            self,
            {k: row[k] for k in ("title", "tags", "cat", "body")},
            categories(self.db.d),
        )
        for k, v in (result or {}).items():
            if k == "body":
                self.body.selectAll()
                self.body.insertPlainText(v)
            elif k == "cat":
                self.fields[k].setCurrentText(v)
            elif k in ("tags", "title"):
                self.fields[k].setText(v)

    def value(self):
        return dict(
            body=self.body.toPlainText(),
            images=self.images,
            **{
                k: w.currentText() if k == "cat" else w.text()
                for k, w in self.fields.items()
            },
        )

    def reject(self):
        if (
            self.value() == self.initial
            or QMessageBox.question(
                self,
                tr("放弃修改"),
                tr("关闭后将丢失未保存的内容。继续吗？"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            super().reject()

    def save(self):
        r = self.value()
        for k in self.fields:
            r[k] = r[k].strip()

        try:
            r["cat"] = folder_name(r["cat"])
            parse(r["body"])
            self.saved = self.db.change(r, self.old, self.restore)
        except Exception as exc:
            return notice(self, exc)

        self.accept()


class Desk(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db

        self.group = "all"
        self.sort = 0
        self.matches = None
        self.setObjectName("main")
        self.setWindowTitle(tr("PromptDesk 3.0.2  ·  我的提示词库"))
        self.resize(1210, 760)
        self.setMinimumSize(928, 542)
        self.resize(
            self.size().boundedTo(
                self.screen().availableGeometry().size() - QSize(25, 64)
            )
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        rail, side = panel(layout, "rail", (12, 18, 12, 14), 12)
        rail.setFixedWidth(224)
        _, brand = panel(side, pad=(8, 0, 0, 8), h=True)
        label(brand, "").setPixmap(self.windowIcon().pixmap(34, 34))
        label(brand, "PromptDesk", "brand")
        brand.addStretch()
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav, self.nav = panel(gap=3)
        sc.setWidget(nav)
        side.addWidget(sc, 1)
        line(side)
        self.expand_btn = button(
            side, tr("快捷输入 · 已暂停"), lambda: self.shell.toggle_expand(), "flat"
        )
        button(side, tr("整理提示词"), self.manage, "", "sort")
        settings = button(side, tr("设置与外观"), lambda: None, "flat")
        self.options = QMenu(settings)
        self.theme_btn = self.options.addAction(
            tr("深色模式"), lambda: self.shell.toggle()
        )
        self.autorun = self.options.addAction(tr("登录 Windows 后启动"))
        self.autorun.setCheckable(True)
        self.autorun.triggered.connect(lambda on: self.shell.autorun(on))
        self.options.addAction(tr("外观与隐私"), lambda: self.shell.preferences())
        self.privacy = self.options.addAction(tr("本地加密"), lambda: protect(self))
        self.options.aboutToShow.connect(
            lambda: self.privacy.setText(
                tr("关闭加密") if self.db.vault.key else tr("启用加密")
            )
        )
        self.options.addAction(tr("快捷输入说明"), lambda: self.shell.help_input())
        self.options.addSeparator()
        self.options.addAction(tr("多设备同步"), lambda: self.extra(Sync))
        self.options.addAction(tr("模板市场、分享与更新"), lambda: self.extra(Market))
        settings.setMenu(self.options)
        button(side, tr("备份与还原"), self.backup, "flat", "back")
        action = button(side, tr("导入与导出"), lambda: None, "flat", "clip")
        self.exchange_menu = QMenu(action)
        self.exchange_menu.addAction(
            tr("模板市场、分享与更新"), lambda: self.extra(Market)
        )
        self.exchange_menu.addAction(tr("多设备同步"), lambda: self.extra(Sync))
        self.exchange_menu.addSeparator()
        self.exchange_menu.addAction(tr("批量导入…"), self.batch_import)
        self.exchange_menu.addAction(tr("导出当前列表…"), lambda: self.export(False))
        self.exchange_menu.addAction(tr("导出全部提示词…"), lambda: self.export(True))
        self.exchange_menu.addSeparator()
        self.exchange_menu.addAction(tr("保存完整备份…"), self.backup_copy)
        self.exchange_menu.addAction(
            tr("打开本地数据目录"),
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.db.home))),
        )
        action.setMenu(self.exchange_menu)
        right, area = panel(layout, gap=0)
        layout.setStretch(1, 1)
        _, top = panel(area, "top", (20, 15, 20, 15), 10, True)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("搜索标题、正文、短码或标签     Ctrl+F"))
        self.search.addAction(icon("search", "#75817f"), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search, 1)
        button(top, tr("AI 搜索"), self.ai_search)
        button(top, tr("剪贴板收集"), self.collect, "", "clip")
        button(top, tr("新建提示词"), self.edit, "primary", "add")
        _, content = panel(area, h=True, gap=0)
        area.setStretch(1, 1)
        mid, center = panel(content, "center", (12, 12, 10, 10), 6)
        mid.setMinimumWidth(272)
        _, head = panel(center, pad=(6, 0, 2, 0), h=True)
        self.total = label(head, "", "h2")
        self.total.setMinimumWidth(0)
        self.total.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        head.setStretch(0, 1)
        self.count = label(head, "", "muted")
        sort = button(head, "", lambda: None, "flat", "sort")
        sort.setToolTip(tr("排序和刷新"))
        menu = QMenu(sort)
        for i, s in enumerate(
            [tr("手动顺序"), tr("按标题排序"), tr("按分类排序"), tr("按使用次数")]
        ):
            menu.addAction(s, lambda checked=False, i=i: self.order(i))
        menu.addSeparator()
        menu.addAction(tr("刷新   F5"), self.reload)
        sort.setMenu(menu)
        self.list = QListWidget()
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setItemDelegate(Card(self.list))
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        center.addWidget(self.list)
        detail, self.detail = panel(content, pad=(24, 18, 24, 18), gap=14)
        detail.setMinimumWidth(386)
        content.setStretch(0, 41)
        content.setStretch(1, 59)
        self.msg = label(area, "", "muted")
        self.msg.setFixedHeight(26)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hint)
        self.search.textChanged.connect(self.query_changed)
        self.list.currentRowChanged.connect(self.show_row)
        self.list.itemDoubleClicked.connect(lambda *_: self.copy_text())
        self.list.itemClicked.connect(self.card_action)
        for key, fn in [
            ("Ctrl+F", self.find),
            ("Ctrl+N", self.edit),
            ("Ctrl+E", self.modify),
            ("Ctrl+Return", self.copy_text),
            ("Ctrl+Shift+V", self.collect),
            ("F5", self.reload),
            ("Esc", self.clear_search),
        ]:
            shortcut(self, key, fn)
        self.render()
        self.hint()

    def extra(self, kind):
        dlg = kind(self, self.db, self.shell.settings)
        dlg.exec()
        dlg.deleteLater()
        self.switch("all")

    def manage(self):
        dlg = Manager(self, self.db)
        dlg.exec()
        self.sort = 0
        self.switch("all")
        if dlg.composed:
            self.edit(text=dlg.composed)
        dlg.deleteLater()

    def query_changed(self, *args):
        self.matches = None
        self.render()

    def clear_search(self):
        self.switch(self.group)

    def ai_search(self):
        query = self.search.text().strip()
        if not query:
            query, ok = QInputDialog.getText(
                self,
                tr("AI 搜索"),
                tr("在全部有效提示词中查找，例如：帮我找一条写小红书标题的指令"),
            )
            if not ok or not query.strip():
                return
        result = ai_tools.search(self, self.db.d["rows"], query.strip())
        if result is not None:
            self.group = "all"
            self.matches = result
            self.search.blockSignals(True)
            self.search.setText(query.strip())
            self.search.blockSignals(False)
            self.render()
            self.toast(tr("AI 搜索完成 · 按 Esc 返回列表"))

    def closeEvent(self, event):
        if hasattr(self, "shell") and self.shell.tray and self.shell.tray.isVisible():
            event.ignore()
            self.hide()
            if not self.shell.settings.value("tray_tip", False, type=bool):
                self.shell.tray.showMessage(
                    "PromptDesk", tr("已最小化到托盘。右键托盘图标可完全退出。")
                )
                self.shell.settings.setValue("tray_tip", True)
        else:
            event.accept()

    def find(self):
        self.search.setFocus()
        self.search.selectAll()

    def hint(self):
        self.msg.setText(
            tr(
                "     Ctrl+N  新建     ·     Ctrl+E  编辑     ·     双击或 Ctrl+Enter  复制     ·     F5  刷新    "
            )
            + (
                (tr("·    唤起 ") + (self.shell.hot.name or "快捷键已被占用"))
                if hasattr(self, "shell")
                else ""
            )
        )

    def toast(self, s):
        self.msg.setText("     " + s)
        self.timer.start(3200)

    def reload(self):
        self.db.reload()
        self.render()
        self.toast(tr("已重新读取提示词库"))

    def order(self, n):
        self.sort = n
        self.render(self.row["id"] if self.row else None)

    def switch(self, g, key=None):
        self.group = g
        self.matches = None
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.render(key)

    def sidebar(self):
        clear(self.nav)
        cats = categories(self.db.d)
        totals = counts(self.db.d)
        self.colors = {c: COLORS[i % len(COLORS)] for i, c in enumerate(cats)}
        groups = [
            ("all", tr("全部提示词")),
            ("stars", tr("我的收藏")),
            ("recent", tr("最近复制")),
            ("trash", tr("回收站")),
        ]
        groups.extend(("cat/" + c, c) for c in cats)
        if self.group not in dict(groups):
            self.group = "all"
        for i, (g, t) in enumerate(groups):
            if i == 4:
                self.nav.addSpacing(12)
                line(self.nav)
                _, head = panel(self.nav, pad=(10, 5, 0, 0), h=True)
                label(head, tr("分类"), "muted")
                head.addStretch()
                button(head, "＋", self.category, "flat").setToolTip(tr("新建分类"))
            b = button(self.nav, "", lambda g=g: self.switch(g), "nav")
            b.setFixedHeight(40)
            b.setCheckable(True)
            b.setChecked(g == self.group)
            b.setToolTip(t)
            b.setAccessibleName(t)
            parts = QHBoxLayout(b)
            parts.setContentsMargins(10, 0, 10, 0)
            sym = icon(g) if i < 4 else icon("dot", self.colors[t], True)
            label(parts, "").setPixmap(sym.pixmap(18, 18))
            label(parts, b.fontMetrics().elidedText(t, Qt.ElideRight, 123))
            parts.addStretch()
            count = (
                totals.get(t, 0)
                if i >= 4
                else len(filter_rows(self.db.d, g, "", self.db.prefs))
            )
            label(parts, str(count), "muted")
            for child in b.findChildren(QLabel):
                child.setAttribute(Qt.WA_TransparentForMouseEvents)
        if not cats:
            button(self.nav, tr("＋ 新建分类"), self.category, "flat")
        self.nav.addStretch()
        self.total.setText(dict(groups)[self.group])
        self.total.setToolTip(dict(groups)[self.group])

    def render(self, key=None):
        self.sidebar()
        if self.matches is not None:
            index = {r["id"]: r for r in self.db.d["rows"]}
            self.rows = [index[k] for k in self.matches if k in index]
            self.total.setText(tr("AI 搜索结果"))
        else:
            self.rows = list(
                filter_rows(self.db.d, self.group, self.search.text(), self.db.prefs)
            )
            if self.sort == 3:
                self.rows.sort(key=lambda r: -r.get("uses", 0))
            elif self.sort:
                self.rows.sort(
                    key=lambda r: r["title" if self.sort == 1 else "cat"].casefold()
                )
            if self.group not in ("recent", "trash"):
                self.rows.sort(key=lambda r: not r.get("pinned", False))
        self.count.setText(tr("共 {} 条").format(len(self.rows)))
        self.list.blockSignals(True)
        self.list.clear()
        pos = 0
        for i, r in enumerate(self.rows):
            item = QListWidgetItem()
            item.setData(
                Qt.UserRole,
                (
                    {
                        k: r[k]
                        for k in ("title", "body", "cat", "pinned", "code")
                        if k in r
                    },
                    r["id"] in self.db.prefs["stars"],
                    self.colors.get(r["cat"], TEAL),
                ),
            )
            item.setData(Qt.AccessibleTextRole, r["title"] + " · " + r["cat"])
            item.setToolTip(r["title"] + "  ·  " + r["cat"])
            self.list.addItem(item)
            if r["id"] == key:
                pos = i
        self.list.setCurrentRow(pos if self.rows else -1)
        self.list.blockSignals(False)
        self.show_row(self.list.currentRow())

    def show_row(self, i):
        clear(self.detail)
        r = self.row = self.rows[i] if 0 <= i < len(self.rows) else None
        col = self.detail
        if not r:
            col.addStretch()
            q = self.search.text().strip()
            tips = {
                "stars": tr("点击星标，把常用提示词放在这里。"),
                "recent": tr("通过本窗口复制的提示词会显示在这里。"),
                "trash": tr("移入回收站的提示词可以在这里恢复。"),
            }
            label(
                col,
                tr("没有匹配的结果")
                if q
                else tips.get(self.group, tr("这个分类里还没有提示词")),
                "h2",
            ).setWordWrap(True)
            if q:
                button(col, tr("清空搜索"), self.search.clear)
            else:
                button(col, tr("新建提示词"), self.edit, "primary", "add")
            col.addStretch()
            return
        _, tools = panel(col, h=True)
        label(
            tools, tr("提示词详情") if self.group != "trash" else tr("回收站"), "muted"
        )
        if self.group == "trash":
            tools.addStretch()
            button(tools, tr("恢复"), self.modify, "primary", "back")
        else:
            star = button(tools, "", self.star, "flat")
            on = r["id"] in self.db.prefs["stars"]
            star.setIcon(icon("stars", "#e49a13" if on else "#798381", on))
            star.setToolTip(tr("取消收藏") if on else tr("收藏"))
            button(
                tools,
                tr("取消置顶") if r.get("pinned") else tr("置顶"),
                self.pin,
                "flat",
            )
            tools.addStretch()
            button(tools, tr("编辑"), self.modify, "", "edit")
            button(tools, tr("删除"), self.delete, "danger", "trash")
        if r.get("images"):
            button(
                tools,
                tr("图 ") + str(len(r["images"])),
                lambda: self.preview_images(r),
                "flat",
            )
        title = label(col, r["title"], "h1")
        title.setWordWrap(True)
        title.setMaximumHeight(80)
        title.setToolTip(r["title"])
        _, tags = panel(col, h=True)
        for t in (
            ([r.get("code")] if r.get("code") else [])
            + [r["cat"]]
            + r["tags"].split()[:2]
        ):
            tag = label(tags, t, "tag")
            tag.setMaximumWidth(145)
            tag.setToolTip(r["cat"] + "  " + r["tags"])
        tags.addStretch()
        if self.group != "trash":
            button(
                tags,
                tr("历史 ") + str(len(r.get("history", []))),
                self.history,
                "flat",
                "recent",
            )
        line(col)
        text = QPlainTextEdit()
        text.setObjectName("preview")
        text.setReadOnly(True)
        text.setPlainText(r["body"])
        text.setMinimumSize(80, 80)
        col.addWidget(text, 1)
        line(col)
        _, bottom = panel(col, h=True)
        label(
            bottom,
            tr("{} 字 · {} 次").format(len(r["body"]), r.get("uses", 0)),
            "muted",
        )
        bottom.addStretch()
        template = TOKEN.search(r["body"]) is not None
        if template:
            button(bottom, tr("复制原文"), lambda: self.copy_text(True))
        self.copy_button = button(
            bottom,
            tr("填写并复制") if template else tr("复制提示词"),
            self.copy_text,
            "primary",
            "copy",
        )

    def pin(self):
        r = self.db.lookup(self.row)
        self.db.save(
            dict(
                self.db.d,
                rows=[
                    dict(x, pinned=not x.get("pinned", False))
                    if x["id"] == r["id"]
                    else x
                    for x in self.db.d["rows"]
                ],
            )
        )
        self.render(r["id"])

    def preview_images(self, r):
        dlg = Gallery(self, r["images"])
        dlg.exec()
        dlg.deleteLater()

    def history(self):
        dlg = Versions(self, self.row)
        if dlg.exec():
            self.edit(self.row, revision=dlg.result)
        dlg.deleteLater()

    def card_action(self, item):
        from PySide6.QtGui import QCursor

        pt = self.list.viewport().mapFromGlobal(QCursor.pos())
        rect = self.list.visualItemRect(item)
        if (
            self.group != "trash"
            and rect.right() - 40 < pt.x()
            and 5 < pt.y() - rect.top() < 41
        ):
            self.star()

    def star(self):
        r = self.row
        p = copy.deepcopy(self.db.prefs)
        s = p["stars"]
        if r["id"] in s:
            s.remove(r["id"])
        else:
            s.append(r["id"])
        self.db.prefs_save(p)
        self.render(r["id"])
        self.toast(tr("已更新收藏"))

    def copy_text(self, raw=False):
        if not self.row:
            return
        r = self.row
        body = r["body"]
        if not raw and TOKEN.search(body):
            dlg = Parameters(self, body)
            accepted = dlg.exec()
            body = dlg.result
            dlg.deleteLater()
            if not accepted:
                return
        QApplication.clipboard().setText(body)
        if self.group != "trash":
            self.db.used(r["id"])
            self.render(r["id"])
        self.toast(tr("已复制「") + r["title"][:22] + tr("」 ·  在目标输入框按 Ctrl+V"))

    def category(self):
        name, ok = QInputDialog.getText(self, tr("新建分类"), tr("分类名称"))
        name = name.strip()
        if not ok or not name:
            return
        name = folder_name(name)
        if name in categories(self.db.d):
            return notice(self, tr("此分类已存在。"))
        d = copy.deepcopy(self.db.d)
        d["cats"].append(name)
        self.db.save(d)
        self.switch("cat/" + name)

    def delete(self):
        if not self.row:
            return
        if (
            QMessageBox.question(
                self,
                tr("移入回收站"),
                tr("将选中提示词移入回收站？可在回收站恢复。"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.db.delete(self.row)
            self.render()
            self.toast(tr("已移入回收站，可在左侧恢复"))

    def collect(self):
        text = QApplication.clipboard().text()
        if not text.strip():
            return notice(self, tr("请先复制一段文字。"))
        self.edit(text=text)

    def modify(self):
        if self.row:
            self.edit(self.row, self.group == "trash")

    def edit(self, old=None, restore=False, text="", revision=None):
        dlg = Editor(self, old, restore, text, revision)
        if dlg.exec():
            self.switch("all", dlg.saved)
            self.toast(tr("已保存到本地提示词库"))
        dlg.deleteLater()

    def batch_import(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("批量导入提示词"), "", "提示词文件 (*.xlsx *.md *.json)"
        )
        if not paths:
            return
        added, duplicates, errors = plan(paths, self.db.d["rows"])
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("导入预览"))
        dlg.resize(620, 470)
        col = QVBoxLayout(dlg)
        label(
            col,
            tr("新增 {}   ·   重复跳过 {}   ·   异常 {}").format(
                len(added), duplicates, len(errors)
            ),
            "h2",
        )
        label(col, tr("只追加有效条目，同名但内容不同的条目会保留两份。"), "muted")
        log = QPlainTextEdit()
        log.setReadOnly(True)
        log.setObjectName("input")
        log.setPlainText(
            "\n".join(errors + [f"＋ {r['title']}   /   {r['cat']}" for r in added])
        )
        col.addWidget(log)
        _, bar = panel(col, h=True)
        bar.addStretch()
        button(bar, tr("取消"), dlg.reject)
        button(bar, tr("确认导入"), dlg.accept, "primary").setEnabled(bool(added))
        ok = dlg.exec()
        dlg.deleteLater()
        if not ok or not added:
            return
        d = copy.deepcopy(self.db.d)
        d["rows"] = added + d["rows"]
        self.db.save(d)
        self.db.reload()
        if self.db.d != d:
            raise ValueError("回读校验失败，请检查备份。")
        self.switch("all")
        self.toast(
            f"已导入 {len(added)} 条，跳过 {duplicates} 条重复记录、{len(errors)} 个异常"
        )

    def target(self, full=False):
        filters = (
            "JSON (*.json)"
            if full
            else "Excel (*.xlsx);;Markdown (*.md);;JSON (*.json)"
        )
        base = "PromptDesk-完整备份" if full else "PromptDesk-提示词"
        path, fmt = QFileDialog.getSaveFileName(
            self,
            tr("另存为"),
            base + "-" + datetime.now().strftime("%Y%m%d-%H%M%S"),
            filters,
        )
        if not path:
            return None
        p = Path(path)
        if not p.suffix:
            p = p.with_suffix("." + fmt.split("*.")[1].split(")")[0])
            if (
                p.exists()
                and QMessageBox.question(
                    self,
                    tr("覆盖文件"),
                    tr("目标文件已经存在，确认覆盖？"),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return None
        if p.resolve().is_relative_to(self.db.home.resolve()):
            raise ValueError("请选择数据目录之外的位置。")
        return p

    def export(self, all_rows):
        rows = self.db.d["rows"] if all_rows else self.rows
        if not rows:
            return notice(self, "当前没有可导出的提示词。")
        if self.group == "trash" and not all_rows:
            return notice(self, "请先恢复需要导出的提示词。")
        path = self.target()
        if path:
            export_file(path, rows)
            self.toast(f"已导出 {len(rows)} 条 · {path.name}")

    def backup_copy(self):
        path = self.target(True)
        if path:
            if path.suffix.lower() != ".json":
                raise ValueError("完整备份请选 .json 后缀。")
            atomic(path, self.db.raw)
            self.toast("完整备份已保存，含回收站与版本记录")

    def backup(self):
        self.db.backups.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(
            self, tr("选择要恢复的历史版本"), str(self.db.backups), "完整备份 (*.json)"
        )
        if not path:
            return
        d = read_backup(self, Path(path).read_bytes())
        if d is None:
            return
        if (
            QMessageBox.question(
                self,
                tr("恢复历史版本"),
                tr("恢复 {} 条提示词及对应回收站？会先备份当前版本。").format(
                    len(d["rows"])
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.db.save(d)
            self.switch("all")
            self.toast(tr("已恢复历史版本"))


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(ROOT / "desk.ico")))
    app.setStyleSheet((ROOT / "theme.qss").read_text("utf8"))

    def error(kind, value, tb):
        if sys.stderr:
            traceback.print_exception(kind, value, tb)
        notice(app.activeWindow(), "操作未完成\n" + str(value))

    sys.excepthook = error
    portable = (
        getattr(sys, "frozen", False)
        and (Path(sys.executable).parent / "portable.flag").is_file()
    )
    home = (
        Path(sys.executable).parent / "UserData"
        if portable
        else Path(os.environ["LOCALAPPDATA"]) / "PromptDesk"
    )
    app.setProperty("portable", bool(portable))
    set_language(
        QSettings(str(home / "display.ini"), QSettings.IniFormat).value("lang", "zh")
    )
    home.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(home / "application.lock"))
    if not lock.tryLock(100):
        if wake_existing(home):
            return 0
        notice(None, "提示词库已经打开，请从任务栏切换到原窗口。")
        return 0
    try:
        db = unlock(home / "data")
    except Exception as exc:
        notice(None, str(exc))
        return 1
    if db is None:
        return 0
    window = Desk(db)
    window.shell = Shell(window, ROOT, home)
    window.hint()
    QTimer.singleShot(2500, lambda: check_startup(window))
    window.autorun.setVisible(not portable)
    if "--tray" not in sys.argv or not window.shell.tray:
        window.show()
    if sys.stdout:
        print(
            "PromptDesk 3.0.2",
            "hotkey",
            window.shell.hot.name or "unavailable",
            "tray",
            bool(window.shell.tray),
            "prompts",
            len(db.d["rows"]),
            "expand",
            window.shell.expand.active,
            window.shell.expand.collect_key,
            window.shell.expand.menu_key,
            flush=True,
        )
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
