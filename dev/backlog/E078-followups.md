# E078 followups (qa r1)
- uk metered "up to" reads "до сплати до $19.07" (the word repeats): `src/hrono/server/locales/uk/upgrade.json:13`; translate "billed {about} {amount}" for the up-to case as "до сплати не більше {amount}" or give "up to" its own sentence key.
- `hrono tree estimate <tree> --sections 0` still says "about 0 model calls ... roughly 0 s": `src/hrono/tree/commands.py:132`; say "no model call" when calls is 0.
- `GET /trees/{tree}/estimate?sections=99999999999999999999` is accepted and prices 2.2e19 calls: `src/hrono/server` estimate route; cap sections at a sane bound (pre-existing, not from E078).
- `docs/dashboard.md:71` is a 126-char line the change left unwrapped; reflow the paragraph at 80.
