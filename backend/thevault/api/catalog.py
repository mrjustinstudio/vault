"""The reference pages: every console for the timeline, one console, one
year and one company. Anyone signed in can read them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Path as PathParam
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import server_settings
from ..auth import current_user
from ..catalog import end_dates, launch_days
from ..db import get_session
from ..models import Company, Console, Picture, Series, User
from ..words import tr
from .games import counts_by_console, game_counts
from .pictures import picture_out

router = APIRouter(tags=["catalog"])

REGION_NAMES = {"na": "North America", "eu": "Europe", "jp": "Japan"}
# Consoles of the newest generation are still on sale unless an end date says
# otherwise, and so are older ones the end-date table marks ON_SALE.
NEWEST_GENERATION = 9
# How long a bar runs when the end isn't known and no successor shows it.
GUESS_YEARS = 6
EARLIEST_YEAR = 1950


def this_year() -> int:
    return date.today().year


def year_of(day: str | None) -> int | None:
    return int(day[:4]) if day and day[:4].isdigit() else None


def wikipedia_url(title: str | None) -> str | None:
    if not title:
        return None
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="()_,'!-.")


@dataclass
class Span:
    """Where a console's bar runs on the timeline."""

    start: int
    end: int
    # "ended" (the end date is known), "on_sale" or "unknown" (a guess).
    end_status: str


def spans(consoles: list[Console]) -> dict[str, Span]:
    by_qid = {c.wikidata_id: c for c in consoles if c.wikidata_id}
    now = this_year()
    out: dict[str, Span] = {}
    for c in consoles:
        start = year_of(c.released)
        if start is None:
            continue
        end = year_of(c.discontinued)
        if end is not None:
            out[c.slug] = Span(start, max(start, end), "ended")
        elif c.generation >= NEWEST_GENERATION or end_dates.still_on_sale(c.slug):
            out[c.slug] = Span(start, max(start, now), "on_sale")
        else:
            after = by_qid.get(c.followed_by_qid or "")
            after_start = year_of(after.released) if after else None
            guess = after_start if after_start and after_start > start else start + GUESS_YEARS
            out[c.slug] = Span(start, max(start, min(guess, now)), "unknown")
    return out


def _all_consoles(db: Session) -> list[Console]:
    return list(db.scalars(select(Console)))


def _pictures(db: Session, ids) -> dict[int, Picture]:
    wanted = [i for i in ids if i]
    if not wanted:
        return {}
    return {p.id: p for p in db.scalars(select(Picture).where(Picture.id.in_(wanted)))}


def _sort_key(c: Console, span: Span | None):
    return (c.generation, span.start if span else 9999, c.name)


def link(c: Console | None) -> dict | None:
    return {"slug": c.slug, "name": c.name, "short_name": c.short_name} if c else None


def card(c: Console, span: Span | None, pictures: dict[int, Picture]) -> dict:
    picture = picture_out(pictures.get(c.picture_id)) if c.picture_id else None
    return {
        "slug": c.slug,
        "name": c.name,
        "short_name": c.short_name,
        "kind": c.kind,
        "generation": c.generation,
        "maker": c.maker_name,
        "released": c.released,
        "start": span.start if span else None,
        "end": span.end if span else None,
        "end_status": span.end_status if span else None,
        "picture": picture["url"] if picture else None,
    }


def _regions(first_region: str) -> list[str]:
    return [first_region] + [r for r in server_settings.REGIONS if r != first_region]


def releases(c: Console, first_region: str) -> list[dict]:
    out = []
    for region in _regions(first_region):
        day = getattr(c, f"released_{region}")
        if day:
            out.append({"region": region, "name": REGION_NAMES[region], "date": day})
    return out


def not_sold(c: Console, first_region: str) -> list[dict]:
    """The regions this console never went on sale in, as far as the
    built-in launch-day table knows."""
    gone = set(launch_days.never_sold(c.slug))
    return [
        {"region": r, "name": REGION_NAMES[r]}
        for r in _regions(first_region)
        if r in gone and not getattr(c, f"released_{r}")
    ]


