#!/usr/bin/env python3
"""Painel de organização para docker-mailserver (contas, alias, identidades)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from dms_store import DmsError, DmsStore
from org_store import OrgError, OrgStore, Person

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"


class AppConfig:
    def __init__(self) -> None:
        password = os.environ.get("ORG_ADMIN_PASSWORD", "").strip()
        if not password:
            raise SystemExit("ERRO: defina ORG_ADMIN_PASSWORD")
        config_dir = Path(os.environ.get("DMS_CONFIG", str(ROOT / "var" / "config")))
        secret = os.environ.get("ORG_ADMIN_SECRET", "").strip() or hashlib.sha256(
            password.encode("utf-8")
        ).hexdigest()
        self.password = password
        self.secret = secret.encode("utf-8")
        self.host = os.environ.get("ORG_ADMIN_HOST", "127.0.0.1")
        self.port = int(os.environ.get("ORG_ADMIN_PORT", "1870"))
        self.public_base = os.environ.get("ORG_ADMIN_PUBLIC_BASE", "").rstrip("/")
        self.dms = DmsStore(config_dir)
        self.org = OrgStore(config_dir / "organization.json")


CONFIG: AppConfig | None = None


def config() -> AppConfig:
    if CONFIG is None:
        raise RuntimeError("app não inicializado")
    return CONFIG


def _sign(value: str) -> str:
    digest = hmac.new(config().secret, value.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{value}.{digest}"


def _unsigned(blob: str) -> str | None:
    if "." not in blob:
        return None
    value, digest = blob.rsplit(".", 1)
    expected = hmac.new(config().secret, value.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, digest):
        return None
    return value


class Handler(BaseHTTPRequestHandler):
    server_version = "org-admin/0.1"

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _json(self, status: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise OrgError("JSON inválido")
        return data

    def _str_field(self, data: dict[str, object], key: str) -> str:
        value = data.get(key, "")
        if not isinstance(value, str):
            raise OrgError(f"{key} inválido")
        return value

    def _cookie_ok(self) -> bool:
        header = self.headers.get("Cookie", "")
        jar = SimpleCookie()
        jar.load(header)
        morsel = jar.get("org_admin")
        if morsel is None:
            return False
        return _unsigned(morsel.value) == "ok"

    def _cookie_path(self) -> str:
        base = config().public_base
        return f"{base}/" if base else "/"

    def _set_session(self) -> None:
        self.send_header(
            "Set-Cookie",
            f"org_admin={_sign('ok')}; HttpOnly; SameSite=Lax; Path={self._cookie_path()}",
        )

    def _clear_session(self) -> None:
        self.send_header("Set-Cookie", f"org_admin=; Max-Age=0; Path={self._cookie_path()}")

    def _is_org_admin(self, email: str) -> bool:
        person = config().org.load().people.get(email.strip().lower())
        return person is not None and person.role == "admin"

    def _sso(self, query: dict[str, list[str]]) -> None:
        user = (query.get("u") or [""])[0].strip().lower()
        exp_raw = (query.get("e") or [""])[0].strip()
        sig = (query.get("s") or [""])[0].strip()
        try:
            exp = int(exp_raw)
        except ValueError:
            self._json(401, {"error": "SSO inválido"})
            return
        if not user or not sig or exp < int(time.time()):
            self._json(401, {"error": "SSO inválido"})
            return
        expected = hmac.new(
            config().secret, f"{user}:{exp}".encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, sig):
            self._json(401, {"error": "SSO inválido"})
            return
        if not self._is_org_admin(user):
            self._json(403, {"error": "sem permissão de administração"})
            return
        location = (config().public_base or "") + "/"
        self.send_response(302)
        self._set_session()
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/health":
            self._json(200, {"ok": True})
            return
        if path == "/":
            self._bytes(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            target = (STATIC / rel).resolve()
            if not str(target).startswith(str(STATIC.resolve())) or not target.is_file():
                self._json(404, {"error": "não encontrado"})
                return
            types = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8"}
            self._bytes(200, target.read_bytes(), types.get(target.suffix, "application/octet-stream"))
            return
        if path == "/sso":
            self._sso(parse_qs(parsed.query))
            return
        if path == "/api/session":
            self._json(200, {"ok": self._cookie_ok()})
            return
        if not self._cookie_ok():
            self._json(401, {"error": "não autenticado"})
            return
        if path == "/api/organization":
            self._handle(self._get_organization)
            return
        self._json(404, {"error": "não encontrado"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/login":
            self._handle(self._login)
            return
        if path == "/api/logout":
            self.send_response(200)
            self._clear_session()
            body = b'{"ok":true}'
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if not self._cookie_ok():
            self._json(401, {"error": "não autenticado"})
            return
        routes: dict[str, Callable[[], None]] = {
            "/api/organization": self._patch_org_name,
            "/api/domains": self._add_domain,
            "/api/mailboxes": self._add_mailbox,
            "/api/aliases": self._add_alias,
        }
        handler = routes.get(path)
        if handler is None:
            self._json(404, {"error": "não encontrado"})
            return
        self._handle(handler)

    def do_PATCH(self) -> None:
        if not self._cookie_ok():
            self._json(401, {"error": "não autenticado"})
            return
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/mailboxes/"):
            email = parsed.path[len("/api/mailboxes/") :]
            self._handle(lambda: self._patch_mailbox(email))
            return
        self._json(404, {"error": "não encontrado"})

    def do_DELETE(self) -> None:
        if not self._cookie_ok():
            self._json(401, {"error": "não autenticado"})
            return
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/domains/"):
            domain = path[len("/api/domains/") :]
            self._handle(lambda: self._delete_domain(domain))
            return
        if path.startswith("/api/mailboxes/"):
            email = path[len("/api/mailboxes/") :]
            self._handle(lambda: self._delete_mailbox(email))
            return
        if path.startswith("/api/aliases/"):
            address = path[len("/api/aliases/") :]
            dest = parse_qs(parsed.query).get("destination", [None])[0]
            self._handle(lambda: self._delete_alias(address, dest))
            return
        self._json(404, {"error": "não encontrado"})

    def _handle(self, fn: Callable[[], None]) -> None:
        try:
            fn()
        except (DmsError, OrgError) as exc:
            self._json(400, {"error": str(exc)})
        except json.JSONDecodeError:
            self._json(400, {"error": "JSON inválido"})

    def _login(self) -> None:
        data = self._read_json()
        password = self._str_field(data, "password")
        if not hmac.compare_digest(password, config().password):
            self._json(401, {"error": "senha inválida"})
            return
        body = b'{"ok":true}'
        self.send_response(200)
        self._set_session()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _snapshot(self) -> dict[str, object]:
        org = config().org.load()
        mailboxes = config().dms.list_mailboxes()
        aliases = config().dms.list_aliases()
        people = []
        for box in mailboxes:
            person = org.people.get(box.email)
            people.append(
                {
                    "email": box.email,
                    "display_name": person.display_name if person else "",
                    "role": person.role if person else "member",
                    "organization_label": person.organization_label if person else org.name,
                    "aliases": [
                        alias.address
                        for alias in aliases
                        if box.email in alias.destinations
                    ],
                }
            )
        return {
            "organization": {
                "name": org.name,
                "domains": org.domains,
            },
            "people": people,
            "aliases": [
                {"address": alias.address, "destinations": list(alias.destinations)}
                for alias in aliases
            ],
        }

    def _get_organization(self) -> None:
        self._json(200, self._snapshot())

    def _patch_org_name(self) -> None:
        data = self._read_json()
        config().org.set_name(self._str_field(data, "name"))
        self._json(200, self._snapshot())

    def _add_domain(self) -> None:
        data = self._read_json()
        config().org.add_domain(self._str_field(data, "domain"))
        self._json(200, self._snapshot())

    def _delete_domain(self, domain: str) -> None:
        config().org.remove_domain(domain)
        self._json(200, self._snapshot())

    def _add_mailbox(self) -> None:
        data = self._read_json()
        email = self._str_field(data, "email")
        password = self._str_field(data, "password")
        display = self._str_field(data, "display_name")
        role = self._str_field(data, "role") or "member"
        label = self._str_field(data, "organization_label")
        org = config().org.load()
        box = config().dms.add_mailbox(email, password)
        config().org.upsert_person(
            Person(
                email=box.email,
                display_name=display,
                role=role,
                organization_label=label or org.name,
            )
        )
        self._json(201, self._snapshot())

    def _patch_mailbox(self, email: str) -> None:
        data = self._read_json()
        org = config().org.load()
        current = org.people.get(email.lower(), Person(email=email.lower(), display_name=""))
        display = self._str_field(data, "display_name") if "display_name" in data else current.display_name
        role = self._str_field(data, "role") if "role" in data else current.role
        label = (
            self._str_field(data, "organization_label")
            if "organization_label" in data
            else current.organization_label
        )
        if "password" in data:
            password = self._str_field(data, "password")
            if password:
                config().dms.set_password(email, password)
        config().org.upsert_person(
            Person(
                email=email,
                display_name=display,
                role=role or "member",
                organization_label=label,
            )
        )
        self._json(200, self._snapshot())

    def _delete_mailbox(self, email: str) -> None:
        config().dms.delete_mailbox(email)
        config().org.remove_person(email)
        self._json(200, self._snapshot())

    def _add_alias(self) -> None:
        data = self._read_json()
        config().dms.add_alias(self._str_field(data, "address"), self._str_field(data, "destination"))
        self._json(201, self._snapshot())

    def _delete_alias(self, address: str, destination: str | None) -> None:
        config().dms.delete_alias(address, destination)
        self._json(200, self._snapshot())


def main() -> None:
    global CONFIG
    CONFIG = AppConfig()
    CONFIG.dms.config_dir.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer((CONFIG.host, CONFIG.port), Handler)
    print(f"org-admin em http://{CONFIG.host}:{CONFIG.port}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
