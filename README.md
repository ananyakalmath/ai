# Solopreneur OS — Meera's Bakery Order Desk

A small tool for a one-woman home bakery in Bengaluru to turn WhatsApp
messages into tomorrow's plan: an order table, bills & dues, a baking plan
checked against the 4kg/day cake cap, and draft replies for anything that
needs a human decision.

## Links

- **Local copy:** `/Users/ananyakalmath/tool`
- **Running locally right now:** http://localhost:8000/order-desk.html
  (started with `python3 -m http.server 8000` from this folder)
- **GitHub:** https://github.com/ananyakalmath/ai

## Files

| File | What it is |
|---|---|
| `order-desk.html` | The tool Meera actually uses. Log each WhatsApp message through a small form (new order / change / cancel / payment / needs-reply), or paste raw messages into the Inbox for a best-guess pre-fill. Everything recomputes live and saves to the browser's local storage. |
| `dashboard.html` | A read-only, printable "tonight's report" view — same 4 outputs, styled for a quick look or the viva. |
| `bakery_tool.py` | The same rule engine in plain Python. Edit the `MESSAGES` list and run `python3 bakery_tool.py` to get the same 4 outputs printed to the terminal plus `output.json`. |
| `output.json` | Machine-readable snapshot written by `bakery_tool.py` on each run. |

## Business rules, exactly as given

- Chocolate truffle ₹800/kg, red velvet ₹950/kg, eggless +₹100/kg, brownie ₹60 each,
  cupcake ₹50 each or box of 6 for ₹270, cookie jar ₹350.
- Repeat customers (Anjali, Farhan, Kavya) get 10% off items.
- Delivery ₹80, free at ₹1,500+ (after discount). Pickup is always free.
- Orders need 24 hours' notice — no same-day orders.
- Cakes are sold in 0.5kg steps.
- Up to 4kg of cake can be baked per day.

## How to run it

```bash
cd /Users/ananyakalmath/tool

# the web tool
python3 -m http.server 8000
# then open http://localhost:8000/order-desk.html

# or the plain-Python version
python3 bakery_tool.py
```

To process new WhatsApp messages: either log them through the Order Desk's
forms (or its paste-and-guess Inbox), or append them to `MESSAGES` in
`bakery_tool.py` and re-run — both recompute every output from scratch, so
nothing is ever hand-edited.

## Verified numbers (from the brief's 12 sample messages)

| | Rohit | Kavya | Imran | Divya | **Total** |
|---|---|---|---|---|---|
| Bill | ₹1,145 | ₹2,088 | ₹1,425 | ₹1,520 | **₹6,178** |
| Paid | 0 | 1,000 | 0 | 0 | **₹1,000** |
| Due | 1,145 | 1,088 | 1,425 | 1,520 | **₹5,178** |

- Confirmed orders: **4**
- Thursday's bake: **3.5kg / 4kg**
- Anjali's order: cancelled · Kiran's: rejected (same-day) · Divya's repeat message: held as a possible duplicate
