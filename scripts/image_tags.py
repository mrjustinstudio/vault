"""Which Docker image tags a release publishes. A beta gets its version and :beta;
a full release gets its version, :X.Y, :X, :latest and :beta. A tag only ever
moves forward, so an older fix never takes a tag a newer release holds.

    python3 scripts/image_tags.py <version> [every released version ...]

Prints the tags, one per line, the version itself first. The release
workflow passes every version tag in the repository (with or without the
"v") as the released versions.

1. A beta (1.2.0-beta.1) publishes its version and :beta. It never moves
   :latest, :X.Y or :X.
2. A stable (1.2.0) publishes its version, :1.2, :1, :latest and :beta.
3. A tag only moves forward: an older fix (0.9.1 after 1.0.0) publishes
   :0.9.1 and :0.9, not :0, :latest or :beta, because newer releases hold those.
4. Image tags have no "v": 1.2.0, not v1.2.0.

No packages: the release runner's own Python runs it.
"""

from __future__ import annotations

import re
import sys

VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")


def parse(text: str) -> tuple | None:
    """A version as something that sorts the semver way, or None."""
    m = VERSION.match(text.strip())
    if not m:
        return None
    major, minor, patch, pre = int(m[1]), int(m[2]), int(m[3]), m[4]
    if pre is None:
        # A release sorts after every pre-release of the same version.
        return (major, minor, patch, 1, ())
    parts = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split("."))
    return (major, minor, patch, 0, parts)


def plain(text: str) -> str:
    return text.strip().removeprefix("v")


def tags(version: str, released: list[str]) -> list[str]:
    me = parse(version)
    if me is None:
        raise ValueError(f"not a version: {version!r}")
    known = [v for v in (parse(r) for r in released) if v is not None] + [me]
    out = [plain(version)]
    newest = max(known)
    if me[3] == 0:
        if me >= newest:
            out.append("beta")
        return out
    stable = [v for v in known if v[3] == 1]
    major, minor = me[0], me[1]
    if me >= max(v for v in stable if v[:2] == (major, minor)):
        out.append(f"{major}.{minor}")
    if me >= max(v for v in stable if v[0] == major):
        out.append(f"{major}")
    if me >= max(stable):
        out.append("latest")
    if me >= newest:
        out.append("beta")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print("\n".join(tags(sys.argv[1], sys.argv[2:])))
