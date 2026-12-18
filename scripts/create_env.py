#!/usr/bin/env python3
"""Create or repair the project-root ``.env`` from ``.env.example``.

* Copies ``.env.example`` to ``.env`` if ``.env`` does not exist.
* Replaces placeholder secrets (``change-me`` or empty) with cryptographically random values.
* Never overwrites other values a developer has customised, and never prints secret values.
* Restricts ``.env`` to owner read/write (0600).

Safe to rerun:  python3 scripts/create_env.py
"""

from __future__ import annotations

import os
import re
import secrets
import stat
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SECRET_KEYS = ("SECRET_KEY", "JWT_SECRET_KEY")
PLACEHOLDERS = {"", "change-me", "changeme"}


def main() -> int:
    example = PROJECT_ROOT / ".env.example"
    target = PROJECT_ROOT / ".env"
    if not example.is_file():
        print(f"[FAIL] {example} is missing", file=sys.stderr)
        return 1

    created = not target.exists()
    text = (example if created else target).read_text(encoding="utf-8")

    generated = []
    for key in SECRET_KEYS:
        pattern = re.compile(rf"^{key}=(.*)$", re.MULTILINE)
        match = pattern.search(text)
        if match is None:
            text = text.rstrip("\n") + f"\n{key}={secrets.token_urlsafe(48)}\n"
            generated.append(key)
        elif match.group(1).strip().strip("\"'").lower() in PLACEHOLDERS:
            text = pattern.sub(f"{key}={secrets.token_urlsafe(48)}", text, count=1)
            generated.append(key)

    if created or generated:
        target.write_text(text, encoding="utf-8")
    os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)

    action = "Created" if created else "Checked"
    detail = f"generated {', '.join(generated)}" if generated else "existing secrets kept"
    print(f"[ OK ] {action} {target.relative_to(PROJECT_ROOT)} ({detail}; permissions 0600)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
