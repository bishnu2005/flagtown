"""The Mayor's whole-memo number check can't depend on the calendar.

Found on 28 Nov: the memo footer cited "D-027" as fixed text, and its 27 only passed the number
check while the run's own dates (27 Nov) happened to put a 27 into the facts. The decision it
cites is now a fact, so every number in the footer comes from the facts on any day.
"""

from __future__ import annotations

from support.mayor import dev_facts

from flagtown.mayor.memo import number_violations, render_memo, template_narrative


def test_the_footer_passes_the_number_check_whatever_the_run_dates() -> None:
    for day in ("2026-11-28", "2026-12-03", "2027-01-15"):
        facts = dev_facts()
        for key in ("started_at", "ended_at", "created_at"):
            if key in facts.get("run", {}):
                facts["run"][key] = f"{day}T04:39:00Z"
        facts["memo_id"] = "memo_x"
        facts["mayor"] = {
            "duration_s": 1.0,
            "manual_baseline_min": 45,
            "manual_baseline_decision": "D-027",
        }
        text = render_memo(facts, template_narrative(facts))
        assert "D-027" in text
        assert number_violations(text, facts) == [], day
