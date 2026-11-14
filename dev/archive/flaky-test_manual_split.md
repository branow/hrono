# flaky: test_manual_split umap case

`tests/server/test_manual_split.py::test_a_topic_that_does_not_divide_is_refused_and_left_intact@umap`
failed once in E076 qa's full suite (`pytest -n auto`, epic/E076 at 88154d8,
2026-11-14); it passed alone on the branch and failed alone on main. E076 does
not touch manual split. Likely the real UMAP/HDBSCAN recipe dividing a topic it
is expected to refuse, depending on seed or thread order; look at the fixture's
topic shape before marking it.
