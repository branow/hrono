# `tree estimate --sections 0` says 0 calls and up to $1.00

Found by acceptance pass 2 (2026-11-14), scoped pass on 4c024fe.

**What the user did.** `hrono tree estimate flask --sections 0` on a
served flask bench copy.

**What happened.**

    Syncing 'flask': about 0 model calls over 0 sections, 0 tokens in and 0 out, roughly 0 s.
    At the API's prices, an estimate and not spend: $0.00 to $1.00.
    ... the high end counts 16 topics judged and their briefs written again ...

**What they expected.** No call and no cost for a sync that places no new
section: $0.00, and no high end of 16 topics judged.

**Where it comes from.** `onboarding/estimate.py`: the high end adds the
judged-and-rewritten topics whatever the section count. Pass 1's
"about 192 model calls" is fixed; this half is left. Evidence:
`dev/evidence/acceptance-2/o4-estimate-cli.txt`.
