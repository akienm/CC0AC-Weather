"""1.7.25: one boot loader at a time (issue #9: two ran at once on a Windows computer, and an
update deleted the folder of the station the other one was running); the dashboard keeps
fetching readings when one drawing fails (issue #10: readings stopped until a Save); and
publishing sends only what changed, "Send now" and a restart included (Anthony, Akien
2026-12-24: "If it's always sending all, i'd propose we only send changes")."""
import json
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

from cc0ac import iolog, publish

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "updates"))
import bootloader as bl   # noqa: E402

HTML = (REPO / "weather.html").read_text()


class OneBootLoader(unittest.TestCase):
    def test_a_second_run_leaves_while_the_first_holds_the_lock(self):
        with tempfile.TemporaryDirectory() as d:
            first = bl.hold_the_only_lock(Path(d))
            self.assertIsNotNone(first)
            # Another process, as a second scheduled task would be.
            other = subprocess.run([sys.executable, "-c", textwrap.dedent(f"""
                import sys; sys.path.insert(0, {str(REPO / 'updates')!r})
                import bootloader as bl; from pathlib import Path
                print('held' if bl.hold_the_only_lock(Path({d!r})) is None else 'took')""")],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(other.stdout.strip(), "held", other.stderr)
            first.close()   # as the OS does when the first one ends, however it ends
            again = bl.hold_the_only_lock(Path(d))
            self.assertIsNotNone(again)
            again.close()

    def test_run_returns_without_starting_anything_when_held(self):
        with tempfile.TemporaryDirectory() as d:
            boot = mock.Mock(root=Path(d))
            with mock.patch.object(bl, "hold_the_only_lock", return_value=None), \
                    mock.patch.object(bl, "hide_child_windows"), \
                    mock.patch.object(bl, "Station") as station, \
                    self.assertLogs(bl.log, "WARNING") as said:
                bl.run(boot)
            station.assert_not_called()
            self.assertEqual(boot.method_calls, [])
            self.assertIn("Another boot loader is already running", said.output[0])


    def test_a_boot_loader_that_replaced_itself_waits_for_the_old_one_to_go(self):
        with tempfile.TemporaryDirectory() as d:
            old = bl.hold_the_only_lock(Path(d))
            import threading
            threading.Timer(1.0, old.close).start()
            began = time.monotonic()
            new = bl.hold_the_only_lock(Path(d), wait_s=10)
            self.assertIsNotNone(new)
            self.assertLess(time.monotonic() - began, 5)
            new.close()
        src = (REPO / "updates" / "bootloader.py").read_text()
        refresh = src[src.index("def _refresh_self"):src.index("def _sha")]
        self.assertLess(refresh.index("only.close()"), refresh.index("os.execv("))


class RefreshKeepsGoing(unittest.TestCase):
    def test_the_next_look_is_scheduled_before_drawing_and_a_failed_drawing_is_caught(self):
        body = HTML[HTML.index("lastWritten = written;"):]
        body = body[:body.index("}\n")]
        self.assertLess(body.index("scheduleCurrent("), body.index("drawCurrent()"))
        self.assertIn("try { drawCurrent(); } catch", body)


class OnlyChanges(unittest.TestCase):
    def files(self, d, **contents):
        out = []
        for name, text in contents.items():
            p = Path(d) / name.replace("_", ".")
            p.write_text(text)
            out.append(p)
        return out

    def test_a_restart_sends_only_what_changed(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            dest = mock.Mock()
            files = self.files(d, a_js="1", b_js="1", index_html="1")
            _, n = publish.send_changed(None, w, "ftp://h/www", files, dest)
            self.assertEqual(n, 3)
            # the station restarts: nothing in memory, the record on disk
            files = self.files(d, a_js="2", b_js="1", index_html="1")
            _, n = publish.send_changed(None, w, "ftp://h/www", files, dest)
            self.assertEqual(n, 1)
            self.assertEqual([f.name for f in dest.put_all.call_args[0][0]], ["a.js"])
            _, n = publish.send_changed(None, w, "ftp://h/www", files, dest)
            self.assertEqual(n, 0)

    def test_another_place_or_a_day_later_sends_everything(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            files = self.files(d, a_js="1", b_js="1")
            publish.send_changed(None, w, "ftp://h/www", files, mock.Mock())
            self.assertEqual(publish.send_changed(None, w, "sftp://other/www", files, mock.Mock())[1], 2)
            self.assertEqual(publish.sent_record(w, "sftp://other/www", time.time() + publish.FULL_EVERY_S + 1), {})

    def test_a_failure_forgets_so_the_next_send_is_whole(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            files = self.files(d, a_js="1", b_js="1")
            publish.send_changed(None, w, "ftp://h/www", files, mock.Mock())
            broken = mock.Mock()
            broken.put_all.side_effect = OSError("530 Login incorrect.")
            (Path(d) / "a.js").write_text("2")
            with self.assertRaises(OSError):
                publish.send_changed(None, w, "ftp://h/www", files, broken)
            self.assertEqual(publish.send_changed(None, w, "ftp://h/www", files, mock.Mock())[1], 2)

    def test_each_send_shows_on_the_status_page(self):
        with tempfile.TemporaryDirectory() as d:
            w = Path(d)
            with mock.patch.object(iolog, "SENT_DIR", w / "sent"):
                publish.send_changed(None, w, "ftp://h/www", self.files(d, a_js="1"), mock.Mock())
                self.assertIn("publish", iolog.names())
                self.assertEqual(iolog.latest("publish")["ok_count"], 1)


class PublishedAges(unittest.TestCase):
    def test_the_copy_carries_its_interval_and_the_page_allows_for_it(self):
        self.assertIn("CC0AC_PUBLISHED.every", HTML[:HTML.index("function ")])
        src = (REPO / "cc0ac" / "publish.py").read_text()
        self.assertIn('"every": (settings(cfg) or {}).get("every", EVERY_S)', src)


if __name__ == "__main__":
    unittest.main()
