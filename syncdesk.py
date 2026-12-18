"""Manual single-library exchange with conditional writes and local snapshots."""

from words import tr
from base64 import b64encode
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
from urllib.parse import quote, urlsplit

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from library import atomic
from vault import MAGIC

NAME = "PromptDesk.sync.json"
MAX = 128 * 1024 * 1024
CONFLICT = "两端都有更改，或尚未建立共同版本。请比较后决定保留哪一端。"


@dataclass(frozen=True)
class Version:
    raw: bytes | None
    tag: str = ""

    @property
    def writable(self):
        return self.raw is None or bool(re.fullmatch(r'"[^"\r\n]*"', self.tag))


def _read(stream):
    data = stream.read(MAX + 1)
    if len(data) > MAX:
        raise ValueError("同步文件超过 128 MB。请改用完整备份迁移。")
    return data


class Folder:
    def __init__(self, location, home):
        if not location.strip():
            raise ValueError("请先选择文件夹。")
        root = Path(location).expanduser().resolve()
        if not root.is_dir() or root.is_relative_to(home.resolve()):
            raise ValueError("请选择提示词数据目录以外的现有文件夹。")
        self.path = root / NAME
        self.identity = os.path.normcase(str(self.path))

    def read(self):
        if self.path.is_symlink():
            raise ValueError("同步文件不能是符号链接。")
        try:
            with self.path.open("rb") as handle:
                return Version(_read(handle), '"local"')
        except FileNotFoundError:
            return Version(None)

    def put(self, seen, new):
        lock = self.path.with_suffix(".lock")
        try:
            fd = lock.open("xb")
        except FileExistsError:
            raise ValueError("其他进程正在同步。请等待完成后重试。")
        try:
            if self.read() != seen:
                raise ValueError("目标文件已更改，请重新预览。")
            atomic(self.path, new)
        finally:
            fd.close()
            lock.unlink(missing_ok=True)


class WebDAV:
    """No redirects, no URL credentials, no writes without HTTP preconditions."""

    def __init__(self, url, user, password):
        addr = urlsplit(url.strip())
        if (
            addr.scheme != "https"
            or not addr.hostname
            or addr.username is not None
            or addr.query
            or addr.fragment
            or "\\" in addr.netloc
            or ":" in user
        ):
            raise ValueError("请填写已有目录的 HTTPS 地址，账号和密码请单独填写。")
        self.host = addr.hostname
        self.port = addr.port or 443
        self.path = quote(addr.path.rstrip("/"), safe="/%:@-._~") + "/" + NAME
        self.identity = f"https://{self.host}:{self.port}{self.path}\0{user}"
        self.headers = {"Accept-Encoding": "identity"}
        if user or password:
            self.headers["Authorization"] = (
                "Basic " + b64encode((user + ":" + password).encode()).decode()
            )

    def request(self, method, body=None, condition=None):
        conn = HTTPSConnection(self.host, self.port, timeout=15)
        try:
            conn.request(
                method, self.path, body, headers={**self.headers, **(condition or {})}
            )
            response = conn.getresponse()
            if method == "GET" and response.status == 404:
                return Version(None)
            if response.status in (409, 412):
                raise ValueError("服务器版本已改变或目录不存在，请核对目录并重新预览。")
            if method == "GET" and response.status == 200:
                return Version(_read(response), response.getheader("ETag", ""))
            if method == "PUT" and response.status in (200, 201, 204):
                return
            raise ValueError(
                f"WebDAV 返回 HTTP {response.status}。请检查目录、权限和账号。"
            )
        finally:
            conn.close()

    def read(self):
        return self.request("GET")

    def put(self, seen, new):
        if not seen.writable:
            raise ValueError("服务器未提供强 ETag，无法安全覆盖。")
        condition = (
            {"If-None-Match": "*"} if seen.raw is None else {"If-Match": seen.tag}
        )
        self.request(
            "PUT", new, {**condition, "Content-Type": "application/octet-stream"}
        )


