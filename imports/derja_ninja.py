"""Import Derja.Ninja (Tunisian Arabic → English dictionary) into words/.

Licence (https://derja.ninja/about/, "Licensing"): "The text entries in this
dictionary are licensed under Creative Commons Attribution-ShareAlike 4.0
International ... Please attribute the work to Derja.Ninja." The audio
recordings are all rights reserved: they are NOT imported (no audio URLs kept).

There is no export or API. The entry pages listed in https://derja.ninja/sitemap.xml
are fetched one at a time, at least DELAY seconds apart (robots.txt has no
Disallow), and the entry block of each page is cached in cache/derja-ninja/e/.
A re-run only fetches pages not cached yet.

    python3 -I imports/derja_ninja.py              # fetch what's missing, then import
    python3 -I imports/derja_ninja.py --fetch-only
    python3 -I imports/derja_ninja.py --dry        # fetch, map and validate, write nothing
    python3 -I imports/derja_ninja.py --offline    # use only what is cached
"""
import gzip, html, json, os, re, sys, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

SOURCE = "derja-ninja"
SITE = "https://derja.ninja"
UA = "qamus-import/1.0"
DELAY = 1.0
CACHE = os.path.join(common.CACHE, SOURCE)
PAGES = os.path.join(CACHE, "e")

META = {
    "name": "Derja.Ninja",
    "url": "https://derja.ninja/",
    "licence": "CC BY-SA 4.0",
    "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
    "retrieved": "2026-12-12",
    "credit": "Derja.Ninja (imported)",
    "cite": "Derja.Ninja, Tunisian Arabic–English dictionary, CC BY-SA 4.0",
}

UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def get(url, tries=5):
    wait = 5
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data.decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if i == tries - 1:
                raise
            ra = e.headers.get("Retry-After")
            time.sleep(int(ra) if ra and ra.isdigit() else wait)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == tries - 1:
                raise
            time.sleep(wait)
        wait *= 2


def entry_ids():
    p = os.path.join(CACHE, "sitemap.xml")
    if not os.path.exists(p):
        os.makedirs(CACHE, exist_ok=True)
        text = get(SITE + "/sitemap.xml")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        time.sleep(DELAY)
    text = open(p, encoding="utf-8").read()
    ids = []
    for u in re.findall(r"<loc>https://derja\.ninja/e/([^<]+)</loc>", text):
        if UUID.match(u) and u not in ids:
            ids.append(u)
    return ids


