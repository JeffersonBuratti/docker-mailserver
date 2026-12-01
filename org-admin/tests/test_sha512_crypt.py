import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sha512_crypt import doveadm_sha512_crypt, sha512_crypt, sha512_crypt_verify


class Sha512CryptTest(unittest.TestCase):
    # glibc / FreeBSD vector (the PDF of Drepper has a stale checksum).
    GLIBC = (
        "$6$saltstring$"
        "svn8UoSVapNtMuq1ukKS4tPQd8iKwSMHWjl/O817G3uBnIFNjnQJuesI68u4OTLiBFdcbYEdFCoEOfaS35inz1"
    )

    def test_glibc_hello_world(self) -> None:
        self.assertEqual(sha512_crypt("Hello world!", salt="saltstring"), self.GLIBC)

    def test_verify(self) -> None:
        hashed = sha512_crypt("secret")
        self.assertTrue(sha512_crypt_verify("secret", hashed))
        self.assertFalse(sha512_crypt_verify("wrong", hashed))

    def test_doveadm_prefix(self) -> None:
        hashed = doveadm_sha512_crypt("secret")
        self.assertTrue(hashed.startswith("{SHA512-CRYPT}$6$"))


if __name__ == "__main__":
    unittest.main()
