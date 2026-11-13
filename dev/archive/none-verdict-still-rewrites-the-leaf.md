# a `none` verdict still re-briefs the leaf
Found in E070 t1. `propagate` records `none` and marks nothing above, but the
leaf's own `member_signature` still differs from its brief's, so the brief
stage rewrites the leaf (test_judging_a_leaf_does_not_suppress_its_re_brief
pins it; the step 6 replay on a fake judge that says `none` made 42 leaf
brief calls for 42 `none` topics). E070's `mechanical` adopts the new members
instead, so it rewrites nothing; `none` does not. The epic text says
`mechanical` is "like `none`", which is not so today. Whether `none` should
adopt too is a product choice (a judged-unchanged brief is paid again on
every edit to a line it does not use): PO to rule.
