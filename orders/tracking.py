"""The demo delivery path on the order page.

Nothing here is real tracking: there is no courier. The page shows the
steps an order goes through, from the warehouse to the door, and which of
them are done. That comes from the order's real status and the time since
it was placed:

- pending (paid, not shipped yet) moves through the first five steps as
  time passes, up to "Packed";
- shipped is at "Handed to courier", then "Out for delivery" once a day
  and a half has gone by;
- delivered has every step done;
- cancelled stops where a pending order would be, and moves no further.

Each step has a demo time: the time the order was placed plus that step's
offset below. If the real status is ahead of the clock (an order marked
shipped a minute after it was placed), the times of the steps done so far
are squeezed into the time that has really passed, so no step is ever
dated in the future.
"""

from datetime import timedelta

from django.utils import timezone

from .models import Order

# (key, label, offset after the order was placed) for every step, in order.
STEPS = [
    ("placed", "Order placed", timedelta(0)),
    ("paid", "Payment confirmed", timedelta(minutes=1)),
    ("fulfilment", "Fulfilment started", timedelta(hours=1)),
    ("slip", "Packing slip printed", timedelta(hours=2)),
    ("packed", "Packed", timedelta(hours=4)),
    ("courier", "Handed to courier", timedelta(hours=8)),
    ("out", "Out for delivery", timedelta(hours=36)),
    ("delivered", "Delivered", timedelta(hours=48)),
]

# A shipped order is shown as two days on the road.
DEMO_DELIVERY = STEPS[-1][2]

# The furthest steps (as indexes into STEPS) each status can reach:
# (at least, at most). The clock picks a step in between.
REACH = {
    Order.Status.PENDING: (0, 4),
    Order.Status.CANCELLED: (0, 4),
    Order.Status.SHIPPED: (5, 6),
    Order.Status.DELIVERED: (7, 7),
}


def current_step(order, now):
    """The index of the step the order has reached, from status and clock."""
    elapsed = now - order.created_at
    by_clock = max((i for i, (_, _, offset) in enumerate(STEPS) if offset <= elapsed), default=0)
    low, high = REACH.get(order.status, (0, 0))
    return min(high, max(low, by_clock))


def stage(order, now=None):
    """The stage an order is at: the one place its status chip is named.

    Every page that shows an order's status (the order page, the list of
    orders, the account dashboard) shows this, and the delivery path marks
    the same step as current, so the chip and the path cannot disagree.
    A cancelled order is "Cancelled", where the path stops.
    """
    now = now or timezone.now()
    index = current_step(order, now)
    key, label, _ = STEPS[index]
    if order.status == Order.Status.CANCELLED:
        key, label = "cancelled", "Cancelled"
    return {"index": index, "key": key, "label": label}


def step_times(order, current, now):
    """The demo time of each step up to the current one.

    A step's time is the placing time plus its offset, squeezed if the
    current step's offset is more than the time that has passed.
    """
    elapsed = now - order.created_at
    last = STEPS[current][2]
    scale = min(1, elapsed / last) if last else 1
    return [order.created_at + offset * scale for _, _, offset in STEPS[:current + 1]]


def destination(order):
    """The words for the delivery address: "City, Country", or what there is."""
    parts = [order.shipping_city.strip(), order.get_shipping_country_display()]
    return ", ".join(part for part in parts if part) or "your address"


def delivery_path(order, now=None):
    """Everything the template needs to draw the path of an order.

    The steps come back as a list of dicts with the key, the label, the
    state ("done", "current" or "upcoming") and, when reached, the time.
    """
    now = now or timezone.now()
    at = stage(order, now)
    current = at["index"]
    times = step_times(order, current, now)
    cancelled = order.status == Order.Status.CANCELLED
    steps = []
    for i, (key, label, _) in enumerate(STEPS):
        state = "done" if i < current else "current" if i == current else "upcoming"
        steps.append({"key": key, "label": label, "state": state,
                      "time": times[i] if i <= current else None})
    to = destination(order)
    if cancelled:
        summary = "Cancelled, the order will not be sent"
    elif order.status == Order.Status.DELIVERED:
        summary = f"Delivered to {to}"
    elif order.status == Order.Status.SHIPPED:
        summary = f"On the road to {to}"
    else:
        summary = "Being prepared at the Stagger warehouse"
    eta = None
    if order.status in (Order.Status.PENDING, Order.Status.SHIPPED):
        eta = order.created_at + DEMO_DELIVERY
    return {
        "steps": steps,
        "current": current,
        "stage": at,
        "cancelled": cancelled,
        "summary": summary,
        "eta": eta,
        "destination": to,
    }
