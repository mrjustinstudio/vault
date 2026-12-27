"""A stand-in for Wikidata, Wikimedia Commons and Wikipedia, so the loader
can be tested without the network. Install with ``FakeWiki().install()``."""

from __future__ import annotations

from collections import Counter
from urllib.parse import parse_qs

import httpx

from thevault.sources import http as net

E = "http://www.wikidata.org/entity/"
FP = "http://commons.wikimedia.org/wiki/Special:FilePath/"

# Wikipedia article -> Wikidata item, for the consoles this fake knows.
TITLES = {
    "Nintendo Entertainment System": "Q172742",
    "Super Nintendo Entertainment System": "Q183259",
    "Game Boy": "Q186437",
    "PlayStation (console)": "Q10677",
    "PlayStation 5": "Q63184502",
}


def uri(q):
    return {"type": "uri", "value": E + q}


def lit(v):
    return {"type": "literal", "value": str(v)}


def time_of(text: str) -> str:
    """'1986' or '1889-09-23' -> a Wikidata time value."""
    return (text + "-01-01")[:10] + "T00:00:00Z"


def date(v, prec):
    return {"date": lit(time_of(v)), "prec": lit(prec)}


FACT_ROWS = [
    {"item": uri("Q172742"), **date("1983-07-15", 11), "place": uri("Q17")},
    {"item": uri("Q172742"), **date("1985-10-18", 11), "place": uri("Q30")},
    {"item": uri("Q172742"), **date("1986-09-01", 10), "place": uri("Q46")},
    {"item": uri("Q172742"), "disc": lit("2003-09-25T00:00:00Z"), "discPrec": lit(11)},
    {"item": uri("Q172742"), "units": lit("61910000")},
    {"item": uri("Q172742"), "units": lit("1000")},
    {"item": uri("Q172742"), "maker": uri("Q8093")},
    {"item": uri("Q172742"), "followedBy": uri("Q183259")},
    {"item": uri("Q172742"), "image": {"type": "uri", "value": FP + "NES-Console-Set.jpg"}},
    {"item": uri("Q172742"), "title": lit("Nintendo Entertainment System")},
    {"item": uri("Q183259"), **date("1990-11-21", 11), "place": uri("Q17")},
    {"item": uri("Q183259"), "follows": uri("Q172742")},
    {"item": uri("Q183259"), "maker": uri("Q8093")},
    {"item": uri("Q183259"), "image": {"type": "uri", "value": FP + "Nintendo-Super-Famicom-Set-FL.jpg"}},
    {"item": uri("Q186437"), **date("1989-01-01", 9)},
    {"item": uri("Q186437"), "maker": uri("Q8093")},
    {"item": uri("Q10677"), **date("1994-12-03", 11), "place": uri("Q17")},
    {"item": uri("Q10677"), "maker": uri("Q41187")},
    {"item": uri("Q63184502"), **date("2020-11-12", 11), "place": uri("Q30")},
    {"item": uri("Q63184502"), "maker": uri("Q41187")},
    {"item": uri("Q10677"), "image": {"type": "uri", "value": FP + "PSX-Console-wController.jpg"}},
]

COMPANIES = {
    "Q8093": {
        "name": "Nintendo",
        "countryName": "Japan",
        "founded": "1889-09-23",
        "prec": 11,
        "logo": "Nintendo.svg",
        "title": "Nintendo",
    },
    "Q41187": {
        "name": "Sony Interactive Entertainment",
        "countryName": "United States",
        "founded": "1993-11-16",
        "prec": 11,
        "title": "Sony Interactive Entertainment",
    },
    "Q1132": {"name": "Square", "countryName": "Japan", "founded": "1986", "prec": 9},
}

SERIES_ROWS = [
    {
        "s": uri("Q12395"),
        "name": lit("Super Mario"),
        "title": lit("Super Mario"),
        "start": lit("1985-01-01T00:00:00Z"),
        "prec": lit(9),
        "dev": uri("Q8093"),
        "pub": uri("Q8093"),
    },
    {
        "s": uri("Q12396"),
        "name": lit("Final Fantasy"),
        "title": lit("Final Fantasy"),
        "start": lit("1987-12-18T00:00:00Z"),
        "prec": lit(11),
        "dev": uri("Q1132"),
    },
    {"s": uri("Q12396"), "name": lit("Final Fantasy"), "title": lit("Final Fantasy"), "dev": uri("Q999999")},
]

FILES = {
    "NES-Console-Set.jpg": (
        "https://upload.wikimedia.org/thumb/nes-800.jpg",
        "image/jpeg",
        '<a href="//commons.wikimedia.org/wiki/User:Evan-Amos">Evan-Amos</a>',
        "Public domain",
        None,
    ),
    "PSX-Console-wController.jpg": (
        "https://upload.wikimedia.org/thumb/psx-800.jpg",
        "image/jpeg",
        "Evan-Amos",
        "Public domain",
        None,
    ),
    "Nintendo.svg": (
        "https://upload.wikimedia.org/thumb/nintendo-800.png",
        "image/png",
        "Nintendo &amp; friends",
        "PD-textlogo",
        None,
    ),
}

