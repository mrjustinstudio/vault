"""Addresses and keys for Arcadarr and Requestarr, the Twitch app IGDB
needs, and the contact Wikimedia asks for.

An admin pastes them on Settings > Connections. They're kept in the
settings table on this server; keys are never sent back to a browser.
The THEVAULT_* environment settings still work and are used for anything
not saved on the page.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .models import Setting
from .words import keep

log = logging.getLogger(__name__)

SERVICES = ("arcadarr", "requestarr")
PREFIX = "conn."
CONTACT = PREFIX + "contact"
URL_RE = re.compile(r"^https?://[A-Za-z0-9.\-\[\]:]+(?::\d{1,5})?(?:/[^\s?#]*)?$")
KEY_RE = re.compile(r"^[!-~]{8,300}$")  # printable, no spaces
# An email address, or a web address.
CONTACT_RE = re.compile(r"^(?:[^\s@]+@[^\s@]+\.[^\s@]+|https?://\S+)$")
# A Twitch app's Client ID and secret: letters and digits (30 of them today).
TWITCH_RE = re.compile(r"^[A-Za-z0-9]{10,100}$")
IGDB = "igdb"


@dataclass(frozen=True)
class Conn:
    url: str
    key: str
    url_from: str | None  # "page", "env" or None
    key_from: str | None

    @property
    def ready(self) -> bool:
        return bool(self.url and self.key)


def _saved() -> dict[str, str]:
    try:
        with SessionLocal() as db:
            rows = db.execute(select(Setting.key, Setting.value).where(Setting.key.startswith(PREFIX)))
            return {k: v for k, v in rows if v}
    except OperationalError:  # before the tables exist
        return {}


def _pick(saved: dict[str, str], name: str, env: str | None) -> tuple[str, str | None]:
    if saved.get(name):
        return saved[name].strip(), "page"
    env = (env or "").strip()
    return (env, "env") if env else ("", None)


def get(service: str) -> Conn:
    saved = _saved()
    url, url_from = _pick(saved, f"{PREFIX}{service}.url", getattr(settings, f"{service}_url"))
    key, key_from = _pick(saved, f"{PREFIX}{service}.api_key", getattr(settings, f"{service}_api_key"))
    return Conn(url.rstrip("/"), key, url_from, key_from)


def _address(url: str) -> tuple:
    """What makes two addresses the same server: scheme, login name, host,
    port (the scheme's own when none is given) and path."""
    try:
        u = urlsplit(url.strip())
        port = u.port or {"http": 80, "https": 443}.get(u.scheme.lower())
    except ValueError:
        return ("?", url)
    return (u.scheme.lower(), u.username, (u.hostname or "").lower(), port, u.path.rstrip("/"))


# Where a cloud server answers questions about itself (its keys among
# them): never an address for Arcadarr, Requestarr or RomM.
_METADATA_NAMES = frozenset({"metadata", "metadata.google.internal", "metadata.goog"})
_METADATA_IPS = frozenset(
    ipaddress.ip_address(a) for a in ("100.100.100.200", "fd00:ec2::254", "fd00:ec2::23")
)
METADATA_ADDRESS = keep(
    "The Vault doesn't contact that address: it's where a cloud server keeps its own settings."
)


def _host_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """The address a host part names, written any way a computer would read
    it (169.254.169.254, 2852039166, 0xa9fea9fe, [::ffff:169.254.169.254])."""
    host = host.strip("[]")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        try:
            ip = ipaddress.ip_address(socket.inet_aton(host))
        except (OSError, ValueError):
            return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def metadata_address(url: str) -> bool:
    """Whether ``url`` points at a cloud server's settings address
    (169.254.0.0/16 and the like), however it is written."""
    try:
        host = (urlsplit(url).hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    if host in _METADATA_NAMES:
        return True
    ip = _host_ip(host)
    return ip is not None and (ip.is_link_local or ip in _METADATA_IPS)


def same_address(a: str, b: str) -> bool:
    """Whether a saved key may be sent to address a: only when it is the
    address the key was saved with (b). A key never follows a new address."""
    return bool(a and b) and _address(a) == _address(b)


def describe(service: str) -> dict:
    """What a Settings page may see: the address, never the key."""
    c = get(service)
    return {
        "url": c.url or None,
        "url_from": c.url_from,
        "key_set": bool(c.key),
        "key_from": c.key_from,
        "ready": c.ready,
    }


@dataclass(frozen=True)
class TwitchApp:
    """The Twitch app IGDB signs in with. The Client ID isn't secret (it goes
    with every request); the secret never leaves this server."""

    client_id: str
    secret: str
    id_from: str | None  # "page", "env" or None
    secret_from: str | None

    @property
    def ready(self) -> bool:
        return bool(self.client_id and self.secret)


def igdb() -> TwitchApp:
    saved = _saved()
    cid, cid_from = _pick(saved, f"{PREFIX}{IGDB}.client_id", settings.igdb_client_id)
    secret, secret_from = _pick(saved, f"{PREFIX}{IGDB}.client_secret", settings.igdb_client_secret)
    return TwitchApp(cid, secret, cid_from, secret_from)


def describe_igdb() -> dict:
    """What a Settings page may see: the Client ID, never the secret."""
    t = igdb()
    return {
        "client_id": t.client_id or None,
        "client_id_from": t.id_from,
        "key_set": bool(t.secret),
        "key_from": t.secret_from,
        "ready": t.ready,
    }


def save_igdb(db: Session, client_id: str, secret: str) -> None:
    _write(db, {f"{PREFIX}{IGDB}.client_id": client_id, f"{PREFIX}{IGDB}.client_secret": secret})


def contact() -> tuple[str, str | None]:
    value, source = _pick(_saved(), CONTACT, settings.contact)
    return " ".join(value.split()), source


def _write(db: Session, values: dict[str, str | None]) -> None:
    for name, value in values.items():
        row = db.get(Setting, name)
        if not value:
            if row is not None:
                db.delete(row)
        elif row is None:
            db.add(Setting(key=name, value=value))
        else:
            row.value = value
    db.commit()


def save(db: Session, service: str, url: str, key: str) -> None:
    _write(db, {f"{PREFIX}{service}.url": url.rstrip("/"), f"{PREFIX}{service}.api_key": key})


def forget(db: Session, service: str) -> None:
    db.execute(delete(Setting).where(Setting.key.startswith(f"{PREFIX}{service}.")))
    db.commit()


def save_contact(db: Session, value: str | None) -> None:
    _write(db, {CONTACT: " ".join((value or "").split()) or None})
