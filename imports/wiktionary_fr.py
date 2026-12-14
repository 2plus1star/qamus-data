#!/usr/bin/env python3
"""Import French Wiktionary (Wiktionnaire, via kaikki.org / wiktextract) for the
Arabic varieties kaikki publishes a per-language JSONL dump for.

    cd data && python3 -I imports/wiktionary_fr.py [--dry] [source ...]

One source per language (wiktionary-fr-arb, wiktionary-fr-ary) so each can be
taken down on its own. Licence: Wiktionnaire text is CC BY-SA 4.0 (kaikki.org:
"made available under the same licenses as Wiktionary").

The French edition's wiktextract schema differs from the English one. Mapping
(per kaikki entry = one page + pos section → one reading; readings grouped by
(dialects, rasm) → one qamus entry):
- rasm  = `word` without marks; Arabic script only. A Latin-script (Arabizi)
          page is kept only if its `forms` give an Arabic-script spelling.
- form  = `word` (the French edition titles Arabic pages with vowel marks), or a
          canonical form that spells the same word
- senses: French glosses → def.fra; form-of senses (form_of, tag form-of, or a
          bare "féminin/pluriel/… de <Arabic>" gloss) and "Forme de …" sections
          are skipped. Inline transliterations after Arabic words ("مِنْ (min)")
          are dropped. Examples: the Arabic before the "' '" marker, its French
          from `translation` or the text after " : " (up to 3).
- ipa   = the head line's \\…\\ (entry raw_tags[0], "word, translit \\ipa\\"),
          else the first sounds[].ipa without a regional label
- root  = only when the etymology names exactly one "racine X Y Z"
- noun.plural = the pages whose gloss is "Pluriel de <this exact vocalised
          form>" (nouns, adjectives). The declension tables in this extract are
          not used: they are generated from the pattern and mislabelled (e.g.
          حيوان → "حَاوَانُونَ" tagged accusative plural).
- synonyms/antonyms: given per page; attached when the page has one sense or
          the item has a sense_index
- regional labels (Arabe only): a page whose every sense carries the same
          country label(s) of one dialect is routed to that dialect (still
          source wiktionary-fr-arb); otherwise the label becomes the sense note.
Standard library only. Downloads are parsed, never executed.
"""
import collections, json, os, re, sys, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

CACHE = os.path.join(common.CACHE, "wiktionary-fr")
RETRIEVED = "2026-12-13"
UA = "qamus-import/1.0"

# source id, kaikki language name, dialect code, Wiktionnaire section anchor
LANGS = [
    ("wiktionary-fr-arb", "Arabe", "arb", "ar"),
    ("wiktionary-fr-ary", "Arabe marocain", "ary", "ary"),
]
# Checked 2026-12-13: these are the only Arabic varieties on
# https://kaikki.org/frwiktionary/ ("Arabe", "Arabe marocain").

POS = {
    "noun": "noun", "name": "noun", "num": "noun",
    "verb": "verb",
    "adj": "adjective",
    "adv": "particle", "prep": "particle", "conj": "particle", "pron": "particle",
    "intj": "particle", "particle": "particle", "det": "particle", "article": "particle",
    "postp": "particle", "contraction": "particle",
    "phrase": "phrase", "proverb": "phrase", "prep_phrase": "phrase",
}
# character, suffix, prefix, interfix, symbol … are not word entries: skipped

# Wiktionnaire regional labels → dialect codes (only single-dialect countries)
REGION = {
    "Maroc": "ary", "Algérie": "arq", "Tunisie": "aeb", "Libye": "ayl",
    "Égypte": "arz", "Soudan": "apd", "Syrie": "apc", "Liban": "apc",
    "Palestine": "apc", "Jordanie": "apc", "Irak": "acm", "Mauritanie": "mey",
}
# labels that are regional but name no single dialect: kept as a note only
REGION_NOTE = {"Afrique", "En Afrique", "Asie", "Maghreb", "Levant", "Golfe", "Machrek",
               "Moyen-Orient", "Arabie", "Dans la plupart des dialectes"}

ARABIC = re.compile("[ء-يٱ-ۓۺ-ۿݐ-ݿ]")
LATIN = re.compile(r"[A-Za-zÀ-ÿĀ-ž]")
MARKS = "\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed"   # tashkeel (as common.TASHKEEL, minus tatweel)
AR = "؀-ۿݐ-ݿ"
MAX_EXAMPLE = 400
stats = collections.Counter()   # sense-level skips, reported per run


def kaikki_file(lang):
    return "kaikki.org-dictionary-%s.jsonl" % lang.replace(" ", "")


