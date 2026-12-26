"""1.7.32: on a Windows that hasn't yet fetched a site's root certificate, the install doesn't stop.

Windows fetches most trusted root certificates only when its own HTTPS first needs one; Python
reads only the ones already held. Seen on Reddit 2026-12-26: a fresh install stopped on the first
download from github.com with "unable to get local issuer certificate". The boot loader now has
PowerShell visit the site once (Windows then fetches the root) and tries again.
"""
from __future__ import annotations

import ssl
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "updates"))
import bootloader as bl   # noqa: E402


class _Resp:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body


def _cert_error(*a, **k):
    raise urllib.error.URLError(ssl.SSLCertVerificationError(1, "unable to get local issuer certificate"))


class TheDownloadOnWindows(unittest.TestCase):
    def test_a_missing_root_is_fetched_and_the_download_tried_again(self):
        calls = iter([_cert_error, lambda *a, **k: _Resp(b"archive")])
        with mock.patch.object(bl.sys, "platform", "win32"), \
             mock.patch.object(bl.urllib.request, "urlopen", lambda *a, **k: next(calls)(*a, **k)), \
             mock.patch.object(bl, "prime_windows_roots") as prime:
            body = bl._download("https://github.com/akienm/CC0AC-Weather/archive/refs/tags/v1.7.32.tar.gz")
        self.assertEqual(body, b"archive")
        prime.assert_called_once()
        self.assertEqual(sorted(prime.call_args[0][0]), ["codeload.github.com", "github.com"])

    def test_elsewhere_a_certificate_error_still_stops_it(self):
        with mock.patch.object(bl.sys, "platform", "linux"), \
             mock.patch.object(bl.urllib.request, "urlopen", _cert_error), \
             mock.patch.object(bl, "prime_windows_roots") as prime:
            with self.assertRaises(urllib.error.URLError):
                bl._download("https://github.com/x")
        prime.assert_not_called()

    def test_other_network_errors_are_not_retried(self):
        def refused(*a, **k):
            raise urllib.error.URLError(ConnectionRefusedError())
        with mock.patch.object(bl.sys, "platform", "win32"), \
             mock.patch.object(bl.urllib.request, "urlopen", refused), \
             mock.patch.object(bl, "prime_windows_roots") as prime:
            with self.assertRaises(urllib.error.URLError):
                bl._download("https://github.com/x")
        prime.assert_not_called()


class ThePriming(unittest.TestCase):
    def test_powershell_visits_each_host_once(self):
        with mock.patch.object(bl.sys, "platform", "win32"), mock.patch.object(bl.subprocess, "Popen") as popen:
            bl.prime_windows_roots(["github.com", "api.weather.gov", "github.com", ""])
        argv = popen.call_args[0][0]
        self.assertEqual(argv[0], "powershell")
        self.assertIn("Invoke-WebRequest", argv[4])
        self.assertEqual(argv[5:], ["api.weather.gov", "github.com"])

    def test_nothing_runs_off_windows(self):
        with mock.patch.object(bl.sys, "platform", "linux"), mock.patch.object(bl.subprocess, "Popen") as popen:
            self.assertIsNone(bl.prime_windows_roots(["github.com"]))
        popen.assert_not_called()

    def test_the_sites_the_station_visits_are_found_in_its_code(self):
        hosts = bl.hosts_in(HERE)
        for h in ("github.com", "api.github.com", "api.weather.gov", "api.open-meteo.com"):
            self.assertIn(h, hosts)
        self.assertFalse([h for h in hosts if h.startswith(("localhost", "127."))])

    def test_a_tree_without_code_folders_names_none(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(bl.hosts_in(Path(d)), [])

    def test_the_install_primes_its_release_hosts(self):
        src = (HERE / "updates" / "bootloader.py").read_text()
        self.assertIn("prime_windows_roots(hosts_in(staging), wait=False)", src)


if __name__ == "__main__":
    unittest.main()
