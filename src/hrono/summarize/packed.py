"""Condense several sections in ONE call, and split the reply back apart.

Through ``claude-code`` every call carries the CLI's own harness prompt, about
19k cached tokens and several seconds that no prompt can remove. One
section per call pays that overhead 421 times on a 421-section build; a pack of
``PACK_ITEMS`` pays it once per pack, and the pool still runs packs side by
side.

The template is a role's stored prompt and stays untouched: each section is
rendered through it exactly as a single call would render it, and the pack is a
wrapper of numbered tasks around those renderings. The tags carry a per-pack
NONCE, so a section that itself contains ``</result>`` (an XML file, a doc
about this very format) cannot close a result early.

A section whose result is missing, or talks back to the caller, is condensed
again ALONE through ``shape.answer`` — the unpacked single-section path — so a
pack can only ever save calls, never lose a condensation or change what a
refusal means. A pack whose CALL fails is answered the same way, one section at
a time: a pack is more likely than any one of its sections to run the model out
of room, and one bad pack must not stop a build (one stopped an 8505-section
build 1484 sections in). A section the model cannot finish even alone is
recorded as refused (``unfinished``), because that is a property of its content
and a re-run would pay to fail on it again. A call that was cut off (timed out,
or the server stopped) is no property of the content: its section is ``left``,
with no record, and the next run asks again. Any other failure of a single call
still stops the op.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable, Sequence

from hrono.llm.client import (
    Completion,
    CompletionRequest,
    CompletionResult,
    Interrupted,
    LLMError,
    Unfinished,
    Usage,
)
from hrono.summarize.shape import answer

PACK_ITEMS = 8
PACK_BYTES = 32_000
UNFINISHED = "unfinished"
# not a refusal: the call was cut off (timed out, or the server stopped), the
# section keeps no record and is simply asked again by the next run
LEFT = "left"

Item = tuple[str, bytes]  # (content hash, section body)
Made = tuple[CompletionResult, str]  # (reply, refusal reason or "")


def packs(items: Sequence[Item]) -> list[tuple[Item, ...]]:
    """Group ``items`` greedily, in order, under both pack limits."""
    grouped: list[tuple[Item, ...]] = []
    current: list[Item] = []
    size = 0
    for item in items:
        full = len(current) == PACK_ITEMS or size + len(item[1]) > PACK_BYTES
        if current and full:
            grouped.append(tuple(current))
            current, size = [], 0
        current.append(item)
        size += len(item[1])
    if current:
        grouped.append(tuple(current))
    return grouped


def condense_pack(
    completion: Completion,
    model: dict[str, object],
    render: Callable[[Item], str],
    pack: Sequence[Item],
    gate: Callable[[str], str],
    proceed: Callable[[], bool] = lambda: True,
) -> list[Made]:
    """One reply per item of ``pack``, in order.

    ``proceed`` says whether the job is still running: once it is not, the
    sections not yet answered are left, not asked alone.
    """
    alone = [render(item) for item in pack]
    if len(pack) == 1:
        return [_single(completion, model, alone[0], gate, proceed)]
    nonce = secrets.token_hex(4)
    try:
        reply = completion.complete(
            CompletionRequest(
                model=model, system="", content=_wrap(alone, nonce)
            )
        )
    except LLMError as exc:
        if isinstance(exc, Interrupted) and not proceed():
            raise  # the stop cut the pack: no section is asked alone
        return [
            _single(completion, model, text, gate, proceed) for text in alone
        ]
    found = _results(reply.text, nonce)
    shares = _apportion(reply.usage, alone, found, len(pack))
    made: list[Made] = []
    for index, rendered in enumerate(alone):
        text = found.get(index + 1, "")
        if not gate(text):
            made.append((CompletionResult(text, shares[index]), ""))
        else:
            made.append(_single(completion, model, rendered, gate, proceed))
    return made


def _single(
    completion: Completion,
    model: dict[str, object],
    rendered: str,
    gate: Callable[[str], str],
    proceed: Callable[[], bool],
) -> Made:
    if not proceed():
        return CompletionResult("", Usage(0, 0)), LEFT
    request = CompletionRequest(model=model, system="", content=rendered)
    try:
        return answer(completion, request, gate)
    except Interrupted:
        if not proceed():
            raise  # the stop cut it: the op ends with the server
        return CompletionResult("", Usage(0, 0)), LEFT
    except Unfinished:
        return CompletionResult("", Usage(0, 0)), UNFINISHED


def _wrap(rendered: Sequence[str], nonce: str) -> str:
    tasks = "\n\n".join(
        f'<task-{nonce} id="{index}">\n{text}\n</task-{nonce}>'
        for index, text in enumerate(rendered, start=1)
    )
    return (
        f"Below are {len(rendered)} independent tasks, each inside "
        f'<task-{nonce} id="N"> tags. Do each task on its own, exactly as if '
        f"it were the only one. Write each task's result inside "
        f'<result-{nonce} id="N"></result-{nonce}> with the same id, one '
        f"result per task, in order, and nothing outside the result tags."
        f"\n\n{tasks}"
    )


def _results(text: str, nonce: str) -> dict[int, str]:
    pattern = re.compile(
        rf'<result-{nonce} id="(\d+)">(.*?)</result-{nonce}>', re.DOTALL
    )
    return {
        int(match.group(1)): match.group(2).strip()
        for match in pattern.finditer(text)
    }


def _apportion(
    usage: Usage, rendered: Sequence[str], found: dict[int, str], count: int
) -> list[Usage]:
    """Split one call's tokens across its items, so each section's stored
    cost sums back to what the pack was billed: input by what each task sent,
    output by what each result wrote, cache by input."""
    sent = [len(text) for text in rendered]
    wrote = [len(found.get(index + 1, "")) for index in range(count)]
    inputs = _split(usage.input_tokens, sent)
    outputs = _split(usage.output_tokens, wrote if sum(wrote) else sent)
    reads = _split_optional(usage.cache_read, sent)
    writes = _split_optional(usage.cache_creation, sent)
    return [
        Usage(inputs[i], outputs[i], reads[i], writes[i], usage.model)
        for i in range(count)
    ]


def _split(total: int, weights: Sequence[int]) -> list[int]:
    whole = sum(weights) or len(weights)
    parts = [
        total * (weight if sum(weights) else 1) // whole for weight in weights
    ]
    parts[-1] += total - sum(parts)
    return parts


def _split_optional(
    total: int | None, weights: Sequence[int]
) -> list[int | None]:
    if total is None:
        return [None] * len(weights)
    return list(_split(total, weights))
