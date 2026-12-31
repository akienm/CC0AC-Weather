"""1.5.6: the hub starts on Windows (issue #7).

The hub certificate is made without the `openssl` program, and a source that
fails makes the station exit 1, not the clean exit the boot loader reads as
"settings saved, restart now".
python3 -m unittest tests/test_1_5_6.py"""
import configparser
import os
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import capture, selfsigned   # noqa: E402
from cc0ac.source_plugins import acurite_access   # noqa: E402


class HubCertificate(unittest.TestCase):
    def test_made_with_no_openssl_program(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = configparser.ConfigParser()
            cfg.read_dict({"hub": {"cert_dir": d}})
            with mock.patch.dict(os.environ, {"PATH": ""}), \
                    mock.patch("subprocess.Popen", side_effect=AssertionError("ran a program")):
                ctx = acurite_access._hub_tls_context(cfg)
            self.assertIsInstance(ctx, ssl.SSLContext)
            self.assertEqual(stat.S_IMODE(os.stat(Path(d) / "hub.key").st_mode) & 0o077, 0)

    def test_a_tls_client_gets_the_certificate(self):
        with tempfile.TemporaryDirectory() as d:
            crt, key = Path(d) / "hub.crt", Path(d) / "hub.key"
            selfsigned.write(crt, key, "atlasapi.myacurite.com")
            server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server.load_cert_chain(crt, key)
            client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            client.load_verify_locations(crt)   # verifies the signature, not just the shape
            a, b = socket.socketpair()
            got = {}

            def serve():
                with server.wrap_socket(a, server_side=True) as s:
                    s.sendall(b"ok")
            t = threading.Thread(target=serve)
            t.start()
            with client.wrap_socket(b, server_hostname="atlasapi.myacurite.com") as c:
                got["data"] = c.recv(2)
                got["cn"] = dict(x[0] for x in c.getpeercert()["subject"])["commonName"]
            t.join(5)
            self.assertEqual(got, {"data": b"ok", "cn": "atlasapi.myacurite.com"})

    @unittest.skipUnless(shutil.which("openssl"), "openssl not installed")
    def test_openssl_reads_it_as_a_valid_self_signed_cert(self):
        with tempfile.TemporaryDirectory() as d:
            crt, key = Path(d) / "hub.crt", Path(d) / "hub.key"
            selfsigned.write(crt, key, "atlasapi.myacurite.com", days=3650)
            out = subprocess.run(["openssl", "verify", "-CAfile", str(crt), str(crt)],
                                 capture_output=True, text=True)
            self.assertIn("OK", out.stdout, out.stderr)
            out = subprocess.run(["openssl", "x509", "-in", str(crt), "-noout", "-text"],
                                 capture_output=True, text=True, check=True).stdout
            self.assertIn("sha256WithRSAEncryption", out)
            self.assertIn("Public-Key: (2048 bit)", out)
            self.assertIn("CN=atlasapi.myacurite.com", out.replace(" = ", "="))
            subprocess.run(["openssl", "rsa", "-in", str(key), "-check", "-noout"],
                           capture_output=True, check=True)


class FailedSourceExitsOne(unittest.TestCase):
    def test_station_exits_1_when_its_source_dies(self):
        code = (
            "import sys, types; sys.path.insert(0, %r)\n"
            "from cc0ac import capture\n"
            "class Bad:\n"
            "    NAME = 'bad'\n"
            "    enabled = staticmethod(lambda cfg: True)\n"
            "    def run(cfg, emit): raise FileNotFoundError(2, 'no openssl')\n"
            "capture.load_sources = lambda: [Bad]\n"
            "capture.main()\n" % str(HERE))
        with tempfile.TemporaryDirectory() as d:
            config = Path(d) / "config.ini"
            config.write_text((HERE / "config.ini.example").read_text())
            env = dict(os.environ, HOME=d, USERPROFILE=d, LOCALAPPDATA=d)
            p = subprocess.run([sys.executable, "-c", code, "--config", str(config)],
                               capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(p.returncode, 1, p.stderr[-2000:])
        self.assertIn("Source bad stopped on an error", p.stderr)


if __name__ == "__main__":
    unittest.main()
