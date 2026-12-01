"""Read/write docker-mailserver file provisioner configs (no SQL)."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from pathlib import Path

from sha512_crypt import doveadm_sha512_crypt

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class DmsError(ValueError):
    pass


@dataclass(frozen=True)
class Mailbox:
    email: str


@dataclass(frozen=True)
class Alias:
    address: str
    destinations: tuple[str, ...]


def _normalize_email(value: str) -> str:
    email = value.strip().lower()
    if not EMAIL_RE.match(email):
        raise DmsError(f"endereço inválido: {value}")
    return email


def _valid_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    lines: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if stripped and not stripped.startswith("#"):
            lines.append(stripped)
    return lines


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


class DmsStore:
    def __init__(self, config_dir: Path) -> None:
        self.config_dir = config_dir
        self.accounts_path = config_dir / "postfix-accounts.cf"
        self.virtual_path = config_dir / "postfix-virtual.cf"
        self._lock = threading.Lock()

    def list_mailboxes(self) -> list[Mailbox]:
        boxes: list[Mailbox] = []
        for line in _valid_lines(self.accounts_path):
            email = line.split("|", 1)[0].strip().lower()
            if email:
                boxes.append(Mailbox(email=email))
        return boxes

    def mailbox_exists(self, email: str) -> bool:
        target = _normalize_email(email)
        return any(box.email == target for box in self.list_mailboxes())

    def list_aliases(self) -> list[Alias]:
        aliases: list[Alias] = []
        for line in _valid_lines(self.virtual_path):
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            address = parts[0].strip().lower()
            dests = tuple(
                item.strip().lower()
                for item in parts[1].replace(",", " ").split()
                if item.strip()
            )
            if address and dests:
                aliases.append(Alias(address=address, destinations=dests))
        return aliases

    def alias_exists(self, address: str) -> bool:
        target = address.strip().lower()
        return any(alias.address == target for alias in self.list_aliases())

    def add_mailbox(self, email: str, password: str) -> Mailbox:
        email = _normalize_email(email)
        if not password:
            raise DmsError("senha vazia")
        with self._lock:
            if self.mailbox_exists(email):
                raise DmsError(f"{email} já é uma caixa")
            if self.alias_exists(email):
                raise DmsError(f"{email} já é um alias")
            hashed = doveadm_sha512_crypt(password)
            lines = _valid_lines(self.accounts_path)
            lines.append(f"{email}|{hashed}")
            _atomic_write(self.accounts_path, "\n".join(lines) + "\n")
        return Mailbox(email=email)

    def set_password(self, email: str, password: str) -> None:
        email = _normalize_email(email)
        if not password:
            raise DmsError("senha vazia")
        with self._lock:
            lines = _valid_lines(self.accounts_path)
            found = False
            updated: list[str] = []
            hashed = doveadm_sha512_crypt(password)
            for line in lines:
                current = line.split("|", 1)[0].strip().lower()
                if current == email:
                    updated.append(f"{email}|{hashed}")
                    found = True
                else:
                    updated.append(line)
            if not found:
                raise DmsError(f"{email} não existe")
            _atomic_write(self.accounts_path, "\n".join(updated) + "\n")

    def delete_mailbox(self, email: str) -> None:
        email = _normalize_email(email)
        with self._lock:
            accounts = [
                line
                for line in _valid_lines(self.accounts_path)
                if line.split("|", 1)[0].strip().lower() != email
            ]
            if len(accounts) == len(_valid_lines(self.accounts_path)):
                raise DmsError(f"{email} não existe")
            _atomic_write(self.accounts_path, ("\n".join(accounts) + "\n") if accounts else "")
            remaining: list[str] = []
            for alias in self.list_aliases():
                dests = tuple(d for d in alias.destinations if d != email)
                if not dests:
                    continue
                remaining.append(self._alias_line(alias.address, dests))
            _atomic_write(self.virtual_path, ("\n".join(remaining) + "\n") if remaining else "")

    def add_alias(self, address: str, destination: str) -> Alias:
        address = _normalize_email(address)
        destination = _normalize_email(destination)
        with self._lock:
            if self.mailbox_exists(address):
                raise DmsError(f"{address} já é uma caixa")
            aliases = {item.address: list(item.destinations) for item in self.list_aliases()}
            dests = aliases.get(address, [])
            if destination in dests:
                raise DmsError(f"{address} já aponta para {destination}")
            dests.append(destination)
            aliases[address] = dests
            lines = [self._alias_line(addr, tuple(vals)) for addr, vals in aliases.items()]
            _atomic_write(self.virtual_path, "\n".join(lines) + "\n")
        return Alias(address=address, destinations=tuple(dests))

    def delete_alias(self, address: str, destination: str | None = None) -> None:
        address = _normalize_email(address)
        dest_norm = _normalize_email(destination) if destination else None
        with self._lock:
            aliases = list(self.list_aliases())
            found = False
            remaining: list[str] = []
            for alias in aliases:
                if alias.address != address:
                    remaining.append(self._alias_line(alias.address, alias.destinations))
                    continue
                found = True
                if dest_norm is None:
                    continue
                dests = tuple(d for d in alias.destinations if d != dest_norm)
                if dests:
                    remaining.append(self._alias_line(alias.address, dests))
            if not found:
                raise DmsError(f"{address} não é alias")
            _atomic_write(self.virtual_path, ("\n".join(remaining) + "\n") if remaining else "")

    @staticmethod
    def _alias_line(address: str, destinations: tuple[str, ...]) -> str:
        return f"{address} {','.join(destinations)}"
