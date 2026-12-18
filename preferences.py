import re
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QComboBox,
    QSpinBox,
    QFontComboBox,
    QLabel,
    QPushButton,
    QMessageBox,
    QInputDialog,
)
from PySide6.QtGui import QFont
from vault import MAGIC, Vault
from library import Library, read_library
from words import tr


def password(parent, title):
    return QInputDialog.getText(parent, tr(title), tr("输入密码"), QLineEdit.Password)


def unlock(home):
    path = home / "library.json"
    if not path.exists():
        return Library(home)
    with path.open("rb") as f:
        if f.read(4) != MAGIC:
            return Library(home)
    while True:
        pwd, ok = password(None, "解锁 PromptDesk")
        if not ok:
            return None
        try:
            return Library(home, pwd)
        except ValueError as exc:
            QMessageBox.warning(None, "PromptDesk", str(exc))


def read_backup(parent, raw):
    try:
        return parent.db.open_data(raw)
    except ValueError:
        if not raw.startswith(MAGIC):
            raise
        pwd, ok = password(parent, "备份密码")
        if ok:
            return read_library(Vault(pwd).open(raw))


def protect(parent):
    db = parent.db
    if db.vault.key:
        pwd, ok = password(parent, "验证原密码")
        if not ok:
            return
        Vault(pwd).open(db.raw)
        if (
            QMessageBox.question(
                parent,
                tr("关闭加密"),
                tr("当前提示词库将改为明文。已有加密备份仍需原密码。确认继续？"),
            )
            != QMessageBox.Yes
        ):
            return
        db.protect(None)
    else:
        if (
            QMessageBox.question(
                parent,
                tr("启用加密"),
                tr(
                    "加密当前库和今后的完整备份。旧备份、常规导出及图片原件不会自动加密。密码无法找回，启动时需解锁。继续？"
                ),
            )
            != QMessageBox.Yes
        ):
            return
        pwd, ok = password(parent, "设置密码（至少 10 个字符）")
        if not ok:
            return
        again, ok = password(parent, "再次输入密码")
        if not ok:
            return
        if pwd != again:
            raise ValueError(tr("两次密码不一致。"))
        db.protect(pwd)
    parent.toast(tr("已更新本地加密设置"))


def exclusions(value):
    result = set()
    for name in re.split(r"[,，;\s；]+", value.lower().strip()):
        if not name:
            continue
        if any(c in name for c in r'\/:*?"<>|'):
            raise ValueError(tr("请输入进程名，例如 notepad.exe"))
        result.add(name if name.endswith(".exe") else name + ".exe")
    return result


class Preferences(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle(tr("外观与隐私"))
        self.settings = settings
        self.resize(490, 440)
        area = QVBoxLayout(self)
        area.setContentsMargins(24, 20, 24, 20)

        def field(name, w):
            label = QLabel(tr(name))
            label.setWordWrap(True)
            area.addWidget(label)
            area.addWidget(w)
            return w

        self.lang = field("界面语言（重启生效）", QComboBox())
        self.lang.addItems(["简体中文", "English"])
        self.lang.setCurrentIndex(int(settings.value("lang") == "en"))
        self.face = field("界面字体", QFontComboBox())
        self.face.setCurrentFont(QFont(settings.value("face", "Microsoft YaHei UI")))
        self.size = field("基础字号（像素）", QSpinBox())
        self.size.setRange(12, 19)
        self.size.setValue(settings.value("size", 14, type=int))
        self.accent = field("强调色", QComboBox())
        self.accent.addItems([tr("松绿"), tr("海蓝"), tr("紫罗兰"), tr("陶红")])
        self.accent.setCurrentIndex(settings.value("accent", 0, type=int))
        self.opacity = field("主窗口不透明度", QSpinBox())
        self.opacity.setRange(70, 100)
        self.opacity.setSuffix("%")
        self.opacity.setValue(settings.value("opacity", 100, type=int))
        self.blocked = field(
            "禁用快捷输入的进程（逗号分隔）", QLineEdit(settings.value("blocked", ""))
        )
        self.blocked.setPlaceholderText("notepad.exe, example.exe")
        bar = QHBoxLayout()
        area.addLayout(bar)
        bar.addStretch()
        for label, fn in [("取消", self.reject), ("保存", self.save)]:
            b = QPushButton(tr(label))
            b.clicked.connect(fn)
            bar.addWidget(b)

    def save(self):
        try:
            blocked = exclusions(self.blocked.text())
        except ValueError as exc:
            return QMessageBox.warning(self, "PromptDesk", str(exc))
        for k, v in dict(
            lang=["zh", "en"][self.lang.currentIndex()],
            face=self.face.currentFont().family(),
            size=self.size.value(),
            opacity=self.opacity.value(),
            accent=self.accent.currentIndex(),
            blocked=", ".join(sorted(blocked)),
        ).items():
            self.settings.setValue(k, v)
        self.settings.sync()
        self.accept()
