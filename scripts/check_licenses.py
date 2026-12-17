"""Validate that every runtime dependency (recursively) uses an allowed licence.

Exit code 1 if a dependency is missing or its licence is not on the allow-list.
Run in CI and before releases:  python scripts/check_licenses.py
"""

from __future__ import annotations

import re
import sys
from importlib import metadata

ROOTS = ["PySide6-Essentials", "Pillow", "pikepdf"]

# Licences compatible with distributing SubmitFit (MIT) as a bundled executable.
ALLOWED = {
    "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only": "LGPL-3.0 (Qt for Python)",
    "MIT-CMU": "MIT-CMU / HPND",
    "MPL-2.0": "Mozilla Public License 2.0",
    "BSD-3-Clause": "BSD 3-Clause",
    "Apache-2.0 OR BSD-2-Clause": "Apache-2.0 or BSD-2-Clause",
    "MIT": "MIT",
}
CLASSIFIER_MAP = {
    "License :: OSI Approved :: BSD License": "BSD-3-Clause",
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0 OR BSD-2-Clause",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
}


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def licence_of(dist: metadata.Distribution) -> str:
    md = dist.metadata
    expr = md.get("License-Expression")
    if expr:
        return expr.strip()
    for c in md.get_all("Classifier") or []:
        if c in CLASSIFIER_MAP:
            return CLASSIFIER_MAP[c]
    lic = (md.get("License") or "").strip()
    if lic.upper().startswith("BSD"):
        return "BSD-3-Clause"
    if lic.upper() == "MIT":
        return "MIT"
    return lic or "UNKNOWN"


def main() -> int:
    seen: dict[str, tuple[str, str]] = {}
    queue = list(ROOTS)
    ok = True
    while queue:
        name = queue.pop()
        key = norm(name)
        if key in seen:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            print(f"MISSING  {name}")
            ok = False
            continue
        lic = licence_of(dist)
        seen[key] = (dist.version, lic)
        for req in dist.requires or []:
            if "extra ==" in req:
                continue
            dep = re.split(r"[ ;<>=!~\[(]", req, maxsplit=1)[0]
            queue.append(dep)
    for key, (ver, lic) in sorted(seen.items()):
        allowed = lic in ALLOWED
        ok &= allowed
        print(f"{'OK      ' if allowed else 'REVIEW  '}{key:24} {ver:12} {lic}")
    print("\nAll runtime dependency licences are allowed." if ok else "\nSome licences need review!")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
