"""A stand-in for Twitch's sign-in, IGDB's API and IGDB's image server, so
the IGDB parts can be tested without the network."""

from __future__ import annotations

import re
from collections import Counter
from urllib.parse import parse_qs

import httpx

CLIENT_ID = "abcdefghij0123456789klmnopqrst"
SECRET = "zyxwvutsrq9876543210ponmlkjihg"

PLATFORMS = [
    {"id": 7, "name": "PlayStation"},
    {"id": 18, "name": "Nintendo Entertainment System"},
    {"id": 33, "name": "Game Boy"},
    {"id": 99, "name": "Family Computer"},
    {"id": 416, "name": "64DD"},
]


def game(gid: int, name: str, platforms: list[int], **extra) -> dict:
    return {"id": gid, "name": name, "platforms": platforms, **extra}


GAMES = [
    game(
        1001,
        "Mega Man",
        [18, 6],
        url="https://www.igdb.com/games/mega-man",
        summary="A robot fights robots.",
        alternative_names=[{"id": 1, "name": "Rockman"}],
        genres=[{"id": 8, "name": "Platform"}, {"id": 31, "name": "Adventure"}],
        game_modes=[{"id": 1, "name": "Single player"}],
        involved_companies=[
            {"id": 1, "company": {"id": 37, "name": "Capcom"}, "developer": True, "publisher": True}
        ],
        franchises=[{"id": 1, "name": "Mega Man"}],
        cover={"id": 1, "image_id": "co1abc"},
        screenshots=[{"id": 1, "image_id": "sc1abc"}, {"id": 2, "image_id": "sc2abc"}],
        videos=[{"id": 1, "name": "Trailer", "video_id": "dQw4w9WgXcQ"}],
        aggregated_rating=81.6,
        aggregated_rating_count=4,
        rating=77.2,
        rating_count=210,
        first_release_date=566697600,
        release_dates=[
            {"id": 1, "date": 566697600, "human": "Dec 17, 1987", "platform": 18, "region": 5},
            {"id": 2, "date": 568080000, "human": "Dec 1987", "platform": 18, "region": 2},
            {"id": 3, "date": 1300000000, "human": "Mar 13, 2011", "platform": 6, "region": 8},
        ],
        multiplayer_modes=[{"id": 1, "platform": 6, "offlinemax": 4}],
    ),
    # A later re-release with the same name: the original is preferred.
    game(1002, "Mega Man", [18], version_parent=1001, first_release_date=1600000000),
    game(
        1010,
        "The Legend of Zelda",
        [18, 99],
        alternative_names=[{"id": 2, "name": "Zelda no Densetsu: The Hyrule Fantasy"}],
        multiplayer_modes=[{"id": 2, "platform": 18, "offlinemax": 1}],
    ),
    game(1040, "Super Mario Bros.", [18]),
    game(1070, "1942", [18, 52]),
    game(1080, "Mega Man 2", [18]),  # not on the made-up list
    game(2001, "Tetris", [33], cover={"id": 9, "image_id": "cotetris"}),
    game(3001, "Final Fantasy VII", [7], game_localizations=[{"id": 1, "name": "Fainaru Fantajī Sebun"}]),
    game(3002, "Resident Evil", [7], alternative_names=[{"id": 3, "name": "Biohazard"}]),
]


def _where(body: str) -> tuple[int, list[int] | None]:
    after = int(m.group(1)) if (m := re.search(r"id > (\d+)", body)) else 0
    m = re.search(r"platforms = \(([\d,]+)\)", body)
    return after, [int(x) for x in m.group(1).split(",")] if m else None


class FakeIgdb:
    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()
        self.token_urls: list[str] = []
        self.token_bodies: list[str] = []
        self.bodies: list[str] = []
        self.issued: list[str] = []
        self.revoked: set[str] = set()
        self.rejected: set[str] = set()  # fields IGDB says it doesn't have
        self.games = [dict(g) for g in GAMES]
        self.platforms = list(PLATFORMS)
        self.limit: int | None = None  # a smaller page size, to test paging
        self.pictures_down = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host == "id.twitch.tv":
            return self._token(request)
        if host == "api.igdb.com":
            return self._api(request)
        if host == "images.igdb.com":
            return self._image(request)
        raise AssertionError(f"Unexpected host {host}")

    def _token(self, request: httpx.Request) -> httpx.Response:
        self.calls["token"] += 1
        self.token_urls.append(str(request.url))
        body = request.content.decode()
        self.token_bodies.append(body)
        form = {k: v[0] for k, v in parse_qs(body).items()}
        if form.get("client_id") != CLIENT_ID or form.get("client_secret") != SECRET:
            return httpx.Response(400, json={"status": 400, "message": "invalid client secret"})
        token = f"signin-{len(self.issued) + 1}"
        self.issued.append(token)
        return httpx.Response(
            200, json={"access_token": token, "expires_in": 5_000_000, "token_type": "bearer"}
        )

    def _api(self, request: httpx.Request) -> httpx.Response:
        endpoint = request.url.path.removeprefix("/v4/")
        self.calls[endpoint] += 1
        auth = request.headers.get("authorization", "").removeprefix("Bearer ")
        if request.headers.get("client-id") != CLIENT_ID or auth not in self.issued or auth in self.revoked:
            return httpx.Response(401, json={"message": "Authorization Failure. Have you tried:"})
        body = request.content.decode()
        self.bodies.append(body)
        fields = re.search(r"fields ([^;]+);", body)
        asked = {f.strip() for f in fields.group(1).split(",")} if fields else set()
        bad = asked & self.rejected
        if bad:
            return httpx.Response(
                400, json=[{"title": "Invalid Field", "status": 400, "cause": f"Invalid field '{min(bad)}'"}]
            )
        limit = int(m.group(1)) if (m := re.search(r"limit (\d+);", body)) else 10
        if self.limit:
            limit = min(limit, self.limit)
        after, platforms = _where(body)
        rows = self.platforms if endpoint == "platforms" else self.games
        rows = [r for r in rows if r["id"] > after]
        if platforms is not None:
            rows = [r for r in rows if set(r.get("platforms", [])) & set(platforms)]
        return httpx.Response(200, json=sorted(rows, key=lambda r: r["id"])[:limit])

    def _image(self, request: httpx.Request) -> httpx.Response:
        self.calls["image"] += 1
        if self.pictures_down:
            return httpx.Response(503)
        m = re.fullmatch(r"/igdb/image/upload/t_(\w+)/(\w+)\.jpg", request.url.path)
        assert m, request.url.path
        return httpx.Response(
            200,
            content=b"\xff\xd8\xff" + f"{m.group(1)}/{m.group(2)}".encode(),
            headers={"content-type": "image/jpeg"},
        )
