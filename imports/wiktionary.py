#!/usr/bin/env python3
"""Import English Wiktionary (via kaikki.org / wiktextract) for every Arabic
variety kaikki publishes a per-language JSONL dump for.

    cd data && python3 -I imports/wiktionary.py [--dry] [lang-key ...]

One source per language (wiktionary-arb, wiktionary-arz, …) so each can be taken
down on its own. Licence: Wiktionary text is CC BY-SA 4.0 (kaikki.org: "made
available under the same licenses as Wiktionary").

Mapping (per kaikki entry = one word + pos + etymology section → one reading;
entries grouped by (dialect, rasm) → one qamus entry):
- rasm  = `word` without marks; must be Arabic script (Latin-only entries skipped)
- form  = the `forms` entry tagged "canonical" when it spells the same word
          (vocalised), else the plain `word`
- senses: glosses, minus form-of / alt-of pointers; words left with no sense
          are skipped. Up to 3 Arabic-script examples with their English.
- ipa   = first sounds[].ipa, slashes/brackets stripped
- root  = only when explicit: the language's own *-root / *-rootbox template,
          else a single "<Lang> terms belonging to the root …" category
- noun.plural = head-word plural forms (nouns, adjectives)
Standard library only. Downloads are parsed, never executed.
"""
import collections, json, os, re, sys, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

CACHE = os.path.join(common.CACHE, "wiktionary")
RETRIEVED = "2026-12-12"

# source id, kaikki language name, dialect code, lemmas only
LANGS = [
    ("wiktionary-arb", "Arabic", "arb"),
    ("wiktionary-arz", "Egyptian Arabic", "arz"),
    ("wiktionary-apc-south", "South Levantine Arabic", "apc"),
    ("wiktionary-apc-north", "North Levantine Arabic", "apc"),
    ("wiktionary-ary", "Moroccan Arabic", "ary"),
    ("wiktionary-aeb", "Tunisian Arabic", "aeb"),
    ("wiktionary-afb", "Gulf Arabic", "afb"),
    ("wiktionary-acw", "Hijazi Arabic", "acw"),
    ("wiktionary-acy", "Cypriot Arabic", "acy"),   # Latin script: nothing survives
]
# Checked 2026-12-12: no kaikki per-language page (404) for Libyan, Algerian,
# Iraqi/Mesopotamian, North Mesopotamian, Najdi, Sudanese, Omani, Sanaani,
# Ta'izzi-Adeni, Hadrami, Hassaniya, Chadian, Juba, Nubi, Bahrani, Dhofari,
# Shihhi, Andalusian, Siculo-Arabic or any Judeo-Arabic variety.

POS = {
    "noun": "noun", "name": "noun", "num": "noun",
    "verb": "verb",
    "adj": "adjective",
    "adv": "particle", "prep": "particle", "conj": "particle", "pron": "particle",
    "intj": "particle", "particle": "particle", "det": "particle", "article": "particle",
    "postp": "particle", "contraction": "particle",
    "phrase": "phrase", "proverb": "phrase", "prep_phrase": "phrase",
}
# everything else (character, suffix, prefix, root, symbol, abbrev, romanization …)
# is not a word entry and is skipped

ARABIC = re.compile("[ء-يٱ-ۓۺ-ۿ]")
LATIN = re.compile("[A-Za-z]")
MARKS = "ؐ-ًؚ-ٰٟۖ-ۭ"
SKIP_SENSE_TAGS = {"form-of", "alt-of"}
PLURAL_TAGS = [{"plural"}, {"common", "plural"}, {"masculine", "plural"}]
MAX_EXAMPLE = 400   # longer quotations are skipped, not cut


def kaikki_file(lang):
    return "kaikki.org-dictionary-%s.jsonl" % lang.replace(" ", "")


def kaikki_page(lang):
    return "https://kaikki.org/dictionary/%s/" % urllib.parse.quote(lang)


