"""1.7.29: uninstall (hub back to AcuRite first, then the service, the files and the program;
the readings kept unless asked), the install guide's "how it gets its readings", and an
install that holds the service back until its migrations are done."""
import json
import logging
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "updates"))
import bootloader as bl   # noqa: E402

README = (REPO / "README.md").read_text()


def make_boot(tmp: Path, platform: str = "debian", home_inside: bool = False) -> "bl.Boot":
    root = tmp / "root"
    home = (root / "station") if home_inside else (tmp / "home")
    (root / "versions" / "1.7.29" / "cc0ac").mkdir(parents=True)
    (home / ".cc0ac-weather").mkdir(parents=True)
    (home / "AcuRite").mkdir()
    (home / "AcuRite" / "weather.db").write_text("readings")
    (root / "bootloader.json").write_text(json.dumps({
        "platform": platform, "config": str(home / ".cc0ac-weather" / "config.ini"), "home": str(home),
        "user": "cc0ac-weather", "python": sys.executable, "releases": "x", "hub_network": False}))
    (root / "state.json").write_text(json.dumps({"current": "1.7.29", "previous": None, "migrations": [],
                                                 "security": 0, "weekday": 0, "jitter_min": 0}))
    (root / "updates.log").write_text("")
    return bl.Boot(root)


