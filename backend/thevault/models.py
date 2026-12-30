from __future__ import annotations

import secrets
from datetime import UTC, date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

ROLE_ADMIN = "admin"
ROLE_USER = "user"
ROLES = (ROLE_ADMIN, ROLE_USER)


def utcnow() -> datetime:
    return datetime.now(UTC)


# Picking together ("What should we play?" with other people here): whether a
# person who never touched the switch can be picked. Off: nobody's games or
# finished list are used until they turn it on themselves. The owner confirms
# this in their run-through; changing it here changes everyone who never chose
# (a stored None), and leaves alone everyone who did.
PICK_TOGETHER_DEFAULT = False
# Whether the person picking must have their own switch on before picking
# with others. Off: only the people whose games are used must have agreed.
# Also on the owner's run-through list; api/play.py reads it on every request.
PICKER_NEEDS_OWN_SWITCH = False


def new_epoch() -> int:
    """A new profile's first session number: random, so a sign-in kept from
    a removed profile can't fit the next profile SQLite gives the same id."""
    return secrets.randbelow(2**62) + 1


class User(Base):
    """A Vault profile. Everyone signs in with a user name and password, and
    later steps hang each person's own marks (owned, wanted) off this row."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Lower-cased copy of the user name, so "Mom" and "mom" can't both exist.
    username_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    username: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str | None] = mapped_column(String(128), default=None)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default=ROLE_USER)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Set when an admin picks the password (new profile or reset): the
    # person chooses their own at their next sign-in.
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    # Bumped whenever the password changes, which signs out every other
    # session of this profile. Starts at a random number (new_epoch).
    session_epoch: Mapped[int] = mapped_column(Integer, default=new_epoch)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    # Count the games in Arcadarr's library as this person's own. Unset
    # means the default: yes for admins (the server's owner), no for others.
    server_games_mine: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # The Requestarr profile this person is linked to (set by an admin on
    # Users); None means "I want this" sends no requests for them.
    requestarr_name: Mapped[str | None] = mapped_column(String(64), default=None)
    # Requestarr's mark for that exact profile ("user_ref"): it changes when a
    # profile is removed and made again under the same name.
    requestarr_ref: Mapped[str | None] = mapped_column(String(32), default=None)
    # The language the pages come in (en, es, fr, de, pt-BR); None follows
    # the browser's.
    language: Mapped[str | None] = mapped_column(String(16), default=None)
    # Others here can pick games with this person (see PICK_TOGETHER_DEFAULT).
    # None: never chosen.
    pick_together: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # The controller drawn for this person's ratings: one of CONTROLLER_STYLES,
    # or None to match each game's console.
    controller_style: Mapped[str | None] = mapped_column(String(10), default=None)
    # Let everyone here see this person's ratings in "Our house". None: never chosen (no).
    share_ratings: Mapped[bool | None] = mapped_column(Boolean, default=None)

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def counts_server_games(self) -> bool:
        return self.is_admin if self.server_games_mine is None else self.server_games_mine

    @property
    def picks_together(self) -> bool:
        return PICK_TOGETHER_DEFAULT if self.pick_together is None else self.pick_together

    @property
    def shares_ratings(self) -> bool:
        return bool(self.share_ratings)


class Picture(Base):
    """A photo or logo from Wikimedia Commons, saved in the data folder, with
    the credit and license its file page gives."""

    __tablename__ = "pictures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # The Commons file name, without "File:".
    commons_file: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    page_url: Mapped[str | None] = mapped_column(String(500), default=None)
    artist: Mapped[str | None] = mapped_column(String(500), default=None)
    license: Mapped[str | None] = mapped_column(String(128), default=None)
    license_url: Mapped[str | None] = mapped_column(String(500), default=None)
    # Relative to <data_dir>/pictures; None until the file has been saved.
    path: Mapped[str | None] = mapped_column(String(255), default=None)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Company(Base):
    """A console maker, developer or publisher."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    wikidata_id: Mapped[str | None] = mapped_column(String(16), unique=True, index=True, default=None)
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    country: Mapped[str | None] = mapped_column(String(128), default=None)
    # "1889", "1889-09" or "1889-09-23", as precise as the source is.
    founded: Mapped[str | None] = mapped_column(String(10), default=None)
    wikipedia_title: Mapped[str | None] = mapped_column(String(255), default=None)
    logo_id: Mapped[int | None] = mapped_column(ForeignKey("pictures.id", ondelete="SET NULL"), default=None)


