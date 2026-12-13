#!/usr/bin/env python3
"""Import the VICAV dictionaries (ACDH-CH, Austrian Academy of Sciences;
CC BY-SA 4.0, github.com/acdh-oeaw/vicav-content/vicav_dicts).

    python3 -I imports/vicav.py               # all five dictionaries
    python3 -I imports/vicav.py vicav-cairo   # some
    python3 -I imports/vicav.py --dry         # report only, write nothing
    python3 -I imports/vicav.py --sample 20   # print 20 converted lemmas per dictionary

VICAV writes the dialects in a Latin transcription (maṭār, l-akṯarīya). The
Arabic `form` is derived from it deterministically, letter by letter, with the
vowels as marks (L2A below). Where VICAV also gives the Arabic spelling (Cairo,
MSA), that spelling is kept and only the marks are taken from the transcription
(align()). The transcription itself goes into `ipa`, converted symbol by symbol.
"""
import os, re, sys, unicodedata, urllib.request, xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

RAW = "https://raw.githubusercontent.com/acdh-oeaw/vicav-content/master/vicav_dicts/"
BLOB = "https://github.com/acdh-oeaw/vicav-content/blob/master/vicav_dicts/"
NS = "{http://www.tei-c.org/ns/1.0}"
XL = "{http://www.w3.org/XML/1998/namespace}lang"
XID = "{http://www.w3.org/XML/1998/namespace}id"

DICTS = {
    "vicav-tunis": dict(file="dc_tunico.xml", dialect="aeb", g="ڨ", emph_z="ðˤ",
                        title="The TUNICO Dictionary (Tunis Arabic)", authors=["Stephan Procházka"]),
    "vicav-cairo": dict(file="dc_arz_eng_publ.xml", dialect="arz", g="ج", emph_z="zˤ",
                        title="The VICAV Dictionary of Egyptian Arabic (Cairo)",
                        authors=["Karlheinz Mörth", "Tarek Eltayeb"]),
    "vicav-damascus": dict(file="dc_apc_eng_publ.xml", dialect="apc", g="گ", emph_z="zˤ",
                           title="A digital dictionary of Damascus Arabic (VICAV)",
                           authors=["Carmen Berlinches Ramos", "Stephan Procházka"]),
    "vicav-baghdad": dict(file="dc_acm_baghdad_eng_001.xml", dialect="acm", g="گ", emph_z="ðˤ",
                          title="VICAV Dictionary of Baghdad Arabic",
                          authors=["Stephan Procházka", "Fady Yousuf"]),
    "vicav-msa": dict(file="dc_ar_en_publ.xml", dialect="arb", g="ج", emph_z="ðˤ",
                      title="A Machine-readable Dictionary of Modern Standard Arabic (VICAV)",
                      authors=["Stephan Procházka", "Lea Müller-Funk", "Karlheinz Mörth"]),
}

# ── Latin transcription → Arabic script ──────────────────────────────────
FATHA, KASRA, DAMMA, SUKUN, SHADDA = "َ", "ِ", "ُ", "ْ", "ّ"
CONS = {
    "b": "ب", "ḅ": "ب", "t": "ت", "ṯ": "ث", "ǧ": "ج", "ž": "ج", "j": "ج", "ḥ": "ح",
    "x": "خ", "ḫ": "خ", "d": "د", "ḏ": "ذ", "r": "ر", "ṛ": "ر", "z": "ز", "s": "س",
    "š": "ش", "ṣ": "ص", "ḍ": "ض", "ṭ": "ط", "ẓ": "ظ", "ḓ": "ظ", "ʕ": "ع", "ġ": "غ",
    "f": "ف", "q": "ق", "k": "ك", "l": "ل", "ḷ": "ل", "m": "م", "ṃ": "م", "n": "ن",
    "ṇ": "ن", "h": "ه", "w": "و", "y": "ي", "ʔ": "ء", "ˀ": "ء", "č": "چ", "p": "پ",
    "v": "ڤ", "g": None,                       # g: per dictionary
}
SHORT = {"a": FATHA, "ä": FATHA, "e": KASRA, "i": KASRA, "í": KASRA, "ə": KASRA,
         "ǝ": KASRA, "ә": KASRA, "u": DAMMA, "o": DAMMA, "ó": DAMMA, "ü": DAMMA}