def fetch(ids):
    os.makedirs(PAGES, exist_ok=True)
    todo = [i for i in ids if not os.path.exists(os.path.join(PAGES, i + ".html"))]
    print("%d entries, %d to fetch" % (len(ids), len(todo)), file=sys.stderr)
    for n, i in enumerate(todo):
        page = get("%s/e/%s" % (SITE, i))
        if page is None:
            block = ""                                  # 404: remember, skip
        else:
            m = re.search(r'<div class="entry">(.*?)<div id="disqus_thread">', page, re.S)
            block = m.group(1) if m else ""
        tmp = os.path.join(PAGES, i + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(block)
        os.replace(tmp, os.path.join(PAGES, i + ".html"))
        if n % 200 == 0:
            print("  fetched %d/%d" % (n + 1, len(todo)), file=sys.stderr, flush=True)
        time.sleep(DELAY)                               # >= DELAY s between requests


def text_of(fragment):
    fragment = re.sub(r"<script.*?</script>", "", fragment, flags=re.S)
    fragment = re.sub(r"<audio.*?</audio>", "", fragment, flags=re.S)
    fragment = re.sub(r'<span class="transliterate-text[^"]*"[^>]*>.*?</span>', "", fragment, flags=re.S)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return common.clean(html.unescape(fragment))


LABEL = {"N": "noun", "V": "verb", "ADJ": "adjective", "ADV": "adverb", "PREP": "preposition",
         "CONJ": "conjunction", "PRON": "pronoun", "INTERJ": "interjection", "NUM": "numeral",
         "PHR": "phrase", "DET": "determiner"}
POS = {"noun": "noun", "verb": "verb", "adjective": "adjective", "numeral": "noun",
       "phrase": "phrase", "adverb": "particle", "preposition": "particle",
       "conjunction": "particle", "pronoun": "particle", "interjection": "particle",
       "determiner": "particle"}
NO_POS = {"arb": "قِسمُ الكلام غيرُ مذكورٍ في المصدر.",
          "eng": "Part of speech not given by the source."}


def parse(i, block):
    """→ dict(term, pos_raw, defs[(eng, [(ar, en)])]) or None."""
    m = re.search(r'<dt class="entry-title__term"[^>]*>(.*?)</dt>\s*(?:\(([^)<]*)\))?', block, re.S)
    if not m:
        return None
    term = text_of(m.group(1))
    pos_raw = (m.group(2) or "").strip()
    defs = []
    for d in re.findall(r'<div class="definition">(.*?)</div>', block, re.S):
        en = re.search(r'<dd class="definition_in_english">(.*?)</dd>', d, re.S)
        if not en:
            continue
        eng = text_of(en.group(1))
        exs = []
        for s in re.findall(r'<p class="definition__sentences">(.*?)</p>', d, re.S):
            se = re.search(r'<span class="definition__sentence-english">(.*?)</span>', s, re.S)
            sa = re.search(r'<span class="definition__sentence-arabic"[^>]*>(.*)', s, re.S)
            ar = text_of(sa.group(1)) if sa else None
            tr = text_of(se.group(1)) if se else None
            if ar:
                exs.append((ar, tr))
        if eng:
            defs.append((eng, exs))
    return {"id": i, "term": term, "pos_raw": pos_raw, "defs": defs}


AR = re.compile(r"[ء-ي]")


def pos_of(raw, term):
    """→ (pos, pos_note or None), or None for a label we don't know.
    Multi-word terms are phrases; the source's own label then goes in pos_note."""
    lab = raw.upper().strip(". ")
    multi = " " in term
    if lab == "":
        return ("phrase", None) if multi else ("noun", NO_POS)
    name = LABEL.get(lab)
    if name is None:
        return None
    pos = "phrase" if multi else POS[name]
    return pos, ({"eng": name} if name != pos else None)


def build(parsed):
    groups, order, skipped = {}, [], {"no arabic": 0, "no definition": 0, "unparsed": 0}
    for e in parsed:
        if e is None:
            skipped["unparsed"] += 1
            continue
        if not e["term"] or not AR.search(e["term"]):
            skipped["no arabic"] += 1
            continue
        if not e["defs"]:
            skipped["no definition"] += 1
            continue
        rasm = common.strip_marks(e["term"]).strip()
        key = "aeb:" + rasm
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(e)
    unknown_pos = {}
    entries = []
    for key in order:
        g = sorted(groups[key], key=lambda e: e["id"])
        readings = {}
        rorder = []
        for e in g:
            pn = pos_of(e["pos_raw"], e["term"])
            if pn is None:
                unknown_pos[e["pos_raw"]] = unknown_pos.get(e["pos_raw"], 0) + 1
                continue
            pos, note = pn
            rk = (e["term"], pos, json.dumps(note, sort_keys=True))
            if rk not in readings:
                readings[rk] = {"form": e["term"], "pos": pos, "senses": []}
                if note:
                    readings[rk]["pos_note"] = note
                rorder.append(rk)
            for eng, exs in e["defs"]:
                s = {"def": {"eng": eng}}
                ex = []
                for ar, tr in exs[:3]:
                    x = {"text": ar}
                    if tr:
                        x["tr"] = {"eng": tr}
                    ex.append(x)
                if ex:
                    s["examples"] = ex
                readings[rk]["senses"].append(s)
        if not readings:
            continue
        first = g[0]["id"]
        rasm = key.split(":", 1)[1]
        entries.append({
            "rasm": rasm,
            "dialects": ["aeb"],
            "status": "unreviewed",
            "readings": [readings[k] for k in rorder],
            "sources": [{"text": META["cite"], "url": "%s/e/%s" % (SITE, e["id"])} for e in g],
            "credits": [META["credit"]],
            "imported": {"source": SOURCE, "id": key, "url": "%s/e/%s" % (SITE, first)},
        })
    return entries, skipped, unknown_pos


def main():
    args = sys.argv[1:]
    ids = entry_ids()
    if "--offline" not in args:
        fetch(ids)
    if "--fetch-only" in args:
        return
    parsed = []
    missing = 0
    for i in ids:
        p = os.path.join(PAGES, i + ".html")
        if not os.path.exists(p):
            missing += 1
            continue
        parsed.append(parse(i, open(p, encoding="utf-8").read()))
    entries, skipped, unknown_pos = build(parsed)
    print("pages: %d, not cached: %d, skipped: %s, unmapped pos labels: %s"
          % (len(ids), missing, skipped, unknown_pos), file=sys.stderr)
    common.register(SOURCE, META)
    common.write(SOURCE, entries, dry="--dry" in args)


if __name__ == "__main__":
    main()
