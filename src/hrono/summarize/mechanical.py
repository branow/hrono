"""A non-model gate: is a file's change only formatting, imports or typing?

``propagate`` asks a judge whether a change breaks a brief. A linter or
type-checker upgrade rewrites dozens of files without changing what any of
them does, and the judge was paid for each. This gate proves the easy case
first, the way Black checks its own output: parse the file before and after,
normalise what such a change touches, and compare the trees. Equal trees mean
the change is ``mechanical`` and no call is made.

It only ever says yes when it can prove it. Text that does not parse, a
language with no grammar, a changed comment or docstring that the brief quotes:
all of these return False and the judge decides, because a wrong yes leaves a
stale brief and a wrong no costs one call.

Python is compared with ``ast`` (``ast.compare`` is 3.14; ``ast.dump`` omits
positions and is the same test). Other code uses tree-sitter: node types and
leaf text, comment nodes skipped.
"""

from __future__ import annotations

import ast
import copy
import inspect
import io
import tokenize
from collections import Counter
from pathlib import Path

from hrono.ingest.split.constants import code_file
from hrono.ingest.split.grammar import parser_for

_QUOTE_WORDS = 6  # a run this long, in the brief, is a quotation
_TYPING = frozenset({"typing", "typing_extensions"})
_DOC_OWNERS = (
    ast.Module,
    ast.ClassDef,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
)


def same(path: str, before: str, after: str, brief: str) -> bool:
    """True when ``after`` differs from ``before`` only mechanically."""
    if before == after:
        return True
    try:
        if path.lower().endswith((".py", ".pyi")):
            return _same_python(before, after, _words(brief))
        if code_file(Path(path)):
            return _same_tree(path, before, after, _words(brief))
    except Exception:  # noqa: BLE001
        # text that does not parse, or anything this gate did not foresee:
        # the judge reads the change, a sync is never stopped by the shortcut
        return False
    return False


def _words(text: str) -> tuple[str, ...]:
    return tuple(text.lower().split())


def _quoted(brief: tuple[str, ...], text: str) -> bool:
    """Whether the brief repeats ``text``: a run of its words, or all of it."""
    words = _words(text)
    if not words:
        return False
    size = min(len(words), _QUOTE_WORDS)
    runs = {words[i : i + size] for i in range(len(words) - size + 1)}
    return any(
        brief[i : i + size] in runs for i in range(len(brief) - size + 1)
    )


def _unquoted(
    brief: tuple[str, ...], before: list[str], after: list[str]
) -> bool:
    """Whether no comment or docstring that came or went is quoted."""
    moved = (Counter(before) - Counter(after)) + (
        Counter(after) - Counter(before)
    )
    return not any(_quoted(brief, " ".join(text.split())) for text in moved)


# --- Python ---------------------------------------------------------------


def _same_python(before: str, after: str, brief: tuple[str, ...]) -> bool:
    old, new = ast.parse(before), ast.parse(after)
    # read before normalising: the transformer rewrites the tree in place
    texts = (
        _docstrings(old) + _comments(before),
        _docstrings(new) + _comments(after),
    )
    if _lost_an_import_annotations_need(old, new) or _plain(old) != _plain(new):
        return False
    return _unquoted(brief, *texts)


def _lost_an_import_annotations_need(old: ast.Module, new: ast.Module) -> bool:
    """Whether ``after`` drops a typing import an annotation still reads.

    The plain tree drops annotations and the typing imports only they use, so
    removing ``from typing import Optional`` while ``x: Optional[int]`` stays
    compares equal. Without ``from __future__ import annotations`` Python
    evaluates a parameter, return or module-level annotation on import, and
    the module then raises NameError. (A local variable's is not evaluated;
    counting it only sends the change to the judge.)
    """
    if any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in new.body
    ):
        return False  # annotations are not evaluated at import
    gone = _typing_names(old) - _typing_names(new)
    return bool(gone & _annotation_names(new))


