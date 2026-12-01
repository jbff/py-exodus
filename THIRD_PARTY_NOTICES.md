# Third-party notices

py-exodus's own code is MIT-licensed (`LICENSE`). It also uses or derives
from the material below, which keeps its own terms.

## Ultima III: Exodus

*Ultima III: Exodus* (1983), its design, story, names and original content
are copyright Richard Garriott / Origin Systems and their successors
(Electronic Arts). The soundtrack (`assets/sound/*.ogg`) is the original
game's music, transcoded. py-exodus is an unofficial, non-commercial fan port for
preservation and study, and is not affiliated with or endorsed by them.

## LairWare Ultima III port (MIT)

Rules are ported from, and the tile sheets in
`assets/graphics/lairware/` (with the intro's "by"), the sound effects
`assets/sound/*.wav` (`Error1`, `ForceField`, `CombatStart`, `Attack`,
`Hit`, `Ouch`, and `Swish.wav`, LairWare's `Swish3`), and the intro and
View data in `assets/data/lairware_intro.json` are copied from (the intro
data extracted by `scripts/extract_lairware_rsrc.py`), LairWare's Mac port
of Ultima III (`refs/ultima3`).

Copyright (c) 2025 Leon McNeill, MIT License; the full text is in
`assets/graphics/lairware/LICENSE-LairWare.txt`.

## Barlow Semi Condensed (SIL Open Font License 1.1)

`assets/fonts/BarlowSemiCondensed-*.ttf`, copyright 2017 The Barlow Project
Authors (https://github.com/jpt/barlow). License: `assets/fonts/OFL-Barlow.txt`.

## gdx-exodus (no license published)

py-exodus began as a port of Paul Antinori's LibGDX Java implementation,
[pantinor/gdx-exodus](https://github.com/pantinor/gdx-exodus). That project
publishes no license. The following still derive from it and are being
replaced over time with LairWare-derived equivalents:

- XML game data (`assets/xml/`: maps, vendors, creatures, weapons, armors,
  tileset)
- maps and roster (`assets/maps/`, `assets/data/`) and parts of the code's
  structure.
- the spell casting sound, `assets/sound/magic.ogg` (kept by choice, not
  pending replacement).

Rights to that material remain with its author.
