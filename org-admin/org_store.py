"""Organization metadata that docker-mailserver does not store (name, role, From)."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROLES = frozenset({"admin", "member"})


class OrgError(ValueError):
    pass


@dataclass
class Person:
    email: str
    display_name: str
    role: str = "member"
    organization_label: str = ""


@dataclass
class Organization:
    name: str
    domains: list[str] = field(default_factory=list)
    people: dict[str, Person] = field(default_factory=dict)


def _normalize_domain(value: str) -> str:
    domain = value.strip().lower().lstrip("@")
    if not domain or "." not in domain or " " in domain:
        raise OrgError(f"domínio inválido: {value}")
    return domain


class OrgStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def load(self) -> Organization:
        if not self.path.exists():
            return Organization(name="")
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise OrgError("organization.json inválido")
        name = raw.get("name")
        if not isinstance(name, str):
            raise OrgError("organization.json sem nome")
        domains_raw = raw.get("domains", [])
        if not isinstance(domains_raw, list) or not all(isinstance(d, str) for d in domains_raw):
            raise OrgError("domains inválido")
        people_raw = raw.get("people", {})
        if not isinstance(people_raw, dict):
            raise OrgError("people inválido")
        people: dict[str, Person] = {}
        for email, item in people_raw.items():
            if not isinstance(email, str) or not isinstance(item, dict):
                raise OrgError("pessoa inválida")
            role = item.get("role", "member")
            if role not in ROLES:
                raise OrgError(f"papel inválido: {role}")
            display = item.get("display_name", "")
            label = item.get("organization_label", "")
            if not isinstance(display, str) or not isinstance(label, str):
                raise OrgError("pessoa inválida")
            key = email.strip().lower()
            people[key] = Person(
                email=key,
                display_name=display,
                role=role,
                organization_label=label,
            )
        return Organization(
            name=name,
            domains=[_normalize_domain(d) for d in domains_raw],
            people=people,
        )

    def save(self, org: Organization) -> None:
        payload = {
            "name": org.name,
            "domains": org.domains,
            "people": {
                email: {
                    "email": person.email,
                    "display_name": person.display_name,
                    "role": person.role,
                    "organization_label": person.organization_label,
                }
                for email, person in org.people.items()
            },
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def set_name(self, name: str) -> Organization:
        label = name.strip()
        if not label:
            raise OrgError("nome da organização vazio")
        with self._lock:
            org = self.load()
            org.name = label
            self.save(org)
            return org

    def add_domain(self, domain: str) -> Organization:
        domain = _normalize_domain(domain)
        with self._lock:
            org = self.load()
            if domain in org.domains:
                raise OrgError(f"{domain} já está na organização")
            org.domains.append(domain)
            self.save(org)
            return org

    def remove_domain(self, domain: str) -> Organization:
        domain = _normalize_domain(domain)
        with self._lock:
            org = self.load()
            if domain not in org.domains:
                raise OrgError(f"{domain} não está na organização")
            org.domains = [item for item in org.domains if item != domain]
            self.save(org)
            return org

    def upsert_person(self, person: Person) -> Organization:
        if person.role not in ROLES:
            raise OrgError(f"papel inválido: {person.role}")
        email = person.email.strip().lower()
        with self._lock:
            org = self.load()
            org.people[email] = Person(
                email=email,
                display_name=person.display_name.strip(),
                role=person.role,
                organization_label=person.organization_label.strip(),
            )
            self.save(org)
            return org

    def remove_person(self, email: str) -> Organization:
        key = email.strip().lower()
        with self._lock:
            org = self.load()
            if key not in org.people:
                return org
            del org.people[key]
            self.save(org)
            return org

    def to_public(self, org: Organization) -> dict[str, object]:
        return {
            "name": org.name,
            "domains": org.domains,
            "people": {email: asdict(person) for email, person in org.people.items()},
        }