class HubsGoBackFirst(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.boot = make_boot(self.tmp)
        self.pointed = Path(self.boot.settings["home"]) / ".cc0ac-weather" / "hub-pointed.json"

    def fake_hub_point(self, ok: bool) -> None:
        # The running version's own hub_point is what sends it back (the setup page's Undo).
        (self.boot.version_dir() / "cc0ac" / "hub_point.py").write_text(textwrap.dedent(f"""
            import json
            from pathlib import Path
            STATE = Path("/nowhere")
            asked = []
            def point_back(ip):
                asked.append(ip)
                if {ok!r}:
                    s = json.loads(STATE.read_text()); s.clear(); STATE.write_text(json.dumps(s))
                    return {{"ok": True, "hub": {{}}}}
                return {{"ok": False, "why": "No AcuRite Access hub answered at " + ip + "."}}
        """))

    def test_a_pointed_hub_is_sent_back_with_the_versions_own_code(self):
        self.pointed.write_text(json.dumps({"24C86E1": {"name": "10-0-0-5.sslip.io", "ip": "10.0.0.9"}}))
        self.fake_hub_point(ok=True)
        self.assertEqual(bl.hubs_back(self.boot), [])
        self.assertEqual(json.loads(self.pointed.read_text()), {})   # STATE aimed at the station's own file

    def test_a_hub_that_cant_be_sent_back_stops_the_uninstall_before_anything_is_removed(self):
        self.pointed.write_text(json.dumps({"24C86E1": {"name": "10-0-0-5.sslip.io", "ip": "10.0.0.9"}}))
        self.fake_hub_point(ok=False)
        with mock.patch.object(bl, "remove_service") as service, mock.patch("builtins.print"):
            self.assertEqual(bl.uninstall(self.boot), 1)
        service.assert_not_called()
        self.assertTrue(self.boot.root.exists())

    def test_leave_hub_goes_on_without_asking_the_hub(self):
        self.pointed.write_text(json.dumps({"24C86E1": {"ip": "10.0.0.9"}}))
        with mock.patch.object(bl, "hubs_back") as back, mock.patch.object(bl, "remove_service", return_value=True), \
                mock.patch.object(bl, "remove_system_files", return_value=[]), mock.patch.object(bl, "settle_system"), \
                mock.patch("builtins.print"):
            self.assertEqual(bl.uninstall(self.boot, leave_hub=True), 0)
        back.assert_not_called()

    def test_no_hub_pointed_is_nothing_to_do(self):
        self.assertEqual(bl.hubs_back(self.boot), [])

    def tearDown(self):
        logging.basicConfig(force=True, handlers=[logging.NullHandler()])


class WhatGoes(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def run_uninstall(self, boot, **kw):
        with mock.patch.object(bl, "hubs_back", return_value=[]), \
                mock.patch.object(bl, "remove_service", return_value=True), \
                mock.patch.object(bl, "remove_system_files", return_value=[]), \
                mock.patch.object(bl, "settle_system"), mock.patch.object(bl.subprocess, "run") as run, \
                mock.patch("builtins.print"):
            code = bl.uninstall(boot, **kw)
        return code, run

    def test_linux_removes_the_program_and_keeps_the_readings(self):
        boot = make_boot(self.tmp)
        code, run = self.run_uninstall(boot)
        self.assertEqual(code, 0)
        self.assertFalse(boot.root.exists())
        self.assertEqual((self.tmp / "home" / "AcuRite" / "weather.db").read_text(), "readings")
        run.assert_not_called()   # no userdel

    def test_everything_takes_the_readings_and_the_user_too(self):
        boot = make_boot(self.tmp)
        code, run = self.run_uninstall(boot, everything=True)
        self.assertEqual(code, 0)
        self.assertFalse((self.tmp / "home").exists())
        run.assert_called_once_with(["userdel", "cc0ac-weather"], capture_output=True)

    def test_windows_keeps_the_station_folder_inside_root(self):
        boot = make_boot(self.tmp, platform="windows", home_inside=True)
        code, _ = self.run_uninstall(boot)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(p.name for p in boot.root.iterdir()), ["station"])
        self.assertEqual((boot.root / "station" / "AcuRite" / "weather.db").read_text(), "readings")

    def test_windows_task_an_admin_made_asks_for_admin(self):
        boot = make_boot(self.tmp, platform="windows", home_inside=True)
        with mock.patch.object(bl, "hubs_back", return_value=[]), mock.patch.object(bl, "stop_service"), \
                mock.patch.object(bl.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                mock.patch("builtins.print"):
            self.assertEqual(bl.uninstall(boot), bl.NEEDS_ADMIN)   # the task still answers after /Delete
        self.assertTrue((boot.root / "bootloader.json").exists())

    def test_docker_only_says_what_to_do(self):
        boot = make_boot(self.tmp, platform="docker")
        with mock.patch("builtins.print") as said:
            self.assertEqual(bl.uninstall(boot), 0)
        self.assertIn("docker compose down", said.call_args[0][0])
        self.assertTrue(boot.root.exists())

    def tearDown(self):
        logging.basicConfig(force=True, handlers=[logging.NullHandler()])


class SystemFiles(unittest.TestCase):
    def setUp(self):
        self.prefix = Path(tempfile.mkdtemp())

    def put(self, path: str, text: str) -> Path:
        f = self.prefix / path.lstrip("/")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        return f

    def test_only_files_still_marked_as_ours_go(self):
        ours = self.put("/etc/systemd/system/cc0ac-weather.service", bl.MARK + "\n[Unit]\n")
        mine = self.put("/etc/sudoers.d/cc0ac-weather-radio", "# I wrote this by hand\n")
        gone = bl.remove_system_files(self.prefix)
        self.assertFalse(ours.exists())
        self.assertTrue(mine.exists())
        self.assertEqual(gone, ["/etc/systemd/system/cc0ac-weather.service"])

    def test_the_firewall_goes_back_to_the_one_kept_before(self):
        nft = self.put("/etc/nftables.conf", "#!/usr/sbin/nft -f\n" + bl.MARK + "\nflush ruleset\n")
        self.put("/etc/nftables.conf.before-cc0ac", "the old firewall\n")
        gone = bl.remove_system_files(self.prefix)
        self.assertEqual(nft.read_text(), "the old firewall\n")
        self.assertIn(bl.NFTABLES, gone)

    def test_with_none_kept_the_firewall_is_debians_own_again(self):
        nft = self.put("/etc/nftables.conf", "#!/usr/sbin/nft -f\n" + bl.MARK + "\n")
        bl.remove_system_files(self.prefix)
        self.assertEqual(nft.read_text(), bl.NFTABLES_STOCK)

    def test_a_firewall_of_your_own_stays(self):
        nft = self.put("/etc/nftables.conf", "my rules\n")
        self.assertEqual(bl.remove_system_files(self.prefix), [])
        self.assertEqual(nft.read_text(), "my rules\n")

    def test_dnsmasq_is_switched_off_when_ours_was_its_only_job(self):
        (self.prefix / "etc" / "dnsmasq.d").mkdir(parents=True)
        with mock.patch.object(bl.subprocess, "run") as run:
            bl.settle_system(["/etc/dnsmasq.d/cc0ac-hub.conf"], self.prefix)
        self.assertIn(mock.call(["systemctl", "disable", "--now", "dnsmasq"], capture_output=True), run.call_args_list)


class InstallHoldsTheServiceBack(unittest.TestCase):
    def test_the_lock_is_held_while_the_migrations_run(self):
        src = REPO / "updates" / "bootloader.py"
        text = src.read_text()
        at = text.index("ran = run_migrations(boot, tree, image=args.image)")
        self.assertIn("only = hold_the_only_lock(root)", text[at - 400:at])
        tmp = Path(tempfile.mkdtemp())
        held = []
        only = bl.hold_the_only_lock(tmp)
        try:
            held.append(subprocess.run([sys.executable, "-c", textwrap.dedent(f"""
                import sys; sys.path.insert(0, {str(REPO / 'updates')!r})
                import bootloader as bl; from pathlib import Path
                print(bl.hold_the_only_lock(Path({str(tmp)!r})) is None)""")], capture_output=True, text=True).stdout)
        finally:
            only.close()
        self.assertEqual(held, ["True\n"])   # a `run` started meanwhile can't take it

    def test_run_reads_the_record_again_once_it_has_the_lock(self):
        text = (REPO / "updates" / "bootloader.py").read_text()
        body = text[text.index("def run(boot: Boot)"):]
        body = body[:body.index("station = Station(boot)")]
        self.assertIn("json.loads(boot.state_path.read_text())", body)


class Guide(unittest.TestCase):
    def test_install_says_how_readings_arrive_and_how_to_tell(self):
        install = README[README.index("## Install"):README.index("## Start here on Windows")]
        self.assertIn("same network as the hub", install)
        self.assertIn("Working: last heard", install)
        self.assertIn("[Uninstall](#uninstall)", install)

    def test_readme_has_an_uninstall_section_for_each_computer(self):
        section = README[README.index("## Uninstall"):README.index("## Looked after for you")]
        for word in ("uninstall.bat", "bootloader.py uninstall", "--everything", "docker compose down",
                     "Undo", "atlasapi.myacurite.com"):
            self.assertIn(word, section)

    def test_setup_says_same_network_when_nothing_has_come(self):
        self.assertIn("network (the same router) as the hub", (REPO / "cc0ac" / "wizard.py").read_text())


class WindowsZip(unittest.TestCase):
    def test_the_zip_carries_the_uninstaller(self):
        out = Path(tempfile.mkdtemp()) / "w.zip"
        subprocess.run(["bash", str(REPO / "setup" / "build-windows-zip.sh"), str(out)], check=True,
                       capture_output=True)
        self.assertEqual(sorted(zipfile.ZipFile(out).namelist()),
                         ["install.bat", "install.ps1", "uninstall.bat", "uninstall.ps1"])

    def test_uninstall_bat_runs_the_ps1_beside_it_with_crlf(self):
        raw = (REPO / "setup" / "uninstall.bat").read_bytes()
        self.assertIn(b"\r\n", raw)
        self.assertNotIn(b"irm ", raw)
        self.assertIn(b'-File "%~dp0uninstall.ps1"', raw)

    def test_uninstall_ps1_asks_admin_only_for_the_task_and_the_firewall(self):
        ps1 = (REPO / "setup" / "uninstall.ps1").read_text()
        self.assertIn('"uninstall", "--root", $Root', ps1)
        self.assertIn("$code -eq 5", ps1)
        self.assertIn("Remove-NetFirewallRule -DisplayName", ps1)
        self.assertEqual(bl.NEEDS_ADMIN, 5)


if __name__ == "__main__":
    unittest.main()
