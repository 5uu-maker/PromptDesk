"""Protect the clipboard during an explicit copy/insert transaction."""

from PySide6.QtCore import QMimeData
from PySide6.QtWidgets import QApplication

LIMIT = 32 * 1024 * 1024


class Unavailable(Exception):
    pass


def snapshot(source):
    clone = QMimeData()
    total = 0
    if source is None:
        return clone
    formats = source.formats()
    # Don't materialise delayed file streams or password-manager content.
    for name in formats:
        if any(
            marker in name.lower()
            for marker in (
                "filecontents",
                "filegroupdescriptor",
                "password",
                "excludeclipboardcontentfrommonitorprocessing",
                "canincludeinclipboardhistory",
                "canuploadtocloudclipboard",
            )
        ):
            raise Unavailable
    for name in formats:
        if name == "application/x-qt-image" and source.hasImage():
            image = source.imageData()
            if image is None or image.isNull():
                raise Unavailable
            total += image.sizeInBytes()
            clone.setImageData(image.copy())
        else:
            raw = source.data(name)
            total += len(raw)
            clone.setData(name, raw)
        if total > LIMIT:
            raise Unavailable
    return clone


class Clipboard:
    def __init__(self, api):
        self.api = api
        self.clip = QApplication.clipboard()
        self.original = self.sequence()
        self.saved = snapshot(self.clip.mimeData())
        self.owned = None
        if self.original != self.sequence():
            raise Unavailable

    def sequence(self):
        return self.api.GetClipboardSequenceNumber()

    def copied(self, source_pid):
        seq = self.sequence()
        if seq == self.original:
            return None
        owner = self.api.GetClipboardOwner()
        if not owner:
            raise Unavailable
        import ctypes
        from ctypes import wintypes

        pid = wintypes.DWORD()
        self.api.GetWindowThreadProcessId(owner, ctypes.byref(pid))
        if not pid.value or pid.value != source_pid:
            raise Unavailable
        self.owned = seq
        text = self.clip.text()
        if self.sequence() != seq:
            raise Unavailable
        return text

    def write(self, text):
        if self.sequence() != (self.original if self.owned is None else self.owned):
            raise Unavailable
        self.clip.setText(text)
        if not self.clip.ownsClipboard():
            raise Unavailable
        self.owned = self.sequence()

    def restore(self):
        if self.saved is not None and self.owned == self.sequence():
            saved, self.saved = self.saved, None
            if saved.formats():
                self.clip.setMimeData(saved)
            else:
                self.clip.clear()
