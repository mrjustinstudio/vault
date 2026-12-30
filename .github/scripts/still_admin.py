"""After a scan (quality.yml): is the copy still up, and still signed in as
the admin the scan used?

A scan that stopped the copy (Restart, which the copy's restart policy
brings back) or ended the admin's sign-in would otherwise pass while every
later answer was an error or a 401, so little was really scanned.

    python3 still_admin.py <scan's name> [--warn]

Waits up to 90 seconds for the copy to answer. Down: always a failure.
Signed out or no longer an admin: a failure, or with --warn a warning in
the log and the job's summary (ZAP's crawler clicks Sign out, and its
packaged scan has no way to keep it off one button yet; see quality.yml).
Needs VAULT_URL and VAULT_ADMIN_COOKIE. Standard library only. Copied from
Requestarr.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ["VAULT_URL"].rstrip("/")


def ask(path: str, cookie: str | None = None):
    req = urllib.request.Request(BASE + path)
    if cookie:
        req.add_header("Cookie", f"vault_session={cookie}")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def main() -> int:
    scan = sys.argv[1]
    warn = "--warn" in sys.argv[2:]
    for _ in range(90):
        try:
            ask("/api/system/health")
            break
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(1)
    else:
        print(f"::error::After {scan}, the copy no longer answers")
        return 1

    user = ask("/api/auth/status", os.environ["VAULT_ADMIN_COOKIE"]).get("user")
    if user and user.get("is_admin"):
        print(f"After {scan}: the copy is up and still signed in as the admin")
        return 0
    what = "signed out" if not user else f"no longer an admin ({user.get('role')})"
    note = f"{scan} ended {what} partway, so what came after was scanned without the admin's pages"
    if not warn:
        print(f"::error::{note}")
        return 1
    print(f"::warning::{note}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"**Note:** {note}.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
