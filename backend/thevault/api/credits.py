"""The Sources and credits page: how much this server holds from each
source, and the credit for every photo and logo it shows."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_session
from ..models import Company, Console, Game, IgdbMatch, Picture, User

router = APIRouter(tags=["credits"])


def _credit(p: Picture) -> dict:
    return {
        "artist": p.artist,
        "license": p.license,
        "license_url": p.license_url,
        "page_url": p.page_url,
    }


@router.get("/credits")
def credits(_: User = Depends(current_user), db: Session = Depends(get_session)) -> dict:
    photos = []
    pictures: set[int] = set()  # one picture can be used twice (two consoles, two companies)
    shown = select(Console, Picture).join(Picture, Console.picture_id == Picture.id)
    for c, p in db.execute(shown.where(Picture.path.is_not(None)).order_by(Console.name)):
        pictures.add(p.id)
        photos.append({"name": c.name, "what": "Photo", "link": f"/consoles/{c.slug}", **_credit(p)})
    logos = select(Company, Picture).join(Picture, Company.logo_id == Picture.id)
    for co, p in db.execute(logos.where(Picture.path.is_not(None)).order_by(Company.name)):
        pictures.add(p.id)
        photos.append({"name": co.name, "what": "Logo", "link": f"/companies/{co.slug}", **_credit(p)})

    count = lambda q: db.scalar(q) or 0  # noqa: E731
    return {
        "counts": {
            "games": count(select(func.count(Game.id)).where(Game.listed.is_(True))),
            "igdb_games": count(select(func.count(IgdbMatch.game_id))),
            "wikidata_consoles": count(
                select(func.count(Console.id)).where(Console.wikidata_id.is_not(None))
            ),
            "wikipedia_intros": count(select(func.count(Console.id)).where(Console.intro.is_not(None))),
            "photos": len(pictures),
        },
        "photos": photos,
    }
