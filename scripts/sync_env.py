#!/usr/bin/env python3
"""Append settings that exist in .env.example but are missing from .env.

Existing lines (and every value in them, including secrets) are never changed, and no value is
ever printed. Safe to run any number of times. `make setup` runs it.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

KEY = re.compile(r"^\s*([A-Z][A-Z0-9_]*)\s*=")


def keys(text: str) -> list[str]:
    return [m.group(1) for line in text.splitlines() if (m := KEY.match(line))]


def sync(example: Path, env: Path) -> list[str]:
    example_text = example.read_text(encoding="utf-8")
    env_text = env.read_text(encoding="utf-8") if env.exists() else ""
    present = set(keys(env_text))
    missing = [
        line
        for line in example_text.splitlines()
        if (m := KEY.match(line)) and m.group(1) not in present
    ]
    if missing:
        block = "\n".join(
            [f"# Added by scripts/sync_env.py on {date.today()} (new in .env.example)", *missing]
        )
        joiner = "" if not env_text or env_text.endswith("\n") else "\n"
        env.write_text(
            env_text + joiner + ("\n" if env_text else "") + block + "\n", encoding="utf-8"
        )
    return [KEY.match(line).group(1) for line in missing]  # type: ignore[union-attr]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--example", default=".env.example")
    parser.add_argument("--env", default=".env")
    args = parser.parse_args(argv)
    added = sync(Path(args.example), Path(args.env))
    print(
        f"sync_env: added {', '.join(added)}"
        if added
        else "sync_env: .env already has every setting"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