LONG = {"ā": (FATHA, "ا"), "ǟ": (FATHA, "ا"), "ī": (KASRA, "ي"), "ū": (DAMMA, "و"),
        "ǖ": (DAMMA, "و"), "ē": (FATHA, "ي"), "ō": (FATHA, "و"), "ȫ": (FATHA, "و"),
        "ȭ": (FATHA, "و")}
I_CLASS, U_CLASS = {"e", "i", "í", "ə", "ǝ", "ә", "ī", "ē"}, {"u", "o", "ó", "ü", "ū", "ō", "ǖ", "ȫ", "ȭ"}
ARTICLE = {"l", "il", "el", "əl", "ǝl", "әl", "al", "ul", "äl"}
SUN = set("tṯdḏrzsšṣḍṭẓḓlnṇṛḷ")
PUNCT = {",": "،", "?": "؟", ";": "؛", ".": ".", "!": "!", ":": ":", "…": "…", "\"": "\"",
         "«": "«", "»": "»", "(": "(", ")": ")"}


def normalize(s):
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"[‎‏‪-‮﻿]", "", s)
    s = s.replace("ḏ̣", "ẓ").replace("g̣", "g").replace("̣", "")
    s = s.replace("ᵊ", "").replace("ᴵ", "").replace("...", "…")
    return s.strip()


def clean_lemma(s):
    """Editorial marks off a lemma: '!ʔaṣdīr', '**!ʕarabi', 'mabrūk!', '(mā) ʕadā'."""
    s = normalize(s)
    s = re.sub(r"^[!*+\s]+|[!*+\s]+$", "", s)
    s = re.sub(r"\s*\(([^)]*)\)\s*", lambda m: " " if s.strip() != m.group(0).strip() else m.group(1), s)
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return s.lower()


class Cell:
    """One Arabic letter (or seat) with the marks after it; `lat` is what it
    came from, for aligning with a written spelling."""
    __slots__ = ("ch", "marks", "lat", "kind")

    def __init__(self, ch, lat, kind, marks=""):
        self.ch, self.lat, self.kind, self.marks = ch, lat, kind, marks


