"""Write the API description to docs/openapi.json, for the website and for
people who read the API before installing. tests/test_security.py checks the
file matches the code, so run this after changing the API:

    python scripts/openapi.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

FILE = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"


def text() -> str:
    from thevault.main import create_app

    return json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_bytes(text().encode("utf-8"))
    print(f"Wrote {FILE}")
