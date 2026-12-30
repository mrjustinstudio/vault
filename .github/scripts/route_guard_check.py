"""Who each API route answers, checked on the running copy
(.github/workflows/quality.yml), from the copy's own API description.

1. Signed out, every route the description marks as needing sign-in
   (`security`) answers 401, and the description itself needs sign-in.
2. As the plain member ci-member, every route marked `x-admin-only` answers
   403, and every other GET answers neither 401 nor 403.
3. Nothing answers 500 or above.

Path parts become "1" and bodies "{}": a guard answers before the values are
looked at, so that's enough to see it. Needs VAULT_URL, VAULT_ADMIN_COOKIE
and VAULT_MEMBER_COOKIE (start_copy.sh sets them). Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE = os.environ["VAULT_URL"].rstrip("/")
METHODS = ("get", "post", "put", "patch", "delete")


def call(method: str, path: str, cookie: str | None = None) -> tuple[int, bytes]:
    data = b"{}" if method != "get" else None
    req = urllib.request.Request(BASE + path, data=data, method=method.upper())
    req.add_header("Content-Type", "application/json")
    if cookie:
        req.add_header("Cookie", f"vault_session={cookie}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main() -> int:
    admin, member = os.environ["VAULT_ADMIN_COOKIE"], os.environ["VAULT_MEMBER_COOKIE"]
    problems: list[str] = []

    status, _ = call("get", "/openapi.json")
    if status != 401:
        problems.append(f"GET /openapi.json answered {status} signed out, not 401")
    status, body = call("get", "/openapi.json", admin)
    if status != 200:
        sys.exit(f"The admin couldn't read the API description ({status})")
    spec = json.loads(body)

    ops = [
        (method, path, op)
        for path, item in sorted(spec["paths"].items())
        for method, op in item.items()
        if method in METHODS
    ]
    guarded = [o for o in ops if o[2].get("security")]
    admin_only = [o for o in ops if o[2].get("x-admin-only")]
    print(f"{len(ops)} routes: {len(guarded)} need sign-in, {len(admin_only)} only for admins")
    if len(guarded) < 30 or len(admin_only) < 10:
        problems.append("The description lists too few guarded routes: the marks are missing")

    for method, path, op in ops:
        url = re.sub(r"\{[^}]+\}", "1", path)
        where = f"{method.upper()} {path}"
        status, _ = call(method, url)
        if op.get("security") and status != 401:
            problems.append(f"{where} answered {status} signed out, not 401")
        elif status >= 500:
            problems.append(f"{where} answered {status} signed out")
        if op.get("x-admin-only"):
            status, _ = call(method, url, member)
            if status != 403:
                problems.append(f"{where} answered {status} to a member, not 403")
        elif method == "get" and op.get("security"):
            status, _ = call(method, url, member)
            if status in (401, 403) or status >= 500:
                problems.append(f"{where} answered {status} to a member")

    for p in problems:
        print(f"::error::{p}")
    print("All guards answered as they should" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
