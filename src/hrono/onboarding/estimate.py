"""What a first build would cost, said before it starts.

An ESTIMATE, and it says what it rests on. The only thing known exactly is how
many sections the files cut into — counted by the same cut a split stores
(`split_op.sections_of`). Everything else is a per-call size and time that was
MEASURED on real builds and is baked below: no install has a history to
project from before its first build, and an invented number shown to someone
deciding whether to spend is worse than none.

Money is the usage price table applied to those tokens, and keeps its two
kinds apart: a metered provider's figure is what the build would be billed, a
subscription's is the API-equivalent estimate and is never called spend.
"""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass, replace
from pathlib import Path

from hrono.ingest.filter import ingestable
from hrono.ingest.split import structure
from hrono.ingest.split_op import sections_of
from hrono.llm.client import LLMError
from hrono.onboarding import rates
from hrono.onboarding.rates import Shape
from hrono.registry import store
from hrono.registry.collections.trees import looks_up, scoped_sources
from hrono.summarize.resolve import resolve_prompt, resolve_text_model
from hrono.usage.prices import from_config, price_for
from hrono.usage.rollup import SUBSCRIPTION

# Bytes of code or prose per token.
BYTES_PER_TOKEN = 3.5
# Tokens the model WRITES per call, by how the provider is reached, for a
# metered API: it bills what is written, which is the text's own length at
# BYTES_PER_TOKEN. Through claude-code the tokens a call bills are measured per
# role (`rates`), including the work the answer does not show.
WRITTEN = {"condense": 220, "brief": 1670, "brief-upper": 1670}
# What a condensation and a brief read as when a brief is written from them.
TEXT = {"condense": 220, "brief": 1670}
# A claude-code call carries a fixed harness prompt, billed as cache:
# read at the cache rate, plus the part written fresh.
HARNESS_READ = 11000
HARNESS_WRITE = 3000
# Seconds one metered call takes: a second and a half, then 80 tokens a second.
API_LATENCY = 1.5
API_TOKENS_PER_SECOND = 80
# Fetching, splitting, embedding and grouping, which call no model.
FIXED_SECONDS = 40
SECONDS_PER_SECTION = 0.5
# Bytes of a section when only their number is known (a sync's new sections).
SECTION_BYTES = 3500
# The money range around a point: a tree's own ledger measured THIS tree, so
# it is narrow; two measured trees (or one) bracket a tree nobody has built.
OWN_SPREAD = (0.8, 1.2)
SHIPPED_SPREAD = (0.9, 1.1)

ROLES = ("condense", "brief", "brief-upper")


@dataclass(frozen=True)
class Stage:
    role: str
    model: str
    upstream: str
    provider: str
    calls: int
    input: int
    output: int
    seconds: float
    usd: float | None
    low: float | None = None
    high: float | None = None

    @property
    def subscription(self) -> bool:
        return self.provider in SUBSCRIPTION


@dataclass(frozen=True)
class Cut:
    """What a set of sources' files cut into."""

    files: int
    sections: int
    bytes: int


