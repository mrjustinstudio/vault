"""Print CodeQL's findings and fail on any that nobody has reviewed.

Run from the repository root after codeql-action/analyze wrote its SARIF
files to codeql-results/. A finding counts as reviewed when the line right
above it is `# codeql[<rule>]` (or `// codeql[<rule>]`), with the reason in
a comment above that. GitHub reads those comments only on its code-scanning
page, which this private repo doesn't have, so this script reads them.
"""

import glob
import json
import sys
from pathlib import Path

files = sorted(glob.glob("codeql-results/*.sarif"))
if not files:
    # No results at all means the analysis didn't write any, not that it
    # found nothing: a pass here would hide a broken run.
    print("::error::No CodeQL results in codeql-results/")
    sys.exit(1)
new = 0
for sarif in files:
    with open(sarif, encoding="utf-8") as f:
        runs = json.load(f)["runs"]
    for run in runs:
        for result in run.get("results", []):
            rule = result["ruleId"]
            where = result["locations"][0]["physicalLocation"]
            path, line = where["artifactLocation"]["uri"], where["region"]["startLine"]
            lines = Path(path).read_text(encoding="utf-8").splitlines()
            above = lines[line - 2].strip() if line >= 2 else ""
            reviewed = above in (f"# codeql[{rule}]", f"// codeql[{rule}]")
            message = " ".join(result["message"]["text"].split())
            print(f"{'reviewed' if reviewed else 'NEW'} {rule}: {message} ({path}:{line})")
            new += not reviewed

print(f"New CodeQL findings: {new}")
sys.exit(1 if new else 0)