class L2A:
    def __init__(self, g):
        self.cons = dict(CONS, g=g)
        self.q = False          # this word's ʔ is a reflex of q (set per lemma)
        self.verb = False       # a verb: final -a is written ى (mša → مْشَى)

    def word_cells(self, w, nominal):
        """One space-free word ('l-akṯarīya', 'b-ǝl-ʔāxer') → [Cell]."""
        parts = [p for p in w.split("-") if p != ""]
        seq, i = [], 0       # seq: ('C', lat, double) / ('V', lat) / ('ART',)
        while i < len(parts):
            p = parts[i]
            nxt = parts[i + 1] if i + 1 < len(parts) else None
            m = re.fullmatch(r"[iəǝeaäuә]?(.)", p)
            if nxt and p in ARTICLE:
                seq.append(("ART",))
            elif nxt and m and m.group(1) in SUN and m.group(1) in self.cons and nxt.startswith(m.group(1)):
                seq.append(("ART",))       # iš-šams: the article, assimilated
            else:
                seq.extend(self.letters(p))
            i += 1
        # doubled consonants → one consonant with shadda (also across ART for iš-šams)
        out = []
        for t in seq:
            if t[0] == "C" and out and out[-1][0] == "C" and out[-1][1] == t[1] and not out[-1][2]:
                out[-1] = ("C", t[1], True)
            else:
                out.append(t)
        return self.render(out, nominal)

    def letters(self, p):
        out = []
        # ḥuṛṛīya → ḥuṛṛiyya (حُرِّيَّة), ʕadūw → ʕaduww
        p = p.replace("īy", "iyy").replace("ūw", "uww")
        for ch in p:
            if ch in self.cons:
                out.append(("C", ch, False))
            elif ch in SHORT or ch in LONG:
                out.append(("V", ch))
            # anything else (digits, stray symbols) is dropped
        return out

    def render(self, seq, nominal):
        cells = []
        n = len(seq)

        def vowel_after(k):
            return seq[k + 1][1] if k + 1 < n and seq[k + 1][0] == "V" else None

        def vowel_before(k):
            return seq[k - 1][1] if k > 0 and seq[k - 1][0] == "V" else None

        k = 0
        start = True                                    # at the start of the written word
        while k < n:
            t = seq[k]
            if t[0] == "ART":
                cells += [Cell("ا", "ART", "A"), Cell("ل", "ART", "A")]
                start = True                # the word proper starts after the article
                # assimilated article: the next consonant is doubled
                if k + 1 < n and seq[k + 1][0] == "C" and seq[k + 1][1] in SUN and seq[k + 1][1] != "l":
                    seq[k + 1] = ("C", seq[k + 1][1], True)
                k += 1
                continue
            if t[0] == "V":
                v = t[1]
                if start or (cells and cells[-1].kind in ("L",)) or (k > 0 and seq[k - 1][0] == "V"):
                    # a vowel with no consonant before it: write a seat
                    if v in LONG:
                        if v in ("ā", "ǟ") and start:
                            cells.append(Cell("آ", v, "S"))
                        else:
                            mark, letter = LONG[v]
                            seat = "إ" if v in I_CLASS else "أ" if start else "ئ" if v in I_CLASS else "ء"
                            cells.append(Cell(seat, v, "S", mark))
                            cells.append(Cell(letter, v, "L"))
                    else:
                        seat = "أ" if v not in I_CLASS else "ا"
                        if not start:
                            seat = "ئ" if v in I_CLASS else "ؤ" if v in U_CLASS else "ء"
                        cells.append(Cell(seat, v, "S", SHORT[v]))
                    start = False
                    k += 1
                    continue
                # a vowel after a consonant is written by the consonant; skip
                k += 1
                continue
            # consonant
            _, lat, double = t
            ch = self.cons[lat]
            if lat in ("ʔ", "ˀ"):
                ch = "ق" if self.q else self.hamza(seq, k, start)
            start = False
            marks = SHADDA if double else ""
            v = vowel_after(k)
            last = (k + 1 == n) or (v is not None and k + 2 == n)
            if v in SHORT:
                if last and v in ("a", "ä", "e", "ə", "ǝ") and nominal:
                    cells.append(Cell(ch, lat, "C", marks + FATHA))
                    cells.append(Cell("ة", "T", "T"))
                elif last and v in ("a", "ä"):
                    cells.append(Cell(ch, lat, "C", marks + FATHA))
                    cells.append(Cell("ى" if self.verb else "ا", v, "F"))
                elif last and v in ("i", "e", "í", "ə", "ǝ", "ә"):
                    cells.append(Cell(ch, lat, "C", marks + KASRA))
                    cells.append(Cell("ي", v, "F"))
                elif last and v in ("u", "o", "ó", "ü"):
                    cells.append(Cell(ch, lat, "C", marks + DAMMA))
                    cells.append(Cell("و", v, "F"))
                else:
                    cells.append(Cell(ch, lat, "C", marks + SHORT[v]))
                k += 2
            elif v in LONG:
                mark, letter = LONG[v]
                if lat in ("ʔ", "ˀ") and ch == "آ":
                    cells.append(Cell("آ", lat, "C", marks))
                else:
                    cells.append(Cell(ch, lat, "C", marks + mark))
                    cells.append(Cell(letter, v, "L"))
                k += 2
            elif k + 1 < n and seq[k + 1][0] == "ART":
                cells.append(Cell(ch, lat, "C", marks + ("" if lat == "w" else KASRA)))   # b-il- → بِال
                k += 1
            else:
                cells.append(Cell(ch, lat, "C", marks or SUKUN))
                k += 1
        return cells

    def hamza(self, seq, k, start):
        nv = seq[k + 1][1] if k + 1 < len(seq) and seq[k + 1][0] == "V" else None
        pv = seq[k - 1][1] if k > 0 and seq[k - 1][0] == "V" else None
        if start:
            if nv in ("ā", "ǟ"):
                return "آ"
            return "إ" if nv in I_CLASS else "أ"
        if nv in I_CLASS or pv in I_CLASS:
            return "ئ"
        if nv in U_CLASS or pv in U_CLASS:
            return "ؤ"
        if nv is None:
            return "أ" if pv in ("a", "ä") else "ء"
        if nv in ("ā", "ǟ") and pv not in LONG:
            return "آ"
        return "أ" if pv not in LONG else "ء"

    def convert(self, text, nominal, adverb=False):
        """A whole lemma or sentence → [Cell], words separated by Cell(' ').
        adverb: final -an is tanwīn (šukran → شُكْرًا)."""
        cells = []
        toks = re.findall(r"[^\s,?;.!:…\"«»()]+|[,?;.!:…\"«»()]", normalize(text).lower())
        for ti, tok in enumerate(toks):
            nxt = toks[ti + 1] if ti + 1 < len(toks) else None
            if tok in PUNCT:
                cells.append(Cell(PUNCT[tok], tok, "P"))
                continue
            if cells:
                cells.append(Cell(" ", " ", "P"))
            if adverb and re.search(r"[^aā]an$", tok):
                cells.extend(self.word_cells(tok[:-2], False))
                cells[-1].marks = cells[-1].marks.replace(SUKUN, "") + "\u064b"
                cells.append(Cell("ا", "a", "F"))
                continue
            if nominal and nxt and nxt not in PUNCT and re.search(r"[^aāiī][ai]t$", tok) and len(tok) > 4:
                tok = tok[:-1] + "a"    # construct state: ʔiǧāzat sōq → إِجَازَة سَوق
            short_word = len(re.sub(r"[^a-zāēīōūəǝäšṣḍṭẓḥʕʔġḏṯž]", "", tok)) <= 3
            cells.extend(self.word_cells(tok, nominal and not short_word))
        return cells