@dataclass(frozen=True)
class Estimate:
    cut: Cut
    stages: tuple[Stage, ...]
    basis: str
    # "build" for a tree from nothing; "sync" for sections added to a built one
    kind: str = "build"
    origin: str = "plain"
    per_topic: int = 0
    asks: float = 1.0
    # topics a sync's high end judges and briefs again
    rewrites: int = 0
    # a metered lookups tree: its lookup turns are not in the price
    lookups_uncounted: bool = False

    @property
    def sections(self) -> int:
        return self.cut.sections

    @property
    def calls(self) -> int:
        return sum(stage.calls for stage in self.stages)

    @property
    def input(self) -> int:
        return sum(stage.input for stage in self.stages)

    @property
    def output(self) -> int:
        return sum(stage.output for stage in self.stages)

    @property
    def seconds(self) -> float:
        """Model time plus the work that calls no model."""
        model = sum(stage.seconds for stage in self.stages)
        if self.kind == "sync" and not self.cut.sections:
            return (
                model  # a sync told of nothing new fetches and embeds nothing
            )
        return model + FIXED_SECONDS + SECONDS_PER_SECTION * self.cut.sections

    @property
    def metered(self) -> float | None:
        """What a metered provider would bill; None when a price is unknown."""
        return _money([s for s in self.stages if not s.subscription])

    @property
    def subscription(self) -> float | None:
        """The API-equivalent of the subscription's calls; never spend."""
        return _money([s for s in self.stages if s.subscription])

    @property
    def metered_range(self) -> tuple[float, float] | None:
        return _span([s for s in self.stages if not s.subscription])

    @property
    def subscription_range(self) -> tuple[float, float] | None:
        return _span([s for s in self.stages if s.subscription])

    def as_json(self) -> dict[str, object]:
        """The figures `GET /trees/{name}/estimate` returns."""
        return {
            "kind": self.kind,
            "sections": self.sections,
            "calls": self.calls,
            "tokens": {"input": self.input, "output": self.output},
            "seconds": round(self.seconds),
            "metered": _priced(self.billed, self.metered, self.metered_range),
            "subscription": _priced(
                self.subscribed, self.subscription, self.subscription_range
            ),
            "unpriced": list(self.unpriced),
            "stages": [
                {
                    "role": s.role,
                    "model": s.upstream,
                    "calls": s.calls,
                    "input": s.input,
                    "output": s.output,
                }
                for s in self.stages
            ],
            "basis": self.basis,
        }

    @property
    def billed(self) -> bool:
        return any(not s.subscription for s in self.stages)

    @property
    def subscribed(self) -> bool:
        return any(s.subscription for s in self.stages)

    @property
    def unpriced(self) -> tuple[str, ...]:
        return tuple(sorted({s.upstream for s in self.stages if s.usd is None}))


def cut(caches: list[tuple[Path, dict[str, object] | None]]) -> Cut:
    """Count the sections the ingestable files of each cache are cut into."""
    files = sections = size = 0
    for cache, filter_config in caches:
        for path in ingestable(cache, filter_config):
            raw = (cache / path).read_bytes()
            made = sections_of(structure(Path(path), raw), path, raw)
            files += 1
            sections += len(made)
            size += len(raw)
    return Cut(files, sections, size)


@dataclass(frozen=True)
class _Basis:
    shapes: tuple[Shape, Shape]
    spread: tuple[float, float]
    origin: str  # LEDGER, LOOKUPS or PLAIN
    per_topic: int
    asks: float


LEDGER = "ledger"
LOOKUPS = "lookups"
PLAIN = "plain"
# the words of each origin; the page says the same in the reader's language
ORIGINS = {
    LEDGER: "calls and tokens per stage from this tree's own ledger "
    "({asks:.1f} brief calls a topic, about {per_topic} sections a topic)",
    LOOKUPS: "calls and tokens per stage from a measured build of a tree with "
    "lookups (webERP; about {per_topic} sections a topic); the number of "
    "topics, and so of briefs, is the loosest part",
    PLAIN: "calls and tokens per stage from measured builds of two "
    "repositories (requests and streamlink; about {per_topic} sections a "
    "topic); the number of topics, and so of briefs, is the loosest part",
}


def _shapes(conn: sqlite3.Connection, tree: str | None) -> _Basis:
    """This tree's own ledger when it has one, else the shipped ratios."""
    own = None if tree is None else rates.measured(conn, tree)
    lookups = tree is not None and looks_up(conn, tree)
    if own is not None:
        shape = rates.complete(own)
        return _Basis(
            (shape, shape),
            OWN_SPREAD,
            LEDGER,
            round(own.sections_per_leaf),
            own.calls["brief"],
        )
    low, high = rates.shipped(lookups)
    return _Basis(
        (low, high),
        SHIPPED_SPREAD,
        LOOKUPS if lookups else PLAIN,
        round(high.sections_per_leaf),
        high.calls["brief"],
    )


