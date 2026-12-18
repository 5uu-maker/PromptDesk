"""Prompt selection. The query stays only in the local dialog."""

from words import tr
import unicodedata

from PySide6.QtCore import Qt, QEvent, QSize
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
)
from dialogs import caption


def normal(value):
    return unicodedata.normalize("NFKC", value).casefold()


def score(term, fields):
    for rank, value in enumerate(fields):
        if term == value:
            return rank
    for rank, value in enumerate(fields):
        if value.startswith(term):
            return 6 + rank
        if term in value:
            return 12 + rank
    if len(term) >= 2:
        for rank, value in enumerate(fields[:3]):
            letters = iter(value)
            if all(ch in letters for ch in term):
                return 20 + rank
    return None


def rank_rows(rows, query, stars):
    terms = normal(query).split()
    ranked = []
    stars = set(stars)
    for index, r in enumerate(rows):
        if terms:
            fields = [
                normal(r.get(k, "")) for k in ("code", "title", "tags", "cat", "body")
            ]
            fields[0] = fields[0].lstrip(":")
            scores = [score(t.lstrip(":") or t, fields) for t in terms]
            if None in scores:
                continue
            relevance = sum(scores)
        else:
            relevance = 0
        ranked.append(
            (
                (
                    relevance,
                    not r.get("pinned"),
                    r["id"] not in stars,
                    -r.get("uses", 0),
                    index,
                ),
                r,
            )
        )
    return [r for _, r in sorted(ranked, key=lambda item: item[0])]


class QuickMenu(QDialog):
    def __init__(self, data, prefix="", anchor=None):
        super().__init__(
            None, Qt.Tool | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint
        )
        self.setWindowTitle(tr("PromptDesk 快捷插入"))
        self.data = data
        self.choice = None
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(9)
        self.query = QLineEdit()
        self.query.setPlaceholderText(tr("搜索提示词、分类、标签或短码"))
        self.query.setClearButtonEnabled(True)
        self.query.setText(prefix)
        box.addWidget(self.query)
        self.items = QListWidget()
        self.items.setStyleSheet(
            "QListWidget::item {padding:5px;border-radius:6px;} QListWidget::item:selected {background:#006c5b;color:white;} QListWidget::item:hover:!selected {background:#80808022;}"
        )
        self.items.setFocusPolicy(Qt.NoFocus)
        box.addWidget(self.items, 1)
        self.status = caption(box, "")
        self.query.installEventFilter(self)
        self.query.textChanged.connect(self.rebuild)
        self.items.itemClicked.connect(self.choose)
        self.query.returnPressed.connect(self.choose)
        self.rebuild()
        p = anchor or QCursor.pos()
        area = (
            QGuiApplication.screenAt(p) or QGuiApplication.primaryScreen()
        ).availableGeometry()
        self.resize(min(470, area.width()), min(388, area.height()))
        top = (
            p.y() + 12
            if p.y() + 12 + self.height() <= area.bottom()
            else p.y() - self.height() - 14
        )
        self.move(
            max(area.left(), min(p.x(), area.right() - self.width())),
            max(area.top(), min(top, area.bottom() - self.height())),
        )
        self.query.setFocus()
        self.query.setCursorPosition(len(prefix))

    def rebuild(self):
        self.items.clear()
        self.results = rank_rows(
            self.data["rows"], self.query.text(), self.data["stars"]
        )
        stars = set(self.data["stars"])
        for r in self.results[:80]:
            flag = "◆ " if r.get("pinned") else "★ " if r["id"] in stars else ""
            code = r.get("code", "")
            item = QListWidgetItem(f"{flag}{code}   {r['title']}    ·    {r['cat']}")
            item.setSizeHint(QSize(1, 38))
            self.items.addItem(item)
        self.items.setCurrentRow(0)
        count = len(self.results)
        self.status.setText(
            (f"{count} 条" if count <= 80 else f"前 80 / {count} 条")
            + tr("    ↑↓ 选择    Enter 插入    Esc 取消")
            if count
            else tr("没有匹配项，换个关键词试试。")
        )

    def eventFilter(self, watched, event):
        if (
            event.type() == QEvent.KeyPress
            and event.key() in (Qt.Key_Up, Qt.Key_Down)
            and self.items.count()
        ):
            step = 1 if event.key() == Qt.Key_Down else -1
            self.items.setCurrentRow(
                (self.items.currentRow() + step) % self.items.count()
            )
            return True
        return super().eventFilter(watched, event)

    def choose(self, *args):
        index = self.items.currentRow()
        if index >= 0:
            self.choice = self.results[index]
            self.accept()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == QEvent.ActivationChange
            and self.choice is None
            and self.isVisible()
            and not self.isActiveWindow()
        ):
            self.reject()
