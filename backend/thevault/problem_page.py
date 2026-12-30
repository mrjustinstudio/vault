"""The page every address shows when The Vault can't open its database
(migrations.StartProblem): a database from a newer version, or an upgrade
or its backup that didn't work. It is plain HTML with its own styles, so it
needs nothing else from the server, and it names no paths or files beyond
what the problem itself says: anyone who can reach the server sees it."""

from __future__ import annotations

import base64
import hashlib
from html import escape

from . import __version__
from .migrations import StartProblem

RELEASES = "https://github.com/mrjustinstudio/vault/releases"

_STYLE = """
:root { color-scheme: light dark; --page: #f3efe8; --card: #fbf9f5; --line: #d9d2c5;
  --text: #24211d; --quiet: #5f5850; --accent: #9a4a1c; }
@media (prefers-color-scheme: dark) {
  :root { --page: #121316; --card: #1b1d21; --line: #2e3138; --text: #e8e6e3;
    --quiet: #a7a39c; --accent: #e08a4f; }
}
* { box-sizing: border-box; }
body { margin: 0; min-height: 100vh; background: var(--page); color: var(--text);
  font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  display: flex; align-items: flex-start; justify-content: center; padding: 48px 16px; }
main { max-width: 720px; width: 100%; background: var(--card); border: 1px solid var(--line);
  border-radius: 8px; padding: 24px; }
.app { font-size: 14px; color: var(--quiet); margin: 0 0 8px; }
h1 { font-size: 24px; line-height: 1.25; margin: 0 0 12px; }
p { margin: 0 0 16px; }
ol { margin: 0 0 16px; padding-left: 24px; }
li { margin-bottom: 8px; }
.quiet { color: var(--quiet); font-size: 14px; margin: 0; }
a { color: var(--accent); }
"""


# The main CSP allows no inline styles, so this page sends its own, which
# allows exactly this one style block by its hash.
_HASH = base64.b64encode(hashlib.sha256(_STYLE.encode()).digest()).decode()
CSP = (
    f"default-src 'none'; style-src 'sha256-{_HASH}'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)


def render(problem: StartProblem) -> str:
    steps = "".join(f"<li>{escape(step)}</li>" for step in problem.steps)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="robots" content="noindex" />
<title>{escape(problem.title)}</title>
<style>{_STYLE}</style>
</head>
<body>
<main>
<p class="app">The Vault {escape(__version__)}</p>
<h1>{escape(problem.title)}</h1>
<p>{escape(problem.summary)}</p>
<p>What to do:</p>
<ol>{steps}</ol>
<p class="quiet">The log has the details. Releases and their notes are on
<a href="{RELEASES}" rel="noreferrer">The Vault's GitHub page</a>.</p>
</main>
</body>
</html>
"""
