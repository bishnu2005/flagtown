"""GET /api/health (liveness, and which keys are configured, never the keys) and GET /api/config."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from flagtown import __version__, git_sha
from flagtown.config import FLAGSMITH_ENVS, Settings
from flagtown.core.errors import FlagTownError

router = APIRouter(prefix="/api", tags=["health"])

KeyStatus = Literal["configured", "not_configured"]


class FlagsmithKeys(BaseModel):
    development: KeyStatus
    production: KeyStatus
    calibration: KeyStatus


class LlmStatus(BaseModel):
    provider: str
    model: str | None
    configured: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    git_sha: str
    flagsmith: FlagsmithKeys
    llm: LlmStatus


@router.get("/health", response_model=HealthResponse, summary="Liveness and configuration status")
def get_health(request: Request) -> HealthResponse:
    settings: Settings = request.app.state.settings
    keys = {
        env: ("configured" if settings.flagsmith_env_key(env) else "not_configured")
        for env in FLAGSMITH_ENVS
    }
    return HealthResponse(
        status="ok",
        version=__version__,
        git_sha=git_sha(),
        flagsmith=FlagsmithKeys(**keys),
        llm=LlmStatus(
            provider=settings.llm_provider,
            model=settings.llm_model,
            configured=settings.llm_configured,
        ),
    )


class VariantInfo(BaseModel):
    value: str
    flagsmith_key: str
    role: Literal["control", "treatment"]
    description: str


class ExperimentInfo(BaseModel):
    name: str
    hypothesis: str
    flag: str
    metric_event: str
    variants: list[VariantInfo]
    split: str
    rollout_percent: int


class FlagKeys(BaseModel):
    experiment: str
    festival_banner: str
    menu_language: str


class PromptInfo(BaseModel):
    version: str
    sha256: str
    render_sha256: str


class LlmInfo(BaseModel):
    provider: str
    model: str | None
    temperature: float


class PopulationInfo(BaseModel):
    default_size: int
    seed: int
    persona_file: str
    sha256: str


class ConfigResponse(BaseModel):
    environments: list[str]
    scenario: str
    experiment: ExperimentInfo
    flags: FlagKeys
    segments: list[str]
    prompt: PromptInfo
    llm: LlmInfo
    population: PopulationInfo


class ScenarioInfo(BaseModel):
    key: str
    name: str
    description: str
    experiment: str
    flag: str
    metric_event: str
    variants: list[str]
    items: int
    sha256: str


@router.get(
    "/scenarios", response_model=list[ScenarioInfo], summary="The scenario packs a run can use"
)
def list_scenarios() -> list[ScenarioInfo]:
    from flagtown.scenarios import available, get_scenario

    return [ScenarioInfo(**get_scenario(key).summary()) for key in available()]


@router.get("/config", response_model=ConfigResponse, summary="Experiment, flags, prompt and model")
def get_config(
    request: Request,
    scenario: str | None = Query(
        None, description="A scenario pack key; default: the configured one"
    ),
) -> ConfigResponse:
    from flagtown.agents.prompt import CitizenPrompt
    from flagtown.experiment import variants_of
    from flagtown.personas.generator import DEFAULT_PATH
    from flagtown.scenarios import available, get_scenario
    from flagtown.sim.runner import persona_file_sha256
    from flagtown.sim.segments import SEGMENTS

    settings: Settings = request.app.state.settings
    runs = request.app.state.runs
    if scenario is not None and scenario not in available():
        raise FlagTownError(
            f"unknown scenario {scenario!r}; available: {', '.join(available())}",
            code="bad_request",
            status_code=400,
        )
    pack = get_scenario(scenario) if scenario else runs.scenario
    experiment = pack.experiment
    prompt = CitizenPrompt.for_scenario(pack)
    return ConfigResponse(
        environments=list(FLAGSMITH_ENVS),
        scenario=pack.key,
        experiment=ExperimentInfo(
            name=experiment.name,
            hypothesis=experiment.hypothesis,
            flag=experiment.flag,
            metric_event=experiment.metric_event,
            variants=[VariantInfo(**v.__dict__) for v in variants_of(pack)],
            split=experiment.split,
            rollout_percent=experiment.rollout_percent,
        ),
        flags=FlagKeys(
            experiment=experiment.flag,
            festival_banner=settings.flagsmith_festival_flag,
            menu_language=settings.flagsmith_language_flag,
        ),
        segments=list(SEGMENTS),
        prompt=PromptInfo(
            version=prompt.version, sha256=prompt.sha256, render_sha256=runs.render_sha256(pack)
        ),
        llm=LlmInfo(
            provider=settings.llm_provider,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
        ),
        population=PopulationInfo(
            default_size=settings.sim_default_population,
            seed=settings.sim_seed,
            persona_file=DEFAULT_PATH.name,
            sha256=persona_file_sha256(),
        ),
    )
