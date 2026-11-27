# FlagTown

**A/B tests tell you which version won. FlagTown tells you why — before you have traffic.**

_Screenshot placeholder: added in Phase 9._

FlagTown is a pixel-art town of AI citizens. Every citizen is a real Flagsmith identity with traits such as age, budget, occupation, network speed and language. Citizens visit **Kulhad Corner**, a small online chai stall. Flagsmith Experimentation assigns each one a menu variant. The citizen reads the page their variant rendered, decides whether to add something to the cart, and says why. Real exposure and conversion events go to Flagsmith, which computes the result. A Mayor agent then explains the result and proposes next steps, which run only after a human approves them.

> **Status:** hackathon build in progress (Toggle Wars, 26–29 Nov 2026). Phase-by-phase progress is in [PROGRESS.md](PROGRESS.md), and every gate report is in [docs/gates/](docs/gates/).

## Problem
_Written in Phase 9 (including the ~31,000 visitors per variant maths)._

## Solution
_Written in Phase 9._

## How Flagsmith is used
_Written in Phase 9 (each feature mapped to the file that uses it)._

## Experiment design
_See [docs/EXPERIMENT.md](docs/EXPERIMENT.md), frozen before the official run (Phase 7)._

## Results
_See [docs/RESULTS.md](docs/RESULTS.md) (Phase 9)._

## Architecture
_See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (Phase 9)._

## Quickstart
Needs macOS or Linux with [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 itself.

```bash
make setup   # install deps, create .env from .env.example, install the secret-scan hook
make dev     # API on http://127.0.0.1:8000 (try /api/health)
make test    # every offline test
make doctor  # check config, keys and tools
```

The mock mode (no keys needed) and the live mode arrive in Phases 3 and 4.

## CLI
_Written in Phase 9. Today: `uv run flagtown --help`._

## API
_See [docs/API.md](docs/API.md) (Phase 5)._

## Limitations and ethics
_Written in Phase 9._

## AI tools used
See [docs/AI_TOOLS.md](docs/AI_TOOLS.md).

## License
MIT. See [LICENSE](LICENSE).
