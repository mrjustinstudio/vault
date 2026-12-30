"""A person's own data (STUDIO-GAPS.md, gap 8): "Export my data" gives a file
with this profile's data only, and "Delete my profile" removes it after the
password is typed again. The last admin can't delete themself."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import __version__, languages
from ..auth import clear_session_cookie, client_ip, current_user, session_user
from ..db import get_session
from ..models import CONTROLLER_STYLES, ROLE_ADMIN, ApiKey, Console, Game, GameHide, Mark, Play, User
from ..passwords import verify_password
from ..services import events
from ..words import tr
from .auth import _locked, _throttle

log = logging.getLogger(__name__)
router = APIRouter(prefix="/me", tags=["me"])


def _stamp(value: datetime | None) -> str | None:
    """SQLite hands back times without a zone; they are UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


def _games(db: Session, model, user: User) -> list:
    return db.execute(
        select(model, Game, Console)
        .join(Game, Game.id == model.game_id)
        .join(Console, Console.id == Game.console_id)
        .where(model.user_id == user.id)
        .order_by(Console.released.is_(None), Console.released, Console.name, Game.sort_title)
    ).all()


def export_for(db: Session, user: User) -> dict:
    """Everything kept about this one profile, and nothing about anyone else.
    No password or key is in it, not even scrambled."""
    marks = [
        {
            "console": c.name,
            "game": g.title,
            "variant": g.variant,
            "mark": m.status,
            "form": m.form,
            "marked_at": _stamp(m.created_at),
            "request": {"status": m.request_status, "note": m.request_note} if m.request_status else None,
        }
        for m, g, c in _games(db, Mark, user)
    ]
    plays = [
        {
            "console": c.name,
            "game": g.title,
            "variant": g.variant,
            "status": p.status,
            "started_on": p.started_on.isoformat() if p.started_on else None,
            "finished_on": p.finished_on.isoformat() if p.finished_on else None,
            "rating": p.rating,
            "updated_at": _stamp(p.updated_at),
        }
        for p, g, c in _games(db, Play, user)
    ]
    set_aside = [
        {
            "console": c.name,
            "game": g.title,
            "variant": g.variant,
            "why": h.kind,
            "at": _stamp(h.created_at),
        }
        for h, g, c in _games(db, GameHide, user)
    ]
    keys = [
        {"name": k.name, "made_at": _stamp(k.created_at), "last_used_at": _stamp(k.last_used_at)}
        for k in db.scalars(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.created_at))
    ]
    return {
        "app": "The Vault",
        "version": __version__,
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "profile": {
            "user_name": user.username,
            "display_name": user.display_name,
            "role": user.role,
            "turned_on": user.is_active,
            "made_at": _stamp(user.created_at),
            "last_sign_in": _stamp(user.last_login_at),
            "password_changed_at": _stamp(user.password_changed_at),
            "server_games_count_as_mine": user.counts_server_games,
            "others_can_pick_games_with_me": user.picks_together,
            "requestarr_name": user.requestarr_name,
            "language": user.language,
            "rating_controller": user.controller_style or "match the console",
            "ratings_shared_with_everyone_here": user.shares_ratings,
        },
        "marks": marks,
        "plays": plays,
        "games_set_aside": set_aside,
        "api_keys": keys,
    }


class LanguageIn(BaseModel):
    # One of languages.CODES, or empty to follow the browser.
    language: str | None = Field(default=None, max_length=16)


@router.put("/language")
def set_language(
    body: LanguageIn, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """The language the pages come in for this person."""
    code = (body.language or "").strip() or None
    if code is not None and code not in languages.CODES:
        raise HTTPException(status_code=422, detail=tr("The Vault doesn't come in that language yet."))
    user.language = code
    db.commit()
    return {"language": user.language}


class PickTogetherIn(BaseModel):
    on: bool


@router.put("/pick-together")
def set_pick_together(
    body: PickTogetherIn, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """Whether others here can pick games with this person on What should we
    play?. Turning it off counts at once: every pick asks again."""
    user = db.get(User, user.id)
    user.pick_together = body.on
    db.commit()
    return {"pick_together": user.picks_together}


class ControllerStyleIn(BaseModel):
    # One of CONTROLLER_STYLES, or null to match each game's console.
    style: str | None = Field(default=None, max_length=16)


@router.put("/controller-style")
def set_controller_style(
    body: ControllerStyleIn, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """The controller this person's ratings are drawn with."""
    if body.style is not None and body.style not in CONTROLLER_STYLES:
        raise HTTPException(status_code=422, detail=tr("There's no controller by that name."))
    user = db.get(User, user.id)
    user.controller_style = body.style
    db.commit()
    return {"controller_style": user.controller_style}


class ShareRatingsIn(BaseModel):
    on: bool


@router.put("/share-ratings")
def set_share_ratings(
    body: ShareRatingsIn, user: User = Depends(current_user), db: Session = Depends(get_session)
) -> dict:
    """Let everyone here see this person's ratings in "Our house", or not."""
    user = db.get(User, user.id)
    user.share_ratings = body.on
    db.commit()
    return {"share_ratings": user.shares_ratings}


@router.get("/export")
def export_my_data(user: User = Depends(current_user), db: Session = Depends(get_session)) -> JSONResponse:
    """This profile's data as a file to keep."""
    day = datetime.now(UTC).date().isoformat()
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in user.username).strip("-") or "profile"
    log.info("Profile %s exported its data", user.id)
    return JSONResponse(
        export_for(db, user),
        headers={
            "Content-Disposition": f'attachment; filename="the-vault-{safe}-{day}.json"',
            "Cache-Control": "no-store",
        },
    )


class DeleteMe(BaseModel):
    password: str = Field(max_length=256)


@router.post("/delete", status_code=204)
def delete_my_profile(
    body: DeleteMe,
    request: Request,
    response: Response,
    user: User = Depends(session_user),
    db: Session = Depends(get_session),
) -> Response:
    """Delete this profile with its marks, play status and API keys, after the
    password is typed again. Requests already sent to Requestarr stay there."""
    _locked(request)
    if not verify_password(body.password, user.password_hash):
        _throttle(request).failed(client_ip(request))
        raise HTTPException(status_code=400, detail=tr("That password isn't right."))
    was_admin = user.role == ROLE_ADMIN
    user_id = user.id
    events.forget(db, user_id)
    db.delete(user)
    events.record(db, "account.delete")
    # Count after the delete, in the same write: two admins deleting
    # themselves at once then can't both see the other one still there.
    db.flush()
    if was_admin:
        left = db.scalar(
            select(func.count()).select_from(User).where(User.role == ROLE_ADMIN, User.is_active.is_(True))
        )
        if not left:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail=tr(
                    "You're the only admin. Make someone else an admin first, so someone can still run The Vault."
                ),
            )
    db.commit()
    log.info("Profile %s deleted itself", user_id)
    response.status_code = 204
    clear_session_cookie(response, request)
    return response
