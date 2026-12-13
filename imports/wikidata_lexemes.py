"""Import Wikidata Lexemes of the Arabic varieties in dialects.tsv into words/.

Licence: Wikidata's structured data, lexemes included, is CC0 1.0
(https://www.wikidata.org/wiki/Wikidata:Licensing: "All structured data in the
main, property, lexeme, and entity schema namespaces is available under the
Creative Commons CC0 License").

The languages are the Wikidata items whose ISO 639-3 code (P220) is a dialect
code of dialects.tsv (arb, Fus'ha, excluded). Kept: lexemes with an
Arabic-script lemma and at least one sense with a gloss. Roots and affixes
(lexical category "root", "suffix", …) are not words and are skipped.

Mapping: lemma → form (and, without marks, rasm); lexical category → pos (the
category's own label goes into pos_note when it is not the pos itself, e.g.
"adverb" → particle); glosses → def, keyed by ISO 639-3 (Wikidata's "en" → eng,
"ar" → arb, …); usage examples (P5831) whose "subject sense" (P6072) is a sense →
that sense's examples; root (P5920) → root, when it is 2–6 Arabic letters; IPA
(P898) of the form whose spelling is the lemma → ipa, when there is exactly one.

Homographs (same dialect, same rasm) are one entry with one reading per lexeme;
imported.id is the lowest L-id of the group (L-ids never change).

    python3 -I imports/wikidata_lexemes.py [--dry] [--refresh]
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

SOURCE = "wikidata-lexemes"
ENDPOINT = "https://query.wikidata.org/sparql"
UA = "qamus-import/1.0"
CACHE = os.path.join(common.CACHE, SOURCE)
LEX = "https://www.wikidata.org/wiki/Lexeme:"

META = {
    "name": "Wikidata Lexemes",
    "url": "https://www.wikidata.org/wiki/Wikidata:Lexicographical_data",
    "licence": "CC0 1.0",
    "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
    "retrieved": "2026-12-12",
    "credit": "Wikidata Lexemes (imported)",
    "cite": "Wikidata Lexemes, CC0 1.0",
}


def dialect_codes():
    out = []
    with open(os.path.join(common.ROOT, "dialects.tsv"), encoding="utf-8") as f:
        for line in f:
            c = line.split("\t")[0].strip()
            if re.fullmatch(r"[a-z]{3}", c) and c != "arb":
                out.append(c)
    return out


def sparql(name, query, refresh=False):
    p = os.path.join(CACHE, name + ".json")
    if os.path.exists(p) and not refresh:
        return json.load(open(p, encoding="utf-8"))
    os.makedirs(CACHE, exist_ok=True)
    url = ENDPOINT + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/sparql-results+json"})
    for i in range(6):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:      # 429: the service may allow 1 query/min
            if i == 5:
                raise
            ra = e.headers.get("Retry-After")
            time.sleep(int(ra) + 1 if ra and ra.isdigit() else 65)
        except Exception:
            if i == 5:
                raise
            time.sleep(30 * (i + 1))
    rows = d["results"]["bindings"]
    with open(p, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    time.sleep(65)                              # be gentle: at most ~1 query/min
    return rows


def queries(codes):
    values = " ".join('"%s"' % c for c in codes)
    langs = "VALUES ?code { %s } ?lang wdt:P220 ?code . ?lex dct:language ?lang ." % values
    return {
        "lexemes": """SELECT ?code ?lex ?lemma ?cat ?catLabel ?sense ?gloss WHERE {
  %s
  ?lex wikibase:lemma ?lemma ; wikibase:lexicalCategory ?cat .
  OPTIONAL { ?lex ontolex:sense ?sense . OPTIONAL { ?sense skos:definition ?gloss . } }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}""" % langs,
        "roots": """SELECT ?lex ?rootLemma WHERE {
  %s
  ?lex wdt:P5920 ?root . ?root wikibase:lemma ?rootLemma .
}""" % langs,
        "examples": """SELECT ?lex ?st ?ex ?sense WHERE {
  %s
  ?lex p:P5831 ?st . ?st ps:P5831 ?ex . OPTIONAL { ?st pq:P6072 ?sense . }
}""" % langs,
        "ipa": """SELECT ?lex ?rep ?ipa WHERE {
  %s
  ?lex ontolex:lexicalForm ?f . ?f ontolex:representation ?rep ; wdt:P898 ?ipa .
}""" % langs,
    }


def v(row, k):
    return row[k]["value"] if k in row else None


def lang(row, k):
    return row[k].get("xml:lang") if k in row else None


def qid(uri):
    return uri.rsplit("/", 1)[-1] if uri else None


LANG2 = {"en": "eng", "fr": "fra", "de": "deu", "es": "spa", "ar": "arb", "it": "ita",
         "nl": "nld", "pt": "por", "ru": "rus", "tr": "tur", "he": "heb", "fa": "fas",
         "ur": "urd", "ja": "jpn", "zh": "zho", "sv": "swe", "da": "dan", "nb": "nob",
         "nn": "nno", "pl": "pol", "ca": "cat", "id": "ind", "ms": "msa", "ko": "kor",
         "el": "ell", "fi": "fin", "cs": "ces", "uk": "ukr", "hi": "hin", "bn": "ben",
         "eo": "epo", "la": "lat", "ro": "ron", "hu": "hun", "sq": "sqi", "eu": "eus",
         "gl": "glg", "cy": "cym", "ga": "gle", "kab": "kab", "ber": "ber"}


def iso3(tag):
    if not tag:
        return None
    t = tag.lower().split("-")[0]
    if t in LANG2:
        return LANG2[t]
    return t if re.fullmatch(r"[a-z]{3}", t) else None


POS = {
    "Q1084": "noun", "Q147276": "noun", "Q63116": "noun",
    "Q24905": "verb", "Q2721259": "verb", "Q22716": "verb",
    "Q34698": "adjective",
    "Q83034": "particle", "Q380057": "particle", "Q36224": "particle", "Q468801": "particle",
    "Q36484": "particle", "Q4833830": "particle", "Q2304610": "particle", "Q65279776": "particle",
    "Q184943": "particle", "Q2865743": "particle", "Q956030": "particle", "Q1668170": "particle",
    "Q361669": "particle", "Q12021746": "particle", "Q28833099": "particle", "Q4889706": "particle",
    "Q54310231": "particle", "Q1480152": "particle",
    "Q187931": "phrase", "Q29888377": "phrase", "Q35102": "phrase", "Q184511": "phrase",
    "Q1778442": "phrase", "Q65280376": "phrase", "Q10319522": "phrase",
}
NOT_WORDS = {"Q111029", "Q102047", "Q134830", "Q62155", "Q1153504"}  # root, suffix, prefix, affix, morpheme

AR = re.compile(r"[ء-يٱ-ۓ]")
LATIN = re.compile(r"[A-Za-z]")
LETTERS = re.compile(r"^[ء-يٱ-ۓ]{2,6}$")


def root_of(lemma):
    s = re.sub(r"[\s\-_.،,]", "", common.strip_marks(lemma))
    return " ".join(s) if LETTERS.match(s) else None


def lnum(lid):
    return int(lid[1:])


def main():
    dry = "--dry" in sys.argv
    refresh = "--refresh" in sys.argv
    codes = dialect_codes()
    qs = queries(codes)
    data = {k: sparql(k, q, refresh) for k, q in qs.items()}

    lex = {}
    for r in data["lexemes"]:
        lid = qid(v(r, "lex"))
        x = lex.setdefault(lid, {"code": v(r, "code"), "lemmas": {}, "cat": qid(v(r, "cat")),
                                 "catLabel": v(r, "catLabel"), "senses": {}})
        lemma = v(r, "lemma")
        x["lemmas"][lemma] = lang(r, "lemma")
        s = qid(v(r, "sense"))
        if s:
            g = x["senses"].setdefault(s, {})
            gl, gt = v(r, "gloss"), lang(r, "gloss")
            k = iso3(gt)
            if gl and k and common.clean(gl):
                g[k] = common.clean(gl)
    roots = {}
    for r in data["roots"]:
        roots.setdefault(qid(v(r, "lex")), set()).add(v(r, "rootLemma"))
    examples = {}
    for r in data["examples"]:
        s = qid(v(r, "sense"))
        ex = common.clean(v(r, "ex"))
        if s and ex and AR.search(ex):
            lst = examples.setdefault(s, [])
            if ex not in lst:
                lst.append(ex)
    ipas = {}
    for r in data["ipa"]:
        ipas.setdefault((qid(v(r, "lex")), v(r, "rep")), set()).add(v(r, "ipa"))

    skipped = {"no Arabic-script lemma": 0, "no gloss": 0, "root/affix, not a word": 0,
               "unmapped category": {}}
    groups, order = {}, []
    for lid in sorted(lex, key=lnum):
        x = lex[lid]
        if x["cat"] in NOT_WORDS:
            skipped["root/affix, not a word"] += 1
            continue
        ar = [l for l, t in x["lemmas"].items() if AR.search(l) and not LATIN.search(l)]
        if not ar:
            skipped["no Arabic-script lemma"] += 1
            continue
        plain = [l for l in ar if x["lemmas"][l] == x["code"]]
        form = common.clean((plain or sorted(ar))[0])
        senses = []
        for sid in sorted(x["senses"], key=lambda s: int(s.split("-S")[1])):
            d = x["senses"][sid]
            if not d:
                continue
            s = {"def": dict(sorted(d.items()))}
            ex = examples.get(sid, [])[:3]
            if ex:
                s["examples"] = [{"text": e} for e in ex]
            senses.append(s)
        if not senses:
            skipped["no gloss"] += 1
            continue
        pos = POS.get(x["cat"])
        if " " in form:
            pos = "phrase"
        if pos is None:
            lbl = x["catLabel"] or x["cat"]
            skipped["unmapped category"][lbl] = skipped["unmapped category"].get(lbl, 0) + 1
            continue
        rd = {"form": form, "pos": pos, "senses": senses}
        lbl = x["catLabel"]
        if lbl and lbl != pos and not re.fullmatch(r"Q\d+", lbl):
            rd["pos_note"] = {"eng": lbl}
        ipa = ipas.get((lid, form)) or set()
        ipa = {re.sub(r"^[/\[]|[/\]]$", "", i).strip() for i in ipa}
        if len(ipa) == 1 and next(iter(ipa)):
            rd["ipa"] = next(iter(ipa))
        rts = {root_of(r) for r in roots.get(lid, ())} - {None}
        if len(rts) == 1:
            rd["root"] = next(iter(rts))
        rasm = re.sub(r"\s+", " ", common.strip_marks(form)).strip()
        key = (x["code"], rasm)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((lid, rd))

    entries = []
    for key in order:
        code, rasm = key
        g = groups[key]
        first = g[0][0]
        entries.append({
            "rasm": rasm,
            "dialects": [code],
            "status": "unreviewed",
            "readings": [rd for _, rd in g],
            "sources": [{"text": META["cite"], "url": LEX + lid} for lid, _ in g],
            "credits": [META["credit"]],
            "imported": {"source": SOURCE, "id": first, "url": LEX + first},
        })
    by = {}
    for e in entries:
        by[e["dialects"][0]] = by.get(e["dialects"][0], 0) + 1
    print("lexemes: %d, skipped: %s, entries by dialect: %s"
          % (len(lex), skipped, dict(sorted(by.items()))), file=sys.stderr)
    common.register(SOURCE, META)
    common.write(SOURCE, entries, dry=dry)


if __name__ == "__main__":
    main()
