"""Saved photos, logos and game pictures, for anyone signed in. Pages never
load pictures from other sites; they come from here."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .. import urlbase
from ..auth import current_user
from ..db import get_session
from ..models import Picture, User
from ..services import igdb
from ..services.reference import picture_dir
from ..sources import http as net
from ..words import tr
from .bounds import IdPath

log = logging.getLogger(__name__)

router = APIRouter(prefix="/pictures", tags=["pictures"])


def picture_out(p: Picture | None) -> dict | None:
    """What a page needs to show a picture and its credit."""
    if p is None or not p.path:
        return None
    return {
        "url": urlbase.link(f"/api/pictures/{p.id}"),
        "artist": p.artist,
        "license": p.license,
        "license_url": p.license_url,
        "page_url": p.page_url,
    }


@router.get("/igdb/{size}/{image_id}.jpg")
def get_igdb_picture(
    size: str, image_id: str, _: User = Depends(current_user), db: Session = Depends(get_session)
):
    """A game's cover or screenshot, saved here the first time it's asked for.
    Only images of matched games, at the sizes pages use, while pictures are on."""
    try:
        path = igdb.cached_picture(db, size, image_id)
    except net.SourceError as e:
        log.info("IGDB picture not fetched: %s", e)
        path = None
    if path is None:
        raise HTTPException(status_code=404, detail=tr("No such picture."))
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=2592000"})


@router.get("/{picture_id}")
def get_picture(picture_id: IdPath, _: User = Depends(current_user), db: Session = Depends(get_session)):
    p = db.get(Picture, picture_id)
    folder = picture_dir().resolve()
    path = (folder / p.path).resolve() if p is not None and p.path else None
    if path is None or folder not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail=tr("No such picture."))
    return FileResponse(path, headers={"Cache-Control": "private, max-age=604800"})
