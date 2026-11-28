# Runbook

How to run FlagTown for a demo, how to record it, and how to test any other A/B idea with it.
Every command runs from the project folder, `/Users/bishnu/flagtown`.

## 1. Before you start (once)

| Need | Check it with |
|---|---|
| Dependencies installed (`make setup`, `make ui-setup`) | `uv run flagtown doctor --offline` is all ✅ |
| `.env` filled: Flagsmith server keys, admin key, project id, an AI key | `uv run flagtown doctor --env development` is all ✅ |
| The UI built | `make ui` (re-run after pulling UI changes) |

The AI settings in `.env` for the current setup (Gemini, free tier):

```
LLM_PROVIDER=gemini
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LLM_API_KEY=<your Gemini key>
LLM_MODEL=gemini-3.5-flash-lite
LLM_REASONING_EFFORT=minimal
LLM_MAX_RPM=15
LLM_MAX_TPM=100000
LLM_DAILY_TOKEN_BUDGET=1000000
```

Groq also works (`LLM_PROVIDER=groq`, `LLM_BASE_URL=https://api.groq.com/openai/v1`). Its free
tier allows only 200,000 tokens a day per model, which is about 200 citizens (D-040).

## 2. Start the demo

```bash
make dev
```

Open **http://127.0.0.1:8000/town/** in a browser. If it says the port is in use, another
FlagTown server is already running; use that one, or stop it first.

What you'll see:

| Part | What it shows |
|---|---|
| Run picker (top) | Your runs as Run 1, Run 2, …, and the recording that ships with FlagTown |
| Town tab | The pixel town. "Watch the visits" replays a run: citizens walk to the stall carrying a flag in their version's colour, read the menu, and show a tick (bought) or a cross (left) and their reason |
| Decisions list | Every citizen's decision and reason. Click one to see their persona and exactly what they read |
| Results | One big number per version, "Too few" under 10 visitors, the reasons, the "felt pushed" check, and Flagsmith's official result once fetched |
| Mayor tab | Write the report; approve, preview and run suggestions; the history of every action |

A Production run's results stay hidden until it has completed. That's on purpose: no peeking
at the official experiment (EXPERIMENT.md).

## 3. Record the demo video (3 minutes)

Follow [DEMO_SCRIPT.md](DEMO_SCRIPT.md). Before recording:

1. `make dev` is running and the UI is open at 1440×900.
2. The official run is completed, and its result is fetched:
   `uv run flagtown results fetch 11` (use the official run's number).
3. The Flagsmith dashboard is open in a second tab: project FlagTown → Production →
   Experiments → "Combo-first menu #2".
4. Your name is filled in on the Mayor tab.
5. For the "approve and run" moment, use a **Development** suggestion (the festival banner).
   It changes something visible and harmless.

## 4. Run a new live test (Development)

From the UI: **New run** → pick what to test → how many citizens (start with 10–20) → Start.
The town fills live; when it finishes, "Go to the Mayor" appears.

From the terminal:

```bash
uv run flagtown run --env development --size 20 --mode live
```

```bash
uv run flagtown runs
```

```bash
uv run flagtown mayor brief latest
```

Live Development runs are "tuning runs": the terminal table pools both versions. Add
`--no-blind` to see them split.

## 5. The official run (Production)

Already done for this submission (Run 11). If it ever has to be done again:

1. Pre-register: freeze the values in [EXPERIMENT.md](EXPERIMENT.md), commit, and tag in git.
2. If an older experiment is open on the flag, end it in the Flagsmith dashboard (no winner).
3. `uv run flagtown provision --env production --confirm-environment production`.
   It must print "create experiment … #N" and "start experiment".
4. `uv run flagtown run --env production --size 400 --mode live --blind`. It refuses to start
   if no experiment is open.
5. If it ends "paused" (an AI limit was hit), wait for the limit to reset, then
   `uv run flagtown resume <number>`. Only the cut-off citizens are retried.
6. When it's completed: `uv run flagtown results fetch <number>`, then
   `uv run flagtown mayor brief <number>`.

## 6. Test any other A/B idea (a generic scenario)

An A/B test is a folder of data. The engine, Flagsmith wiring, AI citizens, UI and Mayor work
for any folder without code changes. The second built-in scenario, QuickRecharge (a prepaid
recharge page), is the template; it ran live in Development as Run 5 with 8 of 8 decided and
0 errors.

### Step 1: copy the template

```bash
cp -R backend/flagtown/scenarios/data_recharge backend/flagtown/scenarios/my_test
```

### Step 2: edit `scenario.yaml`

| Field | What to put |
|---|---|
| `key` | The folder name, lowercase with underscores (`my_test`) |
| `name`, `description` | What citizens open, e.g. "a food delivery checkout" |
| `experiment.name`, `hypothesis` | Your experiment, written before you see any result |
| `experiment.flag`, `metric_event` | A new Flagsmith flag key and the event that counts as success |
| `experiment.variants` | Two versions: `value`, `role` (control or treatment), `description`, and `layout` (which sections, in which order, and an optional featured item) |
| `page` | The page text in each language, and the load-time note per network |
| `items` | Everything on the page: id, section, price, name and description per language |
| `reason_tags` | The reasons citizens can give, e.g. `over_budget`, `too_many_choices` |
| `prompt.card` | How the persona is described to the AI, from the shared phrases (`{name}`, `{age}`, `{budget}`, …) |
| `followup` (optional) | Ideas for the Mayor's follow-up flag, one per leave reason |

**Fairness is enforced:** loading fails if the two versions don't show the same items. Only
order and prominence may differ.

### Step 3: edit `citizen_prompt.md`

Keep its structure. Describe what the person has opened, and keep it identical for both
versions. Never mention tests, versions or experiments: a test checks the banned words.

### Step 4: check it offline (no keys, no cost)

```bash
uv run flagtown scenarios
```

```bash
uv run flagtown run --env development --size 20 --mode mock --scenario my_test
```

The mock run uses fixed rules, not an AI. It only proves the pipeline works.

### Step 5: create it in Flagsmith (Development)

```bash
uv run flagtown provision --env development --scenario my_test --dry-run
```

```bash
uv run flagtown provision --env development --scenario my_test
```

This creates the flag with labelled variations, the metric, and the experiment, and starts it.

### Step 6: run it live

From the UI: **New run** → pick your scenario → 10–20 citizens → Start. Or:

```bash
uv run flagtown run --env development --size 20 --mode live --scenario my_test --no-blind
```

```bash
uv run flagtown mayor brief latest
```

The town shows your scenario's name on the stall, its versions as flag colours, and its own
reasons. The Mayor's report and suggestions use your scenario's names and follow-up ideas.

### Step 7: make it the default (optional)

Set `SCENARIO=my_test` in `.env`. The UI, `doctor` and `provision` then use it without
`--scenario`.

## 7. Calibration with real people (optional)

```bash
make dev
```

```bash
cloudflared tunnel --url http://localhost:8000
```

Share `https://<random>.trycloudflare.com/stall`. Visitors get a menu from the **Calibration**
environment only: no personal data, no payment, one purchase counted per visitor. Details are
in [DEPLOY.md](DEPLOY.md).

## 8. When something goes wrong

| You see | It means | Do this |
|---|---|---|
| "excluded 400" in the run table | No experiment is running on the flag | Run `provision` for that environment |
| A run ends "paused" | An AI limit was hit (FlagTown's daily cap, or the provider's) | Wait for the reset, then `flagtown resume <n>` |
| `429` / "tokens per day" errors | The provider's free quota is used up | Wait, or add a paid key / a second key in `LLM_API_KEY_2` |
| "Failed to resolve …flagsmith.com" | The Mac lost internet or DNS | Fix the network; resume the run |
| `doctor` ❌ on the experiment | None is open on the flag, or it isn't started | `provision` again |
| "Port 8000 is already in use" | Another FlagTown server is running | Use it, or stop it |
| The UI shows nothing new | The UI wasn't rebuilt after a change | `make ui`, then reload |