@router.get("/consoles")
def list_consoles(_: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    consoles = _all_consoles(db)
    by_slug = spans(consoles)
    pictures = _pictures(db, {c.picture_id for c in consoles})
    rows = sorted(consoles, key=lambda c: _sort_key(c, by_slug.get(c.slug)))
    starts = [s.start for s in by_slug.values()]
    games = counts_by_console(db)
    return {
        "consoles": [{**card(c, by_slug.get(c.slug), pictures), "games": games.get(c.id, 0)} for c in rows],
        "first_year": min(starts) if starts else None,
        "last_year": this_year(),
    }


@router.get("/consoles/{slug}")
def get_console(slug: str, _: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    consoles = _all_consoles(db)
    c = next((x for x in consoles if x.slug == slug), None)
    if c is None:
        raise HTTPException(status_code=404, detail=tr("No such console."))
    by_slug = spans(consoles)
    by_qid = {x.wikidata_id: x for x in consoles if x.wikidata_id}
    maker = db.get(Company, c.maker_id) if c.maker_id else None
    span = by_slug.get(c.slug)
    family = sorted(
        (x for x in consoles if x.maker_name == c.maker_name and x.slug != c.slug),
        key=lambda x: (by_slug[x.slug].start if x.slug in by_slug else 9999, x.name),
    )
    first_region = server_settings.read_all(db)["first_region"]
    return {
        "slug": c.slug,
        "name": c.name,
        "short_name": c.short_name,
        "kind": c.kind,
        "generation": c.generation,
        "media": c.media,
        "maker": {"name": c.maker_name, "slug": maker.slug if maker else None},
        "released": c.released,
        "releases": releases(c, first_region),
        "not_sold": not_sold(c, first_region),
        # The Launch games list needs a first day known to the day somewhere.
        "launch_day": any(len(getattr(c, f"released_{r}") or "") == 10 for r in server_settings.REGIONS),
        "discontinued": c.discontinued,
        "end_status": span.end_status if span else None,
        "units_sold": c.units_sold,
        "intro": c.intro,
        "wikipedia_url": wikipedia_url(c.wikipedia_title),
        "picture": picture_out(db.get(Picture, c.picture_id)) if c.picture_id else None,
        "before": link(by_qid.get(c.follows_qid or "")),
        "after": link(by_qid.get(c.followed_by_qid or "")),
        "same_maker": [link(x) for x in family],
        "games": game_counts(db, c.id),
    }


@router.get("/years/{year}")
def get_year(
    year: Annotated[int, PathParam(ge=1, le=9999)],
    _: User = Depends(current_user),
    db: Session = Depends(get_session),
) -> dict:
    if not EARLIEST_YEAR <= year <= this_year() + 1:
        raise HTTPException(status_code=404, detail=tr("No such year."))
    consoles = _all_consoles(db)
    by_slug = spans(consoles)
    pictures = _pictures(db, {c.picture_id for c in consoles})
    first_region = server_settings.read_all(db)["first_region"]
    ordered = sorted(consoles, key=lambda c: (c.released or "9999", c.name))

    launched = [c for c in ordered if year_of(c.released) == year]
    arrived = []
    for c in ordered:
        if c in launched:
            continue
        for r in releases(c, first_region):
            if year_of(r["date"]) == year:
                arrived.append(
                    {"console": link(c), "region": r["region"], "name": r["name"], "date": r["date"]}
                )
    ended = [c for c in ordered if by_slug.get(c.slug) and by_slug[c.slug].end_status == "ended"]
    ended = [c for c in ended if by_slug[c.slug].end == year]
    on_sale = [
        c
        for c in ordered
        if (s := by_slug.get(c.slug))
        and s.start < year <= s.end
        and c not in ended
        and s.end_status != "unknown"
    ]
    starts = [s.start for s in by_slug.values()]
    return {
        "year": year,
        "first_year": min(starts) if starts else None,
        "last_year": this_year(),
        "launched": [card(c, by_slug.get(c.slug), pictures) for c in launched],
        "arrived": arrived,
        "ended": [link(c) for c in ended],
        "on_sale": [link(c) for c in on_sale],
    }


@router.get("/companies/{slug}")
def get_company(slug: str, _: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    company = db.scalar(select(Company).where(Company.slug == slug))
    if company is None:
        raise HTTPException(status_code=404, detail=tr("No such company."))
    consoles = _all_consoles(db)
    by_slug = spans(consoles)
    made = sorted(
        (c for c in consoles if c.maker_id == company.id),
        key=lambda c: (by_slug[c.slug].start if c.slug in by_slug else 9999, c.name),
    )
    pictures = _pictures(db, {c.picture_id for c in made})
    series = db.scalars(
        select(Series).where(or_(Series.developer_id == company.id, Series.publisher_id == company.id))
    ).all()

    def role(s: Series) -> str:
        if s.developer_id == company.id and s.publisher_id == company.id:
            return "Made and published"
        return "Made" if s.developer_id == company.id else "Published"

    return {
        "slug": company.slug,
        "name": company.name,
        "country": company.country,
        "founded": company.founded,
        "wikipedia_url": wikipedia_url(company.wikipedia_title),
        "logo": picture_out(db.get(Picture, company.logo_id)) if company.logo_id else None,
        "consoles": [card(c, by_slug.get(c.slug), pictures) for c in made],
        "series": [
            {
                "slug": s.slug,
                "name": s.name,
                "started": s.started,
                "role": role(s),
                "wikipedia_url": wikipedia_url(s.wikipedia_title),
            }
            for s in sorted(series, key=lambda s: (s.started or "9999", s.name))
        ],
    }
