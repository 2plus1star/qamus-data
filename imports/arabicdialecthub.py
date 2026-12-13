"""Import ArabicDialectHub (552 phrases across six varieties) into words/.

Licence: the paper (Lahlou, "ArabicDialectHub: A Cross-Dialectal Arabic Learning
Resource and Platform", AbjadNLP @ EACL 2026, https://arxiv.org/abs/2601.22987)
says: "Both the dataset and complete platform source code are released under MIT
license." The GitHub repository the paper links (github.com/saleml/arabic-dialect-hub)
is no longer public, so the data is read from the platform the paper names,
https://arabic-dialect-hub.netlify.app, whose JavaScript bundle embeds the phrase
list as object literals. The bundle is only parsed (a small literal parser
below), never run.

Varieties → dialect codes: darija → ary, lebanese and syrian → apc, emirati →
afb, msa / formal_msa → arb. "saudi" is skipped: the data does not say whether it
is Najdi (ars) or Hijazi (acw).

One entry per (dialect, rasm); every reading is pos "phrase". The English is
the source's own: `english` (or `literal_english`) for the Moroccan phrase, and
each translation's `literal` when it has one. The other varieties' phrases for
the same item go into `other_in`, the source's own alternatives into `synonyms`,
and `usage_note` into the sense's note.

    python3 -I imports/arabicdialecthub.py [--dry]
"""
import json, os, re, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

SOURCE = "arabicdialecthub"
SITE = "https://arabic-dialect-hub.netlify.app"
PAPER = "https://arxiv.org/abs/2601.22987"
UA = "qamus-import/1.0"
CACHE = os.path.join(common.CACHE, SOURCE)

META = {
    "name": "ArabicDialectHub",
    "url": PAPER,
    "licence": "MIT",
    "licence_url": "https://opensource.org/license/mit",
    "retrieved": "2026-12-12",
    "credit": "ArabicDialectHub (imported)",
    "cite": "Salem Lahlou, ArabicDialectHub: A Cross-Dialectal Arabic Learning Resource and Platform (AbjadNLP @ EACL 2026), MIT",
}

VARIETY = {"darija": "ary", "lebanese": "apc", "syrian": "apc", "emirati": "afb",
           "msa": "arb", "formal_msa": "arb"}
