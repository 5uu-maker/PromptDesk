"""Local reference previews. Photos are re-encoded, not linked to original files."""

from words import tr
import base64
from pathlib import Path

from PySide6.QtCore import Qt, QBuffer, QIODevice, QSize
from PySide6.QtGui import QImageReader, QPixmap, QImage, QPainter
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox, QSizePolicy
from dialogs import Panel, action, caption


def preview(path):
    if Path(path).stat().st_size > 32 * 1024**2:
        raise ValueError("原图上限为 32 MB。")
    reader = QImageReader(str(path))
    if bytes(reader.format()).lower() not in (b"jpg", b"jpeg", b"png", b"webp"):
        raise ValueError("请选择 PNG、JPEG 或 WebP。")
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 48000000:
        raise ValueError("无法读取尺寸或像素超过 4800 万。")
    if max(size.width(), size.height()) > 1440:
        reader.setScaledSize(size.scaled(QSize(1440, 1440), Qt.KeepAspectRatio))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError("无法解码图片。")
    flat = QImage(image.size(), QImage.Format_RGB32)
    flat.fill(Qt.white)
    painter = QPainter(flat)
    painter.drawImage(0, 0, image)
    painter.end()
    for quality in (86, 70, 55):
        data = QBuffer()
        data.open(QIODevice.WriteOnly)
        if flat.save(data, "JPEG", quality) and data.size() <= 1500000:
            return base64.b64encode(bytes(data.data())).decode("ascii")
    raise ValueError("请先缩小这张图片。")


class Gallery(Panel):
    def __init__(self, parent, images, editable=False):
        super().__init__(parent, tr("效果参考图"))
        self.images = list(images)
        self.index = 0
        if editable:
            caption(
                self.layout_box,
                tr(
                    "最多 4 张，保存为白底 JPEG 预览，长边不超过 1440 像素。完整备份包含图片，常规导出不含图片。"
                ),
            )
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignCenter)
        self.picture.setMinimumSize(1, 1)
        self.picture.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.layout_box.addWidget(self.picture, 1)
        self.prev = action(self.bar, tr("上一张"), lambda: self.show_at(-1))
        self.number = caption(self.bar, "")
        self.next = action(self.bar, tr("下一张"), lambda: self.show_at(1))
        self.bar.addStretch()
        self.remove_btn = None
        if editable:
            self.remove_btn = action(self.bar, tr("移除"), self.remove)
            action(self.bar, tr("添加图片"), self.add)
            action(self.bar, tr("取消"), self.reject)
        action(
            self.bar, tr("应用到草稿") if editable else tr("关闭"), self.accept, True
        )
        self.finish_layout()
        self.show_at()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "number"):
            self.show_at()

    def show_at(self, delta=0):
        n = len(self.images)
        self.index = (self.index + delta) % max(1, n)
        self.number.setText(f"{self.index + 1} / {n}" if n else tr("暂无图片"))
        self.prev.setEnabled(n > 1)
        self.next.setEnabled(n > 1)
        if self.remove_btn:
            self.remove_btn.setEnabled(n > 0)
        if not n:
            self.picture.setText(tr("添加生成效果或构图参考"))
            return
        pix = QPixmap()
        try:
            if not pix.loadFromData(
                base64.b64decode(self.images[self.index], validate=True), "JPEG"
            ):
                raise ValueError()
            self.picture.setPixmap(
                pix.scaled(
                    self.picture.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
        except ValueError:
            self.picture.setText("图片损坏，请移除后重新添加")

    def remove(self):
        if self.images:
            self.images.pop(self.index)
            self.show_at()

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("选择参考图"), "", "图片 (*.jpg *.jpeg *.png *.webp)"
        )
        if len(paths) + len(self.images) > 4:
            return QMessageBox.warning(self, tr("参考图"), "每条最多 4 张。")
        try:
            additions = [preview(p) for p in paths]
        except (OSError, ValueError) as e:
            return QMessageBox.warning(self, tr("参考图"), str(e))
        self.images += additions
        self.index = len(self.images) - 1
        self.show_at()
