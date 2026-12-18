"""Offline collections, selective exports, opt-in public packages and releases."""

from words import tr
import os
import json
import tempfile
from pathlib import Path

from PySide6.QtCore import QUrl, Qt, QTimer, QStandardPaths
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PySide6.QtWidgets import (
    QHBoxLayout,
    QCheckBox,
    QLineEdit,
    QComboBox,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QApplication,
    QFileDialog,
    QSplitter,
)
from dialogs import Panel, caption, view, action
from library import atomic
import market_protocol as mp


class Market(Panel):
    def __init__(self, parent, db, settings):
        super().__init__(parent, tr("模板市场与分享"))
        self.resize(
            min(930, self.screen().availableGeometry().width() - 40),
            min(735, self.screen().availableGeometry().height() - 70),
        )
        self.db = db
        self.settings = settings
        self.reply = None
        self.manager = QNetworkAccessManager(self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.failure("等待超时，请稍后重试。"))
        self.controls = []

        def line():
            bar = QHBoxLayout()
            self.layout_box.addLayout(bar)
            return bar

        def field(bar, k, placeholder, initial=""):
            w = QLineEdit()
            w.setPlaceholderText(placeholder)
            w.setText(settings.value("market/" + k, initial, type=str))
            w.setMaxLength(256)
            bar.addWidget(w, 1)
            self.controls.append(w)
            return w

        top = line()
        self.packs = QComboBox()
        self.packs.addItems(list(mp.FEATURED))
        top.addWidget(self.packs, 1)
        self.packs.activated.connect(self.builtin)
        self.controls.extend(
            [
                self.packs,
                action(top, tr("查看精选"), self.builtin),
                action(top, tr("打开分享包"), self.open_file),
                action(top, tr("分享我的提示词"), self.sharing),
            ]
        )
        online = line()
        self.repo = field(online, "community", tr("社区公开仓库 · owner/repo"))
        self.path = field(
            online, "path", tr("JSON 相对路径"), "examples/PromptDesk.json"
        )
        self.controls.append(action(online, tr("联网读取社区包"), self.community))
        self.note = caption(self.layout_box, "")
        split = QSplitter()
        self.layout_box.addWidget(split, 1)
        self.items = QListWidget()
        split.addWidget(self.items)
        self.items.currentRowChanged.connect(self.show_preview)
        self.items.itemChanged.connect(self.count)
        self.preview = view(self.layout_box)
        split.addWidget(self.preview)
        split.setSizes([315, 535])
        self.controls.append(self.items)
        pick = line()
        action(pick, tr("全选"), lambda: self.mark(Qt.Checked))
        action(pick, tr("清空选择"), lambda: self.mark(Qt.Unchecked))
        self.total = caption(pick, "")
        pick.addStretch()
        self.use = action(pick, tr("导入所选"), self.commit, True)
        self.controls.append(self.use)
        update = line()
        caption(update, tr("当前版本 ") + mp.VERSION)
        self.updates = field(update, "updates", tr("可信的应用发布仓库 · owner/repo"))
        auto = QCheckBox(tr("启动时检查更新"))
        auto.setChecked(settings.value("market/auto", False, type=bool))

        def toggle(on):
            if on:
                try:
                    repo = mp.repo_slug(self.updates.text().strip())
                except ValueError as e:
                    auto.setChecked(False)
                    return self.failure(str(e))
                settings.setValue("market/updates", repo)
            settings.setValue("market/auto", on)
            settings.sync()

        auto.toggled.connect(toggle)
        update.addWidget(auto)
        self.controls.append(auto)
        self.controls.append(action(update, tr("联网检查更新"), self.check))
        self.status = caption(
            self.bar, tr("默认离线。社区仓库与更新仓库独立配置，仅访问公开内容。")
        )
        self.bar.addStretch()
        action(self.bar, tr("关闭"), self.reject)
        self.finish_layout()
        self.builtin()

    def show_rows(self, rows, label, export=False):
        self.export = export
        self.data = rows
        self.note.setText(
            label
            + (
                " · 仅分享标题、分类、标签和正文，导出前请排查隐私。"
                if export
                else " · 请先审阅正文，导入不会执行模板或绑定短码。"
            )
        )
        self.use.setText(tr("导出分享包") if export else tr("导入所选"))
        self.items.blockSignals(True)
        self.items.clear()
        for r in rows:
            item = QListWidgetItem(r["title"][:160])
            item.setCheckState(Qt.Unchecked)
            self.items.addItem(item)
        self.items.blockSignals(False)
        self.items.setCurrentRow(0 if rows else -1)
        self.show_preview(self.items.currentRow())
        self.count()

    def count(self, *_):
        n = len(self.chosen())
        self.total.setText(tr("已选 {} / {}").format(n, len(self.data)))
        self.use.setEnabled(bool(n) and self.reply is None)

    def mark(self, state):
        if self.reply:
            return
        self.items.blockSignals(True)
        for i in range(len(self.data)):
            self.items.item(i).setCheckState(state)
        self.items.blockSignals(False)
        self.count()

    def chosen(self):
        return [
            r
            for i, r in enumerate(self.data)
            if self.items.item(i).checkState() == Qt.Checked
        ]

    def show_preview(self, i):
        if i < 0:
            self.preview.clear()
            return
        r = self.data[i]
        self.preview.setPlainText(
            r["title"] + "\n" + r["cat"] + "   " + r["tags"] + "\n\n" + r["body"]
        )

    def builtin(self, *_):
        name = self.packs.currentText()
        self.show_rows(mp.featured(name), name)

    def sharing(self):
        self.show_rows(self.db.d["rows"], tr("我的提示词"), True)

    def open_file(self):
        file, _ = QFileDialog.getOpenFileName(
            self, tr("打开提示词分享包"), "", "JSON (*.json)"
        )
        if not file:
            return
        try:
            with open(file, "rb") as f:
                self.show_rows(mp.pack_rows(f.read(mp.MAX_PACK + 1)), Path(file).name)
        except (OSError, ValueError, RecursionError) as err:
            self.failure(str(err))

    def ask(self, title, message):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.PlainText)
        box.setText(message)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        return box.exec() == QMessageBox.Yes

    def commit(self):
        rows = self.chosen()
        if not rows or self.reply:
            return
        try:
            if self.export:
                data = mp.serialize(rows)
                file, _ = QFileDialog.getSaveFileName(
                    self, tr("另存分享包"), "PromptDesk-Pack.json", "JSON (*.json)"
                )
                if file:
                    dest = Path(file)
                    if (
                        dest.suffix.lower() != ".json"
                        or dest.resolve() == self.db.file.resolve()
                    ):
                        raise ValueError("请另选 .json 文件，不可覆盖提示词库。")
                    atomic(dest, data)
                    self.status.setText(f"已导出 {len(rows)} 条，无需联网。")
                return
            new = mp.merge(self.db.d["rows"], rows)
            if not new:
                self.status.setText(tr("所选内容均已存在。"))
                return
            if self.ask(
                tr("确认导入"),
                f"新增 {len(new)} 条，跳过重复 {len(rows) - len(new)} 条。继续吗？",
            ):
                self.db.save(dict(self.db.d, rows=new + self.db.d["rows"]))
                self.accept()
        except (ValueError, OSError) as e:
            self.failure(str(e))

    def community(self):
        repo, path = self.repo.text().strip(), self.path.text().strip()
        try:
            url = mp.contents(repo, path)
        except ValueError as err:
            return self.failure(str(err))
        self.settings.setValue("market/community", repo)
        self.settings.setValue("market/path", path)
        self.fetch(url, "pack", repo)

    def check(self):
        try:
            repo = mp.repo_slug(self.updates.text().strip())
        except ValueError as err:
            return self.failure(str(err))
        self.settings.setValue("market/updates", repo)
        self.fetch(
            f"https://api.github.com/repos/{repo}/releases/latest", "release", repo
        )

    def fetch(self, url, kind, repo, asset=None, redirected=False):
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(
            QNetworkRequest.RedirectPolicyAttribute,
            QNetworkRequest.ManualRedirectPolicy,
        )
        req.setRawHeader(b"User-Agent", ("PromptDesk/" + mp.VERSION).encode())
        if kind == "pack":
            req.setRawHeader(b"Accept", b"application/vnd.github.raw+json")
        self.status.setText("正在读取 GitHub · " + repo)
        for w in self.controls:
            w.setEnabled(False)
        reply = self.reply = self.manager.get(req)
        limit = asset["size"] if asset else mp.MAX_PACK

        def check_size():
            if self.reply is reply and reply.bytesAvailable() > limit:
                self.failure("响应超过大小限制。")

        def progress(done, total):
            if self.reply is reply and asset and total > 0:
                self.status.setText(f"正在下载安装包 · {done * 100 // total}%")

        reply.readyRead.connect(check_size)
        reply.downloadProgress.connect(progress)
        reply.finished.connect(
            lambda: self.finished_request(reply, kind, repo, asset, redirected)
        )
        self.timer.start(180000 if asset else 30000)

    def finished_request(self, reply, kind, repo, asset, redirected):
        if self.reply is not reply:
            return
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        redirect = reply.attribute(QNetworkRequest.RedirectionTargetAttribute)
        ok = status == 200 and reply.error() == QNetworkReply.NoError
        self.reset_network()
        try:
            if (
                redirect
                and asset
                and not redirected
                and mp.trusted_redirect(redirect.toString())
            ):
                self.fetch(redirect.toString(), "setup", repo, asset, True)
                return
            if not ok:
                raise ValueError(
                    f"请求失败（{status or '连接失败'}）。请检查仓库、路径、正式发布和访问额度。"
                )
            data = bytes(reply.readAll())
            if kind == "pack":
                self.show_rows(mp.pack_rows(data), repo)
                self.status.setText("已读取社区包，尚未导入。")
            elif kind == "release":
                info = mp.release(repo, json.loads(data))
                if info is None:
                    self.status.setText("该仓库没有更高的正式版本。")
                    return
                self.status.setText(tr("发现新版 ") + info["version"])
                if self.ask(
                    "下载更新？",
                    f"来源 {repo}\n文件 {info['name']}\n大小 {info['size'] / 1048576:.1f} MB\nSHA-256 {info['digest']}\n仅从信任的作者下载，校验通过后仍需确认安装。",
                ):
                    self.fetch(info["url"], "setup", repo, info)
            else:
                mp.verify(asset, data)
                self.install(asset, data)
        except (ValueError, OSError) as err:
            self.failure(str(err))
        except (TypeError, AttributeError, KeyError, RecursionError):
            self.failure("GitHub 返回格式异常。")

    def install(self, asset, data):
        self.status.setText("安装包 SHA-256 验证通过，尚未启动。")
        if not self.ask(
            "启动安装向导并退出 PromptDesk？",
            f"来源 {asset['repo']}\n{asset['name']}\n摘要匹配仅证明文件与仓库发布一致，不能验证作者身份。仅在确认来源可信且已备份后继续。安装时请核对目录。",
        ):
            return
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))
        folder.mkdir(parents=True, exist_ok=True)
        target = (
            Path(tempfile.mkdtemp(prefix="PromptDesk-", dir=folder)) / asset["name"]
        )
        atomic(target, data)
        # Preserve the OS's Internet-zone security checks on downloaded software.
        Path(str(target) + ":Zone.Identifier").write_bytes(
            b"[ZoneTransfer]\r\nZoneId=3\r\n"
        )
        mp.verify(asset, target.read_bytes())
        os.startfile(str(target))
        self.accept()
        QTimer.singleShot(0, QApplication.quit)

    def reset_network(self):
        self.timer.stop()
        reply, self.reply = self.reply, None
        if reply is not None:
            if reply.isRunning():
                reply.abort()
            reply.deleteLater()
        for w in self.controls:
            w.setEnabled(True)
        self.count()

    def failure(self, message):
        self.reset_network()
        self.status.setText(" ".join(message.split())[:100])

    def reject(self):
        self.reset_network()
        super().reject()