def kaikki_page(lang):
    return "https://kaikki.org/frwiktionary/%s/" % urllib.parse.quote(lang)


def fetch(lang):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, kaikki_file(lang))
    if not os.path.exists(p):
        url = kaikki_page(lang) + kaikki_file(lang)
        print("downloading", url, file=sys.stderr)
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req) as r, open(p + ".part", "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        os.replace(p + ".part", p)
    return p


def norm(s):
    s = re.sub("[%sـ]" % MARKS, "", s)
    s = re.sub("[أإآٱ]", "ا", s).replace("ی", "ي")
    return re.sub(r"[\s\.\?؟!،,…]", "", s)


def has_arabic_only(s):
    return bool(s) and bool(ARABIC.search(s)) and not LATIN.search(s)


# "(min)", "(bâta)", "(Xâlifũ)", "(3alé)", "(gāl)" right after an Arabic word: the
# edition's inline transliteration. Dropped when it is one token, or a few tokens
# with transliteration-only characters (so "(le fleuve)" stays).
TR_SPECIAL = re.compile(r"[0-9@^_²~ʔʕʾʿāīūēōâîûêôãĩũẽõṣḍṭẓḥḫġšḏṯčǧ]")
TRANSLIT = re.compile(r"([%s][%s]*)\s*\(\s*([^()%s]{1,40}?)\s*\)" % (AR, MARKS, AR))


def drop_translit(s):
    def rep(m):
        inner = m.group(2).strip()
        toks = inner.split()
        if not LATIN.search(inner) and not TR_SPECIAL.search(inner):
            return m.group(0)
        if len(toks) == 1 or (len(toks) <= 4 and TR_SPECIAL.search(inner)):
            return m.group(1)
        return m.group(0)
    return TRANSLIT.sub(rep, s)


def text_of(s):
    s = common.clean(s)
    if not s:
        return None
    s = drop_translit(s)
    # a vowel mark not on an Arabic letter ("َSgamna") is a typo in the source
    s = re.sub(r"(^|[^%s%s])[%s]+" % (AR, MARKS, MARKS), r"\1", s)
    # "()" is where the extract lost an Arabic word: drop the empty brackets
    s = re.sub(r"\s*\(\s*\)", "", s)
    s = common.clean(s)
    return s or None


# unexpanded or broken wikitext that the extract left in a gloss
BROKEN = re.compile(r"[{}|\\<>]|\n|''")


def sense_def(s, shown):
    """Subsenses come as [parent gloss, …, own gloss] (as in the English
    extract): show only the own gloss when the parent is shown already."""
    g = [text_of(x) for x in s.get("glosses") or []]
    g = [x for x in g if x and re.search(r"\w", x)]      # a bare ":" parent says nothing
    if not g:
        return None
    if len(g) > 1 and tuple(g[:-1]) in shown and not g[-2].endswith(":"):
        return g[-1]
    out = g[0]
    for x in g[1:]:
        out = out[:-1].rstrip() + " : " + x if out.endswith(":") else out + " ; " + x
    return out.strip(" :;") or None


# a gloss that is only "<féminin|pluriel|…> de <Arabic word>"
POINTER = re.compile(
    r"^[\w\s’'-]*\b(féminin|masculin|pluriel|duel|singulier|singulatif|collectif|diminutif|"
    r"forme|variante|graphie|orthographe|nom d’unité|nom d'unité|accusatif|génitif|nominatif|"
    r"personne|participe|passé|inaccompli|accompli|impératif)\b[\w\s’'-]*\b(de|du|d’|d')\s*"
    r"[%s%s\s]+\.?$" % (AR, MARKS), re.I)


# "Nom d'action : le fait de أَقَامَ", "Participe actif : agent qui fait l'action de كَحَلَ"
DERIV_POINTER = re.compile(
    r"^(nom d[’']action|nom verbal|participe (actif|passif))\s*:[^%s]*\b(de|du|d[’'])\s*"
    r"[%s%s]+\s*\.?$" % (AR, AR, MARKS), re.I)


def is_pointer(s, df):
    return ("form-of" in (s.get("tags") or []) or "form_of" in s or "alt_of" in s
            or bool(POINTER.match(df)) or bool(DERIV_POINTER.match(df)))


def example_of(e):
    """'بَيْتُ الرَّاحَةِ ' ' ( baytu elrâH@i) : Latrines.' → Arabic + French."""
    raw = common.clean(e.get("text"))
    if not raw:
        return None
    tr = common.clean(e.get("translation"))
    m = re.match(r"^(.*?)\s*'\s*'\s*(.*)$", raw)
    if m:
        ar, rest = m.group(1), m.group(2)
        rest = re.sub(r"^\([^()]*\)\s*", "", rest).strip()       # the transliteration
        if not tr and rest:
            tr = rest[1:].strip() if rest.startswith(":") else rest
    else:
        ar = raw.strip("'\" ")
    ar = common.clean(ar)
    if not ar or not has_arabic_only(ar) or len(ar) > MAX_EXAMPLE:
        return None
    x = {"text": ar}
    tr = text_of(tr) if tr else None
    if BROKEN.search(ar):
        return None
    if tr and len(tr) <= MAX_EXAMPLE and LATIN.search(tr) and not BROKEN.search(tr):
        x["tr"] = {"fra": tr}
    return x


def examples(s):
    out = []
    for e in s.get("examples") or []:
        x = example_of(e)
        if x and x not in out:
            out.append(x)
        if len(out) == 3:
            break
    return out


def wordrefs(lst):
    out = []
    for w in lst or []:
        f = common.clean(w.get("word"))
        if f and has_arabic_only(f) and {"form": f} not in out:
            out.append({"form": f})
    return out


ROOT = re.compile(r"\bracines?\s+((?:[ء-غف-يٱ][\s ]+){1,5}[ء-غف-يٱ])(?![ء-ي])")


def root_of(d):
    roots = set()
    for t in d.get("etymology_texts") or []:
        for m in ROOT.finditer(t):
            roots.add(re.sub(r"\s+", " ", m.group(1).strip()))
    return roots.pop() if len(roots) == 1 else None


def ipa_of(d, code):
    for t in d.get("raw_tags") or []:
        m = re.search(r"\\([^\\]+)\\", t)
        if m and ARABIC.search(t):
            i = common.clean(m.group(1))
            if i:
                return i
    for s in d.get("sounds") or []:
        i = s.get("ipa")
        labels = s.get("raw_tags") or []
        if code == "ary":
            labels = [x for x in labels if x != "Arabe marocain"]
        if i and not labels:
            i = common.clean(i.strip().strip("\\/[]").strip())
            if i:
                return i
    return None


def region_labels(s):
    return [t for t in (s.get("raw_tags") or []) if t in REGION or t in REGION_NOTE]


# "Pluriel de بَطْنٌ (baTnũ)." — a plural page names its singular explicitly
PLURAL_OF = re.compile(r"^pluriel(?: (?:collectif|brisé|sain|masculin|féminin|irrégulier))? de "
                       r"([%s%s]+)\s*(?:\([^()%s]*\))?\s*\.?$" % (AR, MARKS, AR), re.I)


def plurals_in(path, langname):
    """{singular form: [plural page, …]} from the "Pluriel de X" pages."""
    out = collections.defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d.get("lang") != langname or d.get("pos") not in ("noun", "adj"):
                continue
            w = common.clean(d.get("word"))
            if not w or not has_arabic_only(w):
                continue
            for s in d.get("senses") or []:
                g = common.clean((s.get("glosses") or [""])[-1]) or ""
                m = PLURAL_OF.match(g)
                if m and w not in out[m.group(1)]:
                    out[m.group(1)].append(w)
    return out


def reading_of(d, code, use_regions, plurals=None):
    """→ (reading, dialects, why-skipped)"""
    pos = POS.get(d.get("pos"))
    if not pos:
        return None, None, "pos:" + str(d.get("pos"))
    if (d.get("pos_title") or "").startswith("Forme"):
        return None, None, "form-of section"
    word = common.clean(d.get("word"))
    senses, labels, shown = [], [], set()
    for s in d.get("senses") or []:
        shown.add(tuple(x for x in (text_of(y) for y in s.get("glosses") or []) if x))
        if "no-gloss" in (s.get("tags") or []):
            continue
        df = sense_def(s, shown)
        if not df or is_pointer(s, df) or not LATIN.search(df):
            continue
        if BROKEN.search(df):
            stats["sense with broken markup"] += 1
            continue
        sense = {"def": {"fra": df}}
        ex = examples(s)
        if ex:
            sense["examples"] = ex
        if all(sense["def"] != x["def"] for x in senses):
            senses.append(sense)
            labels.append(region_labels(s) if use_regions else [])
    if not senses:
        return None, None, "form-of only / no gloss"
    # page-level synonyms / antonyms
    for key in ("synonyms", "antonyms"):
        items = d.get(key) or []
        for i, sense in enumerate(senses):
            mine = [w for w in items if (len(senses) == 1 and not w.get("sense_index"))
                    or w.get("sense_index") == i + 1]
            refs = wordrefs(mine)
            if refs:
                sense[key] = refs
    # regional routing
    dialects = [code]
    codes = [tuple(dict.fromkeys(REGION[t] for t in ls if t in REGION)) for ls in labels]
    if use_regions and codes and codes[0] and all(c == codes[0] for c in codes) \
            and all(t in REGION for ls in labels for t in ls):
        dialects = list(codes[0])
    else:
        for sense, ls in zip(senses, labels):
            if ls:
                sense["note"] = {"fra": ", ".join(ls)}
    form = word
    for f in d.get("forms") or []:
        if "canonical" in (f.get("tags") or []):
            c = common.clean(f.get("form", ""))
            if c and has_arabic_only(c) and norm(c) == norm(word):
                form = c
                break
    if " " in common.strip_marks(word).strip() and d.get("pos") != "name":
        pos = "phrase"
    r = {"form": form, "pos": pos}
    ipa = ipa_of(d, code)
    if ipa:
        r["ipa"] = ipa
    if pos in ("noun", "adjective") and plurals and plurals.get(form):
        r["noun"] = {"plural": "، ".join(plurals[form])}
    if code == "arb":
        root = root_of(d)
        if root:
            r["root"] = root
    r["senses"] = senses
    return r, dialects, None


def run(source, langname, code, anchor, dry, show=0):
    path = fetch(langname)
    plurals = plurals_in(path, langname)
    groups = collections.OrderedDict()
    skipped = collections.Counter()
    total = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d.get("lang") != langname:
                skipped["other language"] += 1
                continue
            total += 1
            word = page = common.clean(d.get("word"))
            if not word or not has_arabic_only(word):
                # an Arabizi page: use an Arabic-script spelling from its forms
                alt = [common.clean(x.get("form", "")) for x in d.get("forms") or []
                       if not x.get("tags") and not x.get("raw_tags")]
                alt = [a for a in alt if a and has_arabic_only(a)]
                if not alt:
                    skipped["no Arabic script"] += 1
                    continue
                d = dict(d, word=alt[0])
                word = alt[0]
            r, dialects, why = reading_of(d, code, use_regions=(code == "arb"), plurals=plurals)
            if r is None:
                skipped[why] += 1
                continue
            rasm = common.strip_marks(word).strip()
            g = groups.setdefault((tuple(dialects), rasm), {"page": page, "readings": []})
            if r not in g["readings"]:
                g["readings"].append(r)
    meta = {
        "name": "French Wiktionary (Wiktionnaire) — %s" % langname,
        "url": kaikki_page(langname),
        "licence": "CC BY-SA 4.0",
        "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "retrieved": RETRIEVED,
        "credit": "French Wiktionary (imported)",
        "cite": "Wiktionnaire, French Wiktionary (%s), via kaikki.org/wiktextract, CC BY-SA 4.0" % langname,
    }
    entries = []
    for (dialects, rasm), g in groups.items():
        url = "https://fr.wiktionary.org/wiki/%s#%s" % (
            urllib.parse.quote(g["page"].replace(" ", "_")), anchor)
        entries.append({
            "rasm": rasm,
            "dialects": list(dialects),
            "status": "unreviewed",
            "readings": g["readings"],
            "sources": [{"text": meta["cite"], "url": url}],
            "credits": [meta["credit"]],
            "imported": {"source": source, "id": "%s:%s" % ("+".join(dialects), rasm), "url": url},
        })
    skipped.update(stats)
    stats.clear()
    routed = collections.Counter(e["dialects"][0] for e in entries if e["dialects"] != [code])
    print("%s: %d kaikki entries, %d grouped entries (routed to other dialects: %s), skipped %s"
          % (source, total, len(entries), dict(routed), dict(skipped.most_common())), file=sys.stderr)
    if show:
        import random
        random.seed(source)
        for e in random.sample(entries, min(show, len(entries))):
            print(json.dumps(e, ensure_ascii=False))
        return None
    if not entries and source not in common.sources():
        return None
    common.register(source, meta)
    return common.write(source, entries, dry=dry)


def main(argv):
    dry = "--dry" in argv
    show = 15 if "--sample" in argv else 0
    want = [a for a in argv if not a.startswith("--")]
    for source, langname, code, anchor in LANGS:
        if want and source not in want and source.rsplit("-", 1)[1] not in want:
            continue
        run(source, langname, code, anchor, dry, show)


if __name__ == "__main__":
    main(sys.argv[1:])
