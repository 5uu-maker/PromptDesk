"""Local folder, bulk edit, comparison and composition tools."""

from words import tr
from PySide6.QtCore import Qt, QMimeData
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

import organize as op

ID = Qt.UserRole
MIME = "application/x-promptdesk-selection"


def bar(layout):
    row = QHBoxLayout()
    layout.addLayout(row)
    return row


def button(row, text, fn=None, style=""):
    b = QPushButton(text)
    b.setAutoDefault(False)
    if style:
        b.setObjectName(style)
    if fn:
        b.clicked.connect(lambda checked=False: fn())
    row.addWidget(b)
    return b


def note(row, text="", style="muted"):
    w = QLabel()
    w.setObjectName(style)
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    row.addWidget(w)
    return w


def preview():
    area = QPlainTextEdit()
    area.setObjectName("input")
    area.setReadOnly(True)
    return area


class Tree(QTreeWidget):
    def __init__(self, manager, folder=False):
        super().__init__()
        self.manager = manager
        self.folder = folder
        self.setAcceptDrops(True)
        self.setDragEnabled(not folder)
        self.setDragDropMode(
            QAbstractItemView.DropOnly if folder else QAbstractItemView.DragDrop
        )
        self.setDropIndicatorShown(True)
        self.setIndentation(16)
        self.setStyleSheet("""
            QTreeWidget{border:1px solid #869390;border-radius:7px;outline:none;}
            QTreeWidget::item{height:34px;padding:0 3px;}
            QTreeWidget::item:selected{color:white;background:#007662;}
            QHeaderView::section{padding:6px;background:#e6f5ef;color:#226e60;border:none;text-align:left;}
        """)

    def startDrag(self, actions):
        if not self.manager.selected():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MIME, b"1")
        drag.setMimeData(mime)
        drag.exec(Qt.MoveAction)

    def allowed(self, event):
        return event.source() is self.manager.table and event.mimeData().hasFormat(MIME)

    def dragEnterEvent(self, event):
        if self.allowed(event):
            event.setDropAction(Qt.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not self.allowed(event):
            return event.ignore()
        item = self.itemAt(event.position().toPoint())
        if self.folder and (not item or not item.data(0, ID)):
            return event.ignore()
        if not self.folder and not self.manager.can_sort():
            return event.ignore()
        super().dragMoveEvent(event)
        event.setDropAction(Qt.MoveAction)
        event.accept()

    def dropEvent(self, event):
        if not self.allowed(event):
            return event.ignore()
        pos = event.position().toPoint()
        item = self.itemAt(pos)
        if self.folder:
            if not item or not item.data(0, ID):
                return event.ignore()
            self.manager.apply("move", item.data(0, ID))
        else:
            if not self.manager.can_sort():
                return event.ignore()
            if item and pos.y() > self.visualItemRect(item).center().y():
                item = self.itemBelow(item)
            self.manager.sort_before(item.data(0, ID) if item else None)
        event.setDropAction(Qt.MoveAction)
        event.accept()


class Manager(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.composed = ""
        self.setWindowTitle(tr("整理提示词"))
        self.resize(1050, 690)
        page = QVBoxLayout(self)
        page.setContentsMargins(20, 18, 20, 18)
        page.setSpacing(12)
        top = bar(page)
        note(top, tr("整理提示词"), "h1")
        top.addStretch()
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText(tr("搜索当前文件夹及子目录"))
        top.addWidget(self.query, 1)
        self.mode = QComboBox()
        self.mode.addItems([tr("手动顺序"), tr("使用最多"), tr("置顶优先")])
        top.addWidget(self.mode)
        button(top, tr("查找相似"), self.duplicates)
        tools = bar(page)
        b = button(tools, tr("文件夹"))
        menu = QMenu(b)
        for title, kind in [
            (tr("新建根目录"), "root"),
            (tr("新建子目录"), "child"),
            (tr("重命名或移动…"), "rename"),
            (tr("删除空目录"), "delete"),
        ]:
            menu.addAction(title, lambda checked=False, k=kind: self.edit_folder(k))
        b.setMenu(menu)
        tools.addStretch()
        self.commands = []
        for title, fn in [
            (tr("移动"), self.move_selected),
            (tr("标签"), self.tag),
            (tr("置顶"), self.pin),
            (tr("移入回收站"), self.trash),
            (tr("组合为新稿"), self.combine),
        ]:
            self.commands.append(
                button(
                    tools,
                    title,
                    fn,
                    "primary"
                    if title == tr("组合为新稿")
                    else "danger"
                    if title == tr("移入回收站")
                    else "",
                )
            )
        split = QSplitter(Qt.Horizontal)
        page.addWidget(split, 1)
        self.tree = Tree(self, True)
        self.tree.setHeaderLabel(tr("文件夹"))
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table = Tree(self)
        self.table.setHeaderLabels(
            [tr("提示词"), tr("文件夹"), tr("标签"), tr("使用次数")]
        )
        self.table.setRootIsDecorated(False)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.header().setStretchLastSection(False)
        self.table.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.header().setMinimumSectionSize(84)
        self.table.setColumnWidth(1, 180)
        self.table.setColumnWidth(2, 155)
        self.table.setColumnWidth(3, 90)
        split.addWidget(self.tree)
        split.addWidget(self.table)
        split.setSizes([230, 770])
        self.info = note(page)
        bottom = bar(page)
        note(
            bottom,
            tr(
                "Ctrl / Shift 多选 · 拖到左侧移动 · 在全部提示词的手动顺序下拖动排序 · 操作自动保存"
            ),
        )
        bottom.addStretch()
        button(bottom, tr("完成"), self.accept)
        self.tree.currentItemChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self.update_info)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.query.textChanged.connect(self.refresh)
        self.reload("")

    def folder(self):
        item = self.tree.currentItem()
        return item.data(0, ID) if item else ""

    def reload(self, path, ids=()):
        self.tree.blockSignals(True)
        self.tree.clear()
        totals = op.counts(self.db.d)
        items = {}
        for name in ["", *op.folders(self.db.d)]:
            parent, _, leaf = name.rpartition("/")
            node = QTreeWidgetItem(
                items.get(parent, self.tree),
                [(leaf or tr("全部提示词")) + "   " + str(totals[name])],
            )
            node.setData(0, ID, name)
            items[name] = node
        self.tree.expandAll()
        self.tree.setCurrentItem(items.get(path, items[""]))
        self.tree.blockSignals(False)
        self.refresh()
        self.select(ids)

    def can_sort(self):
        return (
            not self.folder()
            and not self.query.text().strip()
            and not self.mode.currentIndex()
        )

    def refresh(self, *args):
        terms = self.query.text().casefold().split()
        path = self.folder()
        self.rows = [
            r
            for r in self.db.d["rows"]
            if op.inside(r["cat"], path)
            and all(
                t
                in " ".join(
                    r.get(f, "") for f in ("title", "cat", "tags", "body", "code")
                ).casefold()
                for t in terms
            )
        ]
        if self.mode.currentIndex():
            key = "uses" if self.mode.currentIndex() == 1 else "pinned"
            self.rows.sort(key=lambda r: r.get(key, 0), reverse=True)
        self.table.blockSignals(True)
        self.table.clear()
        for r in self.rows:
            values = [
                ("↑  " if r.get("pinned") else "") + r["title"],
                r["cat"],
                r["tags"],
                str(r.get("uses", 0)),
            ]
            obj = QTreeWidgetItem(self.table, values)
            obj.setData(0, ID, r["id"])
            obj.setTextAlignment(3, Qt.AlignCenter)
            for col, text in enumerate(values):
                obj.setToolTip(col, text)
        self.table.blockSignals(False)
        self.update_info()

    def selected(self):
        ids = {i.data(0, ID) for i in self.table.selectedItems()}
        return [r for r in self.rows if r["id"] in ids]

    def select(self, ids):
        keys = set(ids)
        self.table.blockSignals(True)
        self.table.clearSelection()
        for i, row in enumerate(self.rows):
            if row["id"] in keys:
                self.table.topLevelItem(i).setSelected(True)
        self.table.blockSignals(False)
        if self.table.selectedItems():
            self.table.scrollToItem(self.table.selectedItems()[0])
        self.update_info()

    def update_info(self):
        chosen = self.selected()
        n = len(chosen)
        total = sum(r.get("uses", 0) for r in self.rows)
        self.info.setText(
            tr("当前列表 {} 条   ·   累计使用 {} 次   ·   已选 {} 条").format(
                len(self.rows), total, n
            )
        )
        for b in self.commands:
            b.setEnabled(bool(n))
        self.commands[-1].setEnabled(n >= 2)
        self.commands[2].setText(
            tr("取消置顶") if n and all(r.get("pinned") for r in chosen) else tr("置顶")
        )

    def commit(self, fn, ids=(), path=None):
        try:
            d = fn()
            if d != self.db.d:
                self.db.save(d)
            self.reload(self.folder() if path is None else path, ids)
        except Exception as e:
            QMessageBox.warning(self, "未保存", str(e))

    def sort_before(self, before):
        ids = [r["id"] for r in self.selected()]
        self.commit(lambda: op.reorder(self.db.d, ids, before), ids)

    def apply(self, action, value=""):
        ids = [r["id"] for r in self.selected()]
        self.commit(
            lambda: op.batch(self.db.d, ids, action, value),
            ids,
            value if action == "move" else None,
        )

    def edit_folder(self, kind):
        source = self.folder() if kind in ("rename", "delete") else ""
        if kind in ("rename", "delete") and not source:
            return QMessageBox.information(
                self, tr("文件夹"), "请先在左侧选中一个文件夹。"
            )
        if kind == "delete":
            return self.commit(
                lambda: op.change_folder(self.db.d, source, None),
                path=source.rpartition("/")[0],
            )
        initial = source or (
            self.folder() + "/" if self.folder() and kind == "child" else ""
        )
        target, ok = QInputDialog.getText(
            self,
            tr("编辑文件夹"),
            tr("完整路径，例如 工作/策划。更改上级会一起移动子目录。"),
            text=initial,
        )
        if ok:
            self.commit(
                lambda: op.change_folder(self.db.d, source, target),
                path="/".join(x.strip() for x in target.split("/")),
            )

    def move_selected(self):
        path, ok = QInputDialog.getItem(
            self,
            tr("移动提示词"),
            tr("选择文件夹或输入新路径"),
            op.folders(self.db.d),
            0,
            True,
        )
        if ok:
            self.apply("move", path)

    def tag(self):
        options = [tr("追加标签"), tr("移除指定标签"), tr("替换所有标签")]
        what, ok = QInputDialog.getItem(
            self, tr("批量修改标签"), tr("操作"), options, 0, False
        )
        if ok:
            text, ok = QInputDialog.getText(
                self,
                what,
                tr("多个标签用空格分隔")
                + (tr("，留空将清除所有标签") if what == options[2] else ""),
            )
            if ok and (text.strip() or what == options[2]):
                self.apply(["add", "remove", "replace"][options.index(what)], text)

    def pin(self):
        self.apply("pin", not all(r.get("pinned") for r in self.selected()))

    def trash(self):
        if (
            QMessageBox.question(
                self,
                tr("移入回收站"),
                tr("将已选 {} 条提示词移入回收站？").format(len(self.selected())),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            self.apply("trash")

    def combine(self):
        rows = self.selected()
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("组合为新稿"))
        dialog.resize(680, 520)
        box = QVBoxLayout(dialog)
        note(box, tr("上下拖动以调整组合顺序。正文将在新草稿中打开，原文不变。"))
        queue = QListWidget()
        queue.setDragDropMode(QAbstractItemView.InternalMove)
        queue.setDefaultDropAction(Qt.MoveAction)
        for i, r in enumerate(rows):
            item = QListWidgetItem(r["title"] + "   ·   " + r["cat"], queue)
            item.setData(ID, i)
        box.addWidget(queue, 1)
        sep = QComboBox()
        sep.addItems([tr("空行分隔"), tr("换行分隔"), tr("分隔线")])
        box.addWidget(sep)
        area = preview()
        box.addWidget(area, 2)

        def render(*args):
            ordered = [rows[queue.item(i).data(ID)] for i in range(queue.count())]
            area.setPlainText(
                op.compose(ordered, ["\n\n", "\n", "\n\n---\n\n"][sep.currentIndex()])
            )

        sep.currentIndexChanged.connect(render)
        queue.model().rowsMoved.connect(render)
        render()
        bottom = bar(box)
        bottom.addStretch()
        button(bottom, tr("取消"), dialog.reject)
        button(bottom, tr("打开新草稿"), dialog.accept, "primary")
        if dialog.exec():
            render()
            self.composed = area.toPlainText()
            self.accept()

    def duplicates(self):
        rows = self.rows
        pairs = op.similar(rows, 301)
        if not pairs:
            return QMessageBox.information(
                self, tr("查找相似"), "当前列表中没有正文相似度达到 80% 的提示词。"
            )
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("对比相似正文"))
        dialog.resize(800, 580)
        layout = QVBoxLayout(dialog)
        note(
            layout,
            (
                "仅显示前 300 对，请缩小查找范围。"
                if len(pairs) > 300
                else f"发现 {len(pairs)} 对。"
            )
            + "按连续三字符重合度估算，选择一对查看全文。",
        )
        matches = QListWidget()
        for score, i, j in pairs[:300]:
            matches.addItem(
                f"{score:.1%}    {rows[i]['title']}   ↔   {rows[j]['title']}"
            )
        layout.addWidget(matches, 1)
        body = bar(layout)
        left, right = preview(), preview()
        body.addWidget(left)
        body.addWidget(right)

        def display(k):
            for w, index in zip((left, right), pairs[k][1:]):
                r = rows[index]
                w.setPlainText(r["title"] + " · " + r["cat"] + "\n\n" + r["body"])

        matches.currentRowChanged.connect(display)
        matches.setCurrentRow(0)
        bottom = bar(layout)
        bottom.addStretch()
        button(bottom, tr("关闭"), dialog.reject)
        button(bottom, tr("在列表选中这两条"), dialog.accept, "primary")
        if dialog.exec():
            self.select([rows[k]["id"] for k in pairs[matches.currentRow()][1:]])
