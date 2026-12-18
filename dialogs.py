from words import tr
import json
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt, QProcess, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QPushButton,
    QHBoxLayout,
    QVBoxLayout,
    QPlainTextEdit,
    QComboBox,
    QScrollArea,
    QWidget,
    QCheckBox,
    QApplication,
)
from prompt_tools import (
    parse,
    fill,
    ai_request,
    ai_result,
    codex_path,
    arguments,
    SCHEMA,
)


def caption(layout, text, style="muted"):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    w.setObjectName(style)
    w.setText(text)
    layout.addWidget(w)
    return w


def action(layout, title, call, primary=False):
    b = QPushButton(title)
    b.setAutoDefault(False)
    if primary:
        b.setObjectName("primary")
    b.clicked.connect(lambda: call())
    layout.addWidget(b)
    return b


def view(layout):
    w = QPlainTextEdit()
    w.setReadOnly(True)
    w.setObjectName("input")
    layout.addWidget(w, 1)
    return w


class Panel(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, min(660, self.screen().availableGeometry().height() - 65))
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(22, 18, 22, 18)
        self.layout_box.setSpacing(12)
        caption(self.layout_box, title, "h1")
        self.bar = QHBoxLayout()

    def finish_layout(self):
        self.layout_box.addLayout(self.bar)


class Parameters(Panel):
    def __init__(self, parent, body):
        super().__init__(parent, tr("填写参数"))
        self.source = body
        self.inputs = {}
        caption(
            self.layout_box,
            tr("同名变量只需填写一次。填写内容只用于本次复制，不会修改原模板。"),
        )
        area = QScrollArea()
        area.setWidgetResizable(True)
        self.layout_box.addWidget(area, 1)
        form = QWidget()
        area.setWidget(form)
        fields = QVBoxLayout(form)
        for name, (default, options) in parse(body).items():
            caption(fields, name, "")
            if options:
                w = QComboBox()
                w.addItems(options)
                w.setCurrentText(default)
                w.currentTextChanged.connect(self.refresh)
            else:
                w = QPlainTextEdit()
                w.setObjectName("input")
                w.setFixedHeight(68)
                w.setPlainText(default)
                w.setPlaceholderText("输入" + name)
                w.textChanged.connect(self.refresh)
            fields.addWidget(w)
            self.inputs[name] = w
        fields.addStretch()
        caption(self.layout_box, tr("实时预览"))
        self.preview = view(self.layout_box)
        self.note = caption(self.bar, "")
        self.bar.addStretch()
        action(self.bar, tr("取消"), self.reject)
        self.ok = action(self.bar, tr("复制填好的正文"), self.accept, True)
        self.finish_layout()
        self.refresh()

    def refresh(self, *args):
        values = {
            k: w.currentText() if isinstance(w, QComboBox) else w.toPlainText()
            for k, w in self.inputs.items()
        }
        missing = sum(not v.strip() for v in values.values())
        self.result = fill(self.source, values, False)
        self.preview.setPlainText(self.result)
        self.ok.setEnabled(not missing)
        self.note.setText(
            tr("还有 {} 项未填").format(missing) if missing else tr("已填写完整")
        )


class Versions(Panel):
    def __init__(self, parent, row):
        super().__init__(parent, tr("版本历史"))
        self.items = [row] + [v["row"] for v in row.get("history", [])]
        caption(
            self.layout_box,
            tr("保留最近 30 个修改前的版本。选择旧版后可先编辑，保存后才会更新。"),
        )
        self.pick = QComboBox()
        self.pick.addItem(tr("当前版本"))
        for i, v in enumerate(row.get("history", [])):
            self.pick.addItem(
                f"{v['at'].replace('T', ' ')}  ·  {v['row']['title']}  #{len(self.items) - i - 1}"
            )
        self.layout_box.addWidget(self.pick)
        self.title = caption(self.layout_box, "", "h2")
        self.meta = caption(self.layout_box, "")
        self.preview = view(self.layout_box)
        self.bar.addStretch()
        action(self.bar, tr("关闭"), self.reject)
        action(self.bar, tr("复制此版本"), self.copy)
        self.diff = QCheckBox(tr("对比当前正文"))
        self.bar.insertWidget(0, self.diff)
        self.diff.toggled.connect(lambda _: self.select(self.pick.currentIndex()))
        self.use = action(self.bar, tr("恢复到编辑器"), self.accept, True)
        self.finish_layout()
        self.pick.currentIndexChanged.connect(self.select)
        self.select(0)

    def select(self, i):
        self.result = r = self.items[i]
        self.title.setText(r["title"])
        self.meta.setText("   ·   ".join([r["cat"], r["tags"]]))
        self.diff.setEnabled(i > 0)
        if i and self.diff.isChecked():
            from difflib import unified_diff

            lines = unified_diff(
                r["body"].splitlines(),
                self.items[0]["body"].splitlines(),
                fromfile="所选旧版",
                tofile=tr("当前版本"),
                lineterm="",
            )
            self.preview.setPlainText("\n".join(lines) or tr("正文没有行内容差异。"))
        else:
            self.preview.setPlainText(r["body"])
        self.use.setEnabled(i > 0)

    def copy(self):
        QApplication.clipboard().setText(self.result["body"])
        self.setWindowTitle("已复制此版本")