def digest(data):
    return sha256(
        json.dumps(
            data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def compare(local, other, base):
    if other is None:
        return "同步端暂无文件，可以上传本机完整库。"
    a, b = digest(local), digest(other)
    if a == b:
        return "两端内容一致，无需同步。"
    if a == base:
        return "只有同步端有更改，建议下载。"
    if b == base:
        return "只有本机有更改，建议上传。"
    return CONFLICT


def summary(local, other, base):
    def info(d):
        return f"{len(d['rows'])} 条提示词 · 收藏 {len(d['stars'])} · 回收站 {len(d['trash'])}"

    lines = [compare(local, other, base), "", "本机    " + info(local)]
    if other is not None:
        lines.append("同步端  " + info(other))
        a, b = ({r["id"]: r for r in d["rows"]} for d in (local, other))
        for title, keys, source in [
            ("仅本机", a.keys() - b.keys(), a),
            ("仅同步端", b.keys() - a.keys(), b),
            ("同编号内容或属性不同", [k for k in a if k in b and a[k] != b[k]], a),
        ]:
            lines.append(f"\n{title}  {len(keys)} 条")
            lines.extend("  · " + source[k]["title"][:90] for k in sorted(keys)[:20])
            if len(keys) > 20:
                lines.append("  …仅显示前 20 条")
        lines.append("\n顺序、历史、文件夹、收藏、使用记录和回收站也会整库替换。")
    return "\n".join(lines)


def check_local(db, raw):
    if db.raw != raw or db.file.read_bytes() != raw:
        raise ValueError("本机库已变更，请重新预览。如有外部修改，先刷新提示词库。")


def snapshot(db, raw, side):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = db.backups / f"sync-{stamp}-{side}.json"
    atomic(path, raw)
    if path.read_bytes() != raw:
        raise ValueError("快照校验失败，停止同步。")


def upload(storage, seen, raw):
    storage.put(seen, raw)
    if storage.read().raw != raw:
        raise ValueError("上传后的回读校验失败，请重新预览。")


def decode(db, seen):
    if seen.raw is None:
        return None
    if db.raw.startswith(MAGIC) != seen.raw.startswith(MAGIC):
        raise ValueError("两端加密状态不同。请先使两端加密状态一致，使用相同的密码。")
    return db.open_data(seen.raw)


class Worker(QThread):
    def __init__(self, parent, fn):
        super().__init__(parent)
        self.fn = fn
        self.error = ""
        self.result = None

    def run(self):
        try:
            self.result = self.fn()
        except Exception as exc:
            self.error = (
                str(exc)
                if isinstance(exc, (OSError, ValueError))
                else "请求未完成，请检查同步位置和网络。"
            )


class Sync(QDialog):
    def __init__(self, parent, db, settings):
        super().__init__(parent)
        self.db, self.settings = db, settings
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.worker = None
        self.setWindowTitle(tr("多设备同步"))
        self.resize(700, 610)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(10)
        label = QLabel(tr("手动同步完整提示词库"))
        label.setObjectName("h2")
        box.addWidget(label)
        encrypted = db.raw.startswith(MAGIC)
        self.warning = QLabel(
            (
                tr("当前库已加密，另一台设备需要相同密码。")
                if encrypted
                else tr("当前库为明文，建议先启用加密。")
            )
            + tr("同步包含图片、历史及回收站。只选择你信任的私人目录。")
        )
        self.warning.setWordWrap(True)
        box.addWidget(self.warning)
        self.controls = QWidget()
        box.addWidget(self.controls)
        layout = QVBoxLayout(self.controls)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.kind = QComboBox()
        self.kind.addItems([tr("本地同步目录"), "OneDrive", "WebDAV"])
        self.place = QLineEdit()
        self.browse = QPushButton(tr("选择目录"))
        row.addWidget(self.kind)
        row.addWidget(self.place, 1)
        row.addWidget(self.browse)
        auth = QHBoxLayout()
        layout.addLayout(auth)
        self.user = QLineEdit()
        self.user.setPlaceholderText(tr("WebDAV 账号"))
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setPlaceholderText(tr("应用密码，仅本次使用"))
        auth.addWidget(self.user)
        auth.addWidget(self.secret)
        self.preview = QPushButton(tr("预览两端差异"))
        layout.addWidget(self.preview)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setObjectName("input")
        box.addWidget(self.report, 1)
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.state.setTextFormat(Qt.PlainText)
        box.addWidget(self.state)
        bottom = QHBoxLayout()
        box.addLayout(bottom)
        self.push = QPushButton(tr("上传本机库"))
        self.pull = QPushButton(tr("下载到本机"))
        self.close_button = QPushButton(tr("关闭"))
        bottom.addWidget(self.push)
        bottom.addWidget(self.pull)
        bottom.addStretch()
        bottom.addWidget(self.close_button)
        for button in [
            self.preview,
            self.push,
            self.pull,
            self.browse,
            self.close_button,
        ]:
            button.setAutoDefault(False)
        self.preview.setObjectName("primary")
        self.browse.clicked.connect(self.choose)
        self.preview.clicked.connect(self.inspect)
        self.push.clicked.connect(lambda: self.confirm(True))
        self.pull.clicked.connect(lambda: self.confirm(False))
        self.close_button.clicked.connect(self.reject)
        for edit in [self.place, self.user, self.secret]:
            edit.textChanged.connect(self.reset_preview)
        self.kind.currentIndexChanged.connect(self.switch)
        self.switch(0)

    def switch(self, index):
        dav = index == 2
        self.secret.clear()
        self.user.setVisible(dav)
        self.secret.setVisible(dav)
        self.browse.setVisible(not dav)
        self.place.setPlaceholderText(
            "https://dav.example.com/私人目录/" if dav else tr("选择私有同步目录")
        )
        default = os.getenv("OneDrive", "") if index == 1 else ""
        self.place.setText(
            "" if dav else self.settings.value(f"sync/path{index}", default, type=str)
        )
        self.reset_preview()

    def reset_preview(self):
        self.storage = None
        self.seen = None
        self.other = None
        self.push.setEnabled(False)
        self.pull.setEnabled(False)
        self.report.clear()
        self.state.setText(
            "预览时读取 " + NAME + "。上传或下载前会再次确认，切勿让多台设备同时写入。"
        )

    def choose(self):
        result = QFileDialog.getExistingDirectory(
            self, tr("选择同步目录"), self.place.text()
        )
        if result:
            self.place.setText(result)

    def reject(self):
        if not self.worker:
            super().reject()

    def closeEvent(self, event):
        if self.worker:
            event.ignore()
        else:
            super().closeEvent(event)

    def start(self, fn, callback):
        self.controls.setEnabled(False)
        self.close_button.setEnabled(False)
        self.pull.setEnabled(False)
        self.push.setEnabled(False)
        self.state.setText("正在访问同步目录，请稍候…")
        self.callback = callback
        self.worker = Worker(self, fn)
        self.worker.finished.connect(self.done_io)
        self.worker.start()

    def done_io(self):
        job = self.worker
        self.worker = None
        job.deleteLater()
        self.controls.setEnabled(True)
        self.close_button.setEnabled(True)
        if job.error:
            return self.fail(job.error)
        try:
            self.callback(job.result)
        except Exception as e:
            self.fail(str(e))

    def fail(self, text):
        self.reset_preview()
        self.state.setText(text + " 请重新预览。")

    def inspect(self):
        self.reset_preview()
        try:
            self.raw = self.db.raw
            check_local(self.db, self.raw)
            index = self.kind.currentIndex()
            if index == 2:
                self.storage = WebDAV(
                    self.place.text(), self.user.text(), self.secret.text()
                )
            else:
                self.storage = Folder(self.place.text(), self.db.home)
                self.settings.setValue(
                    f"sync/path{index}", str(self.storage.path.parent)
                )
            self.key = (
                "sync/version-" + sha256(self.storage.identity.encode()).hexdigest()
            )
            self.start(self.storage.read, self.show_diff)
        except Exception as e:
            self.fail(str(e))

    def mark(self, data):
        self.settings.setValue(self.key, digest(data))
        self.settings.sync()

    def show_diff(self, seen):
        check_local(self.db, self.raw)
        self.seen = seen
        self.other = decode(self.db, seen)
        d = self.db.d
        base = self.settings.value(self.key, "", type=str)
        self.report.setPlainText(summary(d, self.other, base))
        if self.other == d:
            self.mark(d)
            self.state.setText("已确认两端一致。")
            return
        self.pull.setEnabled(self.other is not None)
        self.push.setEnabled(seen.writable and len(self.raw) <= MAX)
        self.state.setText(
            tr("整库同步，不自动合并。替换前将在本机 backups 文件夹保留快照。")
            if self.push.isEnabled()
            else "上传不可用。覆盖需要强 ETag，单个文件上限 128 MB。"
        )

    def confirm(self, push):
        action = (
            tr("上传本机完整库，替换同步端")
            if push
            else tr("下载同步端完整库，替换本机")
        )
        message = QMessageBox(self)
        message.setTextFormat(Qt.PlainText)
        message.setWindowTitle(tr("确认整库同步"))
        message.setText(
            action
            + "？\n"
            + self.place.text()
            + "\n"
            + self.report.toPlainText().splitlines()[0]
            + tr("\n不会合并，另一端独有的修改会被覆盖。")
        )
        message.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        message.setDefaultButton(QMessageBox.No)
        if message.exec() != QMessageBox.Yes:
            return
        try:
            check_local(self.db, self.raw)
            snapshot(self.db, self.raw, "local")
            if self.seen.raw is not None:
                snapshot(self.db, self.seen.raw, "remote")
            if push:
                storage, seen, raw = self.storage, self.seen, self.raw
                self.start(lambda: upload(storage, seen, raw), self.uploaded)
            else:
                self.start(self.storage.read, self.downloaded)
        except Exception as e:
            self.fail(str(e))

    def uploaded(self, _):
        check_local(self.db, self.raw)
        self.mark(self.db.d)
        self.reset_preview()
        self.state.setText("上传完成，回读内容与本机一致。")

    def downloaded(self, latest):
        check_local(self.db, self.raw)
        if self.seen != latest:
            raise ValueError("同步端在预览后已变更。")
        self.db.save(self.other)
        check_local(self.db, self.db.raw)
        self.mark(self.db.d)
        self.reset_preview()
        self.state.setText("已下载并校验本机文件，原库已备份。")
