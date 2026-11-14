# Sources at 390: the Location column is three letters wide

Found by acceptance pass 1 (2026-11-14), early pass on ef3498f.

**What the user did.** Opened Settings > Sources > "Show all" on a phone
(390 px), light and dark, en and uk, with two sources over the same path.

**What happened.** The table squeezes Location to 3-4 characters a line
("/Us", "hro", "ber", "/fla") and the new "same location as flask-again"
mark is cut at the card's edge; Access and Which files are off screen. The
page itself does not scroll sideways (ui-check clean), so the user has to
find that the table scrolls. Screenshot:
`dev/evidence/acceptance-1/ui-en/ui-config-tree-flask-section-sources-all-1-390-dark.png`.

**What they expected.** At 390 the name, trees, location and the
same-location mark readable without scrolling inside the table (for
example rows as stacked cards, or the location on its own line).

**Where it comes from.** The Sources table in the settings template
(`server/templates/`, settings sources partial) has no narrow layout.