def check_startup(window):
    settings = window.shell.settings
    if not settings.value("market/auto", False, type=bool):
        return
    try:
        repo = mp.repo_slug(settings.value("market/updates", ""))
    except ValueError:
        return
    network = QNetworkAccessManager(window)
    req = QNetworkRequest(QUrl(f"https://api.github.com/repos/{repo}/releases/latest"))
    req.setAttribute(
        QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy
    )
    req.setRawHeader(b"User-Agent", b"PromptDesk/3.0")
    req.setTransferTimeout(12000)
    reply = network.get(req)

    def done():
        try:
            if (
                reply.error() != QNetworkReply.NoError
                or reply.bytesAvailable() > 1048576
            ):
                return
            data = json.loads(bytes(reply.readAll()))
            info = mp.release(repo, data) if isinstance(data, dict) else None
            if info:
                msg = (
                    tr("发现新版 ")
                    + info["version"]
                    + " · "
                    + tr("模板市场、分享与更新")
                )
                if window.shell.tray:
                    window.shell.tray.showMessage("PromptDesk", msg)
                window.toast(msg)
        except (ValueError, TypeError, AttributeError, KeyError):
            pass
        finally:
            network.deleteLater()

    reply.setReadBufferSize(1048577)
    reply.readyRead.connect(
        lambda: reply.abort() if reply.bytesAvailable() > 1048576 else None
    )
    reply.finished.connect(done)
