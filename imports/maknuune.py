"""Import Maknuune, the open Palestinian Arabic lexicon, into words/.

Maknuune (Dibas, Khairallah, Habash, Sadi, Sairafy, Sarabta, Ardah; CAMeL Lab,
NYU Abu Dhabi), https://www.palestine-lexicon.org. Release used: maknuune-v1.0.1
(TSV in a zip), linked from the site's download page
https://sites.google.com/nyu.edu/palestine-lexicon/download , which says: "The
data downloaded from the following links is licensed under a Creative Commons
Attribution-ShareAlike 4.0 International license." The zip's own LICENSE.txt
starts "Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)"; this script
refuses to import if that line is missing.

The TSV has one row per (lemma, form, analysis): lemma rows, inflected rows
(VERB:P/I/C, plurals), variant rows (feminine forms etc.) and phrase rows.
Mapping:
  - a lexeme = rows with the same ROOT, LEMMA and ANALYSIS category (the part
    before ':'). It becomes one reading: form = LEMMA, senses = its distinct
    hand-written English glosses (GLOSS; glosses marked "_[auto]" were copied
    by the authors from the lemma and are used only if there is nothing else),
    def.arb = GLOSS_MSA, examples = EXAMPLE_USAGE (≤3), note = NOTES/SOURCE.
    VERB:P/I/C forms → verb tenses (3ms perfective, 3ms imperfective, 2ms
    imperative, the citation forms CAMeL uses); plural rows → noun.plural.
  - variant rows (form ≠ lemma, not a verb tense and not an auto-glossed
    plural) and phrase rows (ANALYSIS ending ':PHRASE') become readings of
    their own FORM. Multi-word forms are pos "phrase" with no root.
  - readings with the same rasm (marks stripped) are grouped into one entry,
    id "apc:<rasm>".
CAPHI++ transcriptions are not IPA, so `ipa` is left out. LEMMA_BW/FORM_BW
(Buckwalter) and ANNOTATOR are not used.

    python3 -I imports/maknuune.py          # download if needed, import
    python3 -I imports/maknuune.py --dry    # map and validate, write nothing
"""
import csv, io, os, re, sys, urllib.request, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

SOURCE = "maknuune"
DIALECT = "apc"
ZIP_URL = "https://drive.google.com/uc?id=1prIUi6nw9DHVkvBx0YiVcm6aQYYfqXLy&export=download"
PAGE = "https://sites.google.com/nyu.edu/palestine-lexicon/download"
CACHE = os.path.join(common.CACHE, SOURCE)
ZIP = os.path.join(CACHE, "maknuune-v1.zip")
UA = "qamus-import/1.0"

META = {
    "name": "Maknuune — Palestinian Arabic lexicon",
    "url": "https://www.palestine-lexicon.org",
    "licence": "CC BY-SA 4.0",
    "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    "retrieved": "2026-12-12",
    "credit": "Maknuune (imported)",
    "cite": "Maknuune: a Palestinian Arabic lexicon (Dibas et al.), CC BY-SA 4.0",
}