INTROS = {
    "Nintendo Entertainment System": "The Nintendo Entertainment System is an 8-bit home console.\n\nMore.",
    "Game Boy": "The Game Boy is a handheld game console.",
    "Sega Genesis (console)": "The Sega Genesis is a 16-bit home console.",
}
# A "#" marks a redirect into a section of the target article.
REDIRECTS = {
    "Sega Genesis": "Sega Genesis (console)",
    "Mega Drive": "Sega Genesis (console)",
    "Game Boy Camera": "Game Boy#Accessories",
}

JPEG = b"\xff\xd8\xff\xe0fake jpeg bytes"
PNG = b"\x89PNG\r\n\x1a\nfake png bytes"


class FakeWiki:
    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()
        self.sparql_status: list[int] = []  # answers to give before the real one
        self.upload_type: str | None = None  # send this type instead of the picture

    def install(self) -> FakeWiki:
        net.TRANSPORT = httpx.MockTransport(self.handle)
        return self

    def handle(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        self.calls[host] += 1
        if host == "query.wikidata.org":
            if self.sparql_status:
                status = self.sparql_status.pop(0)
                return httpx.Response(status, headers={"Retry-After": "2"}, text="busy")
            query = parse_qs(request.content.decode())["query"][0]
            return httpx.Response(200, json={"head": {}, "results": {"bindings": self.sparql(query)}})
        params = {k: v[0] for k, v in parse_qs(request.url.query.decode()).items()}
        if host == "commons.wikimedia.org":
            return httpx.Response(200, json=self.commons(params))
        if host == "upload.wikimedia.org":
            if self.upload_type:
                return httpx.Response(
                    200, content=b"<html></html>", headers={"Content-Type": self.upload_type}
                )
            if request.url.path.endswith(".png"):
                return httpx.Response(200, content=PNG, headers={"Content-Type": "image/png"})
            return httpx.Response(200, content=JPEG, headers={"Content-Type": "image/jpeg"})
        if host == "en.wikipedia.org":
            return httpx.Response(200, json=self.wikipedia(params))
        return httpx.Response(404)

    def sparql(self, query: str) -> list[dict]:
        if "VALUES ?title" in query:
            return [
                {"item": uri(q), "title": {"type": "literal", "value": t, "xml:lang": "en"}}
                for t, q in TITLES.items()
                if f'"{t}"@en' in query
            ]
        if "p:P577" in query:
            return [r for r in FACT_ROWS if f"wd:{r['item']['value'][len(E) :]} " in query + " "]
        if "wd:Q7058673" in query:
            return SERIES_ROWS
        if "VALUES ?c" in query:
            rows = []
            for cid, c in COMPANIES.items():
                if f"wd:{cid} " not in query + " ":
                    continue
                row = {"c": uri(cid), "name": lit(c["name"]), "countryName": lit(c["countryName"])}
                row["founded"], row["prec"] = lit(time_of(c["founded"])), lit(c["prec"])
                if c.get("logo"):
                    row["logo"] = {"type": "uri", "value": FP + c["logo"]}
                if c.get("title"):
                    row["title"] = lit(c["title"])
                rows.append(row)
            return rows
        return []

    def commons(self, params: dict) -> dict:
        pages = []
        for title in params["titles"].split("|"):
            name = title[len("File:") :]
            if name not in FILES:
                pages.append({"title": title, "missing": True})
                continue
            url, _kind, artist, lic, lic_url = FILES[name]
            meta = {"Artist": {"value": artist}, "LicenseShortName": {"value": lic}}
            if lic_url:
                meta["LicenseUrl"] = {"value": lic_url}
            pages.append(
                {
                    "title": title,
                    "imageinfo": [
                        {
                            "thumburl": url,
                            "url": url,
                            "descriptionurl": f"https://commons.wikimedia.org/wiki/{title}",
                            "extmetadata": meta,
                        }
                    ],
                }
            )
        return {"query": {"pages": pages}}

    def wikipedia(self, params: dict) -> dict:
        asked = params["titles"].split("|")
        redirects = []
        for t in asked:
            if t in REDIRECTS:
                target, _, section = REDIRECTS[t].partition("#")
                step = {"from": t, "to": target}
                if section:
                    step["tofragment"] = section
                redirects.append(step)
        pages: dict[str, dict] = {}  # one entry per article, like the real API
        for t in asked:
            final = REDIRECTS.get(t, t).partition("#")[0]
            if final in INTROS:
                pages[final] = {"title": final, "extract": INTROS[final]}
            else:
                pages[final] = {"title": final, "missing": True}
        return {"query": {"redirects": redirects, "pages": list(pages.values())}}
