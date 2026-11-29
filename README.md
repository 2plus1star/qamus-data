# qamus-data

The open data behind **قاموس (qamus)**, a free dictionary of Arabic dialects and of
every language written in Arabic script.

| file | what it holds |
|---|---|
| `dialects.tsv` | One row per variety: ISO 639-3 code (blank where none exists), Arabic name, endonym, region, speakers with source and year, group, status |
| `notes.json` | Per-dialect notes and words: description lines, words with glosses, and grammatical traits. Keyed by ISO code or slug |
| `etym.json` | Etymology entries: a stage-by-stage derivation tree, cognates, ranked hypotheses and full bibliography |
| `regions.json` | Per dialect: the countries to draw and the bounding box of where the variety is actually spoken. Used to render the region maps |
| `RETIRED.md` | Entries removed after verification, and why. **Read before re-importing from Ethnologue, Glottolog or any aggregator** |

## License

**CC BY-SA 4.0** (`LICENSE`). You can reuse and adapt all of this, commercially or
not, as long as you:

- **credit** "qamus contributors" with a link to this repository, and
- **share alike**: release your adapted version under CC BY-SA 4.0 too.

## Contributing

Additions and corrections are welcome as pull requests or issues. **Please contribute
back here rather than keeping changes in a fork**, so they reach everyone using the
dictionary.

Ground rules:

- **Every entry carries its source.** Say where a word, gloss, speaker figure or
  etymology comes from: a dictionary, a paper, fieldwork, or native-speaker knowledge
  (say so).
- **Only import what CC BY-SA allows.** Wiktionary and VICAV are compatible (both are
  CC BY-SA). "All rights reserved" dictionaries and research-only datasets are not.
- **Keep extinct, tiny or code-less varieties.** None of those is a reason for removal
  on its own (see `RETIRED.md`).
