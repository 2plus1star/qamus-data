# Word entries — format (schema 1)

One file per entry: `words/<slug>.json`, UTF-8, plain JSON (no comments). An
**entry** is one word in one dialect. Dialects that use the same word with the same
meaning share one entry (its `dialects` list); other dialects' different words for
the same concept go in `other_in`.

`python3 validate.py` checks every rule on this page; CI runs it on every push and
pull request. `words/hbs.json` is a complete worked example.

Contents: [conventions](#conventions) · [entry](#the-entry) · [reading](#reading) ·
[sense](#sense) · [smaller objects](#smaller-objects) · [pictures](#pictures) ·
[validation](#what-validatepy-checks)

## Conventions

**Required / optional.** *Required* keys must be present. *Optional* keys may be
left out. "or `null`" means the key may also be present with the value `null`
(same meaning as leaving it out). Any key not listed here is an error: the
validator is strict so that typos (`exemples`, `defs`) are caught, not ignored.

**Language-keyed text** (`LangText` below). Every free-text field that someone
might want in more than one language is an object keyed by
[ISO 639-3](https://iso639-3.sil.org/) codes:

```json
{"arb": "أوْقَفَ شيئًا أو استوقَفَه.", "arq": "تْوَقّفْ، بْقى في بلاصْتُو.", "eng": "To stop."}
```

| key | language |
|---|---|
| `arb` | Fus'ha (Modern Standard Arabic) |
| `arq`, `ary`, `aeb`, `arz`, `apc`, … | the dialects: any code from the first column of `dialects.tsv` |
| `eng`, `fra`, … | other languages |

- At least one key. Arabic (`arb` or the dialect itself) is expected; a
  dialect-only definition is fine. Adding a language is adding a key, never a
  schema change.
- Keys are exactly 3 lowercase ASCII letters. Use the language the text is
  actually written in: a definition written in Algerian Arabic is `arq`, not `arb`.
- Values are non-empty strings without leading/trailing spaces. A newline (`\n`)
  is a **paragraph break**; no other control characters. No HTML or Markdown:
  text is shown as-is.

**Dialect codes** (`dialects`, `dialect_forms`, `other_in`) must appear in the
first column of `dialects.tsv`. Varieties without an ISO code (blank first column)
cannot carry entries yet.

**Arabic forms.** `rasm` is the word as normally written, without vowel marks.
Every `form` is written with the vowel marks (tashkeel) that show how it is
said in this dialect, e.g. `حْبَسْ`.

**Slug.** The file name and the page URL (`/w/<slug>`):

- ASCII, matching `^[a-z0-9]+(-[a-z0-9]+)*$` (lowercase letters and digits,
  single hyphens between parts, no leading/trailing hyphen);
- equal to the file name without `.json`, unique by construction;
- **never changes** once published (links point to it);
- new submissions get `<home dialect>-<transliterated rasm>`, e.g. `arq-tlfn`,
  plus `-2`, `-3` … if taken. Older entries keep their slug (`hbs`).

## The entry

| key | type | | meaning |
|---|---|---|---|
| `schema` | number | **required** | always `1` |
| `slug` | string | **required** | see [Slug](#conventions); equals the file name |
| `rasm` | string | **required** | the word as normally written, no vowel marks: `"حبس"` |
| `dialects` | list of dialect codes | **required**, ≥1, no duplicates | the **first** is the home dialect (breadcrumb, map); the others share the same word **and** meaning: `["arq", "ary", "aeb"]` |
| `status` | string | **required** | `"reviewed"` or `"unreviewed"`. Every new submission is `"unreviewed"`; a reviewer changes it |
| `readings` | list of [reading](#reading) | **required**, ≥1 | the different words this rasm can be read as, in display order |
| `sources` | list of [source](#source) | **required**, ≥1 | where the content comes from |
| `dialect_forms` | object `{code: form}` | optional | spelling in another of `dialects` where it differs: `{"aeb": "حْبَسْ"}`. Keys must be in `dialects` |
| `registers` | list of strings | optional | registers the word is used in, shown under the headword: `["عامّي", "إعلاميّ"]` |
| `notes` | list of [note block](#note-block) | optional | notes shown at the top of the page (e.g. «فَخُّ القراءة») |
| `readings_note` | LangText | optional | a note under the list of readings (e.g. why the readings are split this way) |
| `other_in` | list of [other-in](#other-in) | optional | other dialects that say the same thing with a **different** word |
| `other_note` | LangText | optional | a caveat shown under `other_in` |
| `concept` | string | optional | the concept that links this entry to `other_in`: `"التوقّف"` |
| `lookalikes` | list of [word ref](#word-ref) | optional | other words spelled almost the same (different vowels), not part of this entry |
| `picture` | string | optional | name of a [picture](#pictures): `pictures/<name>.png` must exist |
| `etym` | string | optional | key in `etym.json` (etymologies are shared by root, so several entries can point to one) |
| `credits` | list of strings | optional | people or projects credited, e.g. `["Wiktionary (imported)", "a contributor's name"]`. The edit history itself comes from git |
| `imported` | [imported](#imported) | optional | set on entries copied in by an importer (`imports/`): which source and which of its entries. Hand-made entries have none |

There is no `id` or date: the slug identifies the entry, and git records who
changed what and when.

## Reading

One way to read (vocalise) the rasm: its own form, part of speech and meanings.

| key | type | | meaning |
|---|---|---|---|
| `form` | string | **required** | the word with vowel marks: `"حْبَسْ"` |
| `pos` | string | **required** | `"verb"`, `"noun"`, `"adjective"`, `"particle"` or `"phrase"` |
| `senses` | list of [sense](#sense) | **required**, ≥1 | the meanings, in display order |
| `ipa` | string or `null` | optional | pronunciation in IPA, **without** slashes: `"ħbes"` |
| `translit` | string or `null` | optional | Arabizi (`7bes`). Accepted, and shown if present, but not asked for: existing entries have it removed (`null`) |
| `pos_note` | LangText | optional | qualifies `pos`: `{"arb": "متعدٍّ"}`, `{"arb": "مذكّر"}` |
| `summary` | LangText | optional | a few words for the list of readings at the top of the page: `{"arb": "أوقَفَ غيرَه"}` |
| `root` | string or `null` | optional | the Arabic root, letters separated by single spaces: `"ح ب س"` (2–6 letters). `null` if the word has no Arabic root (loans). Used to list every entry on the same root |
| `pattern` | string or `null` | optional | the morphological pattern (وزن): `"فْعَل"` |
| `loan` | [loan](#loan) or `null` | optional | for loanwords |
| `noun` | [noun](#noun) | optional, only when `pos` is `noun` or `adjective` | number forms |
| `verb` | [verb](#verb) | optional, only when `pos` is `verb` | conjugation |
| `distribution` | list of [place](#place) | optional | where this reading is used, and where it is not |
| `distribution_note` | LangText | optional, needs `distribution` | a note under the distribution table |
| `note` | LangText | optional | a note on the whole reading (e.g. the legal note on الحَبْسْ) |
| `note_title` | LangText | optional, needs `note` | a heading for `note`: `{"arb": "في القانون"}` |

## Sense

One meaning of a reading.

| key | type | | meaning |
|---|---|---|---|
| `def` | LangText | **required**, ≥1 language | the definition: `{"arq": "تْوَقّفْ، بْقى في بلاصْتُو ما تحرّكْش.", "eng": "To stop, halt, stand still."}` |
| `register` | string | optional | `"عامّي"` |
| `note` | LangText | optional | a caveat on this meaning (e.g. "attested only …", "needs field confirmation") |
| `examples` | list of [example](#example) | optional, **at most 3** | |
| `synonyms` | list of [word ref](#word-ref) | optional | |
| `antonyms` | list of [word ref](#word-ref) | optional | |
| `related` | list of [word ref](#word-ref) | optional | close but distinct words; may point to another reading of this entry with `reading` |

## Smaller objects

### Note block

| key | type | | |
|---|---|---|---|
| `text` | LangText | **required** | |
| `title` | LangText | optional | `{"arb": "فَخُّ القراءة"}` |

### Example

| key | type | | |
|---|---|---|---|
| `text` | string | **required** | the example in the dialect, with vowel marks as spoken: `"حْبَسْ! راهُ الضّوْ حْمَرْ."` |
| `translit` | string or `null` | optional | Arabizi; same rule as the reading's `translit` |
| `tr` | LangText | optional | translations: `{"arb": "قِفْ! الإشارة حمراء.", "eng": "Stop! The light's red."}` |

### Word ref

Used by `synonyms`, `antonyms`, `related` and `lookalikes`.

| key | type | | |
|---|---|---|---|
| `form` | string | **required** | `"وْقَفْ"` |
| `note` | LangText | optional | `{"arb": "أقربُ مرادف، وأقلُّ تداولًا في السياق المروريّ."}` |
| `reading` | number | optional, **`related` only** | 1-based number of a reading of **this** entry that the word is: `2` |

### Loan

| key | type | | |
|---|---|---|---|
| `lang` | ISO 639-3 code | **required** | the source language: `"fra"` |
| `form` | string | **required** | the word in that language: `"téléphone"` |
| `standard` | string or `null` | optional | the Fus'ha equivalent: `"هاتف"` |
| `standard_slug` | slug or `null` | optional | the entry for `standard`, if there is one |

### Noun

All keys optional; each a string or `null` (`null` = not known / not recorded).

| key | |
|---|---|
| `singular` | `"حَبْسْ"` |
| `dual` | `"زوجْ تيليفوناتْ"` |
| `plural` | `"أحباس"` |
| `dual_note` | how the dialect forms the dual, if worth saying |

### Verb

| key | type | |
|---|---|---|
| `persons` | list of strings | the person labels, in table order: `["أنا", "نْتا", …, "هوما"]` (any subset, e.g. only `["هو"]`) |
| `tenses` | list of `{"name": string, "forms": list}` | needs `persons`; `forms` has exactly one item per person, in the same order. `""` or `null` = no such form (e.g. imperative of أنا) |
| `participles` | object `{name: form}` | `{"اسم الفاعل": "حابَسْ", "اسم المفعول": "مَحْبوسْ"}` |

All three keys are optional.

### Place

One row of a distribution table.

| key | type | | |
|---|---|---|---|
| `place` | string | **required** | `"الجزائر العاصمة"` |
| `kind` | string | **required** | `"دولة"` (country), `"منطقة"` (region) or `"مدينة"` (city) |
| `status` | string | **required** | one of the values below |

| `status` | shown as | meaning |
|---|---|---|
| `dominant` | ████ سائد | the usual word there |
| `limited` | ██░░ محدود | used, but not by everyone / not everywhere |
| `rare` | █░░░ نادر | known but rare |
| `absent` | ░░░░ غائب | looked for and **not** found |
| `unknown` | ···· لا بيانات | not looked into yet |

`absent` and `unknown` are different claims: do not use `absent` for "I don't know".

### Other-in

| key | type | | |
|---|---|---|---|
| `dialects` | list of dialect codes | **required**, ≥1 | `["arz"]` |
| `forms` | list of strings | **required**, ≥1 | the word(s) those dialects use instead: `["وقف", "بطّل"]` |

### Source

| key | type | | |
|---|---|---|---|
| `text` | string | **required** | what to cite: `"لسان العرب، مادّة حبس"` |
| `url` | string | optional | an `http://` or `https://` link |

Native-speaker knowledge is a valid source; say so (`"native speaker, Oran"`).

### Imported

| key | type | | |
|---|---|---|---|
| `source` | string | **required** | a key of `imports/sources.json`: `"vicav-cairo"`, `"maknuune"`, `"wiktionary-arz"` … |
| `id` | string | **required** | the source's own id for what this entry was made from; the same on every re-import |
| `url` | string | optional | an `http://` or `https://` link to it |

Each importer (`imports/<name>.py`) rewrites only its own entries: it keeps
their slugs (found by `source` + `id`), and deletes those the source no longer
has. `python3 imports/takedown.py <source>` deletes every entry from one source
(`--list` to see them first, `--counts` for all sources). Imported entries are
`"unreviewed"` and never merged with entries from other sources.

## Pictures

An entry may have a small drawing (`"picture": "traffic"` →
`pictures/traffic.png`). The site renders it the way it renders the region maps:
into font glyphs, one per text cell.

- **Grayscale PNG**, three values:
  - **black** (0) = ink: solid shapes and outlines;
  - **mid-grey** (128) = shaded: drawn as the maps' dither (about 25% grey);
  - **white** (255) = empty.
  Use exactly these three values (no anti-aliasing): the drawing is cut into
  sub-pixels, so in-between greys have no meaning.
- Drawn for a canvas of **14 × 7 text cells**. A cell is 8 × 20 sub-pixels, so the
  native size is 448 × 560 px (4× supersampled: 14·8·4 by 7·20·4); any other size
  is resampled to it, so keep the same aspect ratio (4:5).
- Name: like a slug (`^[a-z0-9]+(-[a-z0-9]+)*$`), one file per picture; several
  entries may share one.
- Pictures are original drawings under this repository's licence (CC BY-SA 4.0).
  No photos, no third-party images.

## What `validate.py` checks

```
python3 validate.py                 # all words/*.json
python3 validate.py words/hbs.json  # some files
python3 validate.py --selftest      # broken examples must be rejected
```

- the file is valid JSON (UTF-8), with no duplicate keys;
- `schema` is `1`; every required key is present; **no unknown keys** anywhere
  (with a "did you mean" hint);
- `slug` matches the file name and `^[a-z0-9]+(-[a-z0-9]+)*$`;
- every dialect code exists in `dialects.tsv`; `dialect_forms` keys are among the
  entry's `dialects`;
- `status`, `pos`, distribution `kind` and `status` take only the values above;
- every sense has a `def` with at least one language; at most 3 examples per sense;
- every language key is 3 lowercase letters;
- `root` is spaced Arabic letters; `related[].reading` points to an existing reading;
- `noun` only on nouns/adjectives, `verb` only on verbs; verb tense forms match the
  persons;
- `etym` is a key in `etym.json`; `picture` exists in `pictures/`;
- source URLs are http(s); no empty strings, stray whitespace or control characters;
- `imported.source` is a key of `imports/sources.json`.

Errors name the file and the JSON path, e.g.
`words/hbs.json: $.readings[0].senses[2].examples: 4 examples, at most 3`.
The script exits with status 1 if anything is wrong.
