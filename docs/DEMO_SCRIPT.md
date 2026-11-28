# Demo script (3 minutes)

The video has to show the problem, the build, and Flagsmith's role. Record at 1440×900 with two
browser tabs: the town UI (`127.0.0.1:8000/town/`) and the Flagsmith dashboard (project FlagTown).
Every number shown on screen comes from a real run: the official Production run and the committed
Development recording. Nothing is staged.

Before recording:
- `make ui` and `make dev` are running.
- The Production run is finished, and its result fetched (`flagtown results fetch <run_id>`).
- The festival banner is off in Development.
- In the Mayor tab, your name is filled in.

| Time | On screen | Say |
|---|---|---|
| **0:00** | The README's Problem section, the sample-size formula highlighted | "To trust an A/B test that moves conversion from 5% to 5.5%, you need about 31,000 visitors per variant. A small chai stall gets forty a day. So small teams guess, or fake traffic with a random-number script that already contains the answer." |
| **0:20** | Flagsmith: the `stall_menu_layout` flag with its two labelled variations, then the `Combo-first menu` experiment and its `add_to_cart` metric | "FlagTown runs the experiment for real in Flagsmith: a multivariate flag, a 50/50 experiment, a conversion metric. The visitors are 400 AI citizens, and each one is a real Flagsmith identity with traits: budget, job, network, language." |
| **0:45** | The town: press "Watch the visits" at 2×. Citizens walk to the stall carrying blue or orange flags, and speech bubbles pop up | "Flagsmith assigns each citizen a menu and records the exposure. The citizen reads the page that menu rendered, as text, and decides in character. The prompt is identical for both menus, and it never mentions a test." |
| **1:05** | Click a citizen who left. The panel shows their persona, the exact page they read, their decision and reasons | "Every decision comes with a reason. This student had ₹35 and a slow 3G connection; here is exactly what they saw, and why they left. A normal A/B test can't tell you that." |
| **1:25** | Switch to the official Production run. Results card: the local mirror, segments marked "too few", top reasons, the felt-pushy guardrail, then the Flagsmith (official) table with credible intervals and win probability | "Conversions go to Flagsmith with track_event, and Flagsmith computes the official result. Our local mirror matches its counts. Segments under ten citizens just say 'too few'. And the guardrail checks nobody felt pushed." |
| **1:50** | Mayor tab: its three-step explanation, then "Write the report". Scroll the verdict, the numbers and the quotes | "The Mayor agent writes the memo. The LLM writes only the words. Every number is computed in code, and a check rejects any memo with a number that isn't in the facts." |
| **2:10** | Suggestions: open "The exact Flagsmith command". Type `development` and approve the banner toggle, press "Preview (changes nothing)", then "Run it in Flagsmith". The banner appears over the stall, and the history gets a row | "It proposes next steps as exact Flagsmith commands: a follow-up flag built from the top reasons people left, a toggle. Nothing runs until a human approves. Production needs 'production' typed. A dry run shows the command, and every attempt is audited." |
| **2:35** | `docs/EXPERIMENT.md` with the `preregistration` tag, then `/stall` on a phone | "It's honest by construction. The experiment was pre-registered before the official run. Errors are never counted as decisions. And a calibration page lets real people check the direction, in a separate environment." |
| **2:50** | The town, wide | "A/B tests tell you which version won. FlagTown tells you why, before you have traffic." |
| **3:00** | End | |
