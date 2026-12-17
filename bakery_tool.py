"""
Meera's Bakery - Order & Billing Tool
======================================
Run every evening: python3 bakery_tool.py

HOW TO ADD NEW MESSAGES (when they arrive during the day):
  Scroll down to MESSAGES and append a new entry in the same shape, then re-run.
  Everything (orders, bills, baking plan, replies) is rebuilt from scratch every
  time, in the order messages came in -- so it's always safe to just add
  messages and re-run, never edit totals by hand.

DESIGN NOTE:
  Turning a WhatsApp message into an order is split into two steps on purpose:
    1) INTAKE  - writing down the plain facts of the message (customer, items,
                 date, pickup/delivery...) as structured fields below.
    2) RULES   - all MONEY MATH and POLICY CHECKS (discounts, delivery fee,
                 24h notice, 4kg/day cap, duplicate detection) are kept as
                 separate, fixed code further down, so the bill always comes
                 out exactly right no matter who typed in the order.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional
import json

# ----------------------------------------------------------------------
# BUSINESS RULES (edit here if Meera's policy changes)
# ----------------------------------------------------------------------
REPEAT_CUSTOMERS = {"anjali", "farhan", "kavya"}
REPEAT_DISCOUNT = 0.10

CAKE_PRICE_PER_KG = {
    "chocolate truffle": 800,
    "red velvet": 950,
}
EGGLESS_SURCHARGE_PER_KG = 100
BROWNIE_PRICE = 60
CUPCAKE_SINGLE_PRICE = 50
CUPCAKE_BOX6_PRICE = 270
COOKIE_JAR_PRICE = 350

DELIVERY_FEE = 80
FREE_DELIVERY_THRESHOLD = 1500
MAX_CAKE_KG_PER_DAY = 4.0
CAKE_STEP_KG = 0.5

# Calendar: message day is always "Wed 16" in this batch.
DAY_NUM = {"today": 16, "wed": 16, "tomorrow": 17, "thu": 17, "fri": 18, "sat": 19}
DAY_LABEL = {16: "Wed 16 Dec", 17: "Thu 17 Dec", 18: "Fri 18 Dec", 19: "Sat 19 Dec"}
MESSAGE_DAY = 16  # every message below was sent on Wed 16 Dec

# ----------------------------------------------------------------------
# MESSAGE LOG  (append new ones here and re-run)
# ----------------------------------------------------------------------
MESSAGES = [
    {"id": 1, "time": "09:02", "customer": "Anjali", "type": "order",
     "text": "Hi Meera, 1 kg chocolate truffle for tomorrow evening, pickup. Thanks!",
     "items": [{"kind": "cake", "cake_type": "chocolate truffle", "weight": 1.0, "eggless": False}],
     "date": "tomorrow", "fulfillment": "pickup", "location": None},

    {"id": 2, "time": "09:15", "customer": "Rohit", "type": "order",
     "text": "need half kg red velvet eggless + 6 cupcakes, deliver to HSR on fri",
     "items": [{"kind": "cake", "cake_type": "red velvet", "weight": 0.5, "eggless": True},
               {"kind": "cupcake", "qty": 6}],
     "date": "fri", "fulfillment": "delivery", "location": "HSR"},

    {"id": 3, "time": "09:40", "customer": "Farhan", "type": "unclear",
     "text": "Same as last time pls"},

    {"id": 4, "time": "10:05", "customer": "Kavya", "type": "order",
     "text": "2 kg choco truffle for my son's bday tmrw, delivery to Jayanagar 4th block. also 12 brownies",
     "items": [{"kind": "cake", "cake_type": "chocolate truffle", "weight": 2.0, "eggless": False},
               {"kind": "brownie", "qty": 12}],
     "date": "tomorrow", "fulfillment": "delivery", "location": "Jayanagar 4th block"},

    {"id": 5, "time": "10:30", "customer": "Sneha", "type": "question",
     "text": "Do you do gluten free?"},

    {"id": 6, "time": "11:10", "customer": "Rohit", "type": "modify",
     "text": "sorry make the cupcakes 12 not 6",
     "item_kind": "cupcake", "new_qty": 12},

    {"id": 7, "time": "11:45", "customer": "Imran", "type": "order",
     "text": "one and a half kg red velvet, tomorrow, pickup",
     "items": [{"kind": "cake", "cake_type": "red velvet", "weight": 1.5, "eggless": False}],
     "date": "tomorrow", "fulfillment": "pickup", "location": None},

    {"id": 8, "time": "12:20", "customer": "Divya", "type": "order",
     "text": "3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala",
     "items": [{"kind": "cookie_jar", "qty": 3}, {"kind": "cupcake", "qty": 10}],
     "date": "sat", "fulfillment": "delivery", "location": "Koramangala"},

    {"id": 9, "time": "13:05", "customer": "Anjali", "type": "cancel",
     "text": "Meera cancel my order please, plans changed"},

    {"id": 10, "time": "14:30", "customer": "Kiran", "type": "order",
     "text": "1 kg chocolate cake today 7pm deliver possible?",
     "items": [{"kind": "cake", "cake_type": "chocolate truffle", "weight": 1.0, "eggless": False}],
     "date": "today", "fulfillment": "delivery", "location": None},

    {"id": 11, "time": "15:00", "customer": "Divya", "type": "order",
     "text": "3 cookie jars and 10 cupcakes. Deliver Sat to Koramangala",
     "items": [{"kind": "cookie_jar", "qty": 3}, {"kind": "cupcake", "qty": 10}],
     "date": "sat", "fulfillment": "delivery", "location": "Koramangala"},

    {"id": 12, "time": "16:10", "customer": "Kavya", "type": "payment",
     "text": "Paid 1000 advance on GPay", "amount": 1000, "method": "GPay"},
]

# ----------------------------------------------------------------------
# PRICING HELPERS
# ----------------------------------------------------------------------
def price_cake(cake_type, weight_kg, eggless):
    per_kg = CAKE_PRICE_PER_KG[cake_type] + (EGGLESS_SURCHARGE_PER_KG if eggless else 0)
    return round(per_kg * weight_kg, 2)

def price_cupcakes(qty):
    boxes, rem = divmod(qty, 6)
    return boxes * CUPCAKE_BOX6_PRICE + rem * CUPCAKE_SINGLE_PRICE

def price_brownies(qty):
    return qty * BROWNIE_PRICE

def price_cookie_jars(qty):
    return qty * COOKIE_JAR_PRICE

def describe_and_price_item(item):
    """Returns (label, amount, cake_kg_or_0)"""
    k = item["kind"]
    if k == "cake":
        amt = price_cake(item["cake_type"], item["weight"], item["eggless"])
        label = f'{item["weight"]:g}kg {item["cake_type"]}{" (eggless)" if item["eggless"] else ""}'
        return label, amt, item["weight"]
    if k == "cupcake":
        amt = price_cupcakes(item["qty"])
        return f'{item["qty"]} cupcakes', amt, 0
    if k == "brownie":
        amt = price_brownies(item["qty"])
        return f'{item["qty"]} brownies', amt, 0
    if k == "cookie_jar":
        amt = price_cookie_jars(item["qty"])
        return f'{item["qty"]} cookie jar(s)', amt, 0
    raise ValueError(f"unknown item kind {k}")

# ----------------------------------------------------------------------
# ORDER MODEL
# ----------------------------------------------------------------------
@dataclass
class Order:
    ref: str
    customer: str
    items: List[Dict]
    date_key: str
    fulfillment: str
    location: Optional[str]
    created_id: int
    status: str = "CONFIRMED"      # CONFIRMED / CANCELLED / REJECTED / PENDING_DUPLICATE
    note: str = ""
    paid: float = 0.0

    def is_repeat_customer(self):
        return self.customer.lower() in REPEAT_CUSTOMERS

    def line_items(self):
        """List of (label, amount) after repeat-customer discount."""
        disc = REPEAT_DISCOUNT if self.is_repeat_customer() else 0.0
        out = []
        for it in self.items:
            label, amt, _kg = describe_and_price_item(it)
            net = round(amt * (1 - disc), 2)
            if disc:
                label += f" (10% off)"
            out.append((label, net))
        return out

    def items_subtotal(self):
        return round(sum(a for _l, a in self.line_items()), 2)

    def cake_kg(self):
        return sum(it["weight"] for it in self.items if it["kind"] == "cake")

    def delivery_fee(self):
        if self.fulfillment == "pickup":
            return 0
        return 0 if self.items_subtotal() >= FREE_DELIVERY_THRESHOLD else DELIVERY_FEE

    def bill_total(self):
        return self.items_subtotal() + self.delivery_fee()

    def due(self):
        return round(self.bill_total() - self.paid, 2)

    def item_signature(self):
        sig = []
        for it in self.items:
            if it["kind"] == "cake":
                sig.append(("cake", it["cake_type"], it["weight"], it["eggless"]))
            else:
                sig.append((it["kind"], it.get("qty")))
        return tuple(sorted(sig))


# ----------------------------------------------------------------------
# ENGINE
# ----------------------------------------------------------------------
class BakeryEngine:
    def __init__(self):
        self.orders: Dict[str, Order] = {}
        self.replies: List[Dict] = []
        self._order_seq = 0

    def _new_ref(self):
        self._order_seq += 1
        return f"O{self._order_seq}"

    def _latest_active_order(self, customer, item_kind=None):
        candidates = [o for o in self.orders.values()
                      if o.customer == customer and o.status == "CONFIRMED"]
        if item_kind:
            candidates = [o for o in candidates if any(it["kind"] == item_kind for it in o.items)]
        if not candidates:
            return None
        return max(candidates, key=lambda o: o.created_id)

    def _notice_ok(self, date_key):
        target = DAY_NUM[date_key]
        return target > MESSAGE_DAY   # must be at least next calendar day

    def _weight_steps_ok(self, order_items):
        for it in order_items:
            if it["kind"] == "cake":
                steps = it["weight"] / CAKE_STEP_KG
                if abs(steps - round(steps)) > 1e-9:
                    return False
        return True

    def _duplicate_of(self, customer, items, date_key, fulfillment, location):
        sig = Order("tmp", customer, items, date_key, fulfillment, location, -1).item_signature()
        for o in self.orders.values():
            if (o.customer == customer and o.status == "CONFIRMED" and
                    o.date_key == date_key and o.fulfillment == fulfillment and
                    o.location == location and o.item_signature() == sig):
                return o
        return None

    def process(self, messages):
        for msg in messages:
            mtype = msg["type"]
            cust = msg["customer"]

            if mtype == "order":
                items, date_key = msg["items"], msg["date"]

                dup = self._duplicate_of(cust, items, date_key, msg["fulfillment"], msg["location"])
                if dup:
                    ref = self._new_ref()
                    o = Order(ref, cust, items, date_key, msg["fulfillment"], msg["location"],
                              msg["id"], status="PENDING_DUPLICATE",
                              note=f"Looks identical to {dup.ref} from the same customer.")
                    self.orders[ref] = o
                    self.replies.append({
                        "from": cust, "msg_id": msg["id"], "priority": "HIGH",
                        "reason": f"Possible duplicate order (same as {dup.ref})",
                        "draft": f"Hi {cust}, I already have this exact order booked ({dup.ref}). "
                                 f"Did you want to place it again (2x), or was this message a repeat by mistake?"
                    })
                    continue

                if not self._weight_steps_ok(items):
                    ref = self._new_ref()
                    o = Order(ref, cust, items, date_key, msg["fulfillment"], msg["location"],
                              msg["id"], status="REJECTED", note="Cake weight not in 0.5kg steps.")
                    self.orders[ref] = o
                    self.replies.append({
                        "from": cust, "msg_id": msg["id"], "priority": "HIGH",
                        "reason": "Cake weight must be in 0.5kg steps",
                        "draft": f"Hi {cust}, cakes are sold in steps of 0.5kg -- could you confirm the nearest weight?"
                    })
                    continue

                if not self._notice_ok(date_key):
                    ref = self._new_ref()
                    o = Order(ref, cust, items, date_key, msg["fulfillment"], msg["location"],
                              msg["id"], status="REJECTED", note="Same-day order: needs 24h notice.")
                    self.orders[ref] = o
                    self.replies.append({
                        "from": cust, "msg_id": msg["id"], "priority": "HIGH",
                        "reason": "Same-day order violates 24h notice rule",
                        "draft": f"Hi {cust}, sorry I need at least 24 hours' notice so I can't do today. "
                                 f"Earliest I can delivery/pickup is tomorrow (Thu 17) -- shall I book that instead?"
                    })
                    continue

                ref = self._new_ref()
                o = Order(ref, cust, items, date_key, msg["fulfillment"], msg["location"], msg["id"])
                self.orders[ref] = o
                self.replies.append({
                    "from": cust, "msg_id": msg["id"], "priority": "LOW",
                    "reason": "Order confirmation (courtesy)", "order_ref": ref,
                    "draft": self._confirmation_text(o)
                })

            elif mtype == "modify":
                o = self._latest_active_order(cust, msg.get("item_kind"))
                if o is None:
                    self.replies.append({
                        "from": cust, "msg_id": msg["id"], "priority": "HIGH",
                        "reason": "Change requested but no matching active order found",
                        "draft": f"Hi {cust}, I couldn't find the order you're referring to -- could you resend the details?"
                    })
                    continue
                for it in o.items:
                    if it["kind"] == msg["item_kind"]:
                        it["qty"] = msg["new_qty"]
                o.note += f" Updated {msg['item_kind']} qty to {msg['new_qty']} per msg #{msg['id']}."
                self.replies.append({
                    "from": cust, "msg_id": msg["id"], "priority": "LOW",
                    "reason": "Order updated (courtesy confirmation)", "order_ref": o.ref,
                    "draft": f"Sure {cust}, updated to {msg['new_qty']} {msg['item_kind']}s. "
                             f"{self._confirmation_text(o)}"
                })

            elif mtype == "cancel":
                o = self._latest_active_order(cust)
                if o is None:
                    self.replies.append({
                        "from": cust, "msg_id": msg["id"], "priority": "HIGH",
                        "reason": "Cancellation requested but no active order found",
                        "draft": f"Hi {cust}, I don't see an active order under your name -- could you confirm?"
                    })
                    continue
                o.status = "CANCELLED"
                o.note += " Cancelled by customer."
                self.replies.append({
                    "from": cust, "msg_id": msg["id"], "priority": "LOW",
                    "reason": "Cancellation (courtesy confirmation)",
                    "draft": f"No problem {cust}, your order ({o.ref}) is cancelled. No charge."
                })

            elif mtype == "payment":
                o = self._latest_active_order(cust)
                if o is None:
                    self.replies.append({
                        "from": cust, "msg_id": msg["id"], "priority": "HIGH",
                        "reason": "Payment received but no active order found to apply it to",
                        "draft": f"Hi {cust}, got your payment of Rs {msg['amount']} -- which order is this for?"
                    })
                    continue
                o.paid += msg["amount"]
                self.replies.append({
                    "from": cust, "msg_id": msg["id"], "priority": "LOW",
                    "reason": "Payment acknowledgement (courtesy)",
                    "draft": f"Got it {cust}, Rs {msg['amount']} received via {msg.get('method','payment')}. "
                             f"Balance due: Rs {o.due():.0f}."
                })

            elif mtype == "unclear":
                self.replies.append({
                    "from": cust, "msg_id": msg["id"], "priority": "HIGH",
                    "reason": "Order details not specified (\"same as last time\" -- no order history on file)",
                    "draft": f"Hi {cust}, could you remind me what you'd like? I don't have your last order on file yet."
                })

            elif mtype == "question":
                self.replies.append({
                    "from": cust, "msg_id": msg["id"], "priority": "MED",
                    "reason": "Customer question needs a policy answer",
                    "draft": f"Hi {cust}, I don't offer gluten-free items right now, sorry! Happy to let you know if that changes."
                })

            else:
                raise ValueError(f"unknown message type {mtype}")

        return self

    def _confirmation_text(self, o: Order):
        lines = "; ".join(f"{l} - Rs{a:.0f}" for l, a in o.line_items())
        fee = o.delivery_fee()
        feetxt = "free delivery" if (o.fulfillment == "delivery" and fee == 0) else \
                 (f"+Rs{fee} delivery" if o.fulfillment == "delivery" else "pickup, no delivery fee")
        return (f"Hi {o.customer}, confirmed: {lines}. {feetxt}. "
                f"Total Rs{o.bill_total():.0f}, for {DAY_LABEL[DAY_NUM[o.date_key]]} "
                f"({o.fulfillment}{' to ' + o.location if o.location else ''}). ({o.ref})")

    # ---------------- outputs ----------------
    def order_table(self):
        rows = []
        for o in sorted(self.orders.values(), key=lambda x: x.created_id):
            items_str = "; ".join(l for l, _a in o.line_items()) if o.items else "-"
            rows.append({
                "ref": o.ref, "customer": o.customer, "items": items_str,
                "date": DAY_LABEL[DAY_NUM[o.date_key]],
                "fulfillment": o.fulfillment + (f" ({o.location})" if o.location else ""),
                "status": o.status, "note": o.note.strip(),
            })
        return rows

    def bills_table(self):
        rows = []
        total_rev = total_paid = 0.0
        for o in sorted(self.orders.values(), key=lambda x: x.created_id):
            if o.status != "CONFIRMED":
                continue
            bill = o.bill_total()
            total_rev += bill
            total_paid += o.paid
            rows.append({
                "ref": o.ref, "customer": o.customer, "bill": bill,
                "paid": o.paid, "due": o.due(),
            })
        return rows, round(total_rev, 2), round(total_paid, 2), round(total_rev - total_paid, 2)

    def baking_plan(self):
        plan = {}
        for o in self.orders.values():
            if o.status != "CONFIRMED":
                continue
            day = DAY_NUM[o.date_key]
            plan.setdefault(day, {"cake_kg": 0.0, "cakes": [], "other": []})
            for it in o.items:
                if it["kind"] == "cake":
                    plan[day]["cake_kg"] += it["weight"]
                    plan[day]["cakes"].append(
                        f'{it["weight"]:g}kg {it["cake_type"]}{" (eggless)" if it["eggless"] else ""} - {o.customer} ({o.ref})')
                else:
                    label, _amt, _kg = describe_and_price_item(it)
                    plan[day]["other"].append(f"{label} - {o.customer} ({o.ref})")
        out = []
        for day in sorted(plan):
            p = plan[day]
            out.append({
                "date": DAY_LABEL[day], "cake_kg": round(p["cake_kg"], 2),
                "limit": MAX_CAKE_KG_PER_DAY, "within_limit": p["cake_kg"] <= MAX_CAKE_KG_PER_DAY,
                "cakes": p["cakes"], "other": p["other"],
            })
        return out

    def reply_queue(self):
        stale_reasons = {"Order confirmation (courtesy)", "Order updated (courtesy confirmation)"}
        live = []
        for r in self.replies:
            if r["reason"] in stale_reasons:
                ref = r.get("order_ref")
                if ref and self.orders[ref].status != "CONFIRMED":
                    continue  # superseded by a later cancel/etc -- no need to send
            live.append(r)
        order_pri = {"HIGH": 0, "MED": 1, "LOW": 2}
        return sorted(live, key=lambda r: (order_pri[r["priority"]], r["msg_id"]))


# ----------------------------------------------------------------------
# PRINT HELPERS
# ----------------------------------------------------------------------
def hr(w=100):
    print("-" * w)

def run_and_print():
    engine = BakeryEngine().process(MESSAGES)

    print("\n=== 1. ORDER TABLE ===")
    hr()
    for r in engine.order_table():
        print(f"[{r['ref']}] {r['customer']:8} | {r['items']:70} | {r['date']:11} | "
              f"{r['fulfillment']:22} | {r['status']}")
        if r["note"]:
            print(f"        note: {r['note']}")
    hr()

    print("\n=== 2. BILLS & DUES ===")
    hr()
    rows, total_rev, total_paid, total_due = engine.bills_table()
    for r in rows:
        print(f"[{r['ref']}] {r['customer']:8} | Bill: Rs{r['bill']:>7.0f} | Paid: Rs{r['paid']:>6.0f} | Due: Rs{r['due']:>7.0f}")
    hr()
    print(f"TOTAL REVENUE (confirmed orders): Rs {total_rev:.0f}")
    print(f"TOTAL COLLECTED:                  Rs {total_paid:.0f}")
    print(f"TOTAL DUE:                         Rs {total_due:.0f}")
    hr()

    print("\n=== 3. BAKING PLAN (4kg cake/day limit) ===")
    hr()
    for d in engine.baking_plan():
        status = "OK" if d["within_limit"] else "OVER LIMIT!"
        print(f"{d['date']}: cake = {d['cake_kg']:g}kg / {d['limit']:g}kg  [{status}]")
        for c in d["cakes"]:
            print(f"    cake  - {c}")
        for o in d["other"]:
            print(f"    other - {o}")
    hr()

    print("\n=== 4. REPLIES NEEDED ===")
    hr()
    for r in engine.reply_queue():
        print(f"(#{r['msg_id']}) {r['from']:8} [{r['priority']:4}] {r['reason']}")
        print(f"    draft: {r['draft']}")
    hr()

    # dump machine-readable copy for the dashboard / next run
    data = {
        "orders": engine.order_table(),
        "bills": {"rows": rows, "total_revenue": total_rev, "total_paid": total_paid, "total_due": total_due},
        "baking_plan": engine.baking_plan(),
        "replies": engine.reply_queue(),
    }
    with open("output.json", "w") as f:
        json.dump(data, f, indent=2)
    print("\nSaved machine-readable snapshot to output.json")


if __name__ == "__main__":
    run_and_print()