class Console(Base):
    """A console, handheld or add-on. The hand-kept facts come from
    catalog/consoles.py; dates, units, maker and photo from Wikidata."""

    __tablename__ = "consoles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    short_name: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(16))
    generation: Mapped[int] = mapped_column(Integer)
    media: Mapped[str | None] = mapped_column(String(64), default=None)
    maker_name: Mapped[str] = mapped_column(String(128))
    maker_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), default=None
    )
    wikidata_id: Mapped[str | None] = mapped_column(String(16), index=True, default=None)
    wikipedia_title: Mapped[str | None] = mapped_column(String(255), default=None)
    # The first paragraph of the English Wikipedia article (CC BY-SA).
    intro: Mapped[str | None] = mapped_column(Text, default=None)
    # Dates as precise as the source: "1983", "1983-07" or "1983-07-15".
    released: Mapped[str | None] = mapped_column(String(10), default=None)
    released_na: Mapped[str | None] = mapped_column(String(10), default=None)
    released_eu: Mapped[str | None] = mapped_column(String(10), default=None)
    released_jp: Mapped[str | None] = mapped_column(String(10), default=None)
    discontinued: Mapped[str | None] = mapped_column(String(10), default=None)
    units_sold: Mapped[int | None] = mapped_column(BigInteger, default=None)
    # Wikidata ids of the consoles before and after; pages show them when
    # they are consoles The Vault covers.
    follows_qid: Mapped[str | None] = mapped_column(String(16), default=None)
    followed_by_qid: Mapped[str | None] = mapped_column(String(16), default=None)
    # IGDB's platform ids this console's games were matched on, comma separated.
    igdb_platforms: Mapped[str | None] = mapped_column(String(64), default=None)
    picture_id: Mapped[int | None] = mapped_column(
        ForeignKey("pictures.id", ondelete="SET NULL"), default=None
    )


class Series(Base):
    """A game series, like Metroid or Final Fantasy. Its games are linked in
    a later step, once games are loaded."""

    __tablename__ = "series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    wikidata_id: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    started: Mapped[str | None] = mapped_column(String(10), default=None)
    wikipedia_title: Mapped[str | None] = mapped_column(String(255), default=None)
    developer_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), default=None
    )
    publisher_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), default=None
    )


class Game(Base):
    """One game on one console: every regional release and revision of it
    from the No-Intro or Redump list, grouped. A game's id stays the same
    when the lists are read again, so people's marks stay put."""

    __tablename__ = "games"
    __table_args__ = (
        UniqueConstraint("console_id", "list_key"),
        UniqueConstraint("console_id", "slug"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    console_id: Mapped[int] = mapped_column(ForeignKey("consoles.id", ondelete="CASCADE"), index=True)
    # What ties it to its list: "No-Intro:<list>:<parent id>" or "Redump:<list>:<title>".
    list_key: Mapped[str] = mapped_column(String(400))
    slug: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(255))
    # The title as each region knows it ("Mega Man" / "Rockman"), when released there.
    title_na: Mapped[str | None] = mapped_column(String(255), default=None)
    title_eu: Mapped[str | None] = mapped_column(String(255), default=None)
    title_jp: Mapped[str | None] = mapped_column(String(255), default=None)
    # Tells it apart from another game of the same title on its console
    # ("Capcom Town", "Unl", "Europe"); empty when none shares its title.
    variant: Mapped[str | None] = mapped_column(String(120), default=None)
    # Lower case, leading "The"/"A" dropped: what A to Z sorts on.
    sort_title: Mapped[str] = mapped_column(String(255), index=True)
    # Every region any version lists, comma-separated ("USA,Europe,Japan").
    regions: Mapped[str] = mapped_column(String(500))
    # Released in North America, Europe, Japan (a "World" release counts for all three).
    in_na: Mapped[bool] = mapped_column(Boolean, default=False)
    in_eu: Mapped[bool] = mapped_column(Boolean, default=False)
    in_jp: Mapped[bool] = mapped_column(Boolean, default=False)
    # Sold without the console maker's license (Tengen, Color Dreams): hidden unless asked for.
    unlicensed: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(16))
    # False once a newer list no longer has it; hidden from lists, kept for marks.
    listed: Mapped[bool] = mapped_column(Boolean, default=True)


class GameVersion(Base):
    """One entry of a list: a regional release, revision or re-release."""

    __tablename__ = "game_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(500))
    title: Mapped[str] = mapped_column(String(255))
    regions: Mapped[str] = mapped_column(String(500))
    languages: Mapped[str | None] = mapped_column(String(128), default=None)
    revision: Mapped[str | None] = mapped_column(String(64), default=None)
    serial: Mapped[str | None] = mapped_column(String(128), default=None)
    size: Mapped[int | None] = mapped_column(BigInteger, default=None)
    discs: Mapped[int] = mapped_column(Integer, default=1)
    unlicensed: Mapped[bool] = mapped_column(Boolean, default=False)
    crc32: Mapped[str | None] = mapped_column(String(8), default=None)
    # SHA-1 of the main file: how a library copy is matched to this version.
    sha1: Mapped[str | None] = mapped_column(String(40), index=True, default=None)
    list_name: Mapped[str] = mapped_column(String(255))


