"""Write docs/API.md from the app's OpenAPI schema (`make api-docs`). `--check` only compares."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_MD = ROOT / "docs" / "API.md"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="exit 1 if docs/API.md is stale")
    args = parser.parse_args()

    from flagtown.api.docs import render_api_markdown
    from flagtown.config import load_settings
    from flagtown.main import create_app

    app = create_app(load_settings(ROOT / ".env.example"))  # placeholders only: no keys needed
    text = render_api_markdown(app)
    if args.check:
        current = API_MD.read_text(encoding="utf-8") if API_MD.exists() else ""
        if current != text:
            print("docs/API.md is out of date: run `make api-docs`.")
            return 1
        print("docs/API.md is up to date.")
        return 0
    API_MD.write_text(text, encoding="utf-8")
    print(f"wrote {API_MD.relative_to(ROOT)} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