# ANALYSIS category → (pos, English label for pos_note or None)
CATEGORY = {
    "VERB": ("verb", None),
    "VERB_PSEUDO": ("particle", "pseudo-verb"),
    "VERB_NOM": ("particle", "verbal noun (ism fi'l)"),
    "NOUN": ("noun", None),
    "NOUN_ACT": ("noun", "active participle"),
    "NOUN_PASS": ("noun", "passive participle"),
    "NOUN_PROP": ("noun", "proper noun"),
    "NOUN_NUM": ("noun", "numeral"),
    "NOUN_QUANT": ("noun", "quantifier"),
    "ADJ": ("adjective", None),
    "ADJ/NOUN": ("adjective", "adjective / noun"),
    "ADJ_COMP": ("adjective", "comparative"),
    "ADJ_NUM": ("adjective", "ordinal numeral"),
    "ADV": ("particle", "adverb"),
    "ADV_INTERROG": ("particle", "interrogative adverb"),
    "ADV_REL": ("particle", "relative adverb"),
    "CONJ": ("particle", "conjunction"),
    "CONJ_SUB": ("particle", "subordinating conjunction"),
    "PREP": ("particle", "preposition"),
    "PRON": ("particle", "pronoun"),
    "PRON_DEM": ("particle", "demonstrative pronoun"),
    "PRON_REL": ("particle", "relative pronoun"),
    "PRON_INTERROG": ("particle", "interrogative pronoun"),
    "PRON_EXCLAM": ("particle", "exclamative pronoun"),
    "INTERJ": ("particle", "interjection"),
    "PART": ("particle", None),
    "PART_DET": ("particle", "determiner"),
    "PART_FOCUS": ("particle", "focus particle"),
    "PART_FUT": ("particle", "future particle"),
    "PART_INTERROG": ("particle", "interrogative particle"),
    "PART_NEG": ("particle", "negative particle"),
    "PART_PROG": ("particle", "progressive particle"),
    "PART_RESTRICT": ("particle", "restrictive particle"),
    "PART_VOC": ("particle", "vocative particle"),
    "ABBREV": ("particle", "abbreviation"),
}
FEATS = {"MS": "masculine singular", "FS": "feminine singular", "SF": "feminine singular",
         "MP": "masculine plural", "FP": "feminine plural", "P": "plural", "PL": "plural",
         "S": "singular", "D": "dual"}
PLURAL = {"P", "PL", "MP", "FP"}
PERSONS = ["هو", "إنتَ"]
AUTO = re.compile(r"_?\[auto\]\s*$")
ARABIC = re.compile("[ء-ي]")


def download():
    if os.path.exists(ZIP):
        return
    os.makedirs(CACHE, exist_ok=True)
    req = urllib.request.Request(ZIP_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    if not data.startswith(b"PK"):
        raise SystemExit("download is not a zip (Google Drive may want a confirmation)")
    with open(ZIP + ".part", "wb") as f:
        f.write(data)
    os.replace(ZIP + ".part", ZIP)


def load():
    with zipfile.ZipFile(ZIP) as z:
        names = [n for n in z.namelist() if not n.startswith("__MACOSX")]
        lic = [n for n in names if n.endswith("LICENSE.txt")]
        tsv = [n for n in names if n.endswith(".tsv")]
        if len(tsv) != 1 or not lic:
            raise SystemExit("unexpected zip contents: %r" % names)
        first = z.read(lic[0]).decode("utf-8").strip().splitlines()[0]
        if "CC BY-SA 4.0" not in first:
            raise SystemExit("licence changed? LICENSE.txt starts %r" % first)
        text = z.read(tsv[0]).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE))
    return os.path.basename(tsv[0]), rows


def gloss(s):
    """'needle;injection_[auto]' → ('needle; injection', True)."""
    auto = bool(AUTO.search(s))
    s = AUTO.sub("", s).replace("_", " ")
    parts = [common.clean(p) for p in s.split(";")]
    return "; ".join(p for p in parts if p), auto


def msa(s):
    parts = []
    for p in (s or "").split("#"):
        p = common.clean(p)
        if p and p not in parts:
            parts.append(p)
    return "؛ ".join(parts) or None


def examples(s):
    out = []
    for p in (s or "").split("#"):
        p = common.clean(p)
        if p and p not in out:
            out.append(p)
    return out


def root_of(r):
    if r["ROOT"] == "NTWS":
        return None
    letters = [common.clean(x) for x in r["ROOT"].split(".")]
    root = " ".join(x for x in letters if x)
    return root if 2 <= len(letters) <= 6 and common.validate.ROOT_RE.match(root) else None


def split_analysis(a):
    cat, _, feat = a.strip().partition(":")
    return cat, feat


