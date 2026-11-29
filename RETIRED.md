# مداخل مسحوبة — retired entries

Entries removed from `dialects.tsv` after verification, and why. **Read this before
re-importing from Ethnologue, Glottolog or any aggregator** — both of these are still
present in third-party data dumps and will come back on the next scrape unless the
import filters them.

---

## `bbz` — العربية البابالية الكريولية · Babalia Creole Arabic

Removed 2026-07-30. **The variety does not exist.**

ISO 639-3 retired `bbz` on 2020-01-23 under change request 2019-013. On the
retirement form the checked reason is *"There is no evidence that the language
exists"* — not the adjacent *"equivalent to another ISO 639-3 language"* box — and
**no replacement code was issued**. The rationale reads:

> The inclusion of this language came about from a misunderstanding of a study of
> Chadian Arabic. No one else has ever reported the presence of a unique language
> among these people.

Filed by Ken Decker (Ethnologue), supported by Joey Lovestrand (SIL Chad). The only
fieldwork ever aimed at the question is Lovestrand's *The dubious existence of an
Arabic creole in Chad*, which concluded against it. Glottolog's `baba1273` is a
retired bookkeeping stub carrying **zero descriptive references**.

What actually exists is two things, neither of them this entry:

- the Babalia speak **Chadian Arabic** — already covered by `shu`;
- their ancestral language was **Berakou `bxv`**, a Central Sudanic (Sara) language,
  now extinct — not Arabic, so out of scope for this dictionary entirely.

The circulating "90% Chadian Arabic / 10% Berakou" formula is a misreading of that
language shift as a mixed lect. Removed rather than merged into `shu`: there is no
lexicon to fold in, and merging would import the false creole claim onto a real page.

## `jrb` — العربية اليهودية · Judeo-Arabic

Removed 2026-07-30. **Real field of study, but a container — not a speech community.**

`jrb` is an ISO 639-3 **macrolanguage** (Scope=M). Its members are exactly `aju`
(Moroccan), `jye` (Yemeni), `yhd` (Iraqi), `yud` (Tripolitanian) and `ajt`
(Tunisian) — **all five already have their own entries here**. Glottolog assigns it
no glottocode at all, because Glottolog does not code macrolanguages. Nobody speaks
"Judeo-Arabic" as opposed to Judeo-Moroccan or Judeo-Baghdadi.

Its own row conceded the double count: speakers were given as
«نحو ٢٤٠ ألف متحدث (٢٠٢٢، **مجموع الفروع**)» — the sum of the branches. Its region
box likewise contained 100% of all five member boxes.

Judeo-Arabic as a *subject* — Hebrew-script orthography, the Hebrew/Aramaic lexical
stratum, the sharḥ calque-translation tradition, Blau's and Hary's grammars, the
Geniza corpus — is real and worth covering. It belongs in an essay or a group
heading over the five member entries, not in a page that competes with them.

---

## Checked and NOT retired

Flagged during the same sweep and cleared on defence — do not remove these:

- **`ajt` العربية اليهودية التونسية** — a normal ISO member language with a full
  monograph behind it (David Cohen, *Le parler arabe des Juifs de Tunis*).
- **`ajp` الشامية الجنوبية** — ISO merged it into `apc` in 2023 (CR 2022-006), but
  that change request modifies and expands; the *retire* box is unchecked. A registry
  merge is not non-existence. Standard dialectological division; keep.
- **`khuzistaniyya` الخوزستانية** — has its own 399-page Brill reference grammar
  (Leitner 2022) and its own EALL headword.
- **`fusha-turathiyya` الفصحى التراثية** — Glottolog `clas1259` is a first-class
  languoid; Classical is MSA's sibling, not a register nested inside `arb`.

Extinct, tiny, and code-less are **not** grounds for removal on their own — Andalusi
and Siculo are extinct and entirely real.

## Known data bugs, still open

- `apc` is scoped to the whole Levant (58M) and so double-counts the ~17M speakers of
  `shamiyya-janubiyya`. Fix by re-scoping `apc` to North Levantine.
- The `acm` region column claims «... وخوزستان», double-claiming `khuzistaniyya`'s
  speakers.
