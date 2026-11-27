"""The storefront API (B13): the menu a visitor is served, and their cart.

GET /api/stall/menu resolves the visitor's variant through Flagsmith, which records the
exposure, and returns the menu JSON. POST /api/stall/cart computes the cart value from the
catalog (never from the client) and sends the add_to_cart event for the same identifier.

The rules keep synthetic citizens and real humans apart (A6):
- **Production** is the official synthetic experiment, so this API refuses it.
- **Calibration** is for real humans only: identifiers `ft-human-<12 chars>` with the trait
  `population=human`. Synthetic citizen identifiers are refused.
- **Development** accepts any well-formed identifier, for pipeline tests.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pydantic import BaseModel, Field

from flagtown.config import FlagsmithEnv
from flagtown.core.errors import ConfigError, FlagTownError, IntegrityError
from flagtown.flags.gateway import FlagsmithGateway

router = APIRouter(prefix="/api/stall", tags=["stall"])
page_router = APIRouter(tags=["stall"])

HUMAN_ID = re.compile(r"^ft-human-[a-z0-9]{12}$")
IDENTIFIER_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"


class MenuItemOut(BaseModel):
    id: str
    name: str
    price_inr: int
    description: str
    cta: str
    one_tap: bool


class MenuSectionOut(BaseModel):
    id: str
    title: str
    items: list[MenuItemOut]


class MenuResponse(BaseModel):
    variant: str
    language: str
    banner: str | None
    sections: list[MenuSectionOut]
    identifier: str
    environment: str
    in_experiment: bool


class CartRequest(BaseModel):
    identifier: str = Field(pattern=IDENTIFIER_PATTERN)
    environment: FlagsmithEnv
    items: list[str] = Field(min_length=1, max_length=20)


class CartResponse(BaseModel):
    cart_value_inr: int
    tracked: bool = Field(description="False when this visitor already converted (one per visitor)")


def _traits_for(identifier: str, environment: str) -> dict[str, Any]:
    if environment == "production":
        raise IntegrityError(
            "Production's experiment is for synthetic citizens only, so the stall API doesn't "
            "serve it (A6)."
        )
    is_human = bool(HUMAN_ID.match(identifier))
    if environment == "calibration" and not is_human:
        raise IntegrityError(
            "Calibration is for real humans only (identifiers ft-human-<12 chars>); synthetic "
            "citizens can't join it (A6)."
        )
    return {"population": "human"} if is_human else {}


def _gateway(request: Request, environment: str) -> FlagsmithGateway:
    try:
        return request.app.state.gateways.get(environment)
    except ConfigError as exc:
        raise FlagTownError(str(exc), code="not_configured", status_code=503) from None


@router.get(
    "/menu", response_model=MenuResponse, summary="The visitor's menu (records the exposure)"
)
async def get_menu(
    request: Request,
    identifier: Annotated[str, Query(pattern=IDENTIFIER_PATTERN)],
    environment: Annotated[FlagsmithEnv, Query()],
) -> MenuResponse:
    traits = _traits_for(identifier, environment)
    gateway = _gateway(request, environment)
    flags = await gateway.get_identity_flags(identifier, traits)
    scenario = request.app.state.runs.scenario
    assignment = await gateway.get_experiment_flag(  # the exposure
        identifier, traits, feature=scenario.experiment.flag, variants=scenario.variants
    )
    request.app.state.stall_exposed.add((environment, identifier))
    variant = assignment.variant if assignment.variant in scenario.variants else scenario.control
    banner = flags.festival_banner.text if flags.festival_banner.enabled else None
    page = scenario.render(variant, language=flags.menu_language, banner_text=banner, network="4g")
    return MenuResponse(
        **page.menu,
        identifier=identifier,
        environment=environment,
        in_experiment=assignment.in_experiment and assignment.variant is not None,
    )


@router.post("/cart", response_model=CartResponse, summary="Add to cart: sends add_to_cart")
async def add_to_cart(body: CartRequest, request: Request) -> CartResponse:
    traits = _traits_for(body.identifier, body.environment)
    scenario = request.app.state.runs.scenario
    unknown = sorted(set(body.items) - set(scenario.item_ids))
    if unknown:
        raise FlagTownError(
            f"unknown items {unknown}; the menu has {sorted(scenario.item_ids)}",
            code="unknown_items",
            status_code=422,
        )
    gateway = _gateway(request, body.environment)
    key = (body.environment, body.identifier)
    if key not in request.app.state.stall_exposed:
        # Flagsmith counts a conversion only after an exposure, so record it first. The same
        # identity always gets the same variation, and repeat exposures are deduped.
        await gateway.get_experiment_flag(
            body.identifier, traits, feature=scenario.experiment.flag, variants=scenario.variants
        )
        request.app.state.stall_exposed.add(key)
    value = scenario.cart_value(body.items)
    if key in request.app.state.stall_converted:
        # One conversion per visitor (D-032), like one decision per citizen: later adds change
        # the cart but send no second event.
        return CartResponse(cart_value_inr=value, tracked=False)
    await gateway.track_event(body.identifier, scenario.experiment.metric_event, value=value)
    request.app.state.stall_converted.add(key)
    return CartResponse(cart_value_inr=value, tracked=True)


# ---------------------------------------------------------------------- the calibration page (B16)

VISITOR_COOKIE = "ft_vid"
VISITOR_ID = re.compile(r"^[0-9a-f]{32}$")
CONSENT = "Hackathon experiment · no personal data collected · no payment taken"
_templates = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parents[1] / "stall" / "templates"),
    autoescape=select_autoescape(["html"]),
)


@page_router.get(
    "/stall", response_class=HTMLResponse, summary="The calibration page for real people"
)
async def stall_page(request: Request) -> HTMLResponse:
    """Real people see the menu Flagsmith assigns them (B16).

    - The environment is STALL_ENVIRONMENT: Calibration, or Development for testing, never
      Production (A6).
    - A random `ft_vid` cookie names the visitor; their identifier is `ft-human-<12 chars>`,
      with the trait `population=human`.
    - The exposure is recorded on render. Add buttons call POST /api/stall/cart.
    - Nothing personal is asked for or stored, and no payment is taken.
    """
    settings = request.app.state.settings
    environment = settings.stall_environment
    vid = request.cookies.get(VISITOR_COOKIE, "")
    fresh = not VISITOR_ID.match(vid)
    if fresh:
        vid = uuid.uuid4().hex
    identifier = f"ft-human-{vid[:12]}"
    traits = _traits_for(identifier, environment)
    gateway = _gateway(request, environment)
    scenario = request.app.state.runs.scenario
    flags = await gateway.get_identity_flags(identifier, traits)
    assignment = await gateway.get_experiment_flag(  # the exposure
        identifier, traits, feature=scenario.experiment.flag, variants=scenario.variants
    )
    request.app.state.stall_exposed.add((environment, identifier))
    variant = assignment.variant if assignment.variant in scenario.variants else scenario.control
    banner = flags.festival_banner.text if flags.festival_banner.enabled else None
    language = flags.menu_language
    page = scenario.render(variant, language=language, banner_text=banner, network="4g")
    html = _templates.get_template("stall.html").render(
        title=scenario.text(scenario.spec.page.title, language),
        language=language,
        consent=CONSENT,
        banner=banner,
        currency=scenario.spec.page.currency,
        sections=page.menu["sections"],
        visit={
            "identifier": identifier,
            "environment": environment,
            "currency": scenario.spec.page.currency,
            "added": "Added to your cart",
            "failed": "That didn't work, please try again",
        },
    )
    response = HTMLResponse(html)
    if fresh:
        response.set_cookie(
            VISITOR_COOKIE, vid, max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax"
        )
    return response
