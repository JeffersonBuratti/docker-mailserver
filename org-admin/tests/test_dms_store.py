import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dms_store import DmsError, DmsStore
from sha512_crypt import sha512_crypt_verify


class DmsStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = DmsStore(Path(self.tmp.name))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_add_mailbox_writes_accounts_file(self) -> None:
        box = self.store.add_mailbox("Jefferson@Example.com", "secret")
        self.assertEqual(box.email, "jefferson@example.com")
        line = self.store.accounts_path.read_text(encoding="utf-8").strip()
        email, hashed = line.split("|", 1)
        self.assertEqual(email, "jefferson@example.com")
        self.assertTrue(hashed.startswith("{SHA512-CRYPT}$6$"))
        crypt = hashed[len("{SHA512-CRYPT}") :]
        self.assertTrue(sha512_crypt_verify("secret", crypt))

    def test_mailbox_and_alias_cannot_share_address(self) -> None:
        self.store.add_mailbox("jefferson@example.com", "secret")
        with self.assertRaises(DmsError):
            self.store.add_alias("jefferson@example.com", "contato@example.com")
        self.store.add_alias("admin@example.com", "jefferson@example.com")
        with self.assertRaises(DmsError):
            self.store.add_mailbox("admin@example.com", "secret")

    def test_alias_file_format(self) -> None:
        self.store.add_mailbox("jefferson@example.com", "secret")
        self.store.add_alias("admin@example.com", "jefferson@example.com")
        self.assertEqual(
            self.store.virtual_path.read_text(encoding="utf-8").strip(),
            "admin@example.com jefferson@example.com",
        )

    def test_delete_mailbox_removes_its_aliases(self) -> None:
        self.store.add_mailbox("jefferson@example.com", "secret")
        self.store.add_alias("admin@example.com", "jefferson@example.com")
        self.store.delete_mailbox("jefferson@example.com")
        self.assertEqual(self.store.list_mailboxes(), [])
        self.assertEqual(self.store.list_aliases(), [])

    def test_add_mailbox_twice_is_error(self) -> None:
        self.store.add_mailbox("jefferson@example.com", "secret")
        with self.assertRaises(DmsError):
            self.store.add_mailbox("jefferson@example.com", "secret")


if __name__ == "__main__":
    unittest.main()