SKIPPED_VARIETIES = {"saudi"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def download():
    p = os.path.join(CACHE, "bundle.js")
    if not os.path.exists(p):
        os.makedirs(CACHE, exist_ok=True)
        page = get(SITE + "/")
        m = re.search(r'src="(/assets/index-[0-9a-f]+\.js)"', page)
        if not m:
            raise SystemExit("no bundle found on " + SITE)
        time.sleep(1)
        js = get(SITE + m.group(1))
        with open(p, "w", encoding="utf-8") as f:
            f.write(js)
    return open(p, encoding="utf-8").read()


class Lit:
    """Parser for the JavaScript object/array literals of a minified bundle
    (unquoted keys, "…" strings, numbers, !0/!1, true/false/null, void 0)."""

    def __init__(self, s, i):
        self.s, self.i = s, i

    def ws(self):
        while self.s[self.i] in " \t\r\n":
            self.i += 1

    def value(self):
        self.ws()
        c = self.s[self.i]
        if c == "{":
            return self.obj()
        if c == "[":
            return self.arr()
        if c in "\"'`":
            return self.string(c)
        for lit, v in (("!0", True), ("!1", False), ("true", True), ("false", False),
                       ("null", None), ("void 0", None)):
            if self.s.startswith(lit, self.i):
                self.i += len(lit)
                return v
        m = re.compile(r"-?\d+(\.\d+)?([eE][-+]?\d+)?").match(self.s, self.i)
        if m:
            self.i = m.end()
            return float(m.group(0)) if m.group(1) or m.group(2) else int(m.group(0))
        raise ValueError("unexpected %r at %d" % (self.s[self.i:self.i + 30], self.i))

    def string(self, q):
        if q == "`" and "${" in self.s[self.i:self.s.index("`", self.i + 1)]:
            raise ValueError("template literal with substitutions at %d" % self.i)
        j, out = self.i + 1, []
        while self.s[j] != q:
            if self.s[j] == "\\":
                n = self.s[j + 1]
                if n == "u":
                    out.append(chr(int(self.s[j + 2:j + 6], 16)))
                    j += 6
                    continue
                if n == "x":
                    out.append(chr(int(self.s[j + 2:j + 4], 16)))
                    j += 4
                    continue
                out.append({"n": "\n", "t": "\t", "r": "\r", "b": "", "f": "", "v": "", "0": ""}.get(n, n))
                j += 2
                continue
            out.append(self.s[j])
            j += 1
        self.i = j + 1
        return "".join(out)

    def key(self):
        self.ws()
        c = self.s[self.i]
        if c in "\"'":
            return self.string(c)
        m = re.compile(r"[A-Za-z_$][\w$]*|\d+").match(self.s, self.i)
        if not m:
            raise ValueError("bad key at %d" % self.i)
        self.i = m.end()
        return m.group(0)

    def obj(self):
        self.i += 1
        o = {}
        while True:
            self.ws()
            if self.s[self.i] == "}":
                self.i += 1
                return o
            k = self.key()
            self.ws()
            if self.s[self.i] != ":":
                raise ValueError("expected : at %d" % self.i)
            self.i += 1
            o[k] = self.value()
            self.ws()
            if self.s[self.i] == ",":
                self.i += 1

    def arr(self):
        self.i += 1
        a = []
        while True:
            self.ws()
            if self.s[self.i] == "]":
                self.i += 1
                return a
            a.append(self.value())
            self.ws()
            if self.s[self.i] == ",":
                self.i += 1


def phrases(js):
    """Every object literal in the bundle that has id, darija and translations."""
    out, seen = [], set()
    for m in re.finditer(r'\{id:"([^"]+)",darija:"', js):
        p = Lit(js, m.start()).value()
        if isinstance(p, dict) and isinstance(p.get("translations"), dict) and p["id"] not in seen:
            seen.add(p["id"])
            out.append(p)
    return out


def txt(v):
    return common.clean(v) if isinstance(v, str) else None


def variants(p):
    """→ [(variety, phrase, english, usage_note, alternatives)]"""
    out = [("darija", txt(p.get("darija")), txt(p.get("english")) or txt(p.get("literal_english")),
            None, [])]
    for var, t in p["translations"].items():
        if isinstance(t, str):
            out.append((var, txt(t), None, None, []))
        elif isinstance(t, dict):
            alts = [txt(a) for a in t.get("alternatives") or [] if txt(a)]
            out.append((var, txt(t.get("phrase")), txt(t.get("literal")), txt(t.get("usage_note")), alts))
    return out


AR = re.compile(r"[ء-ي]")


def rasm_of(form):
    r = re.sub(r"\s+", " ", common.strip_marks(form)).strip()
    return re.sub(r"[\s؟?!.,،…]+$", "", r) or r


def main():
    dry = "--dry" in sys.argv
    ps = phrases(download())
    skipped = {"saudi (ars or acw unclear)": 0, "no Arabic script": 0, "no English": 0,
               "unknown variety": {}}
    groups, order = {}, []
    by_phrase = {}
    for p in ps:
        eng_item = txt(p.get("english")) or txt(p.get("literal_english"))
        for var, form, eng, note, alts in variants(p):
            if var in SKIPPED_VARIETIES:
                skipped["saudi (ars or acw unclear)"] += 1
                continue
            d = VARIETY.get(var)
            if d is None:
                skipped["unknown variety"][var] = skipped["unknown variety"].get(var, 0) + 1
                continue
            if not form or not AR.search(form):
                skipped["no Arabic script"] += 1
                continue
            eng = eng or eng_item
            if not eng:
                skipped["no English"] += 1
                continue
            key = "%s:%s" % (d, rasm_of(form))
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append({"pid": p["id"], "var": var, "form": form, "eng": eng,
                                "note": note, "alts": alts})
            by_phrase.setdefault(p["id"], []).append((d, form))

    entries = []
    for key in order:
        d, rasm = key.split(":", 1)
        readings, rorder = {}, []
        pids = []
        for it in groups[key]:
            if it["pid"] not in pids:
                pids.append(it["pid"])
            r = readings.get(it["form"])
            if r is None:
                r = readings[it["form"]] = {"form": it["form"], "pos": "phrase", "senses": []}
                rorder.append(it["form"])
            sense = next((s for s in r["senses"] if s["def"]["eng"] == it["eng"]), None)
            if sense is None:
                sense = {"def": {"eng": it["eng"]}}
                r["senses"].append(sense)
            if it["note"]:
                old = sense.get("note", {}).get("eng")
                if not old:
                    sense["note"] = {"eng": it["note"]}
                elif it["note"] not in old.split("\n"):
                    sense["note"] = {"eng": old + "\n" + it["note"]}
            for a in it["alts"]:
                if rasm_of(a) != rasm and a not in [x["form"] for x in sense.get("synonyms", [])]:
                    sense.setdefault("synonyms", []).append({"form": a})
        other = {}
        for pid in pids:
            for od, of in by_phrase[pid]:
                if od != d and rasm_of(of) != rasm:
                    lst = other.setdefault(od, [])
                    if of not in lst:
                        lst.append(of)
        e = {
            "rasm": rasm,
            "dialects": [d],
            "status": "unreviewed",
            "readings": [readings[f] for f in rorder],
            "sources": [{"text": META["cite"], "url": PAPER}],
            "credits": [META["credit"]],
            "imported": {"source": SOURCE, "id": key, "url": SITE},
        }
        if other:
            e["other_in"] = [{"dialects": [od], "forms": other[od]}
                             for od in ["ary", "apc", "afb", "arb"] if od in other]
        entries.append(e)
    print("phrases: %d, skipped: %s, entries: %d" % (len(ps), skipped, len(entries)), file=sys.stderr)
    common.register(SOURCE, META)
    common.write(SOURCE, entries, dry=dry)


if __name__ == "__main__":
    main()
