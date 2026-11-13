# A lookup brief is asked again only for a connection it never searched

Decided by the user 2026-11-13 (option C).

- Today: `src/hrono/summarize/brief.py:166-185` asks the whole brief again
  when it made no lookup or `lookup.unsearched` finds a `## Lookups` line
  matching `_UNSEARCHED` (`lookup.py:147`): "not searched", "not looked up",
  "not read", "not opened", "not pursued", "no lookups".
- Seen on the webERP build (`~/hrono-weberp/db/snap-842d073.db`): 252
  brief calls for 132 leaves, so the second ask fired for about 120. Every
  brief had its `sender:` line; the trigger was the "not ..." lines. After
  the second ask 97 of 132 final briefs still had one (median 2), mostly
  helpers or tests found and rightly left unread ("found by grep, not
  read", "DB helpers: not searched (behaviour not in this topic)"). About
  $19 of the $60.28 build.
- Want: ask again only when the brief made no lookup, or a line says the
  connection was never searched ("not searched", "not looked up", "no
  lookups"); "not read", "not opened" and "not pursued" (found, judged not
  worth reading) are accepted. The missing `sender:` line rule stays.
- Check first: count on the same snapshot how many briefs the new rule
  would still send back; the docs (`docs/summarization.md`) say the rule.

(po 2026-11-13: folded into E072 ticket 1)
