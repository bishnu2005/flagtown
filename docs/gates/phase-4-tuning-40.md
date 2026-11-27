# run_20261127-1738_dev_txbl · development · live · model `qwen/qwen3.8-27b` · prompt `citizen-v2`

**Realism, variant-blind realism report (pooled across both menus):** add_to_cart rate 57% · 40 decided · 0 errors · 0 excluded
- Leave reasons: not_hungry (9), fits_budget (6), over_budget (6), slow_page (5), no_time (4), wants_coffee (3), other (1), easy_choice (1)
- Contradictions with the citizen's own traits: 0 (hunger 0, budget 0)
- Over budget: 1 repaired once, 0 still over (errors, never decisions)
- Thoughts claiming the combo saves money (it doesn't): 5

### c0001 · Rutuja Parikh · 36, software engineer, ₹81, hungry (5/5), medium time pressure, just browsing, prefers coffee, 4g, en
- Glance: “It's a chai stall, I want coffee. Let's see the options.”
- Decision: **add_to_cart** ['filter_coffee'] → ₹20
- Why: “Coffee is my preference and the price fits my budget easily.” · tags ['wants_coffee', 'fits_budget', 'language_friendly']

### c0002 · Salman Mahapatra · 70, retiree, ₹62, not really hungry (2/5), low time pressure, just browsing, loves chai, 4g, en
- Glance: “Just looking, not really hungry enough to buy anything right now.”
- Decision: **leave** [] → ₹0
- Why: “I don't need food and want to save my money for later.” · tags ['not_hungry', 'fits_budget']

### c0003 · Zainab Mukherjee · 29, delivery rider, ₹66, not really hungry (2/5), low time pressure, ready to buy, neutral, wifi, en
- Glance: “Okay, just chai. I'm not really hungry, so I'll skip the snacks.”
- Decision: **add_to_cart** ['cutting_chai'] → ₹15
- Why: “Just the chai. It's cheap and I don't want to spend more than I need to.” · tags ['fits_budget', 'not_hungry', 'easy_choice']

### c0004 · Aftab Wadia · 44, shopkeeper, ₹41, hungry (5/5), low time pressure, just browsing, prefers coffee, 4g, en
- Glance: “Coffee? Actually, I’m just looking, not buying.”
- Decision: **leave** [] → ₹0
- Why: “I have no plan to buy, so I am just browsing and will close it.” · tags ['wants_coffee', 'other']

### c0005 · Pema Das · 16, student, ₹17, hungry (5/5), low time pressure, just browsing, loves chai, 4g, en
- Glance: “Wait, combos cost more than my total money?”
- Decision: **leave** [] → ₹0
- Why: “I only have seventeen rupees, so I can't even afford the cheapest combo.” · tags ['over_budget']

### c0006 · Bhavana Marak · 35, delivery rider, ₹15, not really hungry (2/5), high time pressure, ready to buy, prefers coffee, 4g, en
- Glance: “Only 15 rupees? That chai costs everything I have.”
- Decision: **leave** [] → ₹0
- Why: “I'm not hungry and I don't want to spend my whole 15 on just tea.” · tags ['over_budget', 'not_hungry', 'no_time']

### c0007 · Charan Kohli · 29, nurse, ₹52, could eat (3/5), high time pressure, ready to buy, loves chai, 4g, hi
- Glance: “₹52 is tight, but this ₹30 combo looks perfect and quick.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “I am in a hurry, so the combo saves time and stays within my budget.” · tags ['fits_budget', 'good_value', 'no_time']

### c0008 · Bidisha Kaur · 75, retiree, ₹10, not really hungry (1/5), low time pressure, just browsing, neutral, 3g, en
- Glance: “Took too long to load, and I have no time for this.”
- Decision: **leave** [] → ₹0
- Why: “I am not hungry and only have ten rupees, so I will not buy anything.” · tags ['not_hungry', 'over_budget', 'slow_page']

### c0009 · Uma Wadia · 23, student, ₹12, could eat (3/5), high time pressure, ready to buy, loves chai, 2g, en
- Glance: “Wait, chai costs fifteen? I only have twelve rupees.”
- Decision: **leave** [] → ₹0 · needed the one budget repair
- Why: “I can't afford anything here. I'll just go back and study.” · tags ['over_budget', 'fits_budget']

### c0010 · Vinod Marak · 21, student, ₹23, could eat (3/5), medium time pressure, maybe, neutral, 4g, en
- Glance: “Chai and samosa for thirty? That's too much for my pocket.”
- Decision: **add_to_cart** ['cutting_chai'] → ₹15
- Why: “I'll just get the cutting chai to save money for later.” · tags ['fits_budget', 'liked_item']

