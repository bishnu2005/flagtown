# Phase 4 · 10 live decisions for the human check (H1)

Run `run_20261127-2103_dev_fzgt` · model `qwen/qwen3.8-27b` · prompt `citizen-v2` (sha256 `6318c5796640…`, render `ebad06b51d5a…`) · personas `v2`

Variant-blind (D-028): this is a tuning run, so no menu or per-menu result is shown. The point is whether each citizen reads as in character and sensible.

**Realism, variant-blind realism report (pooled across both menus):** add_to_cart rate 65% · 20 decided · 0 errors · 0 excluded
- Leave reasons: not_hungry (5), over_budget (4), wants_coffee (3), fits_budget (2), slow_page (2), no_time (1)
- Contradictions with the citizen's own traits: 0 (hunger 0, budget 0)
- Over budget: 2 repaired once, 0 still over (errors, never decisions)
- Thoughts claiming the combo saves money (it doesn't): 4

### c0001 · Rutuja Parikh · 36, software engineer, ₹81, hungry (5/5), medium time pressure, just browsing, prefers coffee, 4g, en
- Glance: “Coffee? Finally, someone sells coffee here. I'm starving.”
- Decision: **add_to_cart** ['filter_coffee', 'samosa'] → ₹35
- Why: “Coffee and samosa for ₹35 leaves some cash. Perfect impulse buy.” · tags ['wants_coffee', 'fits_budget', 'easy_choice']

### c0002 · Salman Mahapatra · 70, retiree, ₹62, not really hungry (2/5), low time pressure, just browsing, loves chai, 4g, en
- Glance: “Just looking, no real hunger, will not spend my money today.”
- Decision: **leave** [] → ₹0
- Why: “I am only browsing and not hungry, so I will not buy anything.” · tags ['not_hungry', 'fits_budget']

### c0003 · Zainab Mukherjee · 29, delivery rider, ₹66, not really hungry (2/5), low time pressure, ready to buy, neutral, wifi, en
- Glance: “Okay, the page loaded fast. Let's see what I can afford.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “The combo is cheap and gives me something to eat without spending much.” · tags ['fits_budget', 'easy_choice', 'liked_item']

### c0004 · Aftab Wadia · 44, shopkeeper, ₹41, hungry (5/5), low time pressure, just browsing, prefers coffee, 4g, en
- Glance: “Coffee? Finally. But I only have 41 rupees, better not spend it all.”
- Decision: **leave** [] → ₹0
- Why: “Just browsing. No plan to buy, and I don't want to waste money on a snack.” · tags ['wants_coffee', 'not_hungry', 'fits_budget']

### c0005 · Pema Das · 16, student, ₹17, hungry (5/5), low time pressure, just browsing, loves chai, 4g, en
- Glance: “₹17? Can't even afford the cheapest chai. Stupid.”
- Decision: **leave** [] → ₹0
- Why: “I'm broke and hungry. Can't buy anything. Closing the page.” · tags ['over_budget']

### c0006 · Bhavana Marak · 35, delivery rider, ₹15, not really hungry (2/5), high time pressure, ready to buy, prefers coffee, 4g, en
- Glance: “Ugh, only chai. I want coffee and I'm broke.”
- Decision: **leave** [] → ₹0
- Why: “Coffee is too expensive. I'm not hungry anyway. No time to wait for delivery.” · tags ['wants_coffee', 'not_hungry', 'no_time']

### c0007 · Charan Kohli · 29, nurse, ₹52, could eat (3/5), high time pressure, ready to buy, loves chai, 4g, hi
- Glance: “₹30 combo is perfect for my budget and hurry.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “Saves money and time; I love chai and need a quick bite.” · tags ['fits_budget', 'good_value', 'no_time']
- ⚠️ claims the combo saves money

### c0008 · Bidisha Kaur · 75, retiree, ₹10, not really hungry (1/5), low time pressure, just browsing, neutral, 3g, en
- Glance: “Page took too long. Everything is already more than my ten rupees.”
- Decision: **leave** [] → ₹0
- Why: “I only have ten rupees and nothing fits. I am not hungry anyway.” · tags ['over_budget', 'not_hungry', 'slow_page']

### c0009 · Uma Wadia · 23, student, ₹12, could eat (3/5), high time pressure, ready to buy, loves chai, 2g, en
- Glance: “Wait, chai is fifteen but I only have twelve rupees on me.”
- Decision: **leave** [] → ₹0 · needed the one budget repair
- Why: “I cannot afford the cheapest chai, so I have to leave without buying anything.” · tags ['over_budget', 'slow_page']

### c0010 · Vinod Marak · 21, student, ₹23, could eat (3/5), medium time pressure, maybe, neutral, 4g, en
- Glance: “Only 23 rupees? The combo is too expensive, but cutting chai is okay.”
- Decision: **add_to_cart** ['cutting_chai'] → ₹15
- Why: “I can afford this. I'll skip the snack to save money.” · tags ['fits_budget', 'easy_choice']
- ⚠️ claims the combo saves money

