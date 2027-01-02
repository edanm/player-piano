# Player Piano

Learn specific piano pieces: follow them on a keyboard at the piano, drill them on a phone.
Everything ships as one `index.html`.

- **Learn**: the score with the current notes marked, the same notes named on the keyboard,
  step by step or at an adjustable speed.
- **Drill**: find the notes yourself. Whole chord or one note; in order, random, weak spots or
  chain; from the score, from memory or by ear; practice, 60 s sprint or three lives.

Arrow keys, Page Up/Down (page-turner pedals) and space work too.

## Building

```
node tools/build.mjs          # src/app.html + pieces -> index.html
```

`pieces/data/*.json` are embedded openly. `pieces/private/*.json` (purchased scores, not in git)
are encrypted with the passphrase in `.passphrase` (not in git). Rebuilding without those two
drops the locked pieces from `index.html`.

## Adding a piece

Both converters need LilyPond (which brings Ghostscript).

```
# from a LilyPond source
python3 tools/build_lilypond.py pieces/x.ly pieces/x.config.json pieces/data/x.json
# from a Musicnotes PDF
python3 tools/extract_musicnotes.py score.pdf pieces/x.config.json pieces/private/x.json --overlay /tmp/check
```

`--overlay` writes a page with every note name printed over the score, for proofreading.
Octave lines, key changes and meters are listed by hand in the config. Rhythm in PDF-derived
pieces is inferred from note spacing, so fast runs are approximate.

`build_lilypond.py` swaps in its own paper and header blocks. Set `rightStaves` in the config when
the right hand's staves are not named `md` (the C-sharp minor uses `upA` and `upB`).

## Credits

Engravings and note data are derived from transcriptions for the
[Mutopia Project](https://www.mutopiaproject.org), licensed
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The derived files here
(`pieces/data/*.json` and their copies inside `index.html`) are under the same licence.

- Rachmaninoff Op. 23 No. 5: Joram Berger
- Rachmaninoff Op. 3 No. 2: Petro Kostandy
