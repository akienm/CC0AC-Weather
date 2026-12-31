"""1.7.33: the hub's TLS starts on a Python built with LibreSSL (macOS's own), issue #11.

LibreSSL has no OpenSSL security levels, so set_ciphers("DEFAULT:@SECLEVEL=0") raised
"No cipher can be selected" and the AcuRite Access source stopped at start.
"""
from __future__ import annotations

import configparser
import ssl
import tempfile
import unittest
from unittest import mock

from cc0ac.source_plugins import acurite_access


class TheHubTLS(unittest.TestCase):
    def cfg(self, d):
        c = configparser.ConfigParser()
        c["hub"] = {"cert_dir": d}
        return c

    def test_with_libressl_it_falls_back_to_the_default_ciphers(self):
        # LibreSSL has no security levels and refuses the word, as Daniel's Mac did.
        calls = []
        real = ssl.SSLContext.set_ciphers

        def libressl(self, spec):
            calls.append(spec)
            if "@SECLEVEL" in spec:
                raise ssl.SSLError("No cipher can be selected.")
            return real(self, spec)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ssl.SSLContext, "set_ciphers", libressl):
            ctx = acurite_access._hub_tls_context(self.cfg(d))
        self.assertEqual(calls, ["DEFAULT:@SECLEVEL=0", "DEFAULT"])
        self.assertEqual(ctx.minimum_version, ssl.TLSVersion.TLSv1)

    def test_with_openssl_the_security_level_is_still_lowered(self):
        calls = []
        real = ssl.SSLContext.set_ciphers

        def spy(self, spec):
            calls.append(spec)
            return real(self, spec)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ssl.SSLContext, "set_ciphers", spy):
            acurite_access._hub_tls_context(self.cfg(d))
        self.assertEqual(calls, ["DEFAULT:@SECLEVEL=0"])


if __name__ == "__main__":
    unittest.main()
