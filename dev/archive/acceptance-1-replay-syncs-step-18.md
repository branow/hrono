# The streamlink replay harness syncs every step to step 18

Found by acceptance pass 1 (2026-11-14), early pass on ef3498f.

**What the user did.** Ran the documented harness
`docs/evaluations/2026-11-incremental/scripts/replay.py 1 on <dir> --judge fake-minor`
(and steps 6 and 7) to replay one stored step on copies.

**What happened.** Every replay synced the copy of `step-<N-1>.db` to
`1bd90e9a2` (step 18's commit), not to step N's commit: after the sync
`source_state` holds `1bd90e9a2`, and step 1 (one file, 5 lines) condensed
230 sections and judged 48 topics. The harness moves the pin COPY's master
and redirects the source URL with `[url ...] insteadOf` in a file it passes
as `GIT_CONFIG_GLOBAL`. hrono's git child env is an allowlist
(`src/hrono/registry/validation/git_auth.py` `_ENV_ALLOWLIST`: PATH, HOME,
SSL and proxy variables) that drops `GIT_CONFIG_GLOBAL`, so git cloned the
ORIGINAL `~/hrono-incremental/pin.git`, whose master sits at step 18 since
2026-11-09. (The original was only read, not changed.)

So the README section "Steps 6 and 16 with the mechanical gate (E070)" and
`data/replay-real/step6-on.json` (48 topics changed, 6 mechanical, 42
judged, 96 judge calls, 42 + 17 briefs), and the E072 note under it (42
`none` -> 0 briefs; `fake-minor` 42 + 20), measure step 5 -> 18 and
15 -> 18, not steps 6 and 16. Their conclusion ("the gate clears only 6 of
48... the cost barely moves") is wrong.

**What they expected.** The replay syncs to the step's commit.

**Measured here with the harness fixed** (the copy's source pointed at the
pin copy with `hrono sources set`; `dev/evidence/acceptance-1/replays/`):

| step (real haiku judge) | topics changed | mechanical | judge verdicts | judge calls | briefs leaf + upper | original run |
|---|---|---|---|---|---|---|
| 6 on step 5 | 32 | 25 | none 3, minor 4 | 14 ($0.018) | 4 + 4 | 33 + 7, $6.25, 51.4% |
| 16 on step 15 | 38 | 3 | none 15, minor 7, major 10 | 71 ($0.09) | 17 + 18 | 41 + 7, $6.88, 56.6% |

Step 1 (fake-minor): one `mechanical` verdict, 0 briefs. Step 7 (fake):
4 mechanical, 1 none, 0 briefs. Step 16's upper count is inflated by the
fake briefs' identical text (topics placed by brief text move).

**Where it comes from.** `replay.py` main(): the gitconfig redirect. Fix:
set the copy's source URL to the pin copy (as `replay_fixed.py` in the
evidence folder does) and rerun the two README tables.
