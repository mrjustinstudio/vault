"""English Wikipedia: the first paragraph of an article (CC BY-SA 4.0,
shown with a link back)."""

from __future__ import annotations

import httpx

from . import http as net

API = "https://en.wikipedia.org/w/api.php"
BATCH = 20  # the API's limit for intro extracts per request
MAX_CHARS = 1500


def first_paragraph(text: str | None) -> str | None:
    for part in (text or "").split("\n"):
        part = part.strip()
        if part:
            return part[:MAX_CHARS]
    return None


def intros(http: httpx.Client, titles: list[str]) -> dict[str, str]:
    """Article title -> its first paragraph, for the articles found. Titles
    that redirect are reported under the title asked for, and when several
    asked titles land on one article, each gets it. A redirect into a section
    of another article is skipped: that article's first paragraph is about
    something else."""
    out: dict[str, str] = {}
    names = sorted({t for t in titles if t})
    for i in range(0, len(names), BATCH):
        batch = names[i : i + BATCH]
        asked = set(batch)
        data = net.get_json(
            http,
            API,
            params={
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "prop": "extracts",
                "exintro": "1",
                "explaintext": "1",
                "exlimit": str(BATCH),
                "redirects": "1",
                "titles": "|".join(batch),
            },
        )
        query = data.get("query") or {}
        asked_as: dict[str, set[str]] = {}
        for step in (query.get("normalized") or []) + (query.get("redirects") or []):
            source, target = step.get("from"), step.get("to")
            if not source or not target:
                continue
            names_for = asked_as.pop(source, None) or ({source} & asked)
            if not step.get("tofragment"):
                asked_as.setdefault(target, set()).update(names_for)
        for page in query.get("pages") or []:
            text = first_paragraph(page.get("extract"))
            title = page.get("title")
            if text and title:
                for name in asked_as.get(title, set()) | ({title} & asked):
                    out[name] = text
    return out
