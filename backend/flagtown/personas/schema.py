"""Citizen schema (B9). These traits are sent to Flagsmith as identity traits."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Occupation = Literal[
    "student",
    "software_engineer",
    "auto_driver",
    "shopkeeper",
    "homemaker",
    "nurse",
    "teacher",
    "office_clerk",
    "delivery_rider",
    "retiree",
]


class Traits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: int = Field(ge=16, le=75)
    age_band: Literal["teen", "young_adult", "adult", "senior"]
    occupation: Occupation
    budget_inr: int = Field(ge=10, le=150)
    price_sensitivity: Literal["low", "medium", "high"]
    hunger_level: int = Field(ge=1, le=5)
    time_pressure: Literal["low", "medium", "high"]
    decision_style: Literal["impulsive", "deliberate", "indecisive"]
    device: Literal["low_end_android", "mid_android", "iphone", "desktop"]
    network: Literal["2g", "3g", "4g", "wifi"]
    preferred_language: Literal["en", "hi"]
    diet: Literal["veg", "eggetarian", "non_veg"]
    tea_preference: Literal["loves_chai", "neutral", "prefers_coffee"]
    visit_intent: Literal["just_browsing", "maybe", "ready_to_buy"]  # persona v2
    population: Literal["synthetic", "human"]
    persona_version: str


class Persona(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citizen_id: str = Field(pattern=r"^c\d{4}$")
    name: str
    avatar_seed: int
    home_tile: tuple[int, int]
    traits: Traits