def text_of(cells):
    s = "".join(c.ch + c.marks for c in cells)
    s = re.sub(r" +([،؟؛.!:…)»])", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


# written spelling ← transcription: which Arabic letters each Latin symbol may be
CAND = {"t": "تطثة", "s": "سصث", "z": "زذظ", "d": "دضذ", "ḍ": "ضظ", "ẓ": "ظضز",
        "h": "هة", "ʔ": "ءأإآؤئقعا", "ˀ": "ءأإآؤئقعا", "g": "جقگ", "ǧ": "ج", "k": "كق",
        "q": "قءأ", "ā": "اىآ", "ī": "يى", "ū": "و", "ē": "يىا", "ō": "و", "y": "يى",
        "w": "و", "T": "ةهاى", "ART": "ال"}
SOFT = set("اويىءأ")


def align(cells, orth):
    """Put the transcription's vowel marks on the dictionary's own spelling.
    Returns the vocalised spelling, or None if the two disagree too much."""
    A = [c for c in cells]
    B = list(orth)
    n, m = len(A), len(B)
    INF = 1e9

    def sub(c, b):
        if c.ch == b:
            return 0
        if b in CAND.get(c.lat, "") or (c.kind == "S" and b in "اأإآءئؤ") or (c.kind == "F" and b in "اويى"):
            return 0
        return 1.3

    def dele(c):                    # a transcribed letter that is not written
        return 0.5 if c.kind in ("S", "L", "F", "T") else 1.0

    def ins(b):                     # a written letter not in the transcription
        return 0.4 if b in SOFT else 1.0

    D = [[INF] * (m + 1) for _ in range(n + 1)]
    D[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            d = D[i][j]
            if d == INF:
                continue
            if i < n and j < m and D[i + 1][j + 1] > d + sub(A[i], B[j]):
                D[i + 1][j + 1] = d + sub(A[i], B[j])
            if i < n and D[i + 1][j] > d + dele(A[i]):
                D[i + 1][j] = d + dele(A[i])
            if j < m and D[i][j + 1] > d + ins(B[j]):
                D[i][j + 1] = d + ins(B[j])
    if D[n][m] > max(1.5, 0.25 * m):
        return None
    out, i, j = [], n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and D[i][j] == D[i - 1][j - 1] + sub(A[i - 1], B[j - 1]):
            a, b = A[i - 1], B[j - 1]
            if b == "ا" and a.lat in ("ʔ", "ˀ") and a.ch in "أآ":
                b = a.ch                        # VICAV often writes initial hamza as a bare alif
            out.append(b + (a.marks if (b not in "اىة " or a.kind in ("S", "C")) else ""))
            i, j = i - 1, j - 1
        elif i > 0 and D[i][j] == D[i - 1][j] + dele(A[i - 1]):
            i -= 1
        else:
            out.append(B[j - 1])
            j -= 1
    return "".join(reversed(out))


# ── transcription → IPA ──────────────────────────────────────────────────
IPA = {"ā": "aː", "ǟ": "æː", "ä": "æ", "ē": "eː", "ī": "iː", "ō": "oː", "ȫ": "øː", "ȭ": "oː",
       "ū": "uː", "ǖ": "yː", "ü": "y", "í": "i", "ó": "o", "ə": "ə", "ǝ": "ə", "ә": "ə",
       "š": "ʃ", "ž": "ʒ", "ǧ": "dʒ", "j": "dʒ", "ḥ": "ħ", "ḫ": "x", "ṯ": "θ", "ḏ": "ð",
       "ṣ": "sˤ", "ḍ": "dˤ", "ṭ": "tˤ", "ḓ": "ðˤ", "ġ": "ɣ", "ʔ": "ʔ", "ˀ": "ʔ", "y": "j",
       "č": "tʃ", "ṛ": "rˤ", "ḷ": "lˤ", "ḅ": "bˤ", "ṃ": "mˤ", "ṇ": "nˤ", "-": ""}


def to_ipa(s, emph_z):
    s = clean_lemma(s)
    return "".join(emph_z if ch == "ẓ" else IPA.get(ch, ch) for ch in s).replace("…", "…").strip()


# ── TEI → entries ────────────────────────────────────────────────────────
POS = {"verb": "verb", "modalVerb": "verb", "pseudoVerb": "verb", "modal": "verb",
       "adjective": "adjective", "participle": "adjective", "activeParticiple": "adjective",
       "activeParticple": "adjective", "passiveParticiple": "adjective", "elative": "adjective",
       "nounPhrase": "phrase", "verbPhrase": "phrase", "phrase": "phrase"}
NOUNISH = {"noun", "collectiveNoun", "unitNoun", "pluralNoun", "verbalNoun", "properNoun",
           "properName", "instanceNoun", "numeral", "ordinal", "ordinalNumber", "fraction"}
POS_NOTE = {"collectiveNoun": "collective noun", "unitNoun": "unit noun", "pluralNoun": "plural noun",
            "verbalNoun": "verbal noun", "properNoun": "proper noun", "properName": "proper noun",
            "instanceNoun": "instance noun", "numeral": "numeral", "ordinal": "ordinal",
            "ordinalNumber": "ordinal", "fraction": "fraction", "participle": "participle",
            "activeParticiple": "active participle", "activeParticple": "active participle",
            "passiveParticiple": "passive participle", "elative": "elative", "adverb": "adverb",
            "preposition": "preposition", "conjunction": "conjunction", "interjection": "interjection",
            "interrogative": "interrogative", "personalPronoun": "personal pronoun",
            "demonstrativePronoun": "demonstrative pronoun", "relativePronoun": "relative pronoun",
            "pronoun": "pronoun", "pronominalSuffix": "pronominal suffix", "modal": "modal",
            "modalVerb": "modal verb", "pseudoVerb": "pseudo-verb", "quantifier": "quantifier",
            "complexPreposition": "complex preposition", "interrogativeAdverb": "interrogative adverb",
            "negatedPersonalPronoun": "negated personal pronoun", "indefinite": "indefinite",
            "indefinitePronoun": "indefinite pronoun", "presentativeParticle": "presentative particle",
            "responseParticle": "response particle", "genitiveParticle": "genitive particle"}
LANG3 = {"en": "eng", "de": "deu", "fr": "fra", "es": "spa", "it": "ita"}
LAT_ROOT = dict((k, v) for k, v in CONS.items() if v)
LAT_ROOT.update({"ʔ": "ء", "ˀ": "ء"})


def pos_of(raw, lemma):
    if " " in lemma and raw not in ("verb",):
        return "phrase"
    if raw in NOUNISH:
        return "noun"
    return POS.get(raw, "particle" if raw and raw != "-" else "noun")


def root_of(raw, g):
    if not raw:
        return None
    raw = normalize(raw).lower().replace("-", "")
    if " " in raw or not raw:
        return None
    letters = []
    for ch in raw:
        a = g if ch == "g" else LAT_ROOT.get(ch)
        if not a:
            return None
        letters.append(a)
    return " ".join(letters) if 2 <= len(letters) <= 6 else None


def gram(el, t):
    g = el.find(NS + "gramGrp")
    if g is None:
        return None
    for x in g.findall(NS + "gram"):
        if x.get("type") == t and (x.text or "").strip():
            return x.text.strip()
    return None


def lat_orth(form):
    for o in form.findall(NS + "orth"):
        if o.get(XL) == "ar-Latn" and (o.text or "").strip():
            return o.text
    return None


def ar_orth(form):
    for o in form.findall(NS + "orth"):
        if o.get(XL) == "ar" and (o.text or "").strip():
            s = common.clean(o.text)
            if s and re.search("[ء-ي]", s):
                return common.strip_marks(s)
    return None


def langtext(pairs):
    d = {}
    for lang, txt in pairs:
        l3 = LANG3.get((lang or "").split("-")[0])
        txt = common.clean(txt)
        if not l3 or not txt or not re.search(r"\w", txt):    # VICAV has "-" for "no gloss"
            continue
        d.setdefault(l3, [])
        if txt not in d[l3]:
            d[l3].append(txt)
    return {k: "; ".join(v) for k, v in d.items()}


class Importer:
    def __init__(self, sid, cfg):
        self.sid, self.cfg = sid, cfg
        self.l2a = L2A(cfg["g"])
        self.skipped = {}

    def skip(self, why):
        self.skipped[why] = self.skipped.get(why, 0) + 1

    def arabic(self, latin, orth, nominal, adverb=False):
        cells = self.l2a.convert(clean_lemma(latin), nominal, adverb)
        if orth:
            a = align(cells, orth)
            if a:
                return a, orth
        t = text_of(cells)
        return t, common.strip_marks(t)

    def sense(self, s):
        tr = []
        for c in s.findall(NS + "cit"):
            if c.get("type") == "translationEquivalent":
                for o in c.iter(NS + "orth"):
                    tr.append((o.get(XL) or c.get(XL), "".join(o.itertext())))
                for q in c.iter(NS + "quote"):
                    tr.append((q.get(XL) or c.get(XL), "".join(q.itertext())))
        d = langtext(tr)
        if not d:
            d = langtext((x.get(XL) or "en", "".join(x.itertext())) for x in s.findall(NS + "def"))
        if not d:
            return None
        out = {"def": d}
        exs = []
        for c in s.findall(NS + "cit"):
            if c.get("type") != "example" or len(exs) == 3:
                continue
            q = next((q for q in c.findall(NS + "quote") if q.get(XL) == "ar-Latn"), None)
            if q is None or not (q.text or "").strip():
                continue
            text = text_of(self.l2a.convert(q.text, True))
            if not re.search("[ء-ي]", text):
                continue
            ex = {"text": text}
            trs = langtext((t.get(XL), "".join(t.itertext()))
                           for cc in c.findall(NS + "cit") if cc.get("type") == "translation"
                           for t in cc.findall(NS + "quote"))
            if trs:
                ex["tr"] = trs
            exs.append(ex)
        if exs:
            out["examples"] = exs
        return out

    def reading(self, el):
        lem = el.find(NS + "form[@type='lemma']")
        latin = lat_orth(lem) if lem is not None else None
        if not latin:
            return self.skip("no transcribed lemma")
        if latin.strip().startswith("["):
            return self.skip("marked as another dialect ([DAMASCUS])")
        lemma = clean_lemma(latin)
        if not re.search(r"[a-zʔʕˀāēīōūḥṣḍṭẓšġḏṯž]", lemma):
            return self.skip("no transcribed lemma")
        raw_pos = gram(el, "pos")
        pos = pos_of(raw_pos, lemma)
        nominal = pos in ("noun", "adjective", "phrase")
        root_lat = normalize(gram(el, "root") or "").lower()
        # Cairo/Damascus ʔ is often old q: trust the root when it has q and no ʔ
        self.l2a.q = self.cfg["dialect"] in ("arz", "apc") and "q" in root_lat \
            and not re.search("[ʔˀ]", root_lat) and not ar_orth(lem)
        self.l2a.verb = pos == "verb" and " " not in lemma
        form, rasm = self.arabic(latin, ar_orth(lem), nominal, adverb=pos == "particle")
        if not re.search("[ء-ي]", rasm):
            return self.skip("no Arabic letters after conversion")
        senses = [x for x in (self.sense(s) for s in el.findall(NS + "sense")) if x]
        if not senses:
            return self.skip("no translation")
        r = {"form": form, "pos": pos, "senses": senses}
        ipa = to_ipa(latin, self.cfg["emph_z"])
        if ipa:
            r["ipa"] = ipa
        note = POS_NOTE.get(raw_pos)
        vc = gram(el, "derivedVerbClass")
        if pos == "verb" and vc and re.fullmatch(r"[IVX]+", vc):
            note = "form " + vc
        if note:
            r["pos_note"] = {"eng": note}
        root = root_of(gram(el, "root"), self.cfg["g"])
        if root:
            r["root"] = root
        # inflected forms
        plural, present, parts = None, None, {}
        for f in el.findall(NS + "form"):
            if f.get("type") != "inflected":
                continue
            lat = lat_orth(f)
            if not lat:
                continue
            gs = {(g.get("type"), (g.text or "").strip()) for g in f.iter(NS + "gram")}
            if ("number", "plural") in gs and len(gs) <= 2 and not any(t in ("tense", "aspect", "person") for t, _ in gs):
                plural = plural or self.arabic(lat, ar_orth(f), True)[0]
            elif (("tense", "present") in gs or ("aspect", "imperfective") in gs) and ("number", "singular") in gs \
                    and any(t == "person" and v.startswith("3") for t, v in gs) and ("gender", "feminine") not in gs:
                present = present or self.arabic(lat, ar_orth(f), False)[0]
            elif ("msd", "activeParticiple") in gs:
                parts.setdefault("اسم الفاعل", self.arabic(lat, ar_orth(f), False)[0])
            elif ("msd", "passiveParticiple") in gs:
                parts.setdefault("اسم المفعول", self.arabic(lat, ar_orth(f), False)[0])
        if pos in ("noun", "adjective") and plural:
            r["noun"] = {"plural": plural}
        if pos == "verb" and (present or parts):
            v = {}
            if present:
                v["persons"] = ["هو"]
                v["tenses"] = [{"name": "الماضي", "forms": [form]}, {"name": "المضارع", "forms": [present]}]
            if parts:
                v["participles"] = parts
            r["verb"] = v
        self.l2a.q = self.l2a.verb = False
        bibl = [common.clean("".join(b.itertext())) for b in lem.findall(NS + "bibl")]
        return el.get(XID) or lemma, rasm, r, [b for b in bibl if b]

    def run(self, dry=False, sample=0):
        path = fetch(self.cfg["file"])
        groups, order = {}, []
        for _, el in ET.iterparse(path, events=("end",)):
            if el.tag != NS + "entry":
                continue
            got = self.reading(el)
            el.clear()
            if not got:
                continue
            xid, rasm, r, bibl = got
            if rasm not in groups:
                groups[rasm] = {"id": xid, "readings": [], "bibl": []}
                order.append(rasm)
            g = groups[rasm]
            g["readings"].append(r)
            g["bibl"] += [b for b in bibl if b not in g["bibl"]]
        cfg, url = self.cfg, BLOB + self.cfg["file"]
        cite = common.sources()[self.sid]["cite"]
        entries = []
        for rasm in order:
            g = groups[rasm]
            srcs = [{"text": cite, "url": url}]
            srcs += [{"text": "%s (cited by VICAV)" % b} for b in g["bibl"][:5]]
            entries.append({
                "rasm": rasm, "dialects": [cfg["dialect"]], "status": "unreviewed",
                "readings": g["readings"], "sources": srcs,
                "credits": ["VICAV (imported)"] + cfg["authors"],
                "imported": {"source": self.sid, "id": g["id"], "url": url},
            })
        if sample:
            import random
            random.seed(1)
            for e in random.sample(entries, min(sample, len(entries))):
                r = e["readings"][0]
                print("  %-28s %-22s %s" % (r.get("ipa", ""), r["form"], r["senses"][0]["def"].get("eng", "")[:40]))
        print(self.sid, "skipped:", self.skipped)
        return common.write(self.sid, entries, dry=dry or bool(sample))


def fetch(name):
    d = os.path.join(common.CACHE, "vicav")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    if not os.path.exists(p):
        with urllib.request.urlopen(RAW + name, timeout=120) as r, open(p + ".part", "wb") as f:
            f.write(r.read())
        os.replace(p + ".part", p)
    return p


def register():
    for sid, cfg in DICTS.items():
        common.register(sid, {
            "name": "VICAV — " + cfg["title"],
            "url": BLOB + cfg["file"],
            "licence": "CC BY-SA 4.0",
            "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "retrieved": "2026-12-12",
            "credit": "VICAV (imported)",
            "cite": "%s, %s; VICAV, ACDH-CH, Austrian Academy of Sciences; CC BY-SA 4.0"
                    % (", ".join(cfg["authors"]), cfg["title"]),
            "note": "Arabic script derived automatically from VICAV's Latin transcription"
                    + ("; spelling from VICAV, vowel marks derived" if sid in ("vicav-cairo", "vicav-msa") else ""),
        })


def main(argv):
    dry = "--dry" in argv
    sample = int(argv[argv.index("--sample") + 1]) if "--sample" in argv else 0
    which = [a for a in argv if a in DICTS] or list(DICTS)
    register()
    for sid in which:
        Importer(sid, DICTS[sid]).run(dry=dry, sample=sample)


if __name__ == "__main__":
    main(sys.argv[1:])
