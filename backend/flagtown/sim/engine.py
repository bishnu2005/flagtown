"""One citizen's visit (B12), the core of FlagTown.

    spawned → (set traits, read menu flags) → get_experiment_flag = exposure → assigned
            → render the page their variant shows → decide (LLM or mock) → thinking → decided
            → if add_to_cart: track_event(add_to_cart, value = server-side cart value) → left

Failures never become decisions. They're recorded as `citizen.error` with the stage
(assign / decide / validate / over_budget / track) and counted per variant. `over_budget`
means the cart still cost more than the citizen's budget after the one neutral repair, or for
any decider, a cart over budget at all (D-028). A citizen Flagsmith doesn't enrol is
`citizen.excluded`, with the SDK's reason.
"""

from __future__ import annotations

from dataclasses import dataclass

from flagtown.agents.citizen_schema import Decider, DecisionError, OverBudgetError
from flagtown.agents.llm import BudgetExhausted
from flagtown.core.clock import iso_now
from flagtown.core.events import RunChannel
from flagtown.core.ids import citizen_identifier
from flagtown.core.redact import mask_secrets
from flagtown.core.scenario import Scenario
from flagtown.flags.gateway import FlagsmithGateway
from flagtown.personas.schema import Persona
from flagtown.sim.segments import segments_for
from flagtown.sim.stats import Outcome


@dataclass
class RunContext:
    run_id: str
    environment: str
    channel: RunChannel
    gateway: FlagsmithGateway
    decider: Decider
    scenario: Scenario
    metric_event: str


async def visit(ctx: RunContext, persona: Persona) -> Outcome:
    channel = ctx.channel
    cid = persona.citizen_id
    identifier = citizen_identifier(ctx.environment, ctx.run_id, cid)
    traits = persona.traits.model_dump()
    outcome = Outcome(
        citizen_id=cid,
        identifier=identifier,
        status="error",
        segments=sorted(segments_for(traits)),
        model=ctx.decider.model,
        temperature=ctx.decider.temperature,
        prompt_version=ctx.decider.prompt_version,
        prompt_sha256=ctx.decider.prompt_sha256,
    )

    def fail(stage: str, exc: BaseException) -> Outcome:
        message = mask_secrets(str(exc) or type(exc).__name__)[:300]
        channel.emit("citizen.error", {"stage": stage, "message": message}, cid)
        outcome.status, outcome.error_stage, outcome.error_message = "error", stage, message
        return outcome

    channel.emit(
        "citizen.spawned",
        {
            "name": persona.name,
            "avatar_seed": persona.avatar_seed,
            "home_tile": list(persona.home_tile),
            "traits_summary": {
                k: traits[k]
                for k in ("occupation", "age_band", "budget_inr", "network", "preferred_language")
            },
        },
        cid,
    )
    try:
        try:
            flags = await ctx.gateway.get_identity_flags(identifier, traits)
            assignment = await ctx.gateway.get_experiment_flag(
                identifier,
                traits,
                feature=getattr(getattr(ctx.scenario, "experiment", None), "flag", None),
                variants=ctx.scenario.variants,
            )
        except Exception as exc:
            return fail("assign", exc)

        if not assignment.in_experiment or assignment.variant is None:
            channel.emit("citizen.excluded", {"reason": assignment.excluded_reason}, cid)
            outcome.status, outcome.excluded_reason = "excluded", assignment.excluded_reason
            return outcome

        banner = flags.festival_banner.text if flags.festival_banner.enabled else None
        outcome.variant, outcome.variant_key = assignment.variant, assignment.variant_key
        outcome.language, outcome.banner_text = flags.menu_language, banner
        channel.emit(
            "citizen.assigned",
            {"variant": assignment.variant, "language": flags.menu_language, "banner_text": banner},
            cid,
        )
        page = ctx.scenario.render(
            assignment.variant,
            language=flags.menu_language,
            banner_text=banner,
            network=traits["network"],
        )
        outcome.snapshot_sha256, outcome.snapshot_text = page.snapshot_sha256, page.snapshot

        try:
            result = await ctx.decider.decide(persona, page, identifier=identifier)
        except BudgetExhausted as exc:  # not the citizen's failure: the run pauses and retries them
            return fail("budget", exc)
        except OverBudgetError as exc:  # still over budget after the one neutral repair
            outcome.repairs = getattr(exc, "repairs", None)
            return fail("over_budget", exc)
        except DecisionError as exc:
            return fail("decide", exc)
        except Exception as exc:  # anything unexpected is still an error, never a decision
            return fail("decide", exc)

        choice = result.decision
        items = (
            [i for i in choice.items if i in ctx.scenario.item_ids]
            if choice.decision == "add_to_cart"
            else []
        )
        outcome.repairs = result.repairs
        if choice.decision == "add_to_cart" and not items:
            return fail("validate", DecisionError("add_to_cart with no valid catalog items"))
        value = ctx.scenario.cart_value(items)
        budget = persona.traits.budget_inr
        if choice.decision == "add_to_cart" and value > budget:  # never a decision (D-028)
            return fail(
                "over_budget", OverBudgetError(f"cart ₹{value} is over the ₹{budget} budget")
            )
        channel.emit("citizen.thinking", {"glance_thought": choice.glance_thought}, cid)
        decided = {
            "decision": choice.decision,
            "items": items,
            "cart_value_inr": value,
            "final_thought": choice.final_thought,
            "reason_tags": list(choice.reason_tags),
            "confidence": choice.confidence,
            "latency_ms": result.latency_ms,
        }
        channel.emit("citizen.decided", decided, cid)
        channel.remember_decision(
            {"citizen_id": cid, "name": persona.name, "variant": assignment.variant, **decided}
        )
        outcome.status = "decided"
        outcome.decision, outcome.items, outcome.cart_value_inr = choice.decision, items, value
        outcome.glance_thought, outcome.final_thought = choice.glance_thought, choice.final_thought
        outcome.reason_tags, outcome.confidence = list(choice.reason_tags), choice.confidence
        outcome.latency_ms, outcome.usage = result.latency_ms, result.usage
        if result.usage and result.usage.get("model"):
            outcome.model = str(result.usage["model"])  # the model that actually answered

        if choice.decision == "add_to_cart":
            try:
                await ctx.gateway.track_event(identifier, ctx.metric_event, value=value)
                outcome.tracked = True
            except Exception as exc:  # the decision stands; the missing conversion is flagged
                message = mask_secrets(str(exc))[:300]
                channel.emit("citizen.error", {"stage": "track", "message": message}, cid)
                outcome.error_stage, outcome.error_message = "track", message
        return outcome
    finally:
        outcome.created_at = iso_now()
        channel.emit("citizen.left", {}, cid)
