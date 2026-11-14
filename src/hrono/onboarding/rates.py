"""How many calls each stage makes per unit of work, and what a call bills.

A first build is priced from the shape of an earlier one: this tree's own
ledger when it has one (`measured`), else the ratios baked below, which were
measured with the same function on real builds through claude-code. A range
comes from two shapes, never from one guessed spread: the plain trees
(lookups off) from streamlink and requests, the lookup trees from webERP.

Per unit: condense per section (packed, about 5 sections a call), brief per
leaf topic (a lookup brief is asked again for a connection it never searched,
so about 2 per leaf), brief-upper per topic above the leaves, insights and
judge per leaf.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, replace

ROLES = ("condense", "brief", "brief-upper", "insights", "judge")
# the stage a role's calls are counted against
UNIT = {
    "condense": "section",
    "brief": "leaf",
    "brief-upper": "upper",
    "insights": "leaf",
    "judge": "leaf",
}


@dataclass(frozen=True)
class Rate:
    """What one call of a role bills, a mean over the ledger's calls."""

    input: int
    output: int
    cache_read: int
    cache_write: int
    seconds: float


@dataclass(frozen=True)
class Shape:
    """Calls per unit of work, and the tokens each role's call bills."""

    sections_per_leaf: float
    # topics above the leaves, per leaf
    uppers: float
    calls: dict[str, float]
    rates: dict[str, Rate]

    def blend(self, other: Shape) -> Shape:
        """The midpoint of two shapes, for the point a range is drawn around."""
        return Shape(
            (self.sections_per_leaf + other.sections_per_leaf) / 2,
            (self.uppers + other.uppers) / 2,
            {
                role: (self.calls[role] + other.calls[role]) / 2
                for role in self.calls.keys() & other.calls.keys()
            },
            {
                role: _mean(self.rates[role], other.rates[role])
                for role in self.rates.keys() & other.rates.keys()
            },
        )

    def under(self, shipped: Shape) -> Shape:
        """This shape, with a role it never ran taken from ``shipped``."""
        return Shape(
            self.sections_per_leaf,
            self.uppers,
            {**shipped.calls, **self.calls},
            {**shipped.rates, **self.rates},
        )

    def only(self, roles: tuple[str, ...]) -> Shape:
        return replace(
            self,
            calls={r: n for r, n in self.calls.items() if r in roles},
            rates={r: n for r, n in self.rates.items() if r in roles},
        )


def _mean(a: Rate, b: Rate) -> Rate:
    return Rate(
        round((a.input + b.input) / 2),
        round((a.output + b.output) / 2),
        round((a.cache_read + b.cache_read) / 2),
        round((a.cache_write + b.cache_write) / 2),
        (a.seconds + b.seconds) / 2,
    )


def _ledger(conn: sqlite3.Connection, tree: str) -> list[sqlite3.Row]:
    """The tree's calls, one row per role.

    ``built`` counts the calls of the tree's builds (its ``maintain`` jobs)
    only: a sync, an upgrade or a re-brief calls the models again for the
    same sections, so counting them in made the calls per unit, and with it
    every estimate, rise with each sync. The tokens a call bills are the mean
    of every call, whichever job made it.

    A run is tied to its tree through its job, and a job is swept after 30
    days. A call that lost that tie says neither whose it is nor which job
    made it, so a swept tree has no ledger and the shipped ratios stand in.
    """
    marks = ", ".join("?" * len(ROLES))
    return conn.execute(
        "SELECT c.role AS role, COUNT(*) AS n, "  # noqa: S608
        "SUM(j.op = 'maintain') AS built, "
        "SUM(c.input_tokens IS NOT NULL) AS told, "
        "COALESCE(SUM(c.input_tokens), 0) AS i, "
        "COALESCE(SUM(c.output_tokens), 0) AS o, "
        "COALESCE(SUM(c.cache_read_tokens), 0) AS r, "
        "COALESCE(SUM(c.cache_creation_tokens), 0) AS w, "
        "SUM(c.duration_ms) AS ms FROM llm_calls c "
        "JOIN jobs j ON j.id = c.run_id WHERE j.tree = ? AND c.ok = 1 "
        f"AND c.role IN ({marks}) GROUP BY c.role",
        (tree, *ROLES),
    ).fetchall()


