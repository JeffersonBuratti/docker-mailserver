from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app as org_admin
from app import AppConfig, Handler, ThreadingHTTPServer


class AppTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["ORG_ADMIN_PASSWORD"] = "painel-secreto"
        os.environ["ORG_ADMIN_SECRET"] = "unit-test-secret"
        os.environ["DMS_CONFIG"] = self.tmp.name
        os.environ["ORG_ADMIN_HOST"] = "127.0.0.1"
        os.environ["ORG_ADMIN_PORT"] = "0"
        org_admin.CONFIG = AppConfig()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        org_admin.CONFIG = None
        self.tmp.cleanup()

    def _request(
        self, method: str, path: str, body: dict[str, object] | None = None, cookie: str = ""
    ) -> tuple[int, dict[str, object], str]:
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        conn.request(method, path, body=payload, headers=headers)
        response = conn.getresponse()
        raw = response.read().decode("utf-8")
        set_cookie = response.getheader("Set-Cookie") or ""
        conn.close()
        data = json.loads(raw) if raw.startswith("{") or raw.startswith("[") else {}
        return response.status, data, set_cookie

    def _login(self) -> str:
        status, _data, set_cookie = self._request(
            "POST", "/api/login", {"password": "painel-secreto"}
        )
        self.assertEqual(status, 200)
        token = set_cookie.split(";", 1)[0]
        self.assertTrue(token.startswith("org_admin="))
        return token

    def test_organization_requires_session(self) -> None:
        status, data, _cookie = self._request("GET", "/api/organization")
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "não autenticado")

    def test_create_mailbox_and_alias(self) -> None:
        cookie = self._login()
        self._request("POST", "/api/organization", {"name": "Riellis Tecnologia"}, cookie)
        status, data, _c = self._request(
            "POST",
            "/api/mailboxes",
            {
                "email": "jefferson@example.com",
                "password": "secret",
                "display_name": "Jefferson Buratti",
                "role": "admin",
                "organization_label": "Riellis Tecnologia",
            },
            cookie,
        )
        self.assertEqual(status, 201)
        people = data["people"]
        self.assertEqual(people[0]["email"], "jefferson@example.com")
        self.assertEqual(people[0]["display_name"], "Jefferson Buratti")
        status, data, _c = self._request(
            "POST",
            "/api/aliases",
            {"address": "admin@example.com", "destination": "jefferson@example.com"},
            cookie,
        )
        self.assertEqual(status, 201)
        self.assertEqual(data["aliases"][0]["address"], "admin@example.com")
        accounts = Path(self.tmp.name, "postfix-accounts.cf").read_text(encoding="utf-8")
        virtual = Path(self.tmp.name, "postfix-virtual.cf").read_text(encoding="utf-8")
        self.assertIn("jefferson@example.com|{SHA512-CRYPT}$6$", accounts)
        self.assertIn("admin@example.com jefferson@example.com", virtual)

    def test_sso_admin_sets_cookie(self) -> None:
        cookie = self._login()
        self._request("POST", "/api/organization", {"name": "Riellis"}, cookie)
        self._request(
            "POST",
            "/api/mailboxes",
            {
                "email": "jefferson.buratti@example.com",
                "password": "secret",
                "display_name": "Jefferson Buratti",
                "role": "admin",
                "organization_label": "Riellis",
            },
            cookie,
        )
        exp = int(__import__("time").time()) + 120
        user = "jefferson.buratti@example.com"
        sig = __import__("hmac").new(
            b"unit-test-secret", f"{user}:{exp}".encode("utf-8"), __import__("hashlib").sha256
        ).hexdigest()
        status, _data, set_cookie = self._request(
            "GET", f"/sso?u={user}&e={exp}&s={sig}"
        )
        self.assertEqual(status, 302)
        self.assertTrue(set_cookie.startswith("org_admin="))

    def test_sso_rejects_member(self) -> None:
        cookie = self._login()
        self._request(
            "POST",
            "/api/mailboxes",
            {
                "email": "contato@example.com",
                "password": "secret",
                "display_name": "Contato",
                "role": "member",
                "organization_label": "Riellis",
            },
            cookie,
        )
        exp = int(__import__("time").time()) + 120
        user = "contato@example.com"
        sig = __import__("hmac").new(
            b"unit-test-secret", f"{user}:{exp}".encode("utf-8"), __import__("hashlib").sha256
        ).hexdigest()
        status, data, _c = self._request("GET", f"/sso?u={user}&e={exp}&s={sig}")
        self.assertEqual(status, 403)
        self.assertEqual(data["error"], "sem permissão de administração")


if __name__ == "__main__":
    unittest.main()
