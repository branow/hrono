# change-impact-judging: how to tell a change is mechanical, and what a judge should see
2026-11-13. Sources (read; WebSearch results marked "search"):
- Black AST safety, source: https://raw.githubusercontent.com/psf/black/main/src/black/parsing.py
- Black style, "AST before and after formatting": https://black.readthedocs.io/en/stable/the_black_code_style/current_style.html
- Python `ast` docs: https://docs.python.org/3/library/ast.html
- Ruff formatter docs: https://docs.astral.sh/ruff/formatter/
- difftastic intro: https://difftastic.wilfred.me.uk/introduction.html ; how it works (search): https://docs.rs/difftastic/
- git blame ignore-revs: https://git-scm.com/docs/git-blame
- GumTree (ASE14): https://www.labri.fr/perso/xblanc/data/papers/ASE14.pdf ; refactoring-aware limits (search): https://speakerdeck.com/tsantalis/source-code-diff-revolution
- DocPrism, LLM doc/code inconsistency: https://arxiv.org/abs/2511.00215
- READU, README drift (search): https://arxiv.org/pdf/2607.15780
- DocPulse, tree-sitter link graph then LLM verifier (search): https://awesome.ecosyste.ms/projects/github.com%2FYoniRaviv%2FDocPulse
- RepoAgent: https://github.com/OpenBMB/RepoAgent
- SWE-Refactor, RefactoringMiner purity filter (search): https://arxiv.org/html/2602.03712v1
- MT-Bench judge biases: https://arxiv.org/pdf/2306.05685 ; bias audit (search): https://tianpan.co/blog/2026-04-27-llm-judge-bias-audit-length-position-format

## Answer
Yes, a cheap non-model pre-filter exists and mature tools use it. Black's
safety check parses source and output with `ast` and compares a stringified
tree; equal tree means the formatter did not change behaviour. hrono can run
the same test per file (or per section) before and after: equal normalised
AST means `mechanical`, no model call. The judge stays for what the filter
cannot prove. No mature doc tool found skips mechanical commits by AST;
the closest are git's ignore-revs list (manual) and DocPulse (deterministic
suspect selection, then LLM). So the pre-filter is hrono's own build, small.

Judge input: the before and after of the used span plus a unified diff of it,
not the whole file and not the bare diff. Nothing found compares these three
inputs head to head; this is a design inference, test it on steps 6 and 16.

Caveat that decides the epic: format and lint changes mostly pass AST
equality, but step 16 (type checker) adds annotations, which change the AST.
Black's equivalence does not cover that. A normaliser that drops annotations
is needed, or those files go to the judge (inference, not sourced).

## What to take
- AST equality as the first gate. Black compares trees with fields sorted,
  line/column dropped, `u` prefix cleared, `del` tuple parens unwrapped,
  standalone strings (docstrings) re-indented and stripped
  (parsing.py `stringify_ast`). `ast.dump` omits attributes by default and
  `ast.compare` ignores them unless `compare_attributes=True` (ast docs).
  Python 3.13 has `ast.compare`; use it, no new dependency.
- Comments never reach the AST, so a comment-only edit compares equal. A
  brief may quote a comment. Decide: comment-only change is `mechanical`
  only if the span's comments are not in the brief's statement; else judge.
  (Black documents it moves comments freely: current_style.)
- Strip type annotations and `# type:` comments in the normaliser for the
  typing case (`ast.parse(..., type_comments=True)` exposes them; Black
  itself skips `TypeIgnore` nodes). Import reorder (lint) also changes the
  AST; compare imports as a sorted set, other statements in order.
- Fall back to the judge, never to "mechanical", when either side fails to
  parse. Black raises `SourceASTParseError` / `SyntaxError` in that case;
  difftastic falls back to a line diff when it cannot parse or the file is
  huge (difftastic intro). Non-Python files: tree-sitter is already in
  hrono (`tree-sitter-language-pack`), compare node type plus leaf text,
  skipping comment nodes; this is the difftastic idea without its diff.
- Run the filter per span, not per commit: a commit mixing a lint pass with
  a real edit must judge only the spans that differ (the SWE-Refactor
  "purity" problem: commits mix refactors and logic changes).
