"""A self-signed RSA certificate and key, made with the standard library alone.

The hub listener needs one for atlasapi.myacurite.com. It used to run the
`openssl` program, which Windows does not have: the hub source died at start and
the station restarted forever (GitHub issue #7, 2026-11-29). This writes the same
thing `openssl req -x509 -newkey rsa:2048 -nodes` did: a PKCS#1 key and a
sha256WithRSA certificate, both PEM, which ssl.SSLContext.load_cert_chain reads.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

_SMALL_PRIMES = [p for p in range(3, 2000) if all(p % d for d in range(2, int(p ** 0.5) + 1))]
_E = 65537
_SHA256_RSA = "1.2.840.113549.1.1.11"
_RSA = "1.2.840.113549.1.1.1"
_CN = "2.5.4.3"
# DER of DigestInfo{sha256, NULL} up to the 32 digest bytes (RFC 8017 9.2 note 1).
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


# --- DER ----------------------------------------------------------------------

def _tlv(tag: int, body: bytes) -> bytes:
    n = len(body)
    if n < 0x80:
        size = bytes([n])
    else:
        raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
        size = bytes([0x80 | len(raw)]) + raw
    return bytes([tag]) + size + body


def _int(v: int) -> bytes:
    raw = v.to_bytes(v.bit_length() // 8 + 1, "big")   # one spare byte keeps the sign bit clear
    while len(raw) > 1 and raw[0] == 0 and raw[1] < 0x80:
        raw = raw[1:]
    return _tlv(0x02, raw)


def _seq(*parts: bytes) -> bytes:
    return _tlv(0x30, b"".join(parts))


def _oid(dotted: str) -> bytes:
    nums = [int(x) for x in dotted.split(".")]
    out = bytearray([40 * nums[0] + nums[1]])
    for n in nums[2:]:
        chunk = [n & 0x7F]
        n >>= 7
        while n:
            chunk.append(0x80 | (n & 0x7F))
            n >>= 7
        out += bytes(reversed(chunk))
    return _tlv(0x06, bytes(out))


def _time(t: datetime) -> bytes:
    if t.year < 2050:
        return _tlv(0x17, t.strftime("%y%m%d%H%M%SZ").encode())
    return _tlv(0x18, t.strftime("%Y%m%d%H%M%SZ").encode())


def _name(common_name: str) -> bytes:
    return _seq(_tlv(0x31, _seq(_oid(_CN), _tlv(0x0C, common_name.encode()))))


def _alg(oid: str) -> bytes:
    return _seq(_oid(oid), b"\x05\x00")


def _pem(label: str, der: bytes) -> str:
    b64 = base64.b64encode(der).decode()
    lines = [b64[i:i + 64] for i in range(0, len(b64), 64)]
    return f"-----BEGIN {label}-----\n" + "\n".join(lines) + f"\n-----END {label}-----\n"


# --- RSA ----------------------------------------------------------------------

def _probably_prime(n: int, rounds: int = 40) -> bool:
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d, s = d // 2, s + 1
    for _ in range(rounds):
        x = pow(secrets.randbelow(n - 3) + 2, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int) -> int:
    while True:
        # Top two bits set, so p*q has exactly 2*bits bits; odd.
        n = secrets.randbits(bits) | (3 << (bits - 2)) | 1
        if (n - 1) % _E and _probably_prime(n):
            return n


def _rsa_key(bits: int) -> tuple[int, ...]:
    while True:
        p, q = _prime(bits // 2), _prime(bits // 2)
        if p != q:
            break
    if p < q:
        p, q = q, p
    n = p * q
    d = pow(_E, -1, (p - 1) * (q - 1))
    return n, _E, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p)


def _sign(message: bytes, n: int, d: int) -> bytes:
    """RSASSA-PKCS1-v1_5 with SHA-256 (RFC 8017 8.2)."""
    k = (n.bit_length() + 7) // 8
    t = _SHA256_DIGEST_INFO + hashlib.sha256(message).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return pow(int.from_bytes(em, "big"), d, n).to_bytes(k, "big")


# --- the certificate ------------------------------------------------------------

def make(common_name: str, days: int = 3650, bits: int = 2048) -> tuple[str, str]:
    """(certificate PEM, private key PEM) for a new self-signed certificate."""
    n, e, d, p, q, dp, dq, qinv = _rsa_key(bits)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    public_key = _seq(_int(n), _int(e))
    tbs = _seq(
        _tlv(0xA0, _int(2)),                                   # v3
        _int(secrets.randbits(63) | 1),                        # serial: positive, nonzero
        _alg(_SHA256_RSA),
        _name(common_name),
        _seq(_time(now - timedelta(days=1)), _time(now + timedelta(days=days))),
        _name(common_name),
        _seq(_alg(_RSA), _tlv(0x03, b"\x00" + public_key)),
    )
    cert = _seq(tbs, _alg(_SHA256_RSA), _tlv(0x03, b"\x00" + _sign(tbs, n, d)))
    key = _seq(*(_int(v) for v in (0, n, e, d, p, q, dp, dq, qinv)))
    return _pem("CERTIFICATE", cert), _pem("RSA PRIVATE KEY", key)


def write(crt: Path, key: Path, common_name: str, days: int = 3650) -> None:
    """Write a new certificate and key; the key readable by its owner only."""
    cert_pem, key_pem = make(common_name, days)
    key.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key_pem)
    crt.write_text(cert_pem)
