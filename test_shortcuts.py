import unittest
from pathlib import Path
import tempfile
import ctypes
from shortcuts import Matcher, selection_paste, Input, Focus, Header, blocked, ctrl_key
from quickmenu import rank_rows
from clipguard import Clipboard, Unavailable, snapshot
from PySide6.QtCore import QMimeData
from unittest.mock import Mock, patch
from shortcuts import Expander, interrupts_insert
from library import Library, filter_rows, entry, read_library


class Shortcuts(unittest.TestCase):
    def test_menu_release_does_not_cancel(self):
        for flags in (0, 2, 8, 32, 128, 512):
            self.assertFalse(interrupts_insert(flags))
        for flags in (1, 4, 16, 64, 256, 1024, 2048):
            self.assertTrue(interrupts_insert(flags))

    def test_picker_to_delayed_input(self):
        ex = Mock(
            active=True,
            current=(11, 12, 13),
            started=1.0,
            trigger="::",
            choose=True,
            collect=False,
        )
        ex.api.GetForegroundWindow.return_value = 11
        ex.target.return_value = ex.current
        ex.safe.side_effect = [True, False, False, True, True, True]
        ex.down.return_value = False
        ex.show_dialog.return_value = True
        ex.resume_input = lambda: Expander.resume_input(ex)
        with (
            patch("shortcuts.QApplication.activeModalWidget", return_value=None),
            patch("shortcuts.QuickMenu") as picker,
            patch(
                "shortcuts.monotonic", side_effect=[1.1, 5, 5, 5.2, 5.35, 5.39, 5.46]
            ),
        ):
            picker.return_value.choice = self.rows[0]
            Expander.begin(ex)
            self.assertEqual(ex.body, self.rows[0]["body"])
            for _ in range(3):
                ex.resume_input()
            ex.prepare.assert_not_called()
            ex.resume_input()
            ex.prepare.assert_called_once()

    def test_changed_window_and_timeout(self):
        ex = Mock(active=True, current=(11, 12, 13), started=1.0)
        ex.api.GetForegroundWindow.return_value = 99
        with patch("shortcuts.monotonic", side_effect=[1.1, 2.5]):
            Expander.resume_input(ex)
            Expander.resume_input(ex)
        self.assertEqual(ex.fail.call_count, 2)
        ex.prepare.assert_not_called()
        ex.api.SetForegroundWindow.assert_not_called()

    def test_confirmed_picker_never_copies_or_sends(self):
        for trigger, expected in [("::", [16, 37, 37, 17, 86]), ("", [17, 86])]:
            ex = Mock(
                trigger=trigger,
                confirmed=True,
                collect=False,
                body="draft",
                item={"id": "sample"},
            )
            ex.safe.return_value = True
            ex.paste = lambda n=0: Expander.paste(ex, n)
            with patch("shortcuts.Clipboard") as clip:
                Expander.prepare(ex)
                clip.return_value.write.assert_called_once_with("draft")
                clip.return_value.copied.assert_not_called()
            ex.send.assert_called_once()
            self.assertEqual(
                [x.vk for x in ex.send.call_args.args[0] if not x.flags & 2], expected
            )
            ex.later.assert_not_called()

    def test_lost_focus_prevents_replacement(self):
        ex = Mock(trigger="::", confirmed=True, collect=False)
        ex.safe.return_value = False
        Expander.prepare(ex)
        ex.paste.assert_not_called()
        ex.send.assert_not_called()
        ex.fail.assert_called_once()

    def test_verified_selection_replaced_without_sending(self):
        ex = Mock(
            current=(11, 12, 13),
            trigger=":xhs",
            collect=False,
            body="draft",
            item={"id": "example"},
        )
        ex.clip.copied.return_value = ":xhs"
        ex.safe.return_value = True
        ex.paste = lambda: Expander.paste(ex)
        Expander.check_copy(ex)
        ex.clip.write.assert_called_once_with("draft")
        self.assertEqual([i.vk for i in ex.send.call_args.args[0]], [17, 86, 86, 17])
        ex.clip.copied.return_value = "not a shortcut"
        Expander.check_copy(ex)
        ex.send.assert_called_once()
        ex.fail.assert_called_once()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Library(Path(tmp.name))
        self.rows = self.db.d["rows"]
        self.r = self.rows[1]

    def test_shortcut(self):
        m = Matcher()
        self.assertEqual(
            [m.step(1, k, self.rows, 1) for k in ":xhs"], [None, None, None, ":xhs"]
        )
        self.assertIsNone(m.step(1, "s", self.rows, 1))
        self.assertEqual(filter_rows(self.db.d, "all", ":xhs", self.db.prefs), [self.r])

    def test_cancel(self):
        for target, key, now in [(2, "h", 1), (1, None, 1), (1, "h", 5), (1, "a", 1)]:
            m = Matcher()
            for k in ":x":
                m.step(1, k, self.rows, 1)
            m.step(target, key, self.rows, now)
            self.assertIsNone(m.step(target, "s", self.rows, now))

    def test_validation(self):
        for code in [":xhs", ":XHS", "：xhs", ":aa!"]:
            with self.assertRaises(ValueError):
                self.db.change(dict(entry("t", "b"), code=code))

    def test_shared_prefix(self):
        self.db.change(dict(entry("t", "b"), code=":xh"))
        m = Matcher()
        for k in ":xh":
            self.assertIsNone(m.step(1, k, self.db.d["rows"], 1))
        self.assertEqual(m.suggest, ":xh")
        self.assertEqual(m.step(1, "s", self.db.d["rows"], 1), ":xhs")
        self.assertFalse(m.suggest)

    def test_double_colon(self):
        m = Matcher()
        self.assertIsNone(m.step(1, ":", [], 1))
        self.assertIsNone(m.step(1, ":", [], 4))
        self.assertEqual(m.step(1, ":", [], 5), "::")
        self.assertFalse(m.target)

    def test_menu_ranking(self):
        a = dict(entry("小红书笔记", "body", "写作"), code=":xhs", uses=5)
        b = dict(entry("小红书标题", "body", "写作"), code=":xhst", pinned=True)
        self.assertEqual(rank_rows([a, b], "", []), [b, a])
        self.assertEqual(rank_rows([a, b], "小书 写作", []), [b, a])
        self.assertEqual(rank_rows([a, b], ":XHS", []), [a, b])
        self.assertEqual(rank_rows([a, b], "小书 笔", []), [a])

    def test_clipboard_preserves_formats_and_guards(self):
        source = QMimeData()
        source.setHtml("<b>test</b>")
        source.setText("test")
        clone = snapshot(source)
        self.assertEqual((clone.text(), clone.html()), ("test", "<b>test</b>"))
        source.setData(
            'application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"',
            b"1",
        )
        with self.assertRaises(Unavailable):
            snapshot(source)

    def test_clipboard_change_is_never_overwritten(self):
        clip = Clipboard.__new__(Clipboard)
        clip.clip = Mock()
        clip.api = Mock()
        clip.saved = snapshot(None)
        clip.saved.setText("before")
        clip.owned = 5
        clip.api.GetClipboardSequenceNumber.return_value = 6
        clip.restore()
        clip.clip.setMimeData.assert_not_called()
        with self.assertRaises(Unavailable):
            clip.write("changed")
        clip.clip.setText.assert_not_called()

    def test_restricted_windows(self):
        self.assertTrue(blocked("Edit", 32))
        self.assertTrue(blocked("RichEdit20W", 32))
        self.assertTrue(blocked("ConsoleWindowClass", 0))
        self.assertFalse(blocked("Edit", 0))
        for seq in (ctrl_key(67, 4), ctrl_key(86)):
            self.assertNotIn(13, [k.vk for k in seq])

    def test_backup_and_delete(self):
        self.db.change(dict(self.r, body="updated"), self.r)
        self.assertEqual(read_library(self.db.raw)["rows"][1]["code"], ":xhs")
        r = self.db.d["rows"][1]
        self.db.delete(r)
        self.db.change(dict(entry("new", "body"), code=":xhs"))
        with self.assertRaises(ValueError):
            self.db.change(r, r, True)
        self.db.change(dict(r, code=""), r, True)
        self.assertNotIn("code", self.db.d["rows"][0])

    def test_paste_never_enter(self):
        self.assertEqual(
            [ctypes.sizeof(i) for i in (Input, Focus, Header)], [40, 72, 24]
        )
        seq = selection_paste(4)
        self.assertEqual(
            [k.vk for k in seq if not k.flags & 2], [16, 37, 37, 37, 37, 17, 86]
        )
        self.assertNotIn(13, [k.vk for k in seq])
