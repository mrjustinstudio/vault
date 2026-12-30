"""Made-up games for the throwaway copy the quality checks start
(.github/workflows/quality.yml). Runs inside the image, beside the running
server: `docker exec vault python /ci/ci_seed.py`.

The copy has background jobs off and no way out to the internet, so it never
reads the real game lists. This gives it the built-in consoles (their
hand-kept facts need nothing from outside) and a few dozen invented games on
two of them, enough for the journeys, the page checks and the fuzzer to have
something to open. One title is HTML, to show pages print names as text.
"""

from __future__ import annotations

from sqlalchemy import func, select
from thevault.db import SessionLocal
from thevault.models import Console, Game
from thevault.services.reference import seed_consoles

WORDS = (
    "Star Lancer",
    "Moss Knight",
    "Copper Comet",
    "Tidal Run",
    "Lantern Keep",
    "Sky Orchard",
    "Pebble Quest",
    "Iron Meadow",
    "Night Ferry",
    "Glass Harbor",
    "Ember Trail",
    "Frost Circuit",
    "Paper Rocket",
    "Velvet Maze",
    "Thunder Garden",
    "Quiet Planet",
    "Rust Racer",
    "Cloud Atlas Rally",
    "Hollow Peak",
    "Bright Burrow",
)
# Shown as text everywhere, never run: the journeys check no dialog opens.
ODD = '<img src=x onerror="alert(1)"> Script Kitty'


def _games(console: Console, titles: list[str]) -> list[Game]:
    out = []
    for n, title in enumerate(titles):
        slug = f"ci-{console.slug}-{n}"
        out.append(
            Game(
                console_id=console.id,
                list_key=slug,
                slug=slug,
                title=title,
                sort_title=title.lower(),
                regions="USA" if n % 3 else "USA, Europe",
                in_na=True,
                in_eu=n % 3 == 0,
                source="nointro",
            )
        )
    return out


def main() -> None:
    with SessionLocal() as db:
        rows = seed_consoles(db)
        if db.scalar(select(func.count()).select_from(Game)):
            print("Games are already there; nothing added.")
            db.commit()
            return
        first, second = (rows.get("nes") or next(iter(rows.values()))), rows.get("snes")
        if second is None:
            second = next(c for c in rows.values() if c.id != first.id)
        db.add_all(_games(first, [*WORDS, ODD]))
        db.add_all(_games(second, [f"{w} Deluxe" for w in WORDS[:12]]))
        db.commit()
        print(f"Added {len(WORDS) + 1} games to {first.slug} and 12 to {second.slug}.")


if __name__ == "__main__":
    main()
