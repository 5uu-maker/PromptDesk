"""Opt-in AI tools. All calls are user-initiated from a payload preview."""

from words import tr
import os
from pathlib import Path
import tempfile

from PySide6.QtCore import QProcess, QTimer, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkRequest
from PySide6.QtWidgets import (
    QComboBox,
    QCheckBox,
    QDialog,
    QLineEdit,
    QHBoxLayout,
    QMessageBox,
)
from dialogs import Panel, caption, view, action
from prompt_tools import arguments, codex_path
import ai_protocol as ai


def assist(parent, row, categories):
    if not row["body"].strip() or len(row["body"]) > 30000:
        QMessageBox.information(
            parent,
            tr("AI 助手"),
            "请先输入 1 至 30000 字的正文，反推模板时可直接粘贴成品。",
        )
        return None
    dialog = Tools(parent, body=row["body"], categories=categories)
    try:
        if dialog.exec() == QDialog.Accepted:
            return {
                k: v for k, v in dialog.answer.items() if dialog.checks[k].isChecked()
            }
    finally:
        dialog.cleanup()
        dialog.deleteLater()


def search(parent, rows, query):
    if not rows:
        QMessageBox.information(parent, tr("AI 搜索"), "没有可搜索的提示词。")
        return None
    dialog = Tools(parent, rows=rows, query=query)
    try:
        if dialog.exec() == QDialog.Accepted:
            return dialog.answer
    finally:
        dialog.cleanup()
        dialog.deleteLater()


