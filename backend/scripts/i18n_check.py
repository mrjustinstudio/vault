"""Which words each server language file (thevault/locales/*.json) is
missing, and which it has that the code no longer uses.

    python scripts/i18n_check.py            # report every file; fails on missing
    python scripts/i18n_check.py --write es # write es.json: kept words,
                                            # plus the missing ones empty
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from thevault.words import LOCALES, keys_in_code  # noqa: E402


def empty(key: str):
    return {"one": "", "other": ""} if "|" in key else ""


def main(argv: list[str]) -> int:
    keys = keys_in_code()
    print(f"{len(keys)} words in the server's code.")
    if argv[:1] == ["--write"] and len(argv) == 2:
        path = LOCALES / f"{argv[1]}.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        new = {k: old.get(k, empty(k)) for k in sorted(keys)}
        LOCALES.mkdir(exist_ok=True)
        path.write_bytes((json.dumps(new, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(f"Wrote {path.name}.")
        return 0
    missing_any = False
    for path in sorted(LOCALES.glob("*.json")):
        have = json.loads(path.read_text(encoding="utf-8"))
        missing = sorted(k for k in keys if not have.get(k))
        stale = [k for k in have if k not in keys]
        missing_any = missing_any or bool(missing)
        print(f"{path.name}: {len(missing)} missing, {len(stale)} no longer used")
        for k in missing[:20]:
            print(f"  missing: {k}")
    return 1 if missing_any else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