class Reading:
    def __init__(self, form, cat, root, pos, first_id):
        self.form, self.cat, self.root, self.pos = form, cat, root, pos
        self.first = first_id
        self.feats = []
        self.senses = []          # [eng, arb set, examples, notes]
        self.plurals = []
        self.tenses = {"P": [], "I": [], "C": []}

    def add_sense(self, eng, arb, exs, note):
        for s in self.senses:
            if s[0] == eng:
                break
        else:
            s = [eng, [], [], []]
            self.senses.append(s)
        if arb and arb not in s[1]:
            s[1].append(arb)
        for x in exs:
            if x not in s[2]:
                s[2].append(x)
        if note and note not in s[3]:
            s[3].append(note)

    def add_examples(self, eng, exs):
        """Examples of an inflected row: to the sense with the same gloss, else the first."""
        if not self.senses:
            return
        s = next((s for s in self.senses if s[0] == eng), self.senses[0])
        for x in exs:
            if x not in s[2]:
                s[2].append(x)

    def build(self):
        r = {"form": self.form, "pos": self.pos}
        label = CATEGORY.get(self.cat, (None, None))[1] if self.pos != "phrase" else None
        feats = [FEATS[f] for f in self.feats if f in FEATS]
        note = ", ".join(x for x in [label] + sorted(set(feats), key=feats.index) if x)
        if note and self.pos != "phrase":
            r["pos_note"] = {"eng": note}
        if self.root and self.pos != "phrase":
            r["root"] = self.root
        senses = []
        for eng, arb, exs, notes in self.senses:
            d = {"eng": eng}
            if arb:
                d["arb"] = "؛ ".join(arb)
            s = {"def": d}
            if notes:
                s["note"] = {"eng": "; ".join(notes)}
            if exs:
                s["examples"] = [{"text": x} for x in exs[:3]]
            senses.append(s)
        r["senses"] = senses
        plurals = [p for p in self.plurals if p != self.form]
        if plurals and self.pos in ("noun", "adjective"):
            r["noun"] = {"plural": "، ".join(plurals)}
        if self.pos == "verb" and any(self.tenses.values()):
            t = self.tenses
            persons = PERSONS if t["C"] else PERSONS[:1]
            tenses = []
            for key, name, who in (("P", "الماضي", 0), ("I", "المضارع", 0), ("C", "الأمر", 1)):
                if t[key]:
                    forms = [""] * len(persons)
                    forms[who] = "، ".join(t[key])
                    tenses.append({"name": name, "forms": forms})
            r["verb"] = {"persons": persons, "tenses": tenses}
        return r


def note_of(r):
    parts = []
    n, src = common.clean(r["NOTES"]), common.clean(r["SOURCE"])
    if n:
        parts.append(n)
    if src:
        parts.append("Source: " + src)
    return "; ".join(parts) or None