def _typing_names(tree: ast.Module) -> set[str]:
    """The names the module binds by importing ``typing`` or its members."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in _TYPING:
            names |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, ast.Import):
            names |= {
                alias.asname or alias.name
                for alias in node.names
                if alias.name in _TYPING
            }
    return names


def _annotation_names(tree: ast.Module) -> set[str]:
    """The names that parameter, return and variable annotations read."""
    shown: list[ast.expr | None] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            shown.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            shown.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            shown.append(node.annotation)
    return {
        name.id
        for annotation in shown
        if annotation is not None
        for name in ast.walk(annotation)
        if isinstance(name, ast.Name)
    }


def _plain(tree: ast.Module) -> str:
    """The dump of the tree a formatter, import sorter or annotator leaves.

    A typing import goes only when nothing in the plain tree still names it:
    dropping ``from typing import cast`` while ``cast(...)`` is called is a
    NameError, not a typing change; so is dropping ``TYPE_CHECKING`` while an
    ``if TYPE_CHECKING:`` stays. The first pass finds the names in use.
    """
    # the names an ``if`` test reads are in use too: the normal form drops an
    # ``if TYPE_CHECKING:`` block, but removing the import of ``TYPE_CHECKING``
    # while that block stays leaves a NameError
    tests = [node.test for node in ast.walk(tree) if isinstance(node, ast.If)]
    used = {
        node.id
        for node in ast.walk(_Plain(None).visit(copy.deepcopy(tree)))
        if isinstance(node, ast.Name)
    } | {
        node.id
        for test in tests
        for node in ast.walk(test)
        if isinstance(node, ast.Name)
    }
    return ast.dump(_Plain(used).visit(tree))


def _flat(text: str) -> str:
    return " ".join(inspect.cleandoc(text).split())


def _docstrings(tree: ast.AST) -> list[str]:
    return [
        text
        for node in ast.walk(tree)
        if isinstance(node, _DOC_OWNERS)
        if (text := ast.get_docstring(node, clean=False)) is not None
    ]


def _comments(source: str) -> list[str]:
    return [
        token.string.lstrip("#")
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type == tokenize.COMMENT
    ]


class _Plain(ast.NodeTransformer):
    """The tree a formatter, import sorter or type annotator leaves alone.

    ``used`` is the set of names the plain tree still reads (``None``: keep
    every typing import).
    """

    def __init__(self, used: set[str] | None) -> None:
        self._used = used
        self._scopes: list[bool] = []  # True: a class body, False: a function

    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.annotation = None
        return node

    def _function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> ast.AST:
        node.returns = None
        self._scopes.append(False)
        try:
            return self.generic_visit(node)
        finally:
            self._scopes.pop()

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        self._scopes.append(True)
        try:
            return self.generic_visit(node)
        finally:
            self._scopes.pop()

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST | None:
        if self._scopes and self._scopes[-1]:
            # a class-body annotation is a field (dataclass, model,
            # NamedTuple, TypedDict): its type decides what the class accepts
            return self.generic_visit(node)
        if node.value is None:
            return None
        self.generic_visit(node)
        return ast.copy_location(
            ast.Assign(targets=[node.target], value=node.value), node
        )

    def visit_If(self, node: ast.If) -> ast.AST | None:
        test = node.test
        name = (
            test.attr
            if isinstance(test, ast.Attribute)
            else getattr(test, "id", "")
        )
        if name == "TYPE_CHECKING" and not node.orelse:
            return None
        return self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> ast.AST | None:
        if self._used is not None:
            node.names = [
                alias
                for alias in node.names
                if alias.name not in _TYPING
                or (alias.asname or alias.name) in self._used
            ]
        return node if node.names else None

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.AST | None:
        if node.module in _TYPING and self._used is not None:
            node.names = [
                alias
                for alias in node.names
                if alias.name == "*"
                or (alias.asname or alias.name) in self._used
            ]
        if node.module == "__future__":
            node.names = [a for a in node.names if a.name != "annotations"]
        return node if node.names else None

    def generic_visit(self, node: ast.AST) -> ast.AST:
        super().generic_visit(node)
        for field, value in ast.iter_fields(node):
            if (
                isinstance(value, list)
                and value
                and all(isinstance(item, ast.stmt) for item in value)
            ):
                setattr(node, field, _block(value))
        if isinstance(node, _DOC_OWNERS):
            node.body = [_flat_doc(stmt) for stmt in node.body[:1]] + node.body[
                1:
            ]
        return node


def _flat_doc(stmt: ast.stmt) -> ast.stmt:
    """A docstring with its whitespace collapsed; other statements as is."""
    if (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    ):
        stmt.value.value = _flat(stmt.value.value)
    return stmt


def _block(body: list[ast.stmt]) -> list[ast.stmt]:
    """A statement list with each run of imports as a sorted set of one-name
    imports, and never empty (a removed annotation can leave nothing)."""
    out: list[ast.stmt] = []
    run: dict[str, ast.stmt] = {}
    for stmt in [*body, None]:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for single in _singles(stmt):
                run[ast.dump(single)] = single
            continue
        out.extend(run[key] for key in sorted(run))
        run = {}
        if stmt is not None:
            out.append(stmt)
    return out or [ast.Pass()]


def _singles(stmt: ast.Import | ast.ImportFrom) -> list[ast.stmt]:
    if isinstance(stmt, ast.Import):
        return [ast.Import(names=[alias]) for alias in stmt.names]
    return [
        ast.ImportFrom(module=stmt.module, names=[alias], level=stmt.level)
        for alias in stmt.names
    ]


# --- other code -------------------------------------------------------------


def _same_tree(
    path: str, before: str, after: str, brief: tuple[str, ...]
) -> bool:
    parser = parser_for(Path(path))
    if parser is None:
        return False
    old = _leaves(parser.parse(before.encode()).root_node)
    new = _leaves(parser.parse(after.encode()).root_node)
    if old is None or new is None or old[0] != new[0]:
        return False
    return _unquoted(brief, old[1], new[1])


def _leaves(root: object) -> tuple[list[tuple[str, str]], list[str]] | None:
    """The tokens of a tree with their nesting, and its comments; ``None``
    when the text did not parse."""
    if root.has_error:  # type: ignore[attr-defined]
        return None
    shape: list[tuple[str, str]] = []
    comments: list[str] = []
    stack = [(root, False)]
    while stack:
        node, leaving = stack.pop()
        if leaving:
            shape.append(("<", ""))
            continue
        if "comment" in node.type:
            comments.append(node.text.decode("utf-8", "replace").strip("/*# "))
            continue
        if node.child_count == 0:
            shape.append((node.type, node.text.decode("utf-8", "replace")))
            continue
        shape.append((">", node.type))
        stack.append((node, True))
        stack.extend((child, False) for child in reversed(node.children))
    return shape, comments
