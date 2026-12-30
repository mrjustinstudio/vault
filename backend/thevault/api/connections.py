"""Settings > Connections: admins paste Arcadarr's and Requestarr's address
and key, the Twitch app IGDB needs, and the contact Wikimedia asks for.

A key is tried before it's kept, and never sent back: pages only learn
whether one is saved and where it came from (this page or the server's
environment settings).
"""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import connections
from ..auth import require_admin, require_signed_in_admin
from ..db import get_session
from ..models import User
from ..services import events, igdb, library, requesting, runner
from ..sources import http as net
from ..sources import igdb as igdb_source
from ..words import tr

log = logging.getLogger(__name__)
router = APIRouter(prefix="/connections", tags=["connections"])

Service = Literal["arcadarr", "requestarr"]
NAMES = {"arcadarr": "Arcadarr", "requestarr": "Requestarr"}


class ServiceIn(BaseModel):
    # Leave either out (or empty) to keep the one already in use. The key can
    # be left out only when the address stays the same.
    url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=300)


class TwitchIn(BaseModel):
    # Leave either out (or empty) to keep the one already in use.
    client_id: str | None = Field(default=None, max_length=100)
    client_secret: str | None = Field(default=None, max_length=100)


class ContactIn(BaseModel):
    contact: str | None = Field(default=None, max_length=200)


def _all() -> dict:
    value, source = connections.contact()
    return {
        **{s: connections.describe(s) for s in connections.SERVICES},
        "igdb": connections.describe_igdb(),
        "contact": {"value": value or None, "from": source},
    }


def _sentence(e: Exception) -> str:
    """The check's message as a sentence, so "Nothing was saved." reads after it."""
    text = tr(str(e).strip())
    return text if text.endswith((".", "!", "?")) else f"{text}."


@router.get("")
def read(_: User = Depends(require_admin)) -> dict:
    return _all()


@router.put("/contact")
def set_contact(
    body: ContactIn, admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)
) -> dict:
    value = " ".join((body.contact or "").split())
    # Reviewed: admins only, and ContactIn caps the value at 200 characters.
    # codeql[py/polynomial-redos]
    if value and not connections.CONTACT_RE.match(value):
        raise HTTPException(
            status_code=422, detail=tr("Give an email address, or a web address starting with https://.")
        )
    connections.save_contact(db, value or None)
    events.record(db, "connection.contact", by=admin)
    db.commit()
    log.info("Wikimedia contact %s by profile %s", "saved" if value else "cleared", admin.id)
    return _all()


@router.put("/igdb")
def save_igdb(
    body: TwitchIn, admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)
) -> dict:
    """Check a Twitch app's Client ID and secret with Twitch and IGDB, keep
    them, and start reading game details."""
    now = connections.igdb()
    client_id = (body.client_id or "").strip() or now.client_id
    secret = (body.client_secret or "").strip() or now.secret
    if not client_id or not secret:
        raise HTTPException(status_code=422, detail=tr("Give the Twitch app's Client ID and its secret."))
    if not connections.TWITCH_RE.match(client_id) or not connections.TWITCH_RE.match(secret):
        raise HTTPException(
            status_code=422,
            detail=tr("Those don't look like a Client ID and secret. Paste them again, without spaces."),
        )
    try:
        said = igdb_source.check(client_id, secret)
    except (igdb_source.Refused, igdb_source.BadQuery, net.SourceError) as e:
        log.info("IGDB connection not saved: the check failed")
        raise HTTPException(
            status_code=400, detail=tr("{problem} Nothing was saved.", problem=_sentence(e))
        ) from e
    connections.save_igdb(db, client_id, secret)
    events.record(db, "connection.save", by=admin, target="IGDB")
    db.commit()
    log.info("IGDB connection saved by profile %s", admin.id)
    started = runner.start(igdb.SOURCE) is not None
    then = tr("Game details are loading now; Settings > Game data shows how far along.") if started else ""
    return {**_all(), "detail": " ".join(x for x in (said, tr("Saved."), then) if x)}


@router.delete("/igdb")
def forget_igdb(admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)) -> dict:
    connections.forget(db, connections.IGDB)
    igdb_source.forget_signins()
    events.record(db, "connection.remove", by=admin, target="IGDB")
    db.commit()
    log.info("IGDB connection removed from the page by profile %s", admin.id)
    return _all()


@router.put("/{service}")
def check_and_save(
    service: Service,
    body: ServiceIn,
    admin: User = Depends(require_signed_in_admin),
    db: Session = Depends(get_session),
) -> dict:
    name = NAMES[service]
    now = connections.get(service)
    url = (body.url or "").strip().rstrip("/") or now.url
    key = (body.api_key or "").strip()
    if not key and now.key:
        # The saved key goes only to the address it was saved with: one typed
        # for a new address could belong to anyone (security-and-quality-pass).
        if not connections.same_address(url, now.url):
            raise HTTPException(
                status_code=422,
                detail=tr(
                    "The address changed, so paste {name}'s key again. A saved key is only sent to "
                    "the address it was saved with. Nothing was saved.",
                    name=name,
                ),
            )
        key = now.key
    if not url or not key:
        raise HTTPException(status_code=422, detail=tr("Give {name}'s address and its key.", name=name))
    if not connections.URL_RE.match(url):
        raise HTTPException(
            status_code=422, detail=tr("The address should look like http://192.168.1.10:6502.")
        )
    if connections.metadata_address(url):
        raise HTTPException(status_code=422, detail=tr(connections.METADATA_ADDRESS))
    if not connections.KEY_RE.match(key):
        raise HTTPException(
            status_code=422, detail=tr("That doesn't look like a key. Paste it again, without spaces.")
        )
    try:
        if service == "arcadarr":
            said = library.check(url, key)
        else:
            said = requesting.check(url, key, admin)
    except (library.Refused, requesting.Problem, net.SourceError) as e:
        log.info("%s connection not saved: the check failed", name)
        raise HTTPException(
            status_code=400, detail=tr("{problem} Nothing was saved.", problem=_sentence(e))
        ) from e
    connections.save(db, service, url, key)
    events.record(db, "connection.save", by=admin, target=name)
    db.commit()
    log.info("%s connection saved by profile %s", name, admin.id)
    return {**_all(), "detail": f"{said} {tr('Saved.')}"}


@router.delete("/{service}")
def forget(
    service: Service, admin: User = Depends(require_signed_in_admin), db: Session = Depends(get_session)
) -> dict:
    connections.forget(db, service)
    events.record(db, "connection.remove", by=admin, target=NAMES[service])
    db.commit()
    log.info("%s connection removed from the page by profile %s", NAMES[service], admin.id)
    return _all()
