"""The reference loader: consoles, companies and series from Wikidata,
console photos and maker logos from Wikimedia Commons, and each console's
first Wikipedia paragraph.

One run reads everything first and saves at the end of each stage, so a
failure part-way leaves what was there before. Pictures are only fetched
once; later runs reuse the saved file.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog import end_dates, launch_days
from ..catalog.consoles import CONSOLES
from ..config import settings
from ..db import SessionLocal
from ..models import Company, Console, LoadRun, Picture, Series, utcnow
from ..sources import commons, wikidata, wikipedia
from ..sources import http as net
from ..text import slugify
from ..words import keep

log = logging.getLogger(__name__)

SOURCE = "reference"
PICTURE_DIR = "pictures"
EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
NO_CONTACT = keep(
    "Wikimedia asks for a way to reach whoever runs this copy. Set THEVAULT_CONTACT to an email "
    "address or website, restart The Vault, and try again."
)


def picture_dir(data_dir: Path | None = None) -> Path:
    return (data_dir or settings.data_dir) / PICTURE_DIR


def _unique_slug(db: Session, model, name: str, wikidata_id: str) -> str:
    base = slugify(name)
    taken = db.scalar(select(model).where(model.slug == base))
    if taken is None or taken.wikidata_id == wikidata_id:
        return base
    return f"{base}-{wikidata_id.lower()}"


def _save_companies(db: Session, facts: dict[str, wikidata.CompanyFacts]) -> dict[str, Company]:
    rows = {c.wikidata_id: c for c in db.scalars(select(Company).where(Company.wikidata_id.in_(list(facts))))}
    for cid, f in sorted(facts.items()):
        row = rows.get(cid)
        if row is None:
            row = Company(wikidata_id=cid, slug=_unique_slug(db, Company, f.name, cid), name=f.name)
            db.add(row)
            db.flush()
            rows[cid] = row
        row.name = f.name
        row.country = f.country
        row.founded = f.founded
        row.wikipedia_title = f.wikipedia_title
    return rows


def seed_consoles(db: Session) -> dict[str, Console]:
    """Every catalog console gets a row with its hand-kept facts, and
    consoles dropped from the catalog go (with their games). Facts from
    Wikidata are left as they are, so either loader can run first."""
    rows = {c.slug: c for c in db.scalars(select(Console))}
    for stale in set(rows) - {d.slug for d in CONSOLES}:
        db.delete(rows.pop(stale))
    for d in CONSOLES:
        row = rows.get(d.slug)
        if row is None:
            row = Console(slug=d.slug, maker_name=d.maker)
            db.add(row)
            rows[d.slug] = row
        row.name, row.short_name, row.kind, row.generation = d.name, d.short, d.kind, d.generation
        row.media = d.media
        if row.maker_id is None:
            row.maker_name = d.maker
        row.wikipedia_title = row.wikipedia_title or d.wikipedia
        launch_days.apply(row)
    db.flush()
    return rows


def fix_launch_days(db: Session) -> int:
    """Puts the hand-kept launch days and end dates (catalog/launch_days.py,
    catalog/end_dates.py) on every console now, without waiting for the
    next Wikidata reading. Says how many consoles changed."""
    changed = sum(bool(launch_days.apply(c) | end_dates.apply(c)) for c in db.scalars(select(Console)))
    if changed:
        db.commit()
    return changed


def _save_consoles(
    db: Session,
    ids: dict[str, str | None],
    facts: dict[str, wikidata.ConsoleFacts],
    companies: dict[str, Company],
) -> dict[str, Console]:
    rows = seed_consoles(db)
    for d in CONSOLES:
        row = rows[d.slug]
        row.maker_name = d.maker
        row.wikidata_id = ids.get(d.slug)
        f = facts.get(row.wikidata_id or "") or wikidata.ConsoleFacts()
        row.wikipedia_title = f.wikipedia_title or d.wikipedia
        row.released, row.released_na = f.released, f.released_na
        row.released_eu, row.released_jp = f.released_eu, f.released_jp
        launch_days.apply(row)
        # An end date Wikidata no longer gives stays: it was known once, and an
        # end date doesn't stop being true. The hand-kept table fills the rest.
        row.discontinued = f.discontinued or row.discontinued
        end_dates.apply(row)
        row.units_sold = f.units_sold
        row.follows_qid, row.followed_by_qid = f.follows, f.followed_by
        maker = next((companies[m] for m in f.makers if m in companies), None)
        row.maker_id = maker.id if maker else None
        if maker:
            row.maker_name = maker.name
    db.flush()
    return rows


def _save_series(db: Session, facts: dict[str, wikidata.SeriesFacts], companies: dict[str, Company]) -> int:
    rows = {s.wikidata_id: s for s in db.scalars(select(Series))}
    for sid, f in sorted(facts.items()):
        row = rows.get(sid)
        if row is None:
            row = Series(wikidata_id=sid, slug=_unique_slug(db, Series, f.name, sid), name=f.name)
            db.add(row)
            db.flush()
            rows[sid] = row
        row.name, row.started, row.wikipedia_title = f.name, f.started, f.wikipedia_title
        dev = next((companies[c] for c in f.developers if c in companies), None)
        pub = next((companies[c] for c in f.publishers if c in companies), None)
        row.developer_id = dev.id if dev else None
        row.publisher_id = pub.id if pub else None
    return len(facts)


def _picture(db: Session, http, info: commons.FileInfo, folder: Path, problems: list[str]) -> Picture:
    row = db.scalar(select(Picture).where(Picture.commons_file == info.file))
    if row is None:
        row = Picture(commons_file=info.file)
        db.add(row)
        db.flush()
    row.page_url, row.artist = info.page_url, info.artist
    row.license, row.license_url = info.license, info.license_url
    if row.path and (folder / row.path).is_file():
        return row
    try:
        if not info.thumb_url.startswith(commons.PICTURE_HOST):
            raise net.SourceError("not on upload.wikimedia.org")
        r = net.get(http, info.thumb_url, max_bytes=commons.MAX_BYTES)
        kind = r.headers.get("Content-Type", "").split(";")[0].strip()
        ext = EXTENSIONS.get(kind)
        if ext is None or len(r.content) > commons.MAX_BYTES:
            raise net.SourceError(f"not a usable picture ({kind or 'unknown type'})")
        # Reviewed: a short file name, not security. Changing the hash would
        # rename every saved picture.
        # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        digest = hashlib.sha1(info.file.encode(), usedforsecurity=False)
        name = digest.hexdigest()[:16] + ext
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(r.content)
        row.path, row.fetched_at = name, utcnow()
        net.sleep(0.3)  # one at a time, gently
    except net.SourceError as e:
        problems.append(f"Picture {info.file}: {e}")
    return row


class Run:
    """Keeps the LoadRun row up to date so the Settings page can show it."""

    def __init__(self, db: Session, run: LoadRun) -> None:
        self.db, self.row = db, run
        self.problems: list[str] = []

    def stage(self, text: str) -> None:
        log.info("Reference data: %s", text)
        self.row.stage = text
        self.db.commit()


def run(
    run_id: int | None = None,
    *,
    session_factory: Callable[[], Session] = SessionLocal,
    data_dir: Path | None = None,
) -> int:
    """Load everything. Returns the LoadRun id; its ``ok`` says how it went."""
    folder = picture_dir(data_dir)
    with session_factory() as db, net.client() as http:
        row = db.get(LoadRun, run_id) if run_id else None
        if row is None:
            row = LoadRun(source=SOURCE)
            db.add(row)
            db.commit()
        job = Run(db, row)
        try:
            if not net.contact():
                raise net.SourceError(NO_CONTACT)
            job.stage("Finding the consoles on Wikidata")
            found = wikidata.find_by_wikipedia(http, [d.wikipedia for d in CONSOLES if not d.qid])
            ids = {d.slug: d.qid or found.get(d.wikipedia) for d in CONSOLES}
            missing = [d.name for d in CONSOLES if not ids[d.slug]]
            if missing:
                job.problems.append("Not found on Wikidata: " + ", ".join(missing))

            job.stage("Reading console facts")
            facts = wikidata.console_facts(http, sorted({i for i in ids.values() if i}))

            job.stage("Reading game series")
            series = wikidata.game_series(http)

            job.stage("Reading companies")
            makers = {m for f in facts.values() for m in f.makers}
            wanted = makers | {c for s in series.values() for c in s.developers + s.publishers}
            company_facts = wikidata.company_facts(http, sorted(wanted))

            job.stage("Saving consoles, companies and series")
            companies = _save_companies(db, company_facts)
            consoles = _save_consoles(db, ids, facts, companies)
            series_count = _save_series(db, series, companies)
            db.commit()

            job.stage("Fetching console photos and maker logos")
            files = {
                c.slug: f.image
                for c in consoles.values()
                if (f := facts.get(c.wikidata_id or "")) and f.image
            }
            logos = {
                cid: company_facts[cid].logo
                for cid in makers
                if cid in company_facts and company_facts[cid].logo
            }
            infos = commons.file_info(http, list(files.values()) + list(logos.values()))
            for n, (slug, file) in enumerate(sorted(files.items()), 1):
                job.stage(f"Fetching console photos, {n} of {len(files)}")
                info = infos.get(file)
                if info is None:
                    job.problems.append(f"Photo for {consoles[slug].name} isn't on Commons: {file}")
                    continue
                consoles[slug].picture_id = _picture(db, http, info, folder, job.problems).id
                db.commit()
            for cid, file in sorted(logos.items()):
                info = infos.get(file)
                if info is not None and cid in companies:
                    companies[cid].logo_id = _picture(db, http, info, folder, job.problems).id
                    db.commit()

            job.stage("Reading console histories from Wikipedia")
            texts = wikipedia.intros(
                http, [c.wikipedia_title for c in consoles.values() if c.wikipedia_title]
            )
            # Wikipedia answered for every title (a failed request stops the whole
            # load), so a title without text has none now, say an article folded
            # into another one: drop the old text rather than keep a wrong one.
            for c in consoles.values():
                c.intro = texts.get(c.wikipedia_title or "")

            row.counts = json.dumps(
                {
                    "consoles": len(consoles),
                    "found_on_wikidata": len(CONSOLES) - len(missing),
                    "with_photo": sum(1 for c in consoles.values() if c.picture_id),
                    "with_history": sum(1 for c in consoles.values() if c.intro),
                    "companies": len(companies),
                    "series": series_count,
                }
            )
            row.ok = True
            row.stage = "Done"
        except net.SourceError as e:
            db.rollback()
            row = db.get(LoadRun, job.row.id)
            row.ok = False
            row.error = str(e)[:1000]
            row.stage = "Stopped"
            log.warning("Reference data stopped: %s", e)
        except Exception as e:  # keep the run row honest, then let the log show the details
            db.rollback()
            row = db.get(LoadRun, job.row.id)
            row.ok = False
            row.error = f"Unexpected error: {type(e).__name__}"
            row.stage = "Stopped"
            log.exception("Reference data failed")
        finally:
            row.problems = "\n".join(job.problems)[:20_000] or None
            row.finished_at = utcnow()
            db.commit()
            if row.ok:
                log.info("Reference data loaded: %s", row.counts)
        return row.id
