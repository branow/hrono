# Questions for the user

The PO asks here and goes on with its recommended answer, except for
proposals (work beyond what you asked), which wait for your yes. Answer by
replacing the `A:` line; the PO applies it on its next plan and marks it
`applied`.

<!-- example
## Q1 (E012) tables: one library for every list?
Options: a) Tabulator, vendored (recommended: sort, filter, group built in);
b) keep the hand-built grid.
A: (unanswered; going with a)
-->

## Q1 (E054) which minor fixes?
Options: a) E054's small tickets 506, 511, 512 and 521 (recommended: they
share the prompt batch with insights and need no rebuild); b) only defects
found while building insights; c) others: name them.
A: (unanswered; going with a)

## Q2 (E054) real model calls while verifying?
Options: a) yes, at most 10 claude-code subscription calls per epic, on the
flask copy and the stored trees, never a rebuild (recommended: a fake model
cannot show a pass works); b) no, fakes only, you run the real ones.
A: (unanswered; going with a)

## Q3 (E054) the bcreg rebuild that checks 501-505 and 511?
Options: a) after this run, on your go (recommended: it bills the
subscription for hours and is your call); b) in this run, as its last step.
A: (unanswered; going with a)

## Q4 (run 2026-11-13) real model calls while verifying sync fixes?
Options: a) per epic at most 10 brief/review/upper calls and 150 judge
calls on copies of stored trees, never a rebuild (recommended: the judge
fixes can only be shown with a real judge; replaces Q2 for this run);
b) 10 calls in all per epic, as before; c) fakes only, you run the real
ones.
A: (unanswered; going with a)
