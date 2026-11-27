# Phase 4 · 10 live decisions for the human check (H1)

Run `run_20261127-1736_dev_3w3t` · model `qwen/qwen3.8-27b` · prompt `citizen-v2` (sha256 `6318c5796640…`, render `ebad06b51d5a…`) · personas `v2`

Variant-blind (D-028): this is a tuning run, so no menu or per-menu result is shown. The point is whether each citizen reads as in character and sensible.

**Realism, variant-blind realism report (pooled across both menus):** add_to_cart rate 55% · 20 decided · 0 errors · 0 excluded
- Leave reasons: not_hungry (7), over_budget (5), slow_page (3), wants_coffee (2), no_time (2), fits_budget (2), language_friendly (1)
- Contradictions with the citizen's own traits: 0 (hunger 0, budget 0)
- Over budget: 0 repaired once, 0 still over (errors, never decisions)
- Thoughts claiming the combo saves money (it doesn't): 1

### c0001 · Rutuja Parikh · 36, software engineer, ₹81, hungry (5/5), medium time pressure, just browsing, prefers coffee, 4g, en
- Glance: “Finally, filter coffee. I'm hungry but short on cash.”
- Decision: **add_to_cart** ['filter_coffee', 'samosa'] → ₹35
- Why: “Coffee and samosa is cheap enough and satisfies my hunger and preference.” · tags ['fits_budget', 'wants_coffee', 'easy_choice']

### c0002 · Salman Mahapatra · 70, retiree, ₹62, not really hungry (2/5), low time pressure, just browsing, loves chai, 4g, en
- Glance: “Just looking around, not really hungry or in a rush.”
- Decision: **leave** [] → ₹0
- Why: “I have no intention of buying, just satisfying my curiosity about the menu.” · tags ['not_hungry', 'language_friendly']

### c0003 · Zainab Mukherjee · 29, delivery rider, ₹66, not really hungry (2/5), low time pressure, ready to buy, neutral, wifi, en
- Glance: “₹66 is enough, but I don't really want to spend it all.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “The combo is only thirty rupees, saving my money while satisfying the small craving.” · tags ['fits_budget', 'easy_choice', 'not_hungry']
- ⚠️ claims the combo saves money

### c0004 · Aftab Wadia · 44, shopkeeper, ₹41, hungry (5/5), low time pressure, just browsing, prefers coffee, 4g, en
- Glance: “Coffee? Finally, a chai stall that actually sells what I want.”
- Decision: **add_to_cart** ['filter_coffee', 'samosa'] → ₹35
- Why: “Coffee and samosa for thirty-five rupees. Cheap, filling, and I'm not in a rush.” · tags ['wants_coffee', 'fits_budget', 'good_value']

### c0005 · Pema Das · 16, student, ₹17, hungry (5/5), low time pressure, just browsing, loves chai, 4g, en
- Glance: “Eh, everything is too expensive. I only have seventeen rupees.”
- Decision: **leave** [] → ₹0
- Why: “I don't want to spend all my money on just chai.” · tags ['over_budget', 'not_hungry']

### c0006 · Bhavana Marak · 35, delivery rider, ₹15, not really hungry (2/5), high time pressure, ready to buy, prefers coffee, 4g, en
- Glance: “No coffee? Just chai. I'm in a rush, leaving.”
- Decision: **leave** [] → ₹0
- Why: “I prefer coffee and am too hurried to drink chai right now.” · tags ['wants_coffee', 'no_time', 'not_hungry']

### c0007 · Charan Kohli · 29, nurse, ₹52, could eat (3/5), high time pressure, ready to buy, loves chai, 4g, hi
- Glance: “₹30 combo is perfect, fits my tight budget and hunger.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “Got the chai and samosa quickly without spending my whole ₹52.” · tags ['fits_budget', 'good_value', 'no_time']

### c0008 · Bidisha Kaur · 75, retiree, ₹10, not really hungry (1/5), low time pressure, just browsing, neutral, 3g, en
- Glance: “Everything is too expensive for my ten rupees.”
- Decision: **leave** [] → ₹0
- Why: “I am not hungry and cannot afford even the cheapest item.” · tags ['over_budget', 'not_hungry', 'slow_page']

### c0009 · Uma Wadia · 23, student, ₹12, could eat (3/5), high time pressure, ready to buy, loves chai, 2g, en
- Glance: “Ugh, slow load. Everything is way more than my twelve rupees.”
- Decision: **leave** [] → ₹0
- Why: “I can't even afford the cheapest chai, so I'll just skip it.” · tags ['over_budget', 'slow_page']

### c0010 · Vinod Marak · 21, student, ₹23, could eat (3/5), medium time pressure, maybe, neutral, 4g, en
- Glance: “₹23 in pocket. Chai and samosa for ₹30 is too much.”
- Decision: **add_to_cart** ['cutting_chai'] → ₹15
- Why: “Just cutting chai. It's cheap and I'm careful with my budget.” · tags ['fits_budget', 'easy_choice']