class Suggest(Panel):
    def __init__(self, parent, body):
        super().__init__(parent, "AI 优化")
        self.body = body
        self.worker = None
        self.temp = None
        caption(
            self.layout_box,
            "点击生成后，将下方正文交给已登录的 Codex CLI 在线处理，使用账号额度。请先移除敏感内容。不会自动保存。",
        )
        self.status = caption(self.layout_box, "待发送的正文", "h2")
        self.preview = view(self.layout_box)
        self.preview.setPlainText(body)
        self.checks = {}
        for key, name in [
            ("title", tr("标题")),
            ("tags", tr("标签")),
            ("body", "优化后的正文"),
        ]:
            box = QCheckBox(name)
            box.setChecked(True)
            box.hide()
            self.layout_box.addWidget(box)
            self.checks[key] = box
        self.bar.addStretch()
        action(self.bar, tr("取消"), self.reject)
        self.go = action(self.bar, "生成建议", self.start, True)
        self.apply_btn = action(self.bar, "应用勾选项", self.accept, True)
        self.apply_btn.hide()
        self.finish_layout()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.timeout)

    def start(self):
        program = codex_path()
        if not program:
            self.status.setText("未找到 codex.exe。请安装 Codex CLI 并登录后重试。")
            return
        try:
            prompt = ai_request(self.body)
        except ValueError as e:
            self.status.setText(str(e))
            return
        self.temp = tempfile.TemporaryDirectory(
            prefix="promptdesk-", ignore_cleanup_errors=True
        )
        folder = Path(self.temp.name)
        (folder / "schema.json").write_text(json.dumps(SCHEMA), encoding="utf8")
        proc = QProcess(self)
        self.worker = proc
        proc.setWorkingDirectory(str(folder))
        proc.setStandardErrorFile(QProcess.nullDevice())
        proc.setStandardOutputFile(QProcess.nullDevice())
        proc.finished.connect(lambda code, *_: self.done(proc, code))
        proc.errorOccurred.connect(
            lambda err: self.fail("无法启动 Codex CLI，请检查安装。")
            if err == QProcess.FailedToStart and self.worker is proc
            else None
        )
        self.status.setText("正在生成标题、标签和优化正文…")
        self.go.setEnabled(False)
        self.timer.start(120000)
        proc.start(program, arguments())
        if self.worker is proc:
            proc.write(prompt.encode("utf8"))
            proc.closeWriteChannel()

    def done(self, proc, code):
        if proc is not self.worker:
            return
        if code:
            self.fail("生成失败。请检查 Codex 登录、网络、版本和额度后重试。")
            return
        try:
            raw = (Path(self.temp.name) / "answer.json").read_text("utf-8-sig")
            self.result = ai_result(raw, self.body)
        except (OSError, ValueError) as exc:
            self.fail(
                str(exc) if isinstance(exc, ValueError) else "没有收到有效的结果。"
            )
            return
        self.cleanup()
        self.status.setText("预览建议，勾选要带回编辑器的内容")
        self.preview.setPlainText(
            self.result["title"]
            + "\n"
            + self.result["tags"]
            + "\n\n"
            + self.result["body"]
        )
        for box in self.checks.values():
            box.show()
        self.go.hide()
        self.apply_btn.show()

    def cleanup(self):
        self.timer.stop()
        proc, self.worker = self.worker, None
        if proc:
            if proc.state() != QProcess.NotRunning:
                proc.kill()
                proc.waitForFinished(2000)
            proc.deleteLater()
        if self.temp:
            self.temp.cleanup()
            self.temp = None

    def fail(self, message):
        self.cleanup()
        self.status.setText(message)
        self.go.setEnabled(True)

    def timeout(self):
        self.fail("等待超过两分钟，已取消本次生成。")

    def reject(self):
        self.cleanup()
        super().reject()
