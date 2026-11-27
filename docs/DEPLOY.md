# Deploy

Real people reach the calibration page, `GET /stall` (B16), in one of two ways: through a free
Cloudflare quick tunnel to your laptop, or by deploying the container.

## The calibration page

- **Where it runs:** `STALL_ENVIRONMENT` decides the Flagsmith environment, `calibration` by
  default. It can be `development` for testing, never `production`, because the official
  experiment is synthetic-only (A6).
- **Who the visitor is:** each visitor gets one random cookie, `ft_vid`, and the identifier
  `ft-human-<12 chars>` with the trait `population=human`. Nothing personal is asked for or
  stored, and no payment is taken. The page says so at the top.
- **Events:** Flagsmith records the exposure when the page renders. The first *Add* sends
  `add_to_cart`, with the value computed from the catalog on the server. After that, adds
  change the cart but send no second event: one conversion per visitor, like one decision per
  citizen (D-032).

Calibration needs its own Flagsmith setup, the same as Production:

```bash
uv run flagtown provision --env calibration
```

```bash
uv run flagtown doctor --env calibration
```

It also needs a server-side key for Calibration in `.env` (`FLAGSMITH_ENV_KEY_CALIBRATION`).

## Option 1: Cloudflare quick tunnel (from your laptop)

Start the server:

```bash
make dev
```

In a second terminal, open a tunnel to it:

```bash
cloudflared tunnel --url http://localhost:8000
```

cloudflared prints a `https://<random>.trycloudflare.com` address. Share
`https://<random>.trycloudflare.com/stall` (MT-15). The tunnel lives as long as that terminal,
and it needs no Cloudflare account.

## Option 2: Docker

Build and run with your `.env` (it stays outside the image):

```bash
docker build -t flagtown --build-arg GIT_SHA=$(git rev-parse --short HEAD) .
```

```bash
docker run --env-file .env -p 8000:8000 flagtown
```

Or use Compose, which keeps the database and recordings in named volumes:

```bash
docker compose up --build
```

The image runs as a non-root user and reads its defaults from `.env.example`. A health check
calls `/api/health`.

## Option 3: Render or Railway (from this repository)

1. Create a new **Web Service** from the GitHub repository, with the **Dockerfile** runtime.
2. Set these environment variables in the service's settings. They're secrets, so never commit
   them:
   - `FLAGSMITH_ENV_KEY_CALIBRATION`, plus the others you need (Development, Production)
   - `FLAGSMITH_ADMIN_API_KEY` and `FLAGSMITH_PROJECT_ID`, only if the Mayor will run there
   - `LLM_API_KEY` and `LLM_MODEL`, only if runs will be started there
3. Expose port 8000 and open `/stall` on the service's address.

**SQLite is ephemeral there:** the database and `runs/` vanish on every redeploy. That's fine
for the calibration page, because Flagsmith holds the exposures and conversions. Keep the
official run and the Mayor's memos on a machine with a disk, or attach a volume at `/app/var`
and `/app/runs`.

## Checks

The tests in `tests/phase8/` check:
- the page for both variants;
- that the visitor cookie stays stable;
- that the event and its value are sent once;
- that Production and synthetic identifiers are refused;
- that no personal data is collected;
- the Dockerfile and Compose file, statically.

Gate 8 doesn't build the image, because the user asked that nothing outside the project folder
be changed (a build writes into Docker's storage). Build it yourself with the command above
(D-032).
