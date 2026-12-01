import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from org_store import OrgError, OrgStore, Person


class OrgStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = OrgStore(Path(self.tmp.name) / "organization.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_set_name_and_domain(self) -> None:
        self.store.set_name("Riellis Tecnologia")
        self.store.add_domain("riellistecnologia.com.br")
        org = self.store.load()
        self.assertEqual(org.name, "Riellis Tecnologia")
        self.assertEqual(org.domains, ["riellistecnologia.com.br"])

    def test_person_identity(self) -> None:
        self.store.upsert_person(
            Person(
                email="jefferson@riellistecnologia.com.br",
                display_name="Jefferson Buratti",
                role="admin",
                organization_label="Riellis Tecnologia",
            )
        )
        person = self.store.load().people["jefferson@riellistecnologia.com.br"]
        self.assertEqual(person.display_name, "Jefferson Buratti")
        self.assertEqual(person.role, "admin")

    def test_empty_name_is_error(self) -> None:
        with self.assertRaises(OrgError):
            self.store.set_name("  ")


if __name__ == "__main__":
    unittest.main()