def main():
    dry = "--dry" in sys.argv
    download()
    tsv, rows = load()
    stats = {"rows": len(rows), "no_arabic": 0, "no_gloss": 0, "unknown_tag": 0}

    readings = {}   # (form, cat, root) → Reading

    def reading(form, cat, root, pos, rid):
        k = (form, cat, root)
        if k not in readings:
            readings[k] = Reading(form, cat, root, pos, rid)
        return readings[k]

    lexemes = {}
    for r in rows:
        r = {k: (v or "").strip() for k, v in r.items()}
        cat, feat = split_analysis(r["ANALYSIS"])
        if feat == "PHRASE":
            cat_base = cat
            if cat_base not in CATEGORY:
                stats["unknown_tag"] += 1
                continue
            form = common.clean(r["FORM"]) or ""
            if not ARABIC.search(form):
                stats["no_arabic"] += 1
                continue
            eng, _ = gloss(r["GLOSS"])
            if not eng:
                stats["no_gloss"] += 1
                continue
            multi = " " in form
            pos = "phrase" if multi else CATEGORY[cat_base][0]
            rd = reading(form, "PHRASE" if multi else cat_base, None if multi else root_of(r), pos, int(r["ID"]))
            rd.add_sense(eng, msa(r["GLOSS_MSA"]), examples(r["EXAMPLE_USAGE"]), note_of(r))
            continue
        if cat not in CATEGORY:
            stats["unknown_tag"] += 1
            continue
        lexemes.setdefault((r["ROOT"], r["LEMMA"], cat), []).append((r, feat))

    for (_, lemma, cat), group in lexemes.items():
        lemma = common.clean(lemma) or ""
        pos = CATEGORY[cat][0]
        if " " in lemma:
            pos = "phrase"
        first = min(int(r["ID"]) for r, _ in group)
        root = root_of(group[0][0])
        if not ARABIC.search(lemma):
            stats["no_arabic"] += len(group)
            continue
        base, inflected = [], []
        for r, feat in group:
            form = common.clean(r["FORM"]) or ""
            if cat == "VERB" and feat in ("P", "I", "C"):
                base.append((r, feat, form))
            elif form == lemma:
                base.append((r, feat, form))
            else:
                inflected.append((r, feat, form))
        rd = reading(lemma, cat, root, pos, first)
        # senses: hand-written glosses of the base rows; auto glosses only as a fallback
        cands = [(r, f) for r, f, _ in base] or [(r, f) for r, f, _ in inflected if f in PLURAL]
        hand = [(r, f) for r, f in cands if not gloss(r["GLOSS"])[1]]
        for r, feat in (hand or cands):
            eng, _ = gloss(r["GLOSS"])
            if not eng:
                stats["no_gloss"] += 1
                continue
            rd.add_sense(eng, msa(r["GLOSS_MSA"]), examples(r["EXAMPLE_USAGE"]), note_of(r))
        for r, feat, form in base:
            if cat == "VERB" and feat in rd.tenses and form and form not in rd.tenses[feat]:
                rd.tenses[feat].append(form)
            elif cat != "VERB" and feat not in rd.feats:
                rd.feats.append(feat)
        for r, feat, form in base:
            if (r, feat) not in (hand or cands):
                rd.add_examples(gloss(r["GLOSS"])[0], examples(r["EXAMPLE_USAGE"]))
        for r, feat, form in inflected:
            eng, auto = gloss(r["GLOSS"])
            if not ARABIC.search(form) or not eng:
                stats["no_gloss" if ARABIC.search(form) else "no_arabic"] += 1
                continue
            if feat in PLURAL and pos in ("noun", "adjective"):
                if form not in rd.plurals:
                    rd.plurals.append(form)
                if auto or eng in [s[0] for s in rd.senses]:
                    rd.add_examples(eng, examples(r["EXAMPLE_USAGE"]))
                    continue
            # a variant with its own gloss (or a feminine form etc.): its own reading
            vpos = "phrase" if " " in form else pos
            vr = reading(form, cat, None if vpos == "phrase" else root, vpos, int(r["ID"]))
            if feat and feat not in vr.feats:
                vr.feats.append(feat)
            vr.add_sense(eng, msa(r["GLOSS_MSA"]), examples(r["EXAMPLE_USAGE"]), note_of(r))
        if not rd.senses:
            del readings[(lemma, cat, root)]

    entries = {}
    for rd in sorted(readings.values(), key=lambda x: x.first):
        if not rd.senses:
            continue
        rasm = common.clean(common.strip_marks(rd.form))
        if not rasm or not ARABIC.search(rasm):
            stats["no_arabic"] += 1
            continue
        entries.setdefault(rasm, []).append(rd)

    url = PAGE
    out = []
    for rasm, rds in entries.items():
        out.append({
            "rasm": rasm,
            "dialects": [DIALECT],
            "status": "unreviewed",
            "readings": [rd.build() for rd in rds],
            "sources": [{"text": META["cite"], "url": url}],
            "credits": [META["credit"]],
            "imported": {"source": SOURCE, "id": "%s:%s" % (DIALECT, rasm), "url": url},
        })
    print("rows %(rows)d, skipped: no Arabic %(no_arabic)d, no gloss %(no_gloss)d, unknown tag %(unknown_tag)d" % stats)
    print("readings %d, entries %d" % (sum(len(v) for v in entries.values()), len(out)))
    common.register(SOURCE, META)
    common.write(SOURCE, out, dry=dry)


if __name__ == "__main__":
    main()