class Tools(Panel):
    def __init__(self, parent, body="", categories=(), rows=None, query=""):
        super().__init__(
            parent, tr("AI 搜索") if rows is not None else tr("AI 提示词助手")
        )
        self.find = rows is not None
        self.body = body
        self.categories = list(categories)
        self.rows = rows
        self.proc = self.temp = self.reply = self.manager = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.fail("已等待两分钟，停止本次请求。"))
        self.controls = []

        def line():
            layout = QHBoxLayout()
            self.layout_box.addLayout(layout)
            return layout

        def field(widget, layout):
            self.controls.append(widget)
            layout.addWidget(widget)
            return widget

        top = line()
        self.service = field(QComboBox(), top)
        self.service.addItems(list(ai.SERVICES))
        self.model = field(QLineEdit(), top)
        self.model.setPlaceholderText(tr("模型 ID"))
        self.key = field(QLineEdit(), top)
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setMaxLength(1024)
        opts = line()
        if self.find:
            self.query = field(QLineEdit(), opts)
            self.query.setMaxLength(300)
            self.query.setPlaceholderText(tr("例如，找能把文章改成视频脚本的模板"))
            self.query.setText(query)
            self.query.textChanged.connect(self.refresh)
            self.extra = field(QCheckBox(tr("附正文前 120 字")), opts)
        else:
            self.operation = field(QComboBox(), opts)
            self.operation.addItems([tr(mode) for mode in ai.MODES])
            self.operation.currentIndexChanged.connect(self.refresh)
            self.extra = field(QCheckBox(tr("附现有分类供参考")), opts)
        self.extra.toggled.connect(self.refresh)
        self.warning = caption(self.layout_box, "")
        self.status = caption(self.layout_box, "", "h2")
        self.preview = view(self.layout_box)
        checks = line()
        self.checks = {}
        if not self.find:
            for k, label in ai.LABELS.items():
                box = QCheckBox(tr(label))
                checks.addWidget(box)
                box.toggled.connect(self.checked)
                self.checks[k] = box
        self.bar.addStretch()
        action(self.bar, tr("取消"), self.reject)
        self.back = action(self.bar, tr("重新设置"), self.unlock)
        self.go = action(
            self.bar,
            tr("确认发送并检索") if self.find else tr("确认发送并生成"),
            self.start,
            True,
        )
        self.apply = action(
            self.bar,
            tr("查看匹配项") if self.find else tr("带回编辑器"),
            self.accept,
            True,
        )
        self.finish_layout()
        self.service.currentIndexChanged.connect(self.configure)
        self.configure()
        self.unlock()

    def configure(self, *_):
        name = self.service.currentText()
        _, env, model = ai.SERVICES[name]
        self.key.clear()
        self.key.setVisible(bool(env))
        self.key.setPlaceholderText(
            tr("已读取 ") + env if os.getenv(env) else tr("临时密钥或 ") + env
        )
        self.model.setVisible(bool(model))
        self.model.setText(model)
        who = {
            "Codex CLI": tr("已登录的 Codex CLI，可能使用账号额度"),
            "Ollama": tr("本机 Ollama 服务，请使用本地模型"),
        }.get(name, name + tr(" 官方接口，可能产生 API 费用"))
        self.warning.setText(
            tr("发送到")
            + who
            + tr("。请核对下方数据并移除敏感内容。取消无法撤回已发出的请求。")
        )

    def refresh(self, *_):
        if self.find:
            query = self.query.text().strip()
            self.filtered = ai.candidates(self.rows, query)
            self.payload = dict(
                query=query,
                documents=ai.documents(self.filtered, self.extra.isChecked()),
            )
            self.mode = ai.SEARCH
            self.go.setEnabled(bool(query))
            self.status.setText(
                f"待发送 · {len(self.filtered)} / {len(self.rows)} 条"
                + (tr("（本机初筛）") if len(self.rows) > ai.LIMIT else "")
            )
            self.preview.setPlainText(
                "\n\n".join(ai.dumps(d) for d in self.payload["documents"])
            )
        else:
            self.mode = list(ai.MODES)[self.operation.currentIndex()]
            self.payload = {"source": self.body}
            if self.extra.isChecked():
                self.payload["categories"] = self.categories[:120]
            self.preview.setPlainText(
                (
                    "\n".join(self.payload.get("categories", [])) + "\n\n"
                    if self.extra.isChecked()
                    else ""
                )
                + self.body
            )
            self.status.setText(tr("待发送 · ") + self.mode)
            self.go.setEnabled(True)

    def unlock(self):
        for w in self.controls:
            w.setEnabled(True)
        for box in self.checks.values():
            box.hide()
        self.back.hide()
        self.apply.hide()
        self.go.show()
        self.refresh()

    def start(self):
        if not self.go.isEnabled():
            return
        for w in self.controls:
            w.setEnabled(False)
        self.go.setEnabled(False)
        name = self.service.currentText()
        prompt = ai.request(self.mode, self.payload)
        self.status.setText(tr("正在等待模型响应…"))
        self.timer.start(120000)
        try:
            if name == "Codex CLI":
                self.cli(prompt)
            else:
                self.http(name, prompt)
        except ValueError as ex:
            self.fail(str(ex))
        except OSError:
            self.fail("启动失败，请检查临时目录权限。")

    def cli(self, prompt):
        program = codex_path()
        if not program:
            raise ValueError("未找到 codex.exe，请安装并登录，或选择其他服务。")
        self.temp = tempfile.TemporaryDirectory(
            prefix="pd-ai-", ignore_cleanup_errors=True
        )
        folder = Path(self.temp.name)
        (folder / "schema.json").write_text(
            ai.dumps(ai.schema(self.mode)), encoding="utf8"
        )
        p = self.proc = QProcess(self)
        p.setWorkingDirectory(str(folder))
        p.setStandardErrorFile(QProcess.nullDevice())
        p.setStandardOutputFile(QProcess.nullDevice())
        p.errorOccurred.connect(
            lambda *_: self.fail("Codex CLI 进程异常，请检查安装。")
            if self.proc is p
            else None
        )
        p.finished.connect(
            lambda code, *_: self.cli_done(code) if self.proc is p else None
        )
        p.start(program, arguments())
        if self.proc is p:
            p.write(prompt.encode())
            p.closeWriteChannel()

    def cli_done(self, code):
        path = Path(self.temp.name) / "answer.json"
        try:
            if code or path.stat().st_size > ai.MAX_RESPONSE:
                raise OSError
            raw = path.read_text("utf-8-sig")
        except (OSError, UnicodeError):
            return self.fail("未收到有效结果，请检查 Codex 登录、版本、网络和额度。")
        self.show_result(raw)

    def http(self, name, prompt):
        env = ai.SERVICES[name][1]
        key = self.key.text().strip() or os.getenv(env, "")
        url, headers, data = ai.api_call(
            name, self.model.text().strip(), key, prompt, self.mode
        )
        self.key.clear()
        manager = self.manager = QNetworkAccessManager(self)
        if name == "Ollama":
            manager.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(
            QNetworkRequest.RedirectPolicyAttribute,
            QNetworkRequest.ManualRedirectPolicy,
        )
        req.setRawHeader(b"Content-Type", b"application/json")
        for k, v in headers.items():
            req.setRawHeader(k.encode(), v.encode())
        reply = self.reply = manager.post(req, data)
        reply.readyRead.connect(
            lambda: self.fail("响应超过 1 MB，已停止。")
            if self.reply is reply and reply.bytesAvailable() > ai.MAX_RESPONSE
            else None
        )
        reply.finished.connect(
            lambda: self.http_done(reply, name) if self.reply is reply else None
        )

    def http_done(self, reply, name):
        code = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        if code != 200 or reply.error() != reply.NetworkError.NoError:
            return self.fail(
                f"请求失败（{code or '连接失败'}），请检查模型、密钥、网络或本机服务。"
            )
        try:
            raw = ai.extract(name, bytes(reply.readAll()))
        except (
            TypeError,
            ValueError,
            KeyError,
            IndexError,
            AttributeError,
            RecursionError,
        ):
            return self.fail("服务返回的响应格式异常，请更换模型或重试。")
        self.show_result(raw)

    def show_result(self, raw):
        try:
            self.answer = ai.result(
                raw, self.mode, self.body, self.filtered if self.find else ()
            )
        except (TypeError, ValueError, RecursionError):
            return self.fail("模型返回格式异常或更改了变量，未应用。请重试。")
        self.cleanup()
        self.go.hide()
        self.back.show()
        self.apply.show()
        if self.find:
            titles = {r["id"]: r["title"] for r in self.filtered}
            self.preview.setPlainText(
                "\n".join(f"{i}. {titles[k]}" for i, k in enumerate(self.answer, 1))
            )
            self.status.setText(f"匹配到 {len(self.answer)} 条提示词")
            self.apply.setEnabled(bool(self.answer))
        else:
            self.status.setText(tr("勾选要带回草稿的内容，保存后才更新提示词库"))
            self.preview.setPlainText(
                "\n\n".join(ai.LABELS[k] + "\n" + v for k, v in self.answer.items())
            )
            for k, box in self.checks.items():
                box.setVisible(k in self.answer)
                box.setChecked(k in self.answer)
            self.checked()

    def checked(self, *_):
        self.apply.setEnabled(any(b.isChecked() for b in self.checks.values()))

    def cleanup(self):
        self.timer.stop()
        reply, self.reply = self.reply, None
        if reply is not None:
            if reply.isRunning():
                reply.abort()
            self.manager.deleteLater()
            self.manager = None
        p, self.proc = self.proc, None
        if p:
            if p.state() != QProcess.NotRunning:
                p.kill()
                p.waitForFinished(2000)
            p.deleteLater()
        if self.temp:
            self.temp.cleanup()
            self.temp = None

    def fail(self, message):
        self.cleanup()
        self.unlock()
        self.status.setText(message)

    def reject(self):
        self.cleanup()
        super().reject()