def estimate(
    conn: sqlite3.Connection,
    found: Cut,
    width: int,
    tree: str | None = None,
) -> Estimate:
    """The calls, tokens, time and money of building ``found`` from nothing.

    ``tree`` names the tree it is for: its ledger prices it when it has one,
    and its lookups and insights settings say which stages run.
    """
    basis = _shapes(conn, tree)
    insights = _insights_on(conn, tree)
    scenarios = [
        _stages(conn, found, width, shape, insights) for shape in basis.shapes
    ]
    stages = _merge(scenarios, basis.spread)
    uncounted = _uncounted(conn, tree, stages)
    return Estimate(
        found,
        stages,
        _said(found, basis, 0, uncounted),
        origin=basis.origin,
        per_topic=basis.per_topic,
        asks=basis.asks,
        lookups_uncounted=uncounted,
    )


@dataclass(frozen=True)
class Sized:
    """A tree's build estimate, and the sources it could not count."""

    estimate: Estimate | None
    unread: tuple[str, ...]  # git sources not fetched yet
    elsewhere: tuple[str, ...]  # sources only git can be sized from here


def for_tree(
    conn: sqlite3.Connection,
    tree: str,
    cache_root: Path | None,
    width: int,
) -> Sized:
    """What building ``tree`` from its fetched git sources would cost.

    The Set up page and `GET /trees/{name}/estimate` both read this, so they
    print the same figures.
    """
    caches: list[tuple[Path, dict[str, object] | None]] = []
    unread, elsewhere = [], []
    for name in scoped_sources(conn, tree):
        row = store.get(conn, "sources", name)
        config = {} if row is None else json.loads(row["config"])
        cache = None if cache_root is None else cache_root / name
        if str(config.get("type")) != "git":
            elsewhere.append(name)
        elif cache is None or not cache.exists():
            unread.append(name)
        else:
            filtered = config.get("filter")
            caches.append(
                (cache, filtered if isinstance(filtered, dict) else None)
            )
    found = estimate(conn, cut(caches), width, tree=tree) if caches else None
    return Sized(found, tuple(unread), tuple(elsewhere))


def sync(
    conn: sqlite3.Connection, tree: str, sections: int, width: int
) -> Estimate:
    """What placing ``sections`` new sections into a built ``tree`` costs.

    The low end is the new sections built as a tree of their own would be.
    The high end adds what a sync that places them badly does: every topic
    judged and its brief written again: the threads sync wrote 384 briefs
    over 132 topics, one more pass of a build's 1.9 a topic on top of the new
    ones. A topic judged `none` or `mechanical` keeps its brief and costs its
    judge call only, so those verdicts only lower the figure: it is the cost
    when every verdict is `minor` or `major`.
    """
    found = Cut(0, max(sections, 0), max(sections, 0) * SECTION_BYTES)
    basis = _shapes(conn, tree)
    insights = _insights_on(conn, tree)
    leaves = int(
        conn.execute(
            "SELECT COUNT(*) FROM nodes WHERE tree = ? AND level = 0", (tree,)
        ).fetchone()[0]
    )
    shape = basis.shapes[1]
    plain = _stages(conn, found, width, shape, insights)
    # a sync told of nothing new places nothing and judges nothing again
    again = (
        {"brief": round(leaves * shape.calls["brief"]), "judge": leaves}
        if sections
        else {}
    )
    worst = _stages(conn, found, width, shape, insights, extra=again)
    # a sync that is told of nothing new is a quiet one: it makes no call,
    # and that is the figure; the topics judged again are its high end only
    stages = _merge(
        [plain, worst], basis.spread, expected=0 if not sections else None
    )
    uncounted = _uncounted(conn, tree, stages)
    return Estimate(
        found,
        stages,
        _said(found, basis, leaves if sections else 0, uncounted),
        kind="sync",
        origin=basis.origin,
        per_topic=basis.per_topic,
        asks=basis.asks,
        rewrites=leaves if sections else 0,
        lookups_uncounted=uncounted,
    )


def _uncounted(
    conn: sqlite3.Connection, tree: str, stages: tuple[Stage, ...]
) -> bool:
    """Whether a lookups tree's briefs are billed per token here.

    A metered brief is priced as one call that reads its sections and writes
    its text. A lookups brief also takes turns that each re-send the
    conversation, and those are not in that price (a subscription's rates are
    measured, so they are).
    """
    return bool(
        tree
        and looks_up(conn, tree)
        and any(s.role == "brief" and not s.subscription for s in stages)
    )


