# Build and sync estimates are 2-5x below the real cost

- Seen: webERP build estimate $32.50, real $60.28 (1.85x,
  `docs/evaluations/2026-11-weberp/README.md:46, 58-60`); threads source
  $15.29 vs $80.55 (5.3x, `:347-356`); private platform about 2.6x.
- Cause: `src/hrono/onboarding/estimate.py:39-61, 172-185` counts condense,
  brief and brief-upper at one call per leaf. It counts no lookup tool
  turns, the lookup second ask (`summarize/brief.py:166-185`, about 2
  calls per leaf: 253 brief calls for 132 topics), insights, judge, or
  repair re-briefs. `health/upgrade.py:180` (`calls = leaves + upper`) has
  the same gap, and misses migrations (`E064-followups.md`, 25 vs 28 calls).
- Expected: estimates within the stated "about"; base the per-brief price
  on this tree's own ledger when it has one (as `upgrade.py` does for tokens).

(po 2026-11-13: folded into E072)