def fetch(lang):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, kaikki_file(lang))
    if not os.path.exists(p):
        url = kaikki_page(lang) + kaikki_file(lang)
        print("downloading", url, file=sys.stderr)
        req = urllib.request.Request(url, headers={"User-Agent": "qamus-importer/1"})
        with urllib.request.urlopen(req) as r, open(p + ".part", "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        os.replace(p + ".part", p)
    return p


def norm(s):
    """Compare spellings: no marks, bare alif, no punctuation or spaces."""
    s = re.sub("[%sـ]" % MARKS, "", s)
    s = re.sub("[أإآٱ]", "ا", s).replace("ی", "ي")
    return re.sub(r"[\s\.\?؟!،,…]", "", s)


def tidy_form(s):
    s = common.clean(s) or ""
    s = re.sub(r"\s+([%s])" % MARKS, r"\1", s)            # "رم ّ" → "رمّ"
    s = re.sub(r"(\s+[A-Za-z\.]+)+$", "", s)                 # "سلّم II", "رتيلة f ."
    return s.strip()


def has_arabic_only(s):
    return bool(s) and bool(ARABIC.search(s)) and not LATIN.search(s)


def text_of(s):
    s = common.clean(s)
    return s if s else None


def sense_def(s, shown):
    """wiktextract gives a subsense as [parent gloss, …, own gloss]. When the
    parent is already shown as a sense of its own, show only the subsense's own
    gloss (unless the parent ends in ':' and the child depends on it)."""
    g = [text_of(x) for x in s.get("glosses") or []]
    g = [x for x in g if x]
    if not g:
        return None
    if len(g) > 1 and tuple(g[:-1]) in shown and not g[-2].endswith(":"):
        return g[-1]
    out = g[0]
    for x in g[1:]:
        out = out[:-1] + ": " + x if out.endswith(":") else out + "; " + x
    return out


# a gloss that is nothing but "<…> form/spelling/plural … of <Arabic word> (translit)"
POINTER = re.compile(
    r"^[\w\s/-]*\b(form|forms|spelling|degree|plural|singular|singulative|feminine|"
    r"masculine|diminutive|inflection|participle|noun|misspelling|romanization|"
    r"conjugation|variant|alternative|alternation)\s+of:?\s+[\u0600-\u06ff\s]+(\s*\([^()]*(\([^()]*\)[^()]*)*\))?\.?$")


def is_pointer(s, df):
    return (bool(SKIP_SENSE_TAGS & set(s.get("tags") or [])) or "form_of" in s or "alt_of" in s
            or bool(POINTER.match(df)))


def examples(s):
    out = []
    for e in sorted(s.get("examples") or [], key=lambda e: e.get("type") == "quotation"):
        t = text_of(e.get("text"))
        if not t or not ARABIC.search(t) or len(t) > MAX_EXAMPLE:
            continue
        x = {"text": t}
        en = text_of(e.get("english") or e.get("translation"))
        if en and len(en) <= MAX_EXAMPLE:
            x["tr"] = {"eng": en}
        if x not in out:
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


def root_of(d, code, langname):
    roots = set()
    own = {"arb": "ar", "apc": "(apc|ajp)"}.get(code, code)
    for t in d.get("etymology_templates") or []:
        # *-root with nocat is an inline mention ("compare root …"), not this word's root
        if re.fullmatch(r"%s-root(box)?" % own, t.get("name", "")) and not (t.get("args") or {}).get("nocat"):
            r = (t.get("args") or {}).get("1", "")
            roots.add(re.sub(r"\s+", " ", r.strip()))
    if not roots:
        pre = "%s terms belonging to the root " % langname
        for c in (d.get("categories") or []) + [c for s in d.get("senses") or [] for c in s.get("categories") or []]:
            n = c.get("name") if isinstance(c, dict) else c
            if n and n.startswith(pre):
                roots.add(re.sub(r"\s+", " ", n[len(pre):].strip()))
    roots = {r for r in roots if r and re.fullmatch(r"[ء-غف-يٱ-ۓۺ-ۿ]( [ء-غف-يٱ-ۓۺ-ۿ]){1,5}", r)}
    return roots.pop() if len(roots) == 1 else None


def ipa_of(d):
    for s in d.get("sounds") or []:
        i = s.get("ipa")
        if i:
            i = common.clean(i.strip().strip("/[]").strip())
            if i:
                return i
    return None


def reading_of(d, code, langname):
    pos = POS.get(d.get("pos"))
    if not pos:
        return None, "pos:" + str(d.get("pos"))
    word = common.clean(d.get("word"))
    senses, shown = [], set()
    for s in d.get("senses") or []:
        shown.add(tuple(x for x in (text_of(y) for y in s.get("glosses") or []) if x))
        df = sense_def(s, shown)
        if not df or is_pointer(s, df):
            continue
        sense = {"def": {"eng": df}}
        ex = examples(s)
        if ex:
            sense["examples"] = ex
        syn, ant = wordrefs(s.get("synonyms")), wordrefs(s.get("antonyms"))
        if syn:
            sense["synonyms"] = syn
        if ant:
            sense["antonyms"] = ant
        if all(sense["def"] != x["def"] for x in senses):
            senses.append(sense)
    if not senses:
        return None, "form-of only / no gloss"
    form = None
    for f in d.get("forms") or []:
        if "canonical" in (f.get("tags") or []):
            c = tidy_form(f.get("form", ""))
            if has_arabic_only(c) and norm(c) == norm(word):
                form = c
                break
    if form is None:
        form = word
    if " " in common.strip_marks(word).strip() and d.get("pos") != "name":
        pos = "phrase"
    r = {"form": form, "pos": pos}
    ipa = ipa_of(d)
    if ipa:
        r["ipa"] = ipa
    root = root_of(d, code, langname)
    if root:
        r["root"] = root
    if pos in ("noun", "adjective"):
        pl = []
        for f in d.get("forms") or []:
            if f.get("source") or set(f.get("tags") or []) not in PLURAL_TAGS:
                continue
            x = tidy_form(f.get("form", ""))
            if has_arabic_only(x) and x not in pl:
                pl.append(x)
        if pl:
            r["noun"] = {"plural": "، ".join(pl)}
    r["senses"] = senses
    return r, None


def run(source, langname, code, dry):
    path = fetch(langname)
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
                # a Latin-script entry: use an Arabic-script canonical form if any
                can = [tidy_form(x.get("form", "")) for x in d.get("forms") or []
                       if "canonical" in (x.get("tags") or [])]
                can = [c for c in can if has_arabic_only(c)]
                if not can:
                    skipped["no Arabic script"] += 1
                    continue
                d = dict(d, word=common.strip_marks(can[0]))
                word = d["word"]
            r, why = reading_of(d, code, langname)
            if r is None:
                skipped[why] += 1
                continue
            rasm = common.strip_marks(word).strip()
            g = groups.setdefault(rasm, {"page": page, "readings": []})
            if r not in g["readings"]:
                g["readings"].append(r)
    meta = {
        "name": "English Wiktionary — %s" % langname,
        "url": kaikki_page(langname),
        "licence": "CC BY-SA 4.0",
        "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "retrieved": RETRIEVED,
        "credit": "Wiktionary (imported)",
        "cite": "English Wiktionary (%s), via kaikki.org/wiktextract, CC BY-SA 4.0" % langname,
    }
    entries = []
    for rasm, g in groups.items():
        url = "https://en.wiktionary.org/wiki/%s#%s" % (
            urllib.parse.quote(g["page"].replace(" ", "_")), langname.replace(" ", "_"))
        entries.append({
            "rasm": rasm,
            "dialects": [code],
            "status": "unreviewed",
            "readings": g["readings"],
            "sources": [{"text": meta["cite"], "url": url}],
            "credits": [meta["credit"]],
            "imported": {"source": source, "id": "%s:%s" % (code, rasm), "url": url},
        })
    print("%s: %d kaikki entries, %d grouped entries, skipped %s"
          % (source, total, len(entries), dict(skipped.most_common())), file=sys.stderr)
    if not entries and source not in common.sources():
        return None
    common.register(source, meta)
    return common.write(source, entries, dry=dry)


def main(argv):
    dry = "--dry" in argv
    want = [a for a in argv if not a.startswith("--")]
    for source, langname, code in LANGS:
        if want and source not in want and source.split("-", 1)[1] not in want:
            continue
        run(source, langname, code, dry)


if __name__ == "__main__":
    main(sys.argv[1:])
