"""The "Copy diagnostics" report (STUDIO-GAPS.md, gap 7): no names,
addresses, keys or file paths."""

import logging

from thevault import models
from thevault.config import settings
from thevault.db import SessionLocal
from thevault.services import diagnostics

from .conftest import make_user, sign_in

ARC_KEY = "arcadarr-key-0123456789abcdef"


def test_scrub_takes_out_addresses_paths_and_keys():
    s = diagnostics.scrub
    assert s("Couldn't reach http://192.168.1.20:8989/api?x=1 in time", []) == "Couldn't reach [link] in time"
    assert s("from 10.0.0.7", []) == "from [address]"
    assert s("from fe80::1c2:3ff and 2001:db8:0:0:0:0:2:1", []) == "from [address] and [address]"
    assert s("at 12:34:56 it stopped", []) == "at 12:34:56 it stopped"
    assert s("mail owner@example.org", []) == "mail [email]"
    # A Windows home folder, built from pieces so that text isn't in this file.
    home = "C:" + "\\" + "Users"
    assert s("can't open " + home + r"\Someone\vault\vault.db", []) == "can't open [path]"
    assert s(r"can't open \\nas\share\file", []) == "can't open [path]"
    assert s("bad /volume1/Game Lists/Redump/x.dat here", []) == "bad [path] here"
    assert s("bad " + home + r"\Some One\lists\x.dat here", []) == "bad [path] here"
    assert s("can't open /volume1/docker/vault/data/vault.db now", []) == "can't open [path] now"
    assert s("host nas.local and media.example.com", []) == "host [address] and [address]"
    assert s("file vault.db.bak and a.b.c.d.lan-thing.xyz", []).startswith("file vault.db.bak and ")
    assert s("token=abc123 and Bearer abcdefgh12345678", []) == "token=*** and Bearer ***"
    assert s("got 3f9a8c7d6e5b4a39281706f5e4d3c2b1a0 back", []) == "got [key] back"
    # Known private values go even when they look like plain words.
    assert s("Boss's request failed", ["Boss"]) == "[private]'s request failed"
    assert s("bossy words stay", ["Boss"]) == "bossy words stay"
    assert s("enter this setup code: BN78-7UZV-HWUB now", []) == "enter this setup code: [key] now"
    assert s(None, []) == ""


def test_the_report_leaves_out_what_is_private(app, admin_client, monkeypatch, tmp_path):
    make_user(admin_client, "Gamer Kid", display_name="Kiddo", must_change_password=False)
    monkeypatch.setattr(settings, "contact", "owner@example.invalid")
    monkeypatch.setattr(settings, "arcadarr_url", "http://arcadarr.home.test:9999")
    monkeypatch.setattr(settings, "arcadarr_api_key", ARC_KEY)
    lists = tmp_path / "Game Lists" / "Redump"
    lists.mkdir(parents=True)
    monkeypatch.setattr(settings, "lists_dir", lists)
    with SessionLocal() as db:
        db.add(
            models.LoadRun(
                source="library",
                ok=False,
                finished_at=models.utcnow(),
                error=f"arcadarr.home.test:9999 said no to {ARC_KEY} for Kiddo",
            )
        )
        db.commit()
    logging.getLogger("thevault.test").warning(
        "Gamer Kid couldn't open %s from 192.168.1.50", settings.data_dir / "vault.db"
    )
    logging.getLogger("thevault.test").warning("Skipping %s: unreadable", lists / "Sony - PlayStation.dat")
    # The first-admin setup code, which the log shows on purpose, is a key too.
    logging.getLogger("thevault.setup_code").warning("Enter this setup code: ABCD-EFGH-JKLM")

    r = admin_client.get("/api/system/diagnostics")
    assert r.status_code == 200
    text = r.json()["text"]
    assert text.startswith("The Vault diagnostics, made ")
    assert "Version: " in text and "Counts: 0 consoles, 0 games, 2 users (1 admin)" in text
    assert "Checks:\n  OK: Database:" in text
    assert (
        "Arcadarr's library: set up" in text
        and "stopped: [private] said no to [private] for [private]" in text
    )
    assert "WARNING thevault.test: [private] couldn't open [private] from [address]" in text
    for secret in (
        "Gamer Kid",
        "Kiddo",
        "Boss",
        "owner@example",
        "arcadarr.home",
        ARC_KEY,
        "192.168",
        "ABCD-EFGH-JKLM",
        "Game Lists",
        str(settings.data_dir),
    ):
        assert secret not in text, secret


def test_only_admins_get_the_report(app, admin_client):
    make_user(admin_client, "kid", must_change_password=False)
    kid = sign_in(app, "kid", "first password 1")
    assert kid.get("/api/system/diagnostics").status_code == 403


def test_a_very_long_line_is_cut_before_it_is_scrubbed(monkeypatch):
    import time

    for line in ("a." * 4000, "a." * 15_000, "word " * 10_000, "x" * 30_000):
        started = time.perf_counter()
        out = diagnostics.scrub(line, ["someone"])
        assert time.perf_counter() - started < 0.5, len(line)
        assert len(out) <= diagnostics.LINE_MAX
    # The word the cut goes through is dropped, not left in half.
    monkeypatch.setattr(diagnostics, "LINE_MAX", 10_000)
    words = diagnostics.SCRUB_MAX // 2 - 1
    cut = diagnostics.scrub("a " * words + "abcdefghij" * 10, [])
    assert "abc" not in cut and cut.endswith("a …")
    # A private name of several words is taken out before the cut, so the
    # cut can't leave half of it.
    long_link = "https://example.test/" + "x" * 1975
    out = diagnostics.scrub(f"{long_link} user Jane Doe", ["Jane Doe"])
    assert "Jane" not in out and "Doe" not in out
