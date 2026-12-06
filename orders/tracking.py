"""The demo delivery map on the order page.

Nothing here is real tracking. There is no courier and no geocoding: the
map is one made-up town, the same for every order, and each order gets
its own route through it, picked from its id. The truck's place on the
route comes from the order's status and the time since it was placed.

Everything is worked out on a flat "plan" of the town, 360 by 360 units,
x to the right and y towards us. The template turns the plan into an
isometric picture with one SVG matrix, the same projection as iso.js:
a plan point (x, y) lands on the screen at ((x - y) * 0.866, (x + y) / 2).
"""

import math
import random
from datetime import timedelta

from django.utils import timezone

from .models import Order

SIZE = 360            # the plan is SIZE x SIZE units
STREETS = range(30, SIZE, 60)  # the streets run along x and y at 30, 90, ... 330
HALF_STREET = 7       # half the width of a street
RIVER_ROW = 2         # the row of blocks between streets 150 and 210 is the river
PARK = (3, 3)         # the column and row of the park block
WAREHOUSE = (90, 270)  # where every route starts: the street in front of the warehouse

# A shipped order is shown as two days on the road.
DEMO_DELIVERY = timedelta(hours=48)


def screen(x, y):
    """The screen point of a plan point (the projection of iso.js)."""
    return round((x - y) * 0.866, 1), round((x + y) * 0.5, 1)


def _below(point, gap, left=0):
    """A screen point moved down by gap units (and left by "left")."""
    return point[0] - left, point[1] + gap


def points(path):
    """A list of plan points as the text of an SVG points attribute."""
    return " ".join(f"{x:g},{y:g}" for x, y in path)


def route_for(order_id):
    """The route of an order: a list of plan points along the streets.

    random.Random(order_id) gives the same "random" numbers every time
    for the same id, so an order keeps its route on every visit while two
    orders usually get different ones. The route bends twice, either
    across, up, across or up, across, up, and always ends at a street
    corner in the far part of town.
    """
    rng = random.Random(order_id)
    start_x, start_y = WAREHOUSE
    end = (rng.choice([270, 330]), rng.choice([30, 90]))
    if rng.random() < 0.5:
        turn = rng.choice([150, 210])  # the street where it turns up
        path = [WAREHOUSE, (turn, start_y), (turn, end[1]), end]
    else:
        turn = rng.choice([150, 210])  # the street where it turns across
        path = [WAREHOUSE, (start_x, turn), (end[0], turn), end]
    # Drop a point that lies on a straight line (when the turn and the
    # end share a street), so every point left is a real corner.
    return [p for i, p in enumerate(path) if i in (0, len(path) - 1) or
            not _straight(path[i - 1], p, path[i + 1])]


def _straight(a, b, c):
    """True when b is on the straight line from a to c."""
    return (a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1])


def split(path, progress):
    """Cut a route at a fraction of its length.

    Returns (the part already driven, the part still to go, the point
    where the truck is). The streets are straight, so a corner-to-corner
    walk adding up lengths is enough.
    """
    lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
    left = sum(lengths) * progress
    done = [path[0]]
    for (a, b), length in zip(zip(path, path[1:]), lengths):
        if left <= length:
            t = left / length if length else 0
            here = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            return done + [here], [here] + path[len(done):], here
        left -= length
        done.append(b)
    return path, [path[-1]], path[-1]


def stage(order, now=None):
    """Where the order is: a stage name, the progress (0 to 1) and the ETA.

    - pending (paid, not shipped yet): at the warehouse, progress 0;
    - shipped: on the road, the time since the order was placed over the
      demo delivery time, kept between 8% and 92% so it never looks
      parked at either end;
    - delivered: at the door, progress 1.
    A cancelled order is never delivered, so it has no map: None.
    """
    now = now or timezone.now()
    eta = order.created_at + DEMO_DELIVERY
    if order.status == Order.Status.PENDING:
        return "processing", 0.0, eta
    if order.status == Order.Status.SHIPPED:
        elapsed = (now - order.created_at) / DEMO_DELIVERY
        return "shipped", min(0.92, max(0.08, elapsed)), eta
    if order.status == Order.Status.DELIVERED:
        return "delivered", 1.0, None
    return None


def destination(order):
    """The words for the delivery address: "City, Country", or what there is."""
    parts = [order.shipping_city.strip(), order.get_shipping_country_display()]
    return ", ".join(part for part in parts if part) or "your address"


def town():
    """The town itself, the same for every order: blocks, lots and the park.

    Each block is a square between four streets. Some are split into two
    lots by a line, to look like separate buildings. Its own fixed seed
    keeps the town the same on every page.
    """
    rng = random.Random(4162)
    blocks, lots = [], []
    for col, x in enumerate(STREETS[:-1]):
        for row, y in enumerate(STREETS[:-1]):
            if row == RIVER_ROW or (col, row) == PARK:
                continue
            x0, y0 = x + HALF_STREET, y + HALF_STREET
            x1, y1 = x + 60 - HALF_STREET, y + 60 - HALF_STREET
            blocks.append({"x": x0, "y": y0, "size": x1 - x0})
            cut = rng.choice([None, 0.4, 0.5, 0.6])
            if cut and rng.random() < 0.5:
                lots.append((x0 + (x1 - x0) * cut, y0, x0 + (x1 - x0) * cut, y1))
            elif cut:
                lots.append((x0, y0 + (y1 - y0) * cut, x1, y0 + (y1 - y0) * cut))
    park_x, park_y = STREETS[PARK[0]] + HALF_STREET, STREETS[PARK[1]] + HALF_STREET
    trees = [(park_x + 8 + rng.random() * 30, park_y + 8 + rng.random() * 30) for _ in range(7)]
    return {"blocks": blocks, "lots": lots, "trees": trees,
            "park": {"x": park_x, "y": park_y, "size": 60 - 2 * HALF_STREET}}


def river():
    """The river along its row of the plan, its banks gently wavy, as a path."""
    top = STREETS[RIVER_ROW] + HALF_STREET + 2
    bottom = STREETS[RIVER_ROW + 1] - HALF_STREET - 2
    xs = range(-20, SIZE + 21, 20)
    upper = [(x, top + 3 * math.sin(x / 40)) for x in xs]
    lower = [(x, bottom + 3 * math.sin(x / 40 + 1.5)) for x in reversed(xs)]
    return "M" + " L".join(f"{x:g},{y:.1f}" for x, y in upper + lower) + "Z"


def delivery_map(order, now=None):
    """Everything the template needs to draw the map, or None for no map."""
    where = stage(order, now)
    if where is None:
        return None
    name, progress, eta = where
    route = route_for(order.pk)
    done, todo, truck = split(route, progress)
    to = destination(order)
    percent = round(progress * 100)
    words = {
        "processing": f"Your order is being packed at the Stagger warehouse, ready to go to {to}.",
        "shipped": f"Your order is on its way to {to}, about {percent}% of the route driven.",
        "delivered": f"Your order was delivered to {to}.",
    }[name]
    return {
        "stage": name,
        "progress": progress,
        "eta": eta,
        "destination": to,
        "label": f"Demo delivery map. {words}",
        "route": points(route),
        "done": points(done),
        "todo": points(todo),
        "start": route[0],
        "end": route[-1],
        "truck": truck,
        # Where the name tags of the two ends go: a little below each end.
        "start_tag": _below(screen(*route[0]), 30),
        # The house stands just below the end, so its tag ends left of it.
        "end_tag": _below(screen(*route[-1]), 30, left=24),
        "river": river(),
        "bridges": [x - HALF_STREET for x in STREETS],
        **town(),
    }
