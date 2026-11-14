# E073 followups (qa round 1)
- `hrono tree estimate flask --sections -1` answers "tree flask is built: say how many new sections a sync would place, as --sections N" as if no number was given; refuse a negative count by name (`src/hrono/tree/commands.py`, estimate option).
- The estimate range is formatted by hand, not through `usage.present.dollars`: a high end under half a cent prints "$0.00" not "<$0.01" (`src/hrono/tree/commands.py:150`).
- `--sections 0` says "about 0 model calls ... roughly 40 s": a quiet sync's time should not carry a fixed 40 s (`onboarding/estimate.py`).
- "Counts since the restart at <time>" is a list item in What it did with the same weight as the counts; show it as a hint under the list (`server/outcome.py:208`, `run.html:277`).
- Dark theme faint text #6b747f on #191e25 is 3.5:1 (detector, pre-existing on main, `base.html`).