NOT_COUNTED = (
    "lookup turns are not counted in the price of the briefs billed per token"
)


def _said(
    found: Cut, basis: _Basis, rewrites: int, uncounted: bool = False
) -> str:
    where = f"counted from {found.files} files" if found.files else "reported"
    unit = "section" if found.sections == 1 else "sections"
    said = f"{found.sections} {unit} {where}; " + ORIGINS[basis.origin].format(
        per_topic=basis.per_topic, asks=basis.asks
    )
    if uncounted:
        said += "; " + NOT_COUNTED
    if rewrites:
        said += (
            f"; the high end counts {rewrites} topics judged and their "
            "briefs written again (a topic judged none keeps its brief and "
            "costs its judge call only)"
        )
    return said


def insights_stage(
    conn: sqlite3.Connection, tree: str, calls: int
) -> Stage | None:
    """What ``calls`` insights calls cost, priced as a build prices them: from
    the tree's own ledger when it has one. None when no model has the role."""
    try:
        return _stage(
            conn, "insights", _Work(calls, 0), 1, _shapes(conn, tree).shapes[1]
        )
    except LLMError:
        return None


def _insights_on(conn: sqlite3.Connection, tree: str | None) -> bool:
    row = None if tree is None else store.get(conn, "trees", tree)
    return bool(row is not None and json.loads(row["config"]).get("insights"))


def _stages(
    conn: sqlite3.Connection,
    found: Cut,
    width: int,
    shape: Shape,
    insights: bool,
    extra: dict[str, int] | None = None,
) -> tuple[Stage, ...]:
    """The stages one shape of work makes; ``extra`` adds calls to a role."""
    plan = _plan(found, shape)
    for role, calls in (extra or {}).items():
        was = plan.get(role, _Work(0, 0))
        plan[role] = replace(was, calls=was.calls + calls)
    roles = [
        *ROLES,
        *(["insights"] if insights else []),
        *(["judge"] if "judge" in plan else []),
    ]
    made = []
    for role in roles:
        try:
            made.append(_stage(conn, role, plan[role], width, shape))
        except LLMError:
            if role not in ("insights", "judge"):
                raise
    return tuple(made)


@dataclass(frozen=True)
class _Work:
    """One role's calls, the content each reads, and the units each writes."""

    calls: int
    content: int
    written: float = 1.0


def _plan(found: Cut, shape: Shape) -> dict[str, _Work]:
    """Per role: its calls and what each reads and writes."""
    if not found.sections:  # nothing to place or write: no leaf, no call
        return {
            role: _Work(0, 0)
            for role in ("condense", "brief", "brief-upper", "insights")
        }
    sections = found.sections
    leaves = max(1, round(sections / shape.sections_per_leaf))
    upper = 0 if leaves == 1 else max(1, round(leaves * shape.uppers))
    calls = shape.calls
    packs = max(math.ceil(found.sections * calls["condense"]), 1)
    # a call condenses a pack of sections: it reads and writes all of them
    per_pack = sections / packs
    return {
        "condense": _Work(
            math.ceil(found.sections * calls["condense"]),
            round(found.bytes / sections / BYTES_PER_TOKEN * per_pack),
            per_pack,
        ),
        "brief": _Work(
            round(leaves * calls["brief"]),
            round(sections / leaves * TEXT["condense"]),
        ),
        "brief-upper": _Work(
            round(upper * calls["brief-upper"]),
            round(leaves / max(upper, 1)) * TEXT["brief"],
        ),
        "insights": _Work(round(leaves * calls["insights"]), 0),
    }


