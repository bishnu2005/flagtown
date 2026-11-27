"""Run ids and citizen identifiers (B12).

- run_id: `run_<YYYYMMDD-HHMM>_<dev|prod|cal>_<4 base32>`
- identifier: `ft-<env>-<run4>-<citizen_id>`. It's fresh per run, because Flagsmith dedupes
  exposures per identity: a citizen reused across runs would keep their first variant and never
  count again.
"""

from __future__ import annotations

import re
import secrets
from datetime import datetime

from flagtown.core.clock import utc_now

ENV_SHORT = {"development": "dev", "production": "prod", "calibration": "cal"}
BASE32 = "abcdefghijklmnopqrstuvwxyz234567"
RUN_ID_PATTERN = re.compile(r"^run_\d{8}-\d{4}_(dev|prod|cal)_[a-z2-7]{4}$")


def new_run_id(environment: str, now: datetime | None = None) -> str:
    stamp = (now or utc_now()).strftime("%Y%m%d-%H%M")
    suffix = "".join(secrets.choice(BASE32) for _ in range(4))
    return f"run_{stamp}_{ENV_SHORT[environment]}_{suffix}"


def run4(run_id: str) -> str:
    return run_id.rsplit("_", 1)[1]


def citizen_identifier(environment: str, run_id: str, citizen_id: str) -> str:
    return f"ft-{ENV_SHORT[environment]}-{run4(run_id)}-{citizen_id}"


def new_id(prefix: str, now: datetime | None = None) -> str:
    """`<prefix>_<YYYYMMDD-HHMM>_<4 base32>`, e.g. memo_20261128-0930_ab3k (memos, proposals)."""
    stamp = (now or utc_now()).strftime("%Y%m%d-%H%M")
    return f"{prefix}_{stamp}_{''.join(secrets.choice(BASE32) for _ in range(4))}"
