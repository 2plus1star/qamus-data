# qamus-data

The open data behind **قاموسنا (qamusna)**, a free dictionary of Arabic dialects and of
every language written in Arabic script.
Browse it at **https://qamusna.pages.dev**, where you can also add a word.

| file | what it holds |
|---|---|
| `dialects.tsv` | One row per variety: ISO 639-3 code (blank where none exists), Arabic name, endonym, region, speakers with source and year, group, status |
| `notes.json` | Per-dialect notes and words: description lines, words with glosses, and grammatical traits. Keyed by ISO code or slug |
| `etym.json` | Etymology entries: a stage-by-stage derivation tree, cognates, ranked hypotheses and full bibliography |
| `regions.json` | Per dialect: the countries to draw and the bounding box of where the variety is actually spoken. Used to render the region maps |
| `RETIRED.md` | Entries removed after verification, and why. **Read before re-importing from Ethnologue, Glottolog or any aggregator** |
| `words/` | The dictionary entries: one JSON file per word (`words/<slug>.json`, shown at `/w/<slug>` on the site). Format in `SCHEMA.md` |
| `pictures/` | Small drawings that illustrate entries (grayscale PNG: black ink, grey shade, white empty). Format in `SCHEMA.md` |
| `SCHEMA.md` | The word-entry format, field by field: what every key means, which are required, the allowed values |
| `validate.py` | Checks every entry against `SCHEMA.md` (standard-library Python 3.9+). Runs in CI on every push and pull request |
| `imports/` | The importers that copy other open dictionaries into `words/` (one per source), `sources.json` (every source: name, link, licence, what to cite) and `takedown.py` (remove one source's entries) |

## Imported dictionaries

Most entries are copied from other openly licensed dictionaries by the scripts in
`imports/`. Each such entry says where it came from, in its `sources`, `credits`
and `imported` keys, and is marked `"unreviewed"`. `imports/sources.json` lists
every source with its licence. `python3 imports/takedown.py --counts` shows how
many entries each one contributed.

## License

**CC BY-SA 4.0** (`LICENSE`). You can reuse and adapt all of this, commercially or
not, as long as you:

- **credit** "qamus contributors" with a link to this repository, and
- **share alike**: release your adapted version under CC BY-SA 4.0 too.

Contributions (entries, pictures, corrections, whether through the site or a pull
request) are released under the same licence.

## Contributing

Additions and corrections are welcome. **Please contribute back here rather than
keeping changes in a fork**, so they reach everyone using the dictionary.

- **Add a word on the site** (`/add`): a two-step form, no account needed. It opens
  a pull request here with your entry marked `"status": "unreviewed"`; a reviewer
  checks it, and merging it publishes it.
- **Or open a pull request** directly: add or edit `words/<slug>.json` following
  `SCHEMA.md` (`words/hbs.json` is a full example), then run

  ```
  python3 validate.py
  ```

  It must print `all valid`; CI runs the same check (and `--selftest`) on every pull
  request. Corrections to `dialects.tsv`, `etym.json` and the rest are welcome the
  same way.
- **Or open an issue** if you only want to point something out.

Ground rules:

- **Every entry carries its source.** Say where a word, gloss, speaker figure or
  etymology comes from: a dictionary, a paper, fieldwork, or native-speaker knowledge
  (say so).
- **Only import what CC BY-SA allows.** Wiktionary and VICAV are compatible (both are
  CC BY-SA). "All rights reserved" dictionaries and research-only datasets are not.
- **Keep extinct, tiny or code-less varieties.** None of those is a reason for removal
  on its own (see `RETIRED.md`).
