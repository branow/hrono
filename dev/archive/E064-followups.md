# E064 followups (qa, rounds 1-2)

The baseline reset, `set-url --`, the Health hint margin, the boot torch
race and the cents rounding went into E064 round 2 and E066. Open:

- Home computes the rewrite plan live on every load: 0.55 s on the 8459-section bcreg tree; src/hrono/health/upgrade.py:115 `_moving` runs one query per condensation, make it one join.
- The moving line is long ("... placed by their condensations: topics over the size limit split and sections move"); shorten it in en and uk (_parts.html:125).
- The estimate counts splits but not migrations (25 vs 28 calls on the bench copy); see `estimate-misses-lookups-and-insights.md`.
- test_a_baseline_taken_on_raw_vectors_is_measured_again_after_an_upgrade bites only on its baseline assert: the toy tree's misfit rate is 0, so its settle_due and zero-call asserts pass without the reset; tests/tree/test_sync_chain.py:469, give the fixture one real misfit so settle_due itself fails without it.

(po 2026-11-13: Home query, moving line and test into E073; migrations into E072)