- Keep `mechanical` auditable: log which gate said it (`ast-equal` or
  `judge`), like git's `blame.markIgnoredLines` marks ignored lines
  (git-blame docs). Ignored lines are attributed to an earlier commit, i.e.
  "as if the change never happened": the same semantics as a rewrite-nothing
  verdict, so the member signature should still move (content did) while the
  brief stays. Check this against `member_signature` in propagate.
- Judge prompt: the question is "does what the brief states still hold",
  with the brief statement, the old span, the new span. Ask for evidence: a
  quoted line from each side. DocPrism cut the flag rate from 98% to 14%
  (F1 0.22 to 0.77) by having the model first classify locally the kind of
  inconsistency, then filtering externally to incorrectness only. Take the
  idea: make `none` and `mechanical` easy answers, require a quote for
  `minor` and `major`.
- Measure both ways on steps 5 to 6 and 15 to 16: cost with the pre-filter
  on, cost with it off (judge alone). Otherwise the replay measures the
  filter and hides whether the judge can say `mechanical` at all.
- Test the judge for order and padding sensitivity: swap before and after
  presentation order, and pad a span with an unrelated comment, check the
  verdict holds (audit method from the bias posts).

## Traps
- AST equality is not "nothing changed". Black's own docs list the known
  gaps: docstring whitespace, paren changes, comment moves. An early Black
  bug allowed whitespace changes inside all strings, not only docstrings; a
  fix limited it (search: Black commit bf9469f). Normalise strings strictly:
  only a docstring may be whitespace-normalised, and only when the brief does
  not quote it.
- Renames, argument reorders and default changes all change the AST, so they
  correctly fail the filter. Do not add rename-tolerance: GumTree does not
  label renames, it maps nodes; its precision and recall drop to about 84% and
  70% on refactoring data against about 99% on bug fixes (search:
  speakerdeck above). Tree matching is the wrong tool for this gate;
  equality of normalised trees is exact.
- difftastic is order-sensitive (`set(1, 2)` vs `set(2, 1)` differ) and falls
  back to line diff; it is a viewer, not a verdict. Skip it as a dependency.
- Ruff's formatter documents no AST-equivalence guarantee; it skips embedded
  code that fails to parse (Ruff docs). hrono's repos formatted by Ruff get
  no safety proof from the tool, so the hrono check adds real value there.
- Bulk-commit noise: a repo-wide formatter commit touches every file; with
  the filter off this is the 51.4% / 56.6% bill. `.git-blame-ignore-revs`
  lists exactly such commits and GitHub reads it automatically (search:
  https://dev.to/thinkthroo/git-blame-ignore-revs-to-ignore-bulk-formatting-changes-5fee).
  Honour it as an optional hint, not as proof; the AST check stays.
- LLM judges over-flag. DocPrism: plain prompting flagged over 90% of
  functions (98% in ablation). Expect the current judge's 132 verdicts with
  only 10 `none` to be this effect, not only a real change rate.
- Position bias differs by judge from 0.002 to 0.192, and a judge with
  test-retest above 0.95 can still show bias above 0.10 (search: bias audit
  posts). Stable output does not prove a correct output; sample by hand.
- LLM checkers for docs report high false positives without a deterministic
  stage first (DocPrism; DocPulse and READU add one). Gap: no source found
  measuring an LLM on "is this commit behaviour-preserving" directly; our
  replay is the first measurement, treat verdict counts as unvalidated and
  hand-check a sample of `mechanical` verdicts against the actual diff.
- Pre-filter wrongly saying `mechanical` is the costly error (a stale brief
  stays). Wrongly saying "judge it" only costs a call. Bias the filter to
  the second: any doubt goes to the judge.

## Rejected
- difftastic or GumTree as a library: diff algorithms, heuristic or NP-hard
  in the move case, wrong output (an edit script, not a yes/no).
- `git blame --ignore-revs-file` as the mechanism: manual per commit, and
  hrono syncs spans, not commits.
- Judge on the bare diff only: loses the surrounding span the brief was
  written from; RepoAgent and READU feed code plus doc, not diff alone.
  (RepoAgent's README does not say whether it skips formatting-only edits;
  not verified.)
- Whole-file judge input: the current defect (`lookup-judge-sees-whole-file`).
- Always-model `mechanical` verdict with no filter: pays the judge on every
  lint commit, keeps over-flagging bias.
