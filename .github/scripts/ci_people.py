"""Make the throwaway copy's two profiles through its own API, the way a
person would: the first admin with the one-time setup code, then a plain
member the admin adds, who chooses their own password at first sign-in.

    python3 .github/scripts/ci_people.py <setup-code file>

Passwords are random for each run and never printed: GitHub hides them in the
log (::add-mask::) before they're written to $GITHUB_ENV for later steps, as
VAULT_ADMIN_USER / _PASSWORD / _COOKIE and VAULT_MEMBER_USER / _PASSWORD /
_COOKIE. Only the Python standard library, so nothing is installed.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import secrets
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("VAULT_URL", "http://127.0.0.1:6809").rstrip("/")
COOKIE = "vault_session"


class Client:
    def __init__(self) -> None:
        self.jar = http.cookiejar.CookieJar()
        self.http = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def send(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(BASE + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        try:
            with self.http.open(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def must(self, method: str, path: str, body: dict | None = None, ok=(200, 201)) -> dict:
        status, out = self.send(method, path, body)
        if status not in ok:
            # The answer's words only: no request body, so no password, reaches the log.
            sys.exit(f"{method} {path} answered {status}: {out.get('detail')}")
        return out

    def cookie(self) -> str:
        for c in self.jar:
            if c.name == COOKIE:
                return c.value
        sys.exit("No session cookie came back")


def password() -> str:
    value = "ci " + secrets.token_urlsafe(24)
    print(f"::add-mask::{value}")
    return value


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as f:
        code = f.read().strip()
    print(f"::add-mask::{code}")
    env: dict[str, str] = {}

    admin = Client()
    admin_pw = password()
    admin.must("POST", "/api/auth/setup", {"username": "ci-admin", "password": admin_pw, "setup_code": code})
    env.update(VAULT_ADMIN_USER="ci-admin", VAULT_ADMIN_PASSWORD=admin_pw, VAULT_ADMIN_COOKIE=admin.cookie())

    first_pw, member_pw = password(), password()
    admin.must("POST", "/api/users", {"username": "ci-member", "password": first_pw})
    member = Client()
    member.must("POST", "/api/auth/login", {"username": "ci-member", "password": first_pw})
    member.must("POST", "/api/auth/password", {"current_password": first_pw, "new_password": member_pw})
    # A new password ends the old sessions; sign in again for a fresh one.
    member = Client()
    member.must("POST", "/api/auth/login", {"username": "ci-member", "password": member_pw})
    status, _ = member.send("GET", "/api/consoles")
    if status != 200:
        sys.exit(f"The member can't read the consoles after choosing a password ({status})")
    env.update(
        VAULT_MEMBER_USER="ci-member", VAULT_MEMBER_PASSWORD=member_pw, VAULT_MEMBER_COOKIE=member.cookie()
    )

    for value in (env["VAULT_ADMIN_COOKIE"], env["VAULT_MEMBER_COOKIE"]):
        print(f"::add-mask::{value}")
    target = os.environ.get("GITHUB_ENV")
    if target:
        with open(target, "a", encoding="utf-8") as f:
            f.writelines(f"{k}={v}\n" for k, v in env.items())
    print("Made ci-admin and ci-member")


if __name__ == "__main__":
    main()
