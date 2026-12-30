"""The Vault. Its version is written once, in backend/pyproject.toml, the way
the release tag spells it (0.10.0-beta.1). Run from the source folder it's read
from there. Installed, it comes from the package, whose details spell a
pre-release the Python way (0.10.0b1), so that is turned back."""

import re
import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

_PRE = {"a": "alpha", "b": "beta", "rc": "rc"}


def semver(text: str) -> str:
    """0.10.0-beta.1 for Python's 0.10.0b1; any other version as it is."""
    m = re.fullmatch(r"(\d+\.\d+\.\d+)(a|b|rc)(\d+)", text)
    return f"{m.group(1)}-{_PRE[m.group(2)]}.{m.group(3)}" if m else text


def _from_source() -> str | None:
    """The version in pyproject.toml beside this package, run from the source folder."""
    try:
        data = tomllib.loads(
            (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    project = data.get("project") or {}
    found = project.get("version")
    return found if project.get("name") == "thevault" and isinstance(found, str) else None


def _installed() -> str:
    try:
        return semver(version("thevault"))
    except PackageNotFoundError:  # a source folder that was never installed
        return "0.0.0"


__version__ = _from_source() or _installed()
