# Architecture

FlagTown is one Python 3.12 process (FastAPI) that talks to Flagsmith SaaS and an
OpenAI-compatible LLM endpoint, plus a React UI that the same process serves at `/town/`. Every
piece is replaceable for tests: `FakeGateway` stands in for Flagsmith, and the mock decider for
the LLM (Development only).

## Components

```mermaid
flowchart LR
    subgraph Flagsmith["Flagsmith SaaS"]
        direction TB
        ENVS["Development · Production · Calibration"]
        FLAGS["stall_menu_layout (MV, labelled)<br/>stall_festival_banner · stall_menu_language"]
        SEG["segments + Hindi override"]
        EXP["experiment Combo-first menu<br/>metric add_to_cart · warehouse"]
    end

    subgraph Backend["FlagTown backend (backend/flagtown)"]
        direction TB
        PERS["personas/<br/>400 citizens, seed 42"]
        SCEN["scenarios/<br/>pack: page, items, variants, prompt"]
        GATE["flags/<br/>SdkGateway · FakeGateway · WorldPoller"]
        ENG["sim/engine.py + runner.py<br/>one task per citizen"]
        LLM["agents/<br/>LLM client · citizen prompt · validation"]
        BUS["core/events.py<br/>EventBus"]
        STORE["store/<br/>SQLite: runs, decisions, memos,<br/>proposals, audit_log"]
        REC["runs/&lt;id&gt;/events.jsonl<br/>run.json"]
        STATS["sim/stats.py<br/>local mirror"]
        MAYOR["mayor/<br/>facts → memo → proposals<br/>→ approval → executor"]
        API["api/<br/>REST + WS /ws/runs/{id}"]
        STALL["/stall<br/>calibration page"]
    end

    UI["Town UI (frontend/)<br/>React + canvas at /town/"]
    CLI["flagtown CLI<br/>run · doctor · provision · mayor"]
    GROQ["LLM endpoint<br/>(Groq, OpenAI-compatible)"]
    HUMAN["A person<br/>approves or rejects"]

    PERS --> ENG
    SCEN --> ENG
    ENG <--> GATE
    GATE <-->|"server SDK: identities, traits,<br/>get_experiment_flag, track_event"| Flagsmith
    ENG <--> LLM
    LLM <--> GROQ
    ENG --> BUS
    BUS --> REC
    BUS --> API
    ENG --> STORE
    STORE --> STATS
    STATS --> MAYOR
    MAYOR <--> LLM
    MAYOR -->|"results API (read)"| Flagsmith
    HUMAN -->|"typed approval"| MAYOR
    MAYOR -->|"Flagsmith CLI, Admin API fallback<br/>(approved only, audited)"| Flagsmith
    API <--> UI
    CLI --> ENG
    CLI --> MAYOR
    STALL -->|"humans only, Calibration"| GATE
```

| Part | Job | Key files |
|---|---|---|
| Personas | 400 deterministic citizens (seed 42), each with traits and a home tile. Segments are computed, never stored | [`personas/generator.py`](../backend/flagtown/personas/generator.py), [`sim/segments.py`](../backend/flagtown/sim/segments.py) |
| Scenario packs | The page, items, variants, reason tags and citizen prompt of one A/B test, as data. Fairness is checked on load | [`scenarios/`](../backend/flagtown/scenarios/) |
| Flagsmith gateway | One protocol, two implementations. The real one calls the synchronous SDK in a thread and flushes events | [`flags/gateway.py`](../backend/flagtown/flags/gateway.py), [`flags/sdk_gateway.py`](../backend/flagtown/flags/sdk_gateway.py), [`flags/fake_gateway.py`](../backend/flagtown/flags/fake_gateway.py) |
| Engine and runner | Spawns a citizen every 350 ms, runs the visit pipeline below, records everything, stops gracefully, flushes before `completed` | [`sim/engine.py`](../backend/flagtown/sim/engine.py), [`sim/runner.py`](../backend/flagtown/sim/runner.py) |
| Citizen agent | An async LLM client with retries, rate and token limits, JSON validation, one neutral repair, and errors kept as errors | [`agents/llm.py`](../backend/flagtown/agents/llm.py), [`agents/citizen.py`](../backend/flagtown/agents/citizen.py) |
| Events | Every event goes to the WebSocket subscribers and to `events.jsonl`, so any run replays exactly | [`core/events.py`](../backend/flagtown/core/events.py), [`sim/replay.py`](../backend/flagtown/sim/replay.py) |
| Mayor | Facts computed in code (Beta(1,1) credible intervals, P(B>A)), an LLM narrative whose every number is checked, proposals with a state machine, an executor with dry run and audit | [`mayor/`](../backend/flagtown/mayor/) |
| API | The REST and WebSocket contract the UI uses | [`api/`](../backend/flagtown/api/), [API.md](API.md) |
| Town UI | A canvas town driven by the WebSocket, panels driven by REST | [`frontend/`](../frontend/README.md) |

## One citizen's visit

```mermaid
sequenceDiagram
    autonumber
    participant R as Runner
    participant E as Engine (one citizen)
    participant F as Flagsmith (server SDK)
    participant P as Scenario pack
    participant L as Citizen LLM
    participant B as EventBus (WS + events.jsonl)

    R->>E: spawn citizen c0042 as identity ft-prod-RUN-c0042
    E->>B: citizen.spawned {name, home_tile, traits_summary}
    E->>F: get_identity_flags(identifier, traits)
    F-->>E: stall_menu_language, stall_festival_banner
    E->>F: get_experiment_flag("stall_menu_layout", identifier)
    Note over F: picks the variation (50/50) and records the exposure
    F-->>E: combo_first
    E->>B: citizen.assigned {variant, language, banner_text}
    E->>P: render(variant, language, banner, network)
    P-->>E: page snapshot text + sha256
    E->>L: system prompt (same for every variant) + persona card + snapshot
    L-->>E: JSON {glance_thought, decision, items, final_thought, reason_tags}
    E->>E: validate: schema, known items, cart ₹ from the catalog, budget
    alt invalid, or still over budget after one neutral repair
        E->>B: citizen.error {stage} (never a decision)
    else valid
        E->>B: citizen.thinking, then citizen.decided
        opt decision is add_to_cart
            E->>F: track_event("add_to_cart", identifier, value = cart ₹)
            Note over F: a conversion, counted after the exposure
        end
    end
    E->>B: citizen.left
    E->>R: outcome saved to SQLite (snapshot, model, prompt sha256, latency)
```

At the end of a run, the runner flushes and closes the Flagsmith clients before it marks the
run `completed`. Buffered events would otherwise be lost. Flagsmith computes the official result
from these exposures and conversions. The local mirror (`sim/stats.py`) computes the same counts
from the stored outcomes, and is always labelled as the mirror.

## The Mayor's loop

1. **Facts** are computed in code: per-variant counts, rates, Beta(1,1) credible intervals,
   P(treatment > control), segments ("too few" below 10), reasons, quotes, the guardrail, and the
   official Flagsmith result with its source.
2. **The memo:** the LLM writes only the narrative. Every number in it must be a fact, or it is
   regenerated (at most twice), then replaced by a template.
3. **Proposals** come with their exact commands: set the winner (after the experiment ends), a
   follow-up flag (project-wide, off, no experiment), or a flag toggle.
4. **A person approves.** They type the environment name, and "production" for anything that
   reaches Production.
5. **The executor** runs the command through the Flagsmith CLI, falling back to the verified Admin
   API. A dry run prints the commands and changes nothing. Every attempt is written to `audit_log`.
