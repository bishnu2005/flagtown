"""Scenario packs (D-030): any A/B test as data, with no new code.

A pack is a folder `backend/flagtown/scenarios/<key>/` holding:
- `scenario.yaml` covers:
  - the experiment: flag, variants, metric event, hypothesis;
  - the page: languages, text, load notes, and items with prices;
  - each variant's layout, the persona-card lines and the reason tags;
  - follow-up ideas for the Mayor, and an optional bundle (like a combo).
- `citizen_prompt.md` holds the citizen's system prompt and user template.

The engine, the prompt builder, the decision schema, the gateways, the stats, the Mayor and
provisioning all read the pack. A new experiment is a new folder. Kulhad Corner is the pack the
official run uses. `data_recharge` is a second, unrelated pack that the tests run end to end.

Fairness is enforced here for every pack. Both variants show exactly the same items at the
same prices; only order and prominence differ. A pack whose layouts drop or add an item is
rejected when it loads.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from functools import cache, cached_property
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from flagtown.core.errors import ConfigError
from flagtown.core.scenario import RenderedPage

PACKS_DIR = Path(__file__).resolve().parent
DEFAULT_SCENARIO = "kulhad_corner"
FEATURED_ID = "featured"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LoadNote(_Strict):
    duration: str
    label: str


class ItemSpec(_Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    section: str
    price: int = Field(ge=0)
    name: dict[str, str]
    description: dict[str, str]


class FeaturedSpec(_Strict):
    title: str  # a text key
    item: str  # an item id
    cta: str  # a text key


class LayoutSpec(_Strict):
    featured: FeaturedSpec | None = None
    sections: list[str] = Field(min_length=1)


class VariantSpec(_Strict):
    value: str = Field(pattern=r"^[a-z0-9_]+$")
    flagsmith_key: str
    role: Literal["control", "treatment"]
    description: str
    layout: LayoutSpec


class ExperimentSpec(_Strict):
    name: str
    hypothesis: str
    flag: str = Field(pattern=r"^[a-z0-9_]+$")
    metric_event: str = Field(pattern=r"^[a-z0-9_]+$")
    split: str = "50/50"
    rollout_percent: int = Field(100, ge=1, le=100)
    audience: str = "everyone"
    variants: list[VariantSpec] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def _roles(self) -> ExperimentSpec:
        roles = [v.role for v in self.variants]
        if roles != ["control", "treatment"]:
            raise ValueError("variants must be the control first, then the treatment")
        control, treatment = self.variants
        if control.flagsmith_key != "control":
            raise ValueError(
                "the control's flagsmith_key must be 'control' (Flagsmith reserves it)"
            )
        if treatment.flagsmith_key != treatment.value:
            raise ValueError("the treatment's flagsmith_key must equal its value")
        return self

    @property
    def control(self) -> VariantSpec:
        return self.variants[0]

    @property
    def treatment(self) -> VariantSpec:
        return self.variants[1]


class PageSpec(_Strict):
    languages: list[str] = Field(min_length=1)  # the first is the default
    currency: str = "₹"
    title: str = "title"  # the text key of the page title
    add: str = "add"  # the text key of an item's button
    text: dict[str, dict[str, str]]
    load_note: str
    load_notes: dict[str, LoadNote]
    default_network: str

    @model_validator(mode="after")
    def _texts(self) -> PageSpec:
        default = self.languages[0]
        missing = [key for key, by_lang in self.text.items() if default not in by_lang]
        if missing:
            raise ValueError(f"text keys without the default language {default!r}: {missing}")
        for key in (self.title, self.add):
            if key not in self.text:
                raise ValueError(f"text key {key!r} is missing")
        if self.default_network not in self.load_notes:
            raise ValueError("default_network must be one of load_notes")
        return self


class PromptSpec(_Strict):
    file: str = "citizen_prompt.md"
    version: str
    card: list[str] = Field(min_length=1)  # persona-card lines, using the persona phrases


class IdeaSpec(_Strict):
    key: str = Field(pattern=r"^[a-z0-9_]+$")
    idea: str


class FollowupSpec(_Strict):
    flag: str = Field(pattern=r"^[a-z0-9_]+$")
    ideas: dict[str, IdeaSpec]  # leave reason -> the variant that answers it


class BundleSpec(_Strict):
    item: str
    word: str  # how citizens refer to it, e.g. "combo"
    claim: str  # the truth about its price, as a predicate: "costs the same as its parts"


class ScenarioSpec(_Strict):
    key: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str
    description: str  # what the citizen opens, e.g. "a small online chai stall menu"
    experiment: ExperimentSpec
    page: PageSpec
    items: list[ItemSpec] = Field(min_length=1)
    reason_tags: list[str] = Field(min_length=2)
    prompt: PromptSpec
    followup: FollowupSpec | None = None
    bundle: BundleSpec | None = None
    mock: Literal["kulhad", "generic"] = "generic"

    @model_validator(mode="after")
    def _consistent(self) -> ScenarioSpec:
        ids = [i.id for i in self.items]
        if len(set(ids)) != len(ids):
            raise ValueError("item ids must be unique")
        sections = {i.section for i in self.items}
        default = self.page.languages[0]
        for item in self.items:
            if default not in item.name or default not in item.description:
                raise ValueError(f"item {item.id} needs a name and description in {default!r}")
        for variant in self.experiment.variants:
            layout = variant.layout
            for section in layout.sections:
                if section not in sections:
                    raise ValueError(f"{variant.value}: unknown section {section!r}")
                if section not in self.page.text:
                    raise ValueError(f"{variant.value}: section {section!r} has no title text")
            if layout.featured is not None:
                featured = layout.featured
                if featured.item not in ids:
                    raise ValueError(f"{variant.value}: unknown featured item {featured.item!r}")
                for key in (featured.title, featured.cta):
                    if key not in self.page.text:
                        raise ValueError(f"{variant.value}: text key {key!r} is missing")
        shown = [sorted(_shown_ids(self, v)) for v in self.experiment.variants]
        if shown[0] != shown[1]:
            raise ValueError("both variants must show exactly the same items (fairness)")
        if sorted(shown[0]) != sorted(ids):
            raise ValueError("every item must appear in each variant's layout")
        if len(set(self.reason_tags)) != len(self.reason_tags) or "other" not in self.reason_tags:
            raise ValueError("reason_tags must be unique and include 'other'")
        if self.followup is not None:
            unknown = set(self.followup.ideas) - set(self.reason_tags)
            if unknown:
                raise ValueError(f"follow-up ideas for unknown reason tags: {sorted(unknown)}")
        if self.bundle is not None and self.bundle.item not in ids:
            raise ValueError(f"bundle item {self.bundle.item!r} is not an item")
        return self


def _shown_ids(spec: ScenarioSpec, variant: VariantSpec) -> list[str]:
    layout = variant.layout
    featured = [layout.featured.item] if layout.featured else []
    listed = [
        i.id
        for section in layout.sections
        for i in spec.items
        if i.section == section and i.id not in featured
    ]
    return featured + listed


class ScenarioPack:
    """One scenario, loaded from its folder. It implements `core.scenario.Scenario`."""

    def __init__(self, spec: ScenarioSpec, root: Path, raw: bytes) -> None:
        self.spec = spec
        self.root = root
        self.key = spec.key
        self.name = spec.name
        self.description = spec.description
        self.experiment = spec.experiment
        self.sha256 = hashlib.sha256(raw).hexdigest()
        self.variants: tuple[str, ...] = tuple(v.value for v in spec.experiment.variants)
        self.control, self.treatment = self.variants
        self.item_ids = frozenset(i.id for i in spec.items)
        self.reason_tags: tuple[str, ...] = tuple(spec.reason_tags)
        self._items = {i.id: i for i in spec.items}
        self._layouts = {v.value: v.layout for v in spec.experiment.variants}

    def __repr__(self) -> str:
        return f"ScenarioPack({self.key!r})"

    # ------------------------------------------------------------------ catalog

    def items(self) -> list[ItemSpec]:
        return list(self.spec.items)

    def item(self, item_id: str) -> ItemSpec:
        return self._items[item_id]

    def _lang(self, language: str) -> str:
        return language if language in self.spec.page.languages else self.spec.page.languages[0]

    def text(self, key: str, language: str) -> str:
        by_lang = self.spec.page.text[key]
        return by_lang.get(self._lang(language), by_lang[self.spec.page.languages[0]])

    def item_name(self, item: ItemSpec, language: str) -> str:
        return item.name.get(self._lang(language), item.name[self.spec.page.languages[0]])

    def item_description(self, item: ItemSpec, language: str) -> str:
        default = item.description[self.spec.page.languages[0]]
        return item.description.get(self._lang(language), default)

    def cart_value(self, item_ids: Iterable[str]) -> int:
        """Server-side cart value. Unknown ids are ignored (the caller has dropped them)."""
        return sum(self._items[i].price for i in item_ids if i in self._items)

    # ------------------------------------------------------------------ rendering

    def load_note(self, network: str) -> str:
        notes = self.spec.page.load_notes
        note = notes.get(network, notes[self.spec.page.default_network])
        return self.spec.page.load_note.format(duration=note.duration, label=note.label)

    def _item_json(self, item: ItemSpec, language: str, cta: str, one_tap: bool) -> dict[str, Any]:
        return {
            "id": item.id,
            "name": self.item_name(item, language),
            "price_inr": item.price,
            "description": self.item_description(item, language),
            "cta": cta,
            "one_tap": one_tap,
        }

    def menu_json(self, variant: str, language: str, banner_text: str | None) -> dict[str, Any]:
        if variant not in self._layouts:
            raise ValueError(f"unknown variant {variant!r}")
        layout = self._layouts[variant]
        add = self.text(self.spec.page.add, language)
        sections: list[dict[str, Any]] = []
        featured_ids: set[str] = set()
        if layout.featured is not None:
            item = self._items[layout.featured.item]
            featured_ids.add(item.id)
            sections.append(
                {
                    "id": FEATURED_ID,
                    "title": self.text(layout.featured.title, language),
                    "items": [
                        self._item_json(
                            item, language, self.text(layout.featured.cta, language), True
                        )
                    ],
                }
            )
        for section in layout.sections:
            sections.append(
                {
                    "id": section,
                    "title": self.text(section, language),
                    "items": [
                        self._item_json(i, language, add, False)
                        for i in self.spec.items
                        if i.section == section and i.id not in featured_ids
                    ],
                }
            )
        return {
            "variant": variant,
            "language": language,
            "banner": banner_text,
            "sections": sections,
        }

    def snapshot_text(self, menu: dict[str, Any], network: str) -> str:
        """Exactly what the citizen reads, top to bottom. The load note never depends on the
        variant."""
        currency = self.spec.page.currency
        lines = [self.load_note(network)]
        if menu["banner"]:
            lines.append(f"[{menu['banner']}]")
        lines.append(self.text(self.spec.page.title, menu["language"]))
        for section in menu["sections"]:
            lines.append("")
            lines.append(section["title"])
            for item in section["items"]:
                lines.append(
                    f"  • {item['name']} — {currency}{item['price_inr']} — {item['description']}  "
                    f"[{item['cta']}]"
                )
        return "\n".join(lines) + "\n"

    def render(
        self, variant: str, *, language: str, banner_text: str | None, network: str
    ) -> RenderedPage:
        menu = self.menu_json(variant, language, banner_text)
        snapshot = self.snapshot_text(menu, network)
        return RenderedPage(
            variant, language, menu, snapshot, hashlib.sha256(snapshot.encode("utf-8")).hexdigest()
        )

    # ------------------------------------------------------------------ prompt and schema

    @property
    def prompt_path(self) -> Path:
        return self.root / self.spec.prompt.file

    @cached_property
    def decision_model(self) -> type[BaseModel]:
        from flagtown.agents.citizen_schema import decision_model

        return decision_model(self.reason_tags)

    def summary(self) -> dict[str, Any]:
        e = self.experiment
        return {
            "key": self.key,
            "name": self.name,
            "description": self.description,
            "experiment": e.name,
            "flag": e.flag,
            "metric_event": e.metric_event,
            "variants": [v.value for v in e.variants],
            "items": len(self.spec.items),
            "sha256": self.sha256,
        }


def load_pack(root: Path) -> ScenarioPack:
    path = root / "scenario.yaml"
    if not path.exists():
        raise ConfigError(f"No scenario pack at {root} (scenario.yaml is missing).")
    raw = path.read_bytes()
    try:
        spec = ScenarioSpec.model_validate(yaml.safe_load(raw.decode("utf-8")))
    except Exception as exc:
        raise ConfigError(f"Scenario pack {root.name} is invalid: {exc}") from None
    if spec.key != root.name:
        raise ConfigError(f"Scenario pack folder {root.name} declares key {spec.key!r}.")
    pack = ScenarioPack(spec, root, raw)
    if not pack.prompt_path.exists():
        raise ConfigError(f"Scenario pack {spec.key} has no {spec.prompt.file}.")
    return pack


def available() -> list[str]:
    return sorted(p.name for p in PACKS_DIR.iterdir() if (p / "scenario.yaml").exists())


@cache
def get_scenario(key: str = DEFAULT_SCENARIO) -> ScenarioPack:
    if key not in available():
        raise ConfigError(f"Unknown scenario {key!r}; available: {', '.join(available())}.")
    return load_pack(PACKS_DIR / key)
