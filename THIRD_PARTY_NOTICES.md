# Third-party notices

py-exodus's own code is MIT-licensed (`LICENSE`). It also uses or derives
from the material below, which keeps its own terms.

## Ultima III: Exodus

*Ultima III: Exodus* (1983), its design, story, names and original content
are copyright Richard Garriott / Origin Systems and their successors
(Electronic Arts). The maps (`assets/maps/`), the game data in
py-exodus's own JSON (`assets/data/creatures.json`, `maps.json`,
`shops.json`, `tiles.json`: monsters, map links, shop prices and stock,
tile rules) and the Book of Lore (`assets/data/ultima3.txt`, the 1983
*Book of Play*, *Book of Amber Runes* and *Ancient Liturgy of Truth* with
the reference card's commands, checked against scans of the printings) are
the original game's. The MIDI soundtrack (`assets/sound/*.ogg`) is the
original game's music, composed by Kenneth W. Arnold (1983), transcoded. The SID soundtrack
(`assets/music/sid/*.ogg`) is the C64 release's music, composed by Kenneth
W. Arnold (copyright 1983 Origin Systems): recordings of the game's own
music driver and scores played by sidplayfp (libsidplayfp's reSIDfp
emulation of the MOS 6581 SID, GPL; only its audio output is shipped),
cut to loops and normalised by `scripts/render_sid_music.py`
(py-exodus's own code, MIT). The game's program and the `.sid` file it is
rendered from are not shipped. The sound effects (`assets/sound/u3_*.wav`) are
py-exodus's regenerations of the original game's speaker sounds: their
designs are Origin Systems', and `scripts/gen_original_sfx.py` (py-exodus's
own code, MIT) rebuilds each from its algorithm; nothing of the original is
copied. The exceptions are the title's two dissolve sounds
(`assets/sound/u3_intro_dissolve1.wav` and `u3_intro_dissolve2.wav`): the
c64-u3 research project's cycle-exact renders of the C64 release's dissolve
routine (EXOD `$84D5`, `sfx_wav/26_intro_84D5_dissolve_1.wav` and
`27_intro_84D5_dissolve_2.wav`); only the rendered audio is shipped. The C64 wireframe dungeon view (`py_exodus/ui/dungeon_c64.py`,
`--dungeon c64`) is the c64-u3 research project's Python port of the C64
release's dungeon renderer (DDRW): its drawing routines rewritten in
Python, with the original's perspective tables carried as numbers; the
program itself is not shipped. The C64 font (`assets/data/c64_font.json`,
`--font c64`) is the C64 release's 8x8 character set, written out as text
rows by `scripts/extract_c64_font.py` (py-exodus's own code, MIT). py-exodus is an unofficial, non-commercial fan port for
preservation and study, and is not affiliated with or endorsed by them.

## LairWare Ultima III port (MIT)

Rules are ported from, and the tile sheets in
`assets/graphics/lairware/` (with the intro's "by"), and the intro and
View data in `assets/data/lairware_intro.json` are copied from (the intro
data extracted by `scripts/extract_lairware_rsrc.py`), LairWare's Mac port
of Ultima III (`refs/ultima3`).

Copyright (c) 2025 Leon McNeill, MIT License; the full text is in
`assets/graphics/lairware/LICENSE-LairWare.txt`.

## Barlow Semi Condensed (SIL Open Font License 1.1)

`assets/fonts/BarlowSemiCondensed-*.ttf`, copyright 2017 The Barlow Project
Authors (https://github.com/jpt/barlow). License: `assets/fonts/OFL-Barlow.txt`.

## gdx-exodus (no license published)

py-exodus began as a Python port of Paul Antinori's LibGDX Java
implementation, [pantinor/gdx-exodus](https://github.com/pantinor/gdx-exodus),
which publishes no license. None of its files ship with py-exodus: the code
is py-exodus's own Python, the game data is in py-exodus's own formats, and
the messages are the C64 release's. The MIDI soundtrack's OGG files were
transcoded from the MIDI files gdx-exodus carries; the music is Kenneth W.
Arnold's (above).
