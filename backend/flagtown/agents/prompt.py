"""The citizen-v2 prompt (B11, D-028): load, hash, and render it for one person and one page.

Integrity (A6):
- The system prompt and the user template are the same for every variant. Only the page
  snapshot differs, and a test checks that byte for byte.
- The prompt never mentions tests, versions of the page, or the person being studied.
- The item-id legend is alphabetical and identical everywhere, so it gives no layout hint.
- `sha256` is the hash of the whole prompt file. It's stored with every decision and frozen
  before the official run.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from string import Template

from flagtown.agents.citizen_schema import REASON_TAGS
from flagtown.core.scenario import RenderedPage, Scenario
from flagtown.personas.schema import Persona
from flagtown.stall.catalog import CATALOG

PROMPT_VERSION = "citizen-v2"
PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "citizen_v2.md"

OCCUPATION = {
    "student": "student",
    "software_engineer": "software engineer",
    "auto_driver": "auto-rickshaw driver",
    "shopkeeper": "shopkeeper",
    "homemaker": "homemaker",
    "nurse": "nurse",
    "teacher": "teacher",
    "office_clerk": "office clerk",
    "delivery_rider": "delivery rider",
    "retiree": "retiree",
}
SENSITIVITY = {
    "low": "You don't mind paying a little more.",
    "medium": "You're fairly careful with money.",
    "high": "You watch every rupee.",
}
# Plain language with no scale words, so the model can't over-read a level: 1–2 "not really
# hungry", 3 "could eat a little", 4–5 "hungry" (D-028).
HUNGER = {
    1: "You're not really hungry",
    2: "You're not really hungry",
    3: "You could eat a little something",
    4: "You're hungry",
    5: "You're hungry",
}
INTENT = {
    "just_browsing": "You're just browsing, with no plan to buy anything.",
    "maybe": "You might buy something if it catches your eye.",
    "ready_to_buy": "You came here meaning to buy something.",
}
TIME = {
    "low": "you're in no hurry",
    "medium": "you have a few minutes",
    "high": "you're in a real hurry",
}
DECIDING = {
    "impulsive": "You decide on impulse.",
    "deliberate": "You think before you decide.",
    "indecisive": "You often struggle to make up your mind.",
}
DEVICE = {
    "low_end_android": "a basic Android phone",
    "mid_android": "a mid-range Android phone",
    "iphone": "an iPhone",
    "desktop": "a desktop computer",
}
NETWORK = {
    "2g": "a slow 2G connection",
    "3g": "a patchy 3G connection",
    "4g": "a 4G connection",
    "wifi": "Wi-Fi",
}
DIET = {
    "veg": "vegetarian food only",
    "eggetarian": "vegetarian food and eggs",
    "non_veg": "everything, including meat",
}
TEA = {
    "loves_chai": "you love chai",
    "neutral": "chai or coffee are both fine by you",
    "prefers_coffee": "you'd much rather have coffee than chai",
}


def persona_card(person: Persona) -> str:
    """The person, in plain words, built only from their traits."""
    t = person.traits
    article = "an" if t.age in (8, 11, 18) or 80 <= t.age <= 89 else "a"
    return "\n".join(
        [
            f"You are {person.name}, {article} {t.age}-year-old {OCCUPATION[t.occupation]}.",
            f"You have ₹{t.budget_inr} on you and don't like spending all of it. "
            f"{SENSITIVITY[t.price_sensitivity]}",
            f"{HUNGER[t.hunger_level]}, and {TIME[t.time_pressure]}. {DECIDING[t.decision_style]}",
            INTENT[t.visit_intent],
            f"You're using {DEVICE[t.device]} on {NETWORK[t.network]}.",
            f"You read {'Hindi' if t.preferred_language == 'hi' else 'English'} most comfortably. "
            f"You eat {DIET[t.diet]}, and {TEA[t.tea_preference]}.",
        ]
    )


@dataclass(frozen=True)
class CitizenPrompt:
    version: str
    system: str
    user_template: str
    sha256: str

    @classmethod
    def load(cls, path: Path = PROMPT_PATH) -> CitizenPrompt:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        system = text.split("=== system ===", 1)[1].split("=== user ===", 1)[0].strip()
        user = text.split("=== user ===", 1)[1].strip("\n")
        return cls(PROMPT_VERSION, system, user, hashlib.sha256(raw).hexdigest())

    def item_legend(self, language: str) -> str:
        return "\n".join(
            f"- {item.id} = {item.name(language)}" for item in sorted(CATALOG, key=lambda i: i.id)
        )

    def render_user(self, person: Persona, page: RenderedPage) -> str:
        return Template(self.user_template).substitute(
            persona_card=persona_card(person),
            snapshot=page.snapshot,
            item_legend=self.item_legend(page.language),
            reason_tags=", ".join(REASON_TAGS),
        )

    def messages(self, person: Persona, page: RenderedPage) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": self.system},
            {"role": "user", "content": self.render_user(person, page)},
        ]


def render_fingerprint(
    people: Sequence[Persona], scenario: Scenario, prompt: CitizenPrompt | None = None
) -> str:
    """sha256 over exactly what every citizen is sent, for every variant (banner off).

    `CitizenPrompt.sha256` covers the prompt file only. The persona card and the item legend
    are built in code, so this fingerprint covers them as well: a wording change anywhere
    changes it. Both values are frozen in docs/EXPERIMENT.md before the official run (A6).
    """
    prompt = prompt or CitizenPrompt.load()
    digest = hashlib.sha256()
    for person in people:
        for variant in scenario.variants:
            page = scenario.render(
                variant,
                language=person.traits.preferred_language,
                banner_text=None,
                network=person.traits.network,
            )
            for message in prompt.messages(person, page):
                digest.update(f"{message['role']}\0{message['content']}\0".encode())
    return digest.hexdigest()