def _stage(
    conn: sqlite3.Connection,
    role: str,
    plan: _Work,
    width: int,
    shape: Shape,
) -> Stage:
    calls = plan.calls
    model = resolve_text_model(conn, {}, role)
    provider = provider_of(conn, model)
    cli = provider in SUBSCRIPTION
    rate = shape.rates[role]
    if cli:
        each = (rate.input, rate.output, rate.cache_read, rate.cache_write)
        seconds = rate.seconds
    elif role in WRITTEN:
        _, template = resolve_prompt(conn, role)
        prompt = round(len(template) / BYTES_PER_TOKEN) + plan.content
        wrote = round(WRITTEN[role] * plan.written)
        each = (prompt, wrote, 0, 0)
        seconds = API_LATENCY + wrote / API_TOKENS_PER_SECOND
    else:
        # a role with no template of its own to size: what it read, less the
        # harness a metered call does not carry, and what it wrote
        read = rate.input + rate.cache_read + rate.cache_write
        each = (max(read - HARNESS_READ - HARNESS_WRITE, 0), rate.output, 0, 0)
        seconds = API_LATENCY + rate.output / API_TOKENS_PER_SECOND
    price = price_for(upstream_of(conn, model), from_config(model))
    usd = None if price is None else price.cost(*(n * calls for n in each))
    billed_in = each[0] + each[2] + each[3] if cli else each[0]
    return Stage(
        role=role,
        model=str(model["name"]),
        upstream=str(model["model"]),
        provider=provider,
        calls=calls,
        input=billed_in * calls,
        output=each[1] * calls,
        seconds=math.ceil(calls / max(width, 1)) * seconds,
        usd=usd,
    )


def _mean(rows: list[Stage | None], field: str) -> float:
    return sum(getattr(r, field) if r else 0 for r in rows) / len(rows)


def _merge(
    scenarios: list[tuple[Stage, ...]],
    spread: tuple[float, float],
    expected: int | None = None,
) -> tuple[Stage, ...]:
    """One stage per role: the mean of the scenarios, and the range they span.

    ``expected`` names the scenario that is the likely one, when it is not
    the mean of them.

    A role a scenario does not run counts as no calls there, so a stage only
    the high end makes (the judge of a sync) starts from zero.
    """
    roles = {s.role: s for stages in scenarios for s in stages}
    merged = []
    for role, any_stage in roles.items():
        rows = [
            next((s for s in stages if s.role == role), None)
            for stages in scenarios
        ]
        priced = [r.usd if r is not None else 0.0 for r in rows]
        unknown = any(p is None for p in priced)
        known = [p for p in priced if p is not None]
        likely = rows if expected is None else [rows[expected]]
        point = known if expected is None else [priced[expected]]
        merged.append(
            replace(
                any_stage,
                calls=round(_mean(likely, "calls")),
                input=round(_mean(likely, "input")),
                output=round(_mean(likely, "output")),
                seconds=_mean(likely, "seconds"),
                usd=None if unknown else sum(point) / len(point),
                low=None if unknown else min(known) * spread[0],
                high=None if unknown else max(known) * spread[1],
            )
        )
    return tuple(merged)


def upstream_of(conn: sqlite3.Connection, model: dict[str, object]) -> str:
    """The id the provider says it ran, when a call has said it.

    A model may be registered under an alias (`haiku`) the price table does not
    know. Registering it called it once, and the ledger kept the id the
    provider answered with, so that is what is priced.
    """
    row = conn.execute(
        "SELECT upstream_model FROM llm_calls WHERE model = ? "
        "AND upstream_model IS NOT NULL ORDER BY id DESC LIMIT 1",
        (str(model["name"]),),
    ).fetchone()
    return str(model["model"]) if row is None else str(row["upstream_model"])


def provider_of(conn: sqlite3.Connection, model: dict[str, object]) -> str:
    row = store.get(conn, "connections", str(model.get("connection")))
    return "" if row is None else str(json.loads(row["config"])["provider"])


def _money(stages: list[Stage]) -> float | None:
    if any(s.usd is None for s in stages):
        return None
    return round(sum(s.usd or 0.0 for s in stages), 4)


def _priced(
    present: bool, point: float | None, span: tuple[float, float] | None
) -> dict[str, object] | None:
    if not present:
        return None
    return {
        "usd": point,
        "low": None if span is None else span[0],
        "high": None if span is None else span[1],
    }


def _span(stages: list[Stage]) -> tuple[float, float] | None:
    """The lowest and highest the stages' money could come to."""
    if not stages or any(s.low is None or s.high is None for s in stages):
        return None
    return (
        round(sum(s.low or 0.0 for s in stages), 4),
        round(sum(s.high or 0.0 for s in stages), 4),
    )
