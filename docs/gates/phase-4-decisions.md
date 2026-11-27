# Phase 4 · 10 live decisions for the human check (H1)

Run `run_20261127-1615_dev_6tlh` · model `qwen/qwen3.8-27b` · prompt `citizen-v1` (sha256 `a05394e17e49…`, render `9e1f9b81fbc1…`)

All 20 citizens: 20 decided, 0 errors, 15 add_to_cart (= 15 `track_event` calls). a_la_carte: 7/11 added · combo_first: 8/9 added · carts over the citizen's budget: 1 of 15.

These are 20 citizens: too few to compare the menus. The point here is whether each decision reads as in character and sensible.

## c0001 · Rutuja Parikh · 36, software_engineer, ₹81, 4g, en, prefers_coffee, hunger 5/5, medium time pressure
- Saw: **combo_first** (en)
- Glance: “Finally, some coffee. I'm starving and this fits my budget.”
- Decision: **add_to_cart** ['filter_coffee', 'vada_pav'] → ₹40
- Why: “Coffee and a vada pav. Fills me up, fits budget, and I prefer coffee.” · tags ['wants_coffee', 'fits_budget', 'easy_choice'] · confidence 0.95

## c0006 · Bhavana Marak · 35, delivery_rider, ₹15, 4g, en, prefers_coffee, hunger 2/5, high time pressure
- Saw: **a_la_carte** (en)
- Glance: “Only chai and samosa under fifteen, but I want coffee.”
- Decision: **leave** [] → ₹0
- Why: “Coffee is twenty rupees, over budget. Too hungry to eat just samosa.” · tags ['over_budget', 'wants_coffee', 'no_time'] · confidence 0.95

## c0002 · Salman Mahapatra · 70, retiree, ₹62, 4g, en, loves_chai, hunger 2/5, low time pressure
- Saw: **a_la_carte** (en)
- Glance: “Chai and samosa combo looks perfect for my budget.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “I love that combo, it saves money and gives me my favorite snack.” · tags ['good_value', 'fits_budget', 'liked_item'] · confidence 0.95

## c0003 · Zainab Mukherjee · 29, delivery_rider, ₹66, wifi, en, neutral, hunger 2/5, low time pressure
- Saw: **combo_first** (en)
- Glance: “Okay, chai and snacks. Let me check the prices carefully.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “The combo is only 30 rupees, fits my budget, and saves me time.” · tags ['fits_budget', 'easy_choice', 'good_value'] · confidence 0.9

## c0004 · Aftab Wadia · 44, shopkeeper, ₹41, 4g, en, prefers_coffee, hunger 5/5, low time pressure
- Saw: **combo_first** (en)
- Glance: “Filter coffee and vada pav, exactly what I need.”
- Decision: **add_to_cart** ['filter_coffee', 'vada_pav'] → ₹40
- Why: “Coffee beats chai, and vada pav fills me up for ₹40.” · tags ['wants_coffee', 'fits_budget', 'easy_choice'] · confidence 0.95

## c0005 · Pema Das · 16, student, ₹17, 4g, en, loves_chai, hunger 5/5, low time pressure
- Saw: **a_la_carte** (en)
- Glance: “Samosa and chai fit my budget perfectly, I am very hungry.”
- Decision: **add_to_cart** ['cutting_chai', 'samosa'] → ₹30 ⚠️ over budget
- Why: “I can afford exactly this combo and it satisfies my hunger immediately.” · tags ['fits_budget', 'easy_choice', 'liked_item'] · confidence 0.95

## c0007 · Charan Kohli · 29, nurse, ₹52, 4g, hi, loves_chai, hunger 3/5, high time pressure
- Saw: **a_la_carte** (hi)
- Glance: “Page loaded fast. Need quick veg chai and snack within budget.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “Combo is best value, saves time and fits budget perfectly for my hunger.” · tags ['good_value', 'fits_budget', 'no_time'] · confidence 0.95

## c0012 · Neha Shah · 24, student, ₹18, 4g, en, prefers_coffee, hunger 3/5, medium time pressure
- Saw: **a_la_carte** (en)
- Glance: “Ugh, coffee is twenty rupees. I only have eighteen left.”
- Decision: **leave** [] → ₹0
- Why: “I can't afford my coffee and I don't want chai.” · tags ['over_budget', 'wants_coffee'] · confidence 0.95

## c0008 · Bidisha Kaur · 75, retiree, ₹10, 3g, en, neutral, hunger 1/5, low time pressure
- Saw: **a_la_carte** (en)
- Glance: “Six seconds to load? And everything costs more than my ten rupees.”
- Decision: **leave** [] → ₹0
- Why: “Cheapest item is fifteen rupees. I cannot spend more than ten, so I will close this.” · tags ['over_budget', 'slow_page', 'not_hungry'] · confidence 0.95

## c0013 · Jaya Shinde · 36, software_engineer, ₹85, 4g, en, neutral, hunger 2/5, medium time pressure
- Saw: **combo_first** (en)
- Glance: “Page loaded fast. Combo looks like a solid, cheap option for lunch.”
- Decision: **add_to_cart** ['combo_chai_samosa'] → ₹30
- Why: “₹30 is well under my budget and fills me up. No need to overthink.” · tags ['fits_budget', 'good_value', 'easy_choice'] · confidence 0.95