class LoadRun(Base):
    """One run of a data loader, for the Settings page and the weekly refresh."""

    __tablename__ = "load_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ok: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # Where it is, in plain words ("Fetching console photos, 12 of 66").
    stage: Mapped[str | None] = mapped_column(String(255), default=None)
    # JSON: what it found, e.g. {"consoles": 66, "companies": 812}.
    counts: Mapped[str | None] = mapped_column(Text, default=None)
    problems: Mapped[str | None] = mapped_column(Text, default=None)
    error: Mapped[str | None] = mapped_column(String(1000), default=None)


class Setting(Base):
    """Flat key/value store: values the app makes itself (session secret)
    and the server settings admins change."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


MARK_OWN = "own"
MARK_WANT = "want"
MARKS = (MARK_OWN, MARK_WANT)
# How someone has a game they own: the cartridge or disc, or a file.
FORM_SHELF = "shelf"
FORM_FILE = "file"
FORMS = (FORM_SHELF, FORM_FILE)


class Mark(Base):
    """One person's "I own this" or "I want this" on one game."""

    __tablename__ = "marks"
    __table_args__ = (UniqueConstraint("user_id", "game_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(8))
    # For "own": "shelf" (the cartridge or disc) or "file", or empty when not said.
    form: Mapped[str | None] = mapped_column(String(8), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # When the person last changed the mark or its form (on a phone that can
    # be before it reached the server), and when the server last wrote it.
    # A phone's sync keeps the newer change; "what changed since" asks the
    # second (services/marking.py).
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow)
    saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow)
    # For "want": the request made in Requestarr, as it last stood, or why
    # none could be made.
    request_id: Mapped[int | None] = mapped_column(Integer, default=None)
    request_status: Mapped[str | None] = mapped_column(String(16), default=None)
    request_note: Mapped[str | None] = mapped_column(String(500), default=None)


class MarkRemoval(Base):
    """A mark the person took off, so a phone asking what changed since its
    last visit takes it off too. Gone again when the game gets a new mark."""

    __tablename__ = "mark_removals"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # When the person took it off, and when the server wrote that.
    removed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


SERVER_OWNED = "owned"
SERVER_WANTED = "wanted"


class ServerGame(Base):
    """A game in Arcadarr's library: "owned" when it has files there,
    "wanted" when Arcadarr is still looking for it. Read from Arcadarr every
    hour; nothing here is ever sent back."""

    __tablename__ = "server_games"

    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    console_id: Mapped[int] = mapped_column(ForeignKey("consoles.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(8))
    arcadarr_id: Mapped[int | None] = mapped_column(Integer, default=None)


class IgdbGame(Base):
    """One IGDB game that matched a game here: what its page shows, kept as
    IGDB said it at the last weekly reading."""

    __tablename__ = "igdb_games"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # IGDB's own id
    name: Mapped[str] = mapped_column(String(500))
    url: Mapped[str | None] = mapped_column(String(500), default=None)
    cover: Mapped[str | None] = mapped_column(String(64), default=None)  # image id
    # Summary, genres, companies, scores, release dates, players, screenshots
    # and trailers, as JSON (services/igdb.py makes it).
    data: Mapped[str] = mapped_column(Text, default="{}")
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IgdbMatch(Base):
    """Which IGDB game a game here is, and how it was found."""

    __tablename__ = "igdb_matches"

    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    console_id: Mapped[int] = mapped_column(ForeignKey("consoles.id", ondelete="CASCADE"), index=True)
    igdb_id: Mapped[int] = mapped_column(ForeignKey("igdb_games.id", ondelete="CASCADE"), index=True)
    # "name" (IGDB's main name) or "other" (one of its other names).
    how: Mapped[str] = mapped_column(String(8))


class IgdbImage(Base):
    """A picture IGDB has for a matched game. Only these can be fetched, at
    the sizes their kind allows, and only once someone opens a page."""

    __tablename__ = "igdb_images"

    image_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    igdb_id: Mapped[int] = mapped_column(ForeignKey("igdb_games.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # "cover" or "screenshot"


class ApiKey(Base):
    """A key for The Vault's own API, sent as the X-Api-Key header. Only its
    SHA-256 is kept; the key itself is shown once, when an admin makes it.
    It acts as the profile that made it, and goes when that profile does."""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    # The first characters, so a key can be told apart without showing it.
    prefix: Mapped[str] = mapped_column(String(16))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class SignIn(Base):
    """One place a profile is signed in: a browser, or later the phone app.
    The sign-in cookie carries a random id whose SHA-256 is kept here.
    Signing out deletes the row, so a copied cookie stops working at once.
    The label is only the browser and system ("Firefox · Windows"); no
    address is kept."""

    __tablename__ = "sign_ins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    sid_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(8), default="web")
    label: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IgdbRelated(Base):
    """How an IGDB game we keep points at another IGDB game: similar, its
    DLC, a remake or port, a bundle it is in, the game it is an edition or
    DLC of. The other game may be one we don't have."""

    __tablename__ = "igdb_related"

    igdb_id: Mapped[int] = mapped_column(ForeignKey("igdb_games.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    other_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)


# "played": played some, without saying more (and what a rating alone gives).
PLAY_STATUSES = ("playing", "finished", "backlog", "dropped", "played")
# The controllers a rating can be drawn with (frontend/src/controllerShapes.js).
CONTROLLER_STYLES = (
    "stick",
    "keypad",
    "flat",
    "rounded",
    "three",
    "twin",
    "offset",
    "remote",
    "handheld",
    "keyboard",
)
RATING_MAX = 100


class Play(Base):
    """Where one person is with one game: playing, finished, in the backlog or
    dropped, with the days they started and finished. Apart from own/want:
    someone can finish a game they borrowed. Private to each profile."""

    __tablename__ = "plays"
    __table_args__ = (UniqueConstraint("user_id", "game_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    started_on: Mapped[date | None] = mapped_column(Date, default=None)
    finished_on: Mapped[date | None] = mapped_column(Date, default=None)
    # The person's own rating, 0 to 100; None is no rating, never a zero.
    rating: Mapped[int | None] = mapped_column(Integer, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


HIDE_SKIP = "skip"  # "I haven't played it", on Rate games you know
HIDE_NOT_FOR_ME = "not_for_me"  # "Not for me", on the suggestions
HIDE_KINDS = (HIDE_SKIP, HIDE_NOT_FOR_ME)


class GameHide(Base):
    """A game one person set aside: skipped on Rate games you know, or Not
    for me on the suggestions. Private to each profile."""

    __tablename__ = "game_hides"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    game_id: Mapped[int] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GameFacts(Base):
    """What the filters ask about one game here, worked out from its IGDB
    match (services/facts.py): kept apart so a filter is a plain query.
    Only matched games have a row. Empty means IGDB doesn't say, which is
    never taken as "no". Rebuilt from igdb_games after each IGDB reading."""

    __tablename__ = "game_facts"

    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    console_id: Mapped[int] = mapped_column(ForeignKey("consoles.id", ondelete="CASCADE"), index=True)
    igdb_id: Mapped[int] = mapped_column(ForeignKey("igdb_games.id", ondelete="CASCADE"), index=True)
    # The year it first came out on this console (else anywhere), and the
    # first day on this console, there and in each region, only when IGDB
    # gives that release to the day (a worldwide release counts for all).
    year: Mapped[int | None] = mapped_column(Integer, index=True, default=None)
    released: Mapped[str | None] = mapped_column(String(10), default=None)
    released_na: Mapped[str | None] = mapped_column(String(10), default=None)
    released_eu: Mapped[str | None] = mapped_column(String(10), default=None)
    released_jp: Mapped[str | None] = mapped_column(String(10), default=None)
    critic_score: Mapped[int | None] = mapped_column(Integer, default=None)
    critic_count: Mapped[int | None] = mapped_column(Integer, default=None)
    user_score: Mapped[int | None] = mapped_column(Integer, default=None)
    user_count: Mapped[int | None] = mapped_column(Integer, default=None)
    # From IGDB's game modes: one player, more than one, playing together.
    single: Mapped[bool | None] = mapped_column(Boolean, default=None)
    multiplayer: Mapped[bool | None] = mapped_column(Boolean, default=None)
    coop: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # Exact counts in the same room, when IGDB has them for this console.
    max_players: Mapped[int | None] = mapped_column(Integer, default=None)
    coop_players: Mapped[int | None] = mapped_column(Integer, default=None)


# Developers and series (IGDB franchises and collections) feed the suggestions.
TAG_KINDS = ("genre", "theme", "mode", "dev", "series")


class GameTag(Base):
    """One of a game's IGDB genres, themes, game modes, developers or series, by IGDB's English
    name (pages put it into the reader's language). Filled with GameFacts."""

    __tablename__ = "game_tags"
    __table_args__ = (Index("ix_game_tags_kind_name", "kind", "name"),)

    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), primary_key=True)


class Event(Base):
    """One thing that happened, for System > Events: when, who did it, what
    (an action code such as "user.add") and to what. The page turns the code
    into words in the reader's language. Kept 90 days. When someone is
    removed, their name is taken out of every event (who and target)."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    who: Mapped[str | None] = mapped_column(String(64), default=None)
    action: Mapped[str] = mapped_column(String(40))
    target_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    target: Mapped[str | None] = mapped_column(String(200), default=None)