def measured(conn: sqlite3.Connection, tree: str) -> Shape | None:
    """The shape of the work this tree's own ledger shows, or None.

    None while the tree has no leaf, or no condense or brief call recorded
    under it (a ledger from before runs were tied to a tree).
    """
    levels = dict(
        conn.execute(
            "SELECT level, COUNT(*) FROM nodes WHERE tree = ? GROUP BY level",
            (tree,),
        ).fetchall()
    )
    sections = conn.execute(
        "SELECT COUNT(DISTINCT m.section_id) FROM node_members m "
        "JOIN nodes n ON n.id = m.node_id WHERE n.tree = ?",
        (tree,),
    ).fetchone()[0]
    leaves = levels.get(0, 0)
    if not leaves or not sections:
        return None
    units = {
        "section": sections,
        "leaf": leaves,
        "upper": max(sum(n for lv, n in levels.items() if lv > 0), 1),
    }
    calls: dict[str, float] = {}
    rates: dict[str, Rate] = {}
    for row in _ledger(conn, tree):
        role = str(row["role"])
        if row["built"]:
            calls[role] = row["built"] / units[UNIT[role]]
        if row["told"]:
            told = row["told"]
            rates[role] = Rate(
                round(row["i"] / told),
                round(row["o"] / told),
                round(row["r"] / told),
                round(row["w"] / told),
                row["ms"] / row["n"] / 1000,
            )
    if "condense" not in calls or "brief" not in calls:
        return None
    return Shape(sections / leaves, units["upper"] / leaves, calls, rates)


# Measured with `measured` on real builds through claude-code (2026-10 bench
# and 2026-11 webERP). Plain trees: streamlink and requests, lookups off.
STREAMLINK = Shape(
    17.53,
    0.102,
    {
        "brief": 1.0,
        "brief-upper": 1.0,
        "condense": 0.1595,
    },
    {
        "brief": Rate(2, 2548, 10047, 9502, 17.9),
        "brief-upper": Rate(2, 5388, 10047, 32141, 33.1),
        "condense": Rate(10, 2921, 11569, 11432, 32.8),
    },
)

REQUESTS = Shape(
    18.89,
    0.111,
    {
        "brief": 1.0,
        "brief-upper": 1.0,
        "condense": 0.1529,
    },
    {
        "brief": Rate(2, 2520, 10047, 8842, 19.4),
        "brief-upper": Rate(2, 2621, 10047, 26380, 19.8),
        "condense": Rate(10, 2635, 11569, 11436, 29.0),
    },
)

WEBERP = Shape(
    15.17,
    0.0455,
    {
        "brief": 1.8864,
        "brief-upper": 1.0,
        "condense": 0.1762,
        "insights": 0.0455,
    },
    {
        "brief": Rate(7, 8812, 48510, 27032, 56.4),
        "brief-upper": Rate(2, 4268, 0, 195874, 33.7),
        "condense": Rate(76, 3466, 0, 15046, 44.2),
        "insights": Rate(17, 9495, 498614, 45604, 85.4),
    },
)

JUDGE = Shape(
    14.67,
    0.0,
    {
        "judge": 1.0,  # a verdict per leaf a sync may judge
    },
    {
        "judge": Rate(75, 117, 6884, 3442, 4.1),
    },
)

# webERP held lookups on and asked 1.89 briefs a leaf. The rule E072 ticket 1
# set (ask again only for a connection never searched) sends back 54 of its
# 132 stored briefs, so a leaf is asked 1.41 times; the measured shape is the
# high end of the range, that the low end.
WEBERP_LOW = replace(WEBERP, calls={**WEBERP.calls, "brief": 1.41})


def complete(shape: Shape) -> Shape:
    """A shape with the roles it never ran (insights, judge) from others."""
    return shape.under(WEBERP.only(("insights",))).under(JUDGE)


def shipped(lookups: bool) -> tuple[Shape, Shape]:
    """The low and high shape of a tree nobody has built yet."""
    if lookups:
        return complete(WEBERP_LOW), complete(WEBERP)
    return complete(REQUESTS), complete(STREAMLINK)
