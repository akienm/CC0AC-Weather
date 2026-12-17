"""1.7.3: a release is unpacked beside its destination, never in a tempfile folder.

Since Python 3.13 tempfile's folders are owner-only on Windows; moved into versions/ they kept
that lock, and an admin-window install left the station unable to read its own program."""
import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "updates"))
import bootloader as bl   # noqa: E402


def release_archive(tag: str) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, body in {"VERSION": b"1.7.3/1\n", "acurite-capture.py": b"print('hi')\n"}.items():
            info = tarfile.TarInfo(f"CC0AC-Weather-{tag[1:]}/{name}")
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return buf.getvalue()


class FetchUnpacksBesideTheDestination(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.versions = Path(self.tmp.name) / "versions"
        self.versions.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_tempfile_folder_is_used_and_nothing_is_left_over(self):
        dest = self.versions / ".v1.7.3.new"
        refuse = mock.Mock(side_effect=AssertionError("a tempfile folder was used"))
        with mock.patch.object(bl, "_download", return_value=release_archive("v1.7.3")), \
             mock.patch.object(bl.tempfile, "TemporaryDirectory", refuse), \
             mock.patch.object(bl.tempfile, "mkdtemp", refuse):
            bl.GitHub("example/repo").fetch("v1.7.3", dest)
        self.assertEqual((dest / "VERSION").read_text(), "1.7.3/1\n")
        self.assertEqual(sorted(p.name for p in self.versions.iterdir()), [".v1.7.3.new"])

    def test_a_failed_download_leaves_nothing_behind(self):
        dest = self.versions / ".v1.7.3.new"
        with mock.patch.object(bl, "_download", side_effect=OSError("no network")):
            with self.assertRaises(OSError):
                bl.GitHub("example/repo").fetch("v1.7.3", dest)
        self.assertEqual(list(self.versions.iterdir()), [])


class NoDownloadCradle(unittest.TestCase):
    """Windows Security calls "irm URL | iex" under -ExecutionPolicy Bypass a trojan
    (Commando.B/C!ml, measured on akiendell 2026-12-15): the README must not hand it out."""

    def test_the_readme_offers_no_piped_download(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("| iex", readme.replace("\\|", "|"))
        self.assertNotIn("install-windows.bat](", readme)

    def test_the_zip_runs_the_installer_from_disk(self):
        bat = (HERE / "setup" / "install.bat").read_bytes()
        self.assertIn(b"\r\n", bat)   # cmd wants Windows line endings
        self.assertIn(b'-ExecutionPolicy Bypass -File "%~dp0install.ps1"', bat)
        self.assertNotIn(b"irm ", bat)
        self.assertNotIn(b"iex", (HERE / "setup" / "install.ps1").read_bytes())
        self.assertIn("releases/latest/download/CC0AC-Weather-Windows.zip",
                      (HERE / "README.md").read_text(encoding="utf-8"))
        self.assertNotIn("being reworked", (HERE / "README.md").read_text(encoding="utf-8"))


class AllSetMeansTheStationAnswers(unittest.TestCase):
    """1.7.4: "All set" was said over a boot loader whose station failed every 10 s."""

    def test_waits_for_the_web_server(self):
        answers = iter([[], [], ["12345"]])
        with mock.patch.object(bl, "web_answering", lambda boot: next(answers)), \
             mock.patch.object(bl.time, "sleep", lambda s: None):
            self.assertTrue(bl.station_answers(object(), wait_s=60))

    def test_says_no_when_it_never_answers(self):
        with mock.patch.object(bl, "web_answering", lambda boot: []):
            self.assertFalse(bl.station_answers(object(), wait_s=0))


class Readable(unittest.TestCase):
    def test_a_folder_that_refuses_is_not_readable(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "VERSION").write_text("1.7.4/1\n")
            self.assertTrue(bl.readable(Path(d)))
            with mock.patch.object(Path, "read_bytes", side_effect=PermissionError(13, "denied")):
                self.assertFalse(bl.readable(Path(d)))


class ResetPermissions(unittest.TestCase):
    def test_icacls_reset_runs_over_the_whole_tree(self):
        with mock.patch.object(bl.subprocess, "run") as run:
            run.return_value = mock.Mock(stdout="Successfully processed 9 files", stderr="", returncode=0)
            bl.reset_permissions(Path("C:/x/versions/1.7.2"))
        cmd = run.call_args[0][0]
        self.assertEqual((cmd[0], cmd[2:]), ("icacls", ["/reset", "/T", "/C", "/Q"]))

    def test_no_icacls_is_only_a_warning(self):
        with mock.patch.object(bl.subprocess, "run", side_effect=FileNotFoundError("icacls")):
            bl.reset_permissions(Path("/x"))


if __name__ == "__main__":
    unittest.main()
