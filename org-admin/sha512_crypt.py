"""Unix SHA-512 crypt ($6$), Ulrich Drepper spec. No libc / openssl required."""

from __future__ import annotations

import hashlib
import os
import re
import string

ITOA64 = b"./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
SALT_CHARS = string.ascii_letters + string.digits + "./"
_HASH_RE = re.compile(
    r"^\$6\$(?:rounds=(\d+)\$)?([./a-zA-Z0-9]{1,16})\$([./a-zA-Z0-9]+)$"
)

# Drepper b64_from_24bit permutation of the 64-byte digest:
_PERM = (
    (0, 21, 42, 4),
    (22, 43, 1, 4),
    (44, 2, 23, 4),
    (3, 24, 45, 4),
    (25, 46, 4, 4),
    (47, 5, 26, 4),
    (6, 27, 48, 4),
    (28, 49, 7, 4),
    (50, 8, 29, 4),
    (9, 30, 51, 4),
    (31, 52, 10, 4),
    (53, 11, 32, 4),
    (12, 33, 54, 4),
    (34, 55, 13, 4),
    (56, 14, 35, 4),
    (15, 36, 57, 4),
    (37, 58, 16, 4),
    (59, 17, 38, 4),
    (18, 39, 60, 4),
    (40, 61, 19, 4),
    (62, 20, 41, 4),
)


def _b64_from_24bit(b2: int, b1: int, b0: int, n: int) -> bytes:
    bits = (b2 << 16) | (b1 << 8) | b0
    out = bytearray()
    for _ in range(n):
        out.append(ITOA64[bits & 0x3F])
        bits >>= 6
    return bytes(out)


def _encode_digest(digest: bytes) -> str:
    parts = [_b64_from_24bit(digest[i], digest[j], digest[k], n) for i, j, k, n in _PERM]
    parts.append(_b64_from_24bit(0, 0, digest[63], 2))
    return b"".join(parts).decode("ascii")


def _random_salt(length: int = 16) -> str:
    alphabet = SALT_CHARS.encode("ascii")
    return bytes(alphabet[b % len(alphabet)] for b in os.urandom(length)).decode("ascii")


def sha512_crypt(password: str, salt: str | None = None, rounds: int = 5000) -> str:
    if not password:
        raise ValueError("senha vazia")
    if rounds < 1000 or rounds > 999_999_999:
        raise ValueError(f"rounds inválidos: {rounds}")
    if salt is None:
        salt = _random_salt()
    if len(salt) > 16:
        salt = salt[:16]
    if any(ch not in SALT_CHARS for ch in salt):
        raise ValueError("salt inválido")

    pw = password.encode("utf-8")
    salt_b = salt.encode("ascii")
    key_len = len(pw)
    salt_len = len(salt_b)

    digest_b = hashlib.sha512(pw + salt_b + pw).digest()

    ctx_a = hashlib.sha512()
    ctx_a.update(pw)
    ctx_a.update(salt_b)
    n = key_len
    while n > 64:
        ctx_a.update(digest_b)
        n -= 64
    ctx_a.update(digest_b[:n])
    n = key_len
    while n > 0:
        if n & 1:
            ctx_a.update(digest_b)
        else:
            ctx_a.update(pw)
        n >>= 1
    alt = ctx_a.digest()

    dp_ctx = hashlib.sha512()
    for _ in range(key_len):
        dp_ctx.update(pw)
    dp = dp_ctx.digest()
    p_bytes = (dp * ((key_len // 64) + 1))[:key_len]

    ds_ctx = hashlib.sha512()
    for _ in range(16 + alt[0]):
        ds_ctx.update(salt_b)
    ds = ds_ctx.digest()
    s_bytes = (ds * ((salt_len // 64) + 1))[:salt_len]

    for i in range(rounds):
        ctx = hashlib.sha512()
        ctx.update(p_bytes if i & 1 else alt)
        if i % 3:
            ctx.update(s_bytes)
        if i % 7:
            ctx.update(p_bytes)
        ctx.update(alt if i & 1 else p_bytes)
        alt = ctx.digest()

    encoded = _encode_digest(alt)
    if rounds == 5000:
        return f"$6${salt}${encoded}"
    return f"$6$rounds={rounds}${salt}${encoded}"


def sha512_crypt_verify(password: str, hashed: str) -> bool:
    match = _HASH_RE.match(hashed)
    if match is None:
        return False
    rounds_raw, salt, _digest = match.groups()
    rounds = int(rounds_raw) if rounds_raw else 5000
    return sha512_crypt(password, salt=salt, rounds=rounds) == hashed


def doveadm_sha512_crypt(password: str) -> str:
    """Same prefix docker-mailserver writes via `doveadm pw -s SHA512-CRYPT`."""
    return "{SHA512-CRYPT}" + sha512_crypt(password)
