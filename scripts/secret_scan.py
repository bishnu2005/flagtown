#!/usr/bin/env python3
"""FlagTown secret scanner (A5). Standard library only, so the pre-commit hook runs anywhere.

Modes (combine freely):
  --staged   files staged for commit (the pre-commit hook uses this)
  --tree     every file git would commit: tracked, plus untracked files that aren't ignored
  --history  every line ever added in any commit, on all branches

It matches key-SHAPED strings (a known prefix plus a long run of key characters), not bare
prefixes. That way docs mentioning `ser.xxxxx` or the `Api-Key <key>` header format don't trip
it, while a real key always does. Findings are printed masked (`ser.ab…f9`).
Exit code: 0 clean · 1 secrets found · 2 usage error.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

RULES = [
    ("flagsmith_server_key", re.compile(r"\bser\.[A-Za-z0-9]{16,}")),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}")),
    ("groq_key", re.compile(r"\bgsk_[A-Za-z0-9]{20,}")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("api_key_header", re.compile(r"Api-Key\s+[A-Za-z0-9._\-]{16,}")),
    ("token_header", re.compile(r"\bToken\s+[A-Za-z0-9]{24,}")),
    ("bearer_header", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{24,}")),
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
]

# `NAME=value` lines holding a real-looking secret (dotenv, shell, yaml, docs). Python files are
# skipped for this rule: code reads keys from settings, it never holds them.
SECRET_VARS = (
    r"FLAGSMITH_ENV_KEY_[A-Z]+",
    "FLAGSMITH_ADMIN_API_KEY",
    "FLAGSMITH_API_KEY",
    "FLAGSMITH_ENVIRONMENT_KEY",
    r"LLM_API_KEY(?:_\d+)?",  # LLM_API_KEY, LLM_API_KEY_2, LLM_API_KEY_3 (D-017)
    "LLM_FALLBACK_API_KEY",
)
ASSIGNMENT = re.compile(
    r"^\s*(?:export\s+)?(" + "|".join(SECRET_VARS) + r")\s*=\s*([\"']?)([^\s\"'#]+)"
)
PLACEHOLDER_HINTS = ("xxx", "<", "…", "...", "your", "example", "placeholder", "changeme", "$", "{")
ENV_FILE = re.compile(r"(^|/)\.env(\.[^/]+)?$")
ALLOWED_ENV_FILES = {".env.example"}

KNOWN_PREFIXES = (
    "sk-or-v1-",
    "sk-proj-",
    "ser.",
    "sk-",
    "gsk_",
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "AKIA",
)


class Finding(NamedTuple):
    where: str
    line: int
    rule: str
    masked: str


def mask(value: str) -> str:
    for prefix in KNOWN_PREFIXES:
        if value.startswith(prefix) and len(value) > len(prefix) + 4:
            body = value[len(prefix) :]
            return f"{prefix}{body[:2]}…{body[-2:]}"
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:2]}…{value[-2:]}"


def mask_text(text: str) -> str:
    """Mask every key-shaped substring (used by gate.py before it writes command output)."""
    for _rule, pattern in RULES:
        text = pattern.sub(lambda match: mask(match.group(0)), text)
    return text


def is_env_file(path: str) -> bool:
    return bool(ENV_FILE.search(path)) and Path(path).name not in ALLOWED_ENV_FILES


def scan_line(text: str, where: str, line: int, *, is_code: bool) -> list[Finding]:
    found = [
        Finding(where, line, rule, mask(match.group(0)))
        for rule, pattern in RULES
        for match in pattern.finditer(text)
    ]
    if not is_code:
        match = ASSIGNMENT.match(text)
        if match:
            value = match.group(3)
            lowered = value.lower()
            if len(value) >= 12 and not any(hint in lowered for hint in PLACEHOLDER_HINTS):
                found.append(Finding(where, line, f"secret_in_{match.group(1)}", mask(value)))
    return found


def scan_text(text: str, where: str) -> list[Finding]:
    is_code = where.endswith((".py", ".pyi"))
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        findings += scan_line(line, where, number, is_code=is_code)
    return findings


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=True)
    return result.stdout.decode("utf-8", errors="replace")


def git_bytes(root: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout


def decode(data: bytes) -> str | None:
    if b"\0" in data[:8192]:
        return None  # binary
    return data.decode("utf-8", errors="replace")


def scan_tree(root: Path) -> tuple[list[Finding], int]:
    paths = sorted(
        {
            p
            for p in git(
                root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"
            ).split("\0")
            if p
        }
    )
    findings: list[Finding] = []
    scanned = 0
    for rel in paths:
        if is_env_file(rel):
            findings.append(
                Finding(rel, 0, "env_file_not_ignored", ".env files must be git-ignored")
            )
        path = root / rel
        if not path.is_file():
            continue
        text = decode(path.read_bytes())
        if text is None:
            continue
        scanned += 1
        findings += scan_text(text, rel)
    return findings, scanned


def scan_staged(root: Path) -> tuple[list[Finding], int]:
    names = [
        n
        for n in git(root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR").split(
            "\0"
        )
        if n
    ]
    findings: list[Finding] = []
    for rel in names:
        if is_env_file(rel):
            findings.append(Finding(rel, 0, "env_file_staged", "never commit .env files"))
        text = decode(git_bytes(root, "show", f":{rel}"))
        if text is not None:
            findings += scan_text(text, rel)
    return findings, len(names)


HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def scan_history(root: Path) -> tuple[list[Finding], int]:
    commits = [c for c in git(root, "rev-list", "--all").split() if c]
    if not commits:
        return [], 0
    findings: list[Finding] = []
    log = git(
        root,
        "log",
        "--all",
        "-p",
        "--no-color",
        "--no-ext-diff",
        "--unified=0",
        "--format=commit %H",
    )
    commit = path = ""
    line_no = 0
    for raw in log.splitlines():
        if raw.startswith("commit ") and len(raw) == 47:
            commit = raw[7:14]
        elif raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else raw[4:]
        elif raw.startswith("@@"):
            hunk = HUNK.match(raw)
            line_no = int(hunk.group(1)) if hunk else 0
        elif raw.startswith("+"):
            findings += scan_line(
                raw[1:], f"{commit}:{path}", line_no, is_code=path.endswith(".py")
            )
            line_no += 1
    added = git(root, "log", "--all", "--diff-filter=A", "--name-only", "--format=").split("\n")
    for rel in sorted({a.strip() for a in added if a.strip()}):
        if is_env_file(rel):
            findings.append(
                Finding(f"history:{rel}", 0, "env_file_committed", "a .env file was committed")
            )
    return findings, len(commits)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan for committed secrets (FlagTown A5).")
    parser.add_argument("--staged", action="store_true", help="scan files staged for commit")
    parser.add_argument("--tree", action="store_true", help="scan every file git would commit")
    parser.add_argument("--history", action="store_true", help="scan every commit on all branches")
    args = parser.parse_args(argv)
    if not (args.staged or args.tree or args.history):
        parser.error("choose at least one of --staged, --tree, --history")

    try:
        root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("secret scan: not inside a git repository", file=sys.stderr)
        return 2

    findings: list[Finding] = []
    summary: list[str] = []
    if args.staged:
        found, count = scan_staged(root)
        findings += found
        summary.append(f"staged: {count} files")
    if args.tree:
        found, count = scan_tree(root)
        findings += found
        summary.append(f"tree: {count} files")
    if args.history:
        found, count = scan_history(root)
        findings += found
        summary.append(f"history: {count} commits")

    if not findings:
        print(f"✅ secret scan: clean ({' · '.join(summary)})")
        return 0
    print(f"❌ secret scan: {len(findings)} finding(s) ({' · '.join(summary)})")
    for finding in findings:
        print(f"  {finding.where}:{finding.line}  {finding.rule}  {finding.masked}")
    print(
        "Remove the secret, and rotate it if it was ever pushed. "
        "Keys belong in .env, which is git-ignored."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
