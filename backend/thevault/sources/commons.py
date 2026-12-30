"""Wikimedia Commons: a file's 800 px copy and the credit and license from
its file page. Each file carries its own license; the site shows them."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

import httpx

from . import http as net

API = "https://commons.wikimedia.org/w/api.php"
WIDTH = 800
BATCH = 50  # the API's limit on titles per request
MAX_BYTES = 8_000_000
# Where Wikimedia keeps its pictures: the only place one is fetched from.
PICTURE_HOST = "https://upload.wikimedia.org/"

_TAG = re.compile(r"<[^>]+>")


@dataclass
class FileInfo:
    file: str
    thumb_url: str
    page_url: str | None
    artist: str | None
    license: str | None
    license_url: str | None


def plain(text: str | None, limit: int = 500) -> str | None:
    """Commons credit fields are HTML; keep the words."""
    if not text:
        return None
    words = " ".join(html.unescape(_TAG.sub(" ", text)).split())
    return words[:limit] or None


def _meta(meta: dict, key: str) -> str | None:
    value = (meta.get(key) or {}).get("value")
    return value if isinstance(value, str) else None


def web_url(value: str | None) -> str | None:
    """A link pages may show: http(s) only (a protocol-relative one gets https)."""
    value = (value or "").strip()
    if value.startswith("//"):
        value = "https:" + value
    return value if value.lower().startswith(("https://", "http://")) else None


def file_info(http: httpx.Client, files: list[str]) -> dict[str, FileInfo]:
    """File name (no "File:") -> its 800 px address and credit. Missing
    files are left out."""
    out: dict[str, FileInfo] = {}
    names = sorted({f for f in files if f})
    for i in range(0, len(names), BATCH):
        batch = names[i : i + BATCH]
        data = net.get_json(
            http,
            API,
            params={
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata",
                "iiurlwidth": str(WIDTH),
                "titles": "|".join(f"File:{n}" for n in batch),
            },
        )
        for page in (data.get("query") or {}).get("pages") or []:
            title = page.get("title") or ""
            infos = page.get("imageinfo") or []
            if not title.startswith("File:") or not infos:
                continue
            info = infos[0]
            meta = info.get("extmetadata") or {}
            url = info.get("thumburl") or info.get("url")
            if not url:
                continue
            name = title[len("File:") :]
            out[name] = FileInfo(
                file=name,
                thumb_url=url,
                page_url=web_url(info.get("descriptionurl")),
                artist=plain(_meta(meta, "Artist")) or plain(_meta(meta, "Credit")),
                license=plain(_meta(meta, "LicenseShortName"), 128),
                license_url=web_url(_meta(meta, "LicenseUrl")),
            )
    return out
