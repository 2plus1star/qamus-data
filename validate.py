#!/usr/bin/env python3
"""Validate qamus word entries (words/*.json) against SCHEMA.md.

    python3 validate.py                  # every words/*.json
    python3 validate.py words/hbs.json   # only these files
    python3 validate.py --selftest       # check that broken entries are rejected

Standard library only, Python 3.9+. Exits 1 if any file has an error.
Every message names the file and the JSON path of the problem, e.g.
    words/hbs.json: $.readings[0].senses[2].examples: 4 examples, at most 3
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

SCHEMA_VERSION = 1
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LANG_RE = re.compile(r"^[a-z]{3}$")
URL_RE = re.compile(r"^https?://\S+$")
ARABIC_LETTER = "[ء-غف-يٱ-ۓۺ-ۿ]"
ROOT_RE = re.compile(r"^%s( %s){1,5}$" % (ARABIC_LETTER, ARABIC_LETTER))
# control characters other than \n (paragraph break) are never allowed in text
BAD_CHARS_RE = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")

POS = {"verb", "noun", "adjective", "particle", "phrase"}
STATUS = {"reviewed", "unreviewed"}
DIST_STATUS = {"dominant", "limited", "rare", "absent", "unknown"}
PLACE_KINDS = {"دولة", "منطقة", "مدينة"}
MAX_EXAMPLES = 3


def load_dialect_codes(path):
    """ISO 639-3 codes from dialects.tsv: the first column (blank = no code)."""
    codes = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            code = line.split("\t", 1)[0].strip()
            if code:
                codes.add(code)
    return codes


def load_etym_keys(path):
    with open(path, encoding="utf-8") as f:
        return set(json.load(f))


class DuplicateKey(ValueError):
    pass


def _no_duplicates(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise DuplicateKey("duplicate key %r" % k)
        d[k] = v
    return d


class Validator:
    def __init__(self, dialect_codes, etym_keys, pictures_dir, import_sources=None):
        self.codes = dialect_codes
        self.etym_keys = etym_keys
        self.pictures_dir = pictures_dir
        # ids in imports/sources.json; None = don't check `imported.source`
        self.import_sources = import_sources

    # ── helpers ──────────────────────────────────────────────────────────
    def err(self, path, msg):
        self.errors.append("%s: %s" % (path, msg))

    def keys(self, obj, path, required, optional):
        """obj must be an object with all `required` keys and nothing outside
        required + optional. Returns False if obj is not an object."""
        if not isinstance(obj, dict):
            self.err(path, "expected an object, got %s" % _type(obj))
            return False
        for k in required:
            if k not in obj:
                self.err(path, "missing required key %r" % k)
        allowed = set(required) | set(optional)
        for k in obj:
            if k not in allowed:
                hint = _closest(k, allowed)
                self.err("%s.%s" % (path, k), "unknown key %r%s" % (
                    k, " (did you mean %r?)" % hint if hint else ""))
        return True

    def string(self, v, path, nullable=False, empty=False):
        if v is None and nullable:
            return True
        if not isinstance(v, str):
            self.err(path, "expected a string%s, got %s" % (
                " or null" if nullable else "", _type(v)))
            return False
        if not empty and not v.strip():
            self.err(path, "must not be empty")
            return False
        if v != v.strip():
            self.err(path, "leading or trailing whitespace")
        if BAD_CHARS_RE.search(v):
            self.err(path, "contains a control character (only \\n is allowed)")
        return True

    def string_list(self, v, path, nonempty=True):
        if not isinstance(v, list):
            self.err(path, "expected a list, got %s" % _type(v))
            return False
        if nonempty and not v:
            self.err(path, "must not be empty")
        for i, s in enumerate(v):
            self.string(s, "%s[%d]" % (path, i))
        return True

    def list_of(self, v, path, check, nonempty=False, max_len=None, what="items"):
        if not isinstance(v, list):
            self.err(path, "expected a list, got %s" % _type(v))
            return
        if nonempty and not v:
            self.err(path, "must have at least one item")
        if max_len is not None and len(v) > max_len:
            self.err(path, "%d %s, at most %d" % (len(v), what, max_len))
        for i, item in enumerate(v):
            check(item, "%s[%d]" % (path, i))

    def lang_text(self, v, path, nullable=False):
        """Language-keyed text: {"arb": "…", "arq": "…", "eng": "…"}."""
        if v is None and nullable:
            return
        if not isinstance(v, dict):
            self.err(path, "expected language-keyed text like {\"arb\": \"…\"}, got %s" % _type(v))
            return
        if not v:
            self.err(path, "needs at least one language")
        for lang, text in v.items():
            if not LANG_RE.match(lang):
                self.err("%s.%s" % (path, lang),
                         "language key %r is not an ISO 639-3 code (3 lowercase letters)" % lang)
            self.string(text, "%s.%s" % (path, lang))

    def dialect(self, code, path):
        if not isinstance(code, str):
            self.err(path, "expected a dialect code, got %s" % _type(code))
        elif code not in self.codes:
            self.err(path, "dialect code %r is not in dialects.tsv" % code)

    # ── the entry ────────────────────────────────────────────────────────
    def validate(self, entry, filename=None):
        """Returns a list of error strings (paths are JSON paths from $)."""
        self.errors = []
        e, p = entry, "$"
        if not self.keys(e, p,
                         required=["schema", "slug", "rasm", "dialects", "status",
                                   "readings", "sources"],
                         optional=["dialect_forms", "registers", "notes", "readings_note",
                                   "other_in", "other_note", "concept", "lookalikes",
                                   "picture", "etym", "credits", "imported"]):
            return self.errors

        if "schema" in e and (e["schema"] != SCHEMA_VERSION or isinstance(e["schema"], bool)):
            self.err("$.schema", "must be %d, got %r" % (SCHEMA_VERSION, e["schema"]))

        if "slug" in e and self.string(e["slug"], "$.slug"):
            if not SLUG_RE.match(e["slug"]):
                self.err("$.slug", "%r must match ^[a-z0-9]+(-[a-z0-9]+)*$" % e["slug"])
            if filename is not None and e["slug"] + ".json" != filename:
                self.err("$.slug", "%r does not match the file name %r (expected %r)"
                         % (e["slug"], filename, filename[:-5] if filename.endswith(".json") else filename))

        if "rasm" in e:
            self.string(e["rasm"], "$.rasm")

        dialects = []
        if "dialects" in e:
            if isinstance(e["dialects"], list):
                if not e["dialects"]:
                    self.err("$.dialects", "needs at least one dialect (the first is the home dialect)")
                seen = set()
                for i, c in enumerate(e["dialects"]):
                    self.dialect(c, "$.dialects[%d]" % i)
                    if c in seen:
                        self.err("$.dialects[%d]" % i, "duplicate dialect %r" % c)
                    seen.add(c)
                dialects = [c for c in e["dialects"] if isinstance(c, str)]
            else:
                self.err("$.dialects", "expected a list of dialect codes, got %s" % _type(e["dialects"]))

        if "dialect_forms" in e:
            df = e["dialect_forms"]
            if not isinstance(df, dict):
                self.err("$.dialect_forms", "expected an object {code: form}, got %s" % _type(df))
            else:
                for c, form in df.items():
                    q = "$.dialect_forms.%s" % c
                    self.dialect(c, q)
                    if c in self.codes and c not in dialects:
                        self.err(q, "%r is not one of this entry's dialects" % c)
                    self.string(form, q)

        if "status" in e and e["status"] not in STATUS:
            self.err("$.status", "%r is not one of %s" % (e["status"], _one_of(STATUS)))

        if "registers" in e:
            self.string_list(e["registers"], "$.registers")

        if "notes" in e:
            self.list_of(e["notes"], "$.notes", self.note_block)

        if "readings_note" in e:
            self.lang_text(e["readings_note"], "$.readings_note")

        n_readings = len(e["readings"]) if isinstance(e.get("readings"), list) else 0
        if "readings" in e:
            self.list_of(e["readings"], "$.readings",
                         lambda r, q: self.reading(r, q, n_readings), nonempty=True)

        if "other_in" in e:
            self.list_of(e["other_in"], "$.other_in", self.other_in)
        if "other_note" in e:
            self.lang_text(e["other_note"], "$.other_note")
        if "concept" in e:
            self.string(e["concept"], "$.concept")
        if "lookalikes" in e:
            self.list_of(e["lookalikes"], "$.lookalikes", self.word_ref)

        if "picture" in e and e["picture"] is not None and self.string(e["picture"], "$.picture"):
            name = e["picture"]
            if not SLUG_RE.match(name):
                self.err("$.picture", "%r must match ^[a-z0-9]+(-[a-z0-9]+)*$" % name)
            elif not os.path.isfile(os.path.join(self.pictures_dir, name + ".png")):
                self.err("$.picture", "pictures/%s.png does not exist" % name)

        if "etym" in e and e["etym"] is not None and self.string(e["etym"], "$.etym"):
            if e["etym"] not in self.etym_keys:
                self.err("$.etym", "%r is not a key in etym.json" % e["etym"])

        if "sources" in e:
            self.list_of(e["sources"], "$.sources", self.source, nonempty=True)

        if "credits" in e:
            self.string_list(e["credits"], "$.credits", nonempty=False)

        if "imported" in e:
            self.imported(e["imported"], "$.imported")

        return self.errors

    def imported(self, m, p):
        if self.keys(m, p, required=["source", "id"], optional=["url"]):
            if "source" in m and self.string(m["source"], p + ".source") \
                    and self.import_sources is not None and m["source"] not in self.import_sources:
                self.err(p + ".source", "%r is not a source in imports/sources.json" % m["source"])
            if "id" in m:
                self.string(m["id"], p + ".id")
            if "url" in m and self.string(m["url"], p + ".url") and not URL_RE.match(m["url"]):
                self.err(p + ".url", "%r is not an http(s) URL" % m["url"])

    def note_block(self, n, p):
        if self.keys(n, p, required=["text"], optional=["title"]):
            if "title" in n:
                self.lang_text(n["title"], p + ".title")
            if "text" in n:
                self.lang_text(n["text"], p + ".text")

    def reading(self, r, p, n_readings):
        if not self.keys(r, p, required=["form", "pos", "senses"],
                         optional=["ipa", "translit", "pos_note", "summary", "root", "pattern",
                                   "loan", "noun", "verb", "distribution", "distribution_note",
                                   "note", "note_title"]):
            return
        if "form" in r:
            self.string(r["form"], p + ".form")
        for k in ("ipa", "translit", "pattern"):
            if k in r:
                self.string(r[k], "%s.%s" % (p, k), nullable=True)
        pos = r.get("pos")
        if "pos" in r and pos not in POS:
            self.err(p + ".pos", "%r is not one of %s" % (pos, _one_of(POS)))
        for k in ("pos_note", "summary", "distribution_note", "note", "note_title"):
            if k in r:
                self.lang_text(r[k], "%s.%s" % (p, k))
        if "note_title" in r and "note" not in r:
            self.err(p + ".note_title", "note_title without a note")
        if "root" in r and self.string(r["root"], p + ".root", nullable=True) and r["root"] is not None:
            if not ROOT_RE.match(r["root"]):
                self.err(p + ".root", "%r must be 2-6 Arabic letters separated by single spaces, e.g. \"ح ب س\""
                         % r["root"])
        if "loan" in r and r["loan"] is not None:
            self.loan(r["loan"], p + ".loan")
        if "senses" in r:
            self.list_of(r["senses"], p + ".senses",
                         lambda s, q: self.sense(s, q, n_readings), nonempty=True)
        if "noun" in r:
            if pos is not None and pos not in ("noun", "adjective"):
                self.err(p + ".noun", "only for pos noun or adjective (this reading is %r)" % pos)
            self.noun(r["noun"], p + ".noun")
        if "verb" in r:
            if pos is not None and pos != "verb":
                self.err(p + ".verb", "only for pos verb (this reading is %r)" % pos)
            self.verb(r["verb"], p + ".verb")
        if "distribution" in r:
            self.list_of(r["distribution"], p + ".distribution", self.place)
        if "distribution_note" in r and "distribution" not in r:
            self.err(p + ".distribution_note", "distribution_note without a distribution")

    def loan(self, l, p):
        if self.keys(l, p, required=["lang", "form"], optional=["standard", "standard_slug"]):
            if "lang" in l and self.string(l["lang"], p + ".lang") and not LANG_RE.match(l["lang"]):
                self.err(p + ".lang", "%r is not an ISO 639-3 code (3 lowercase letters)" % l["lang"])
            if "form" in l:
                self.string(l["form"], p + ".form")
            if "standard" in l:
                self.string(l["standard"], p + ".standard", nullable=True)
            if "standard_slug" in l and self.string(l["standard_slug"], p + ".standard_slug", nullable=True):
                if l["standard_slug"] is not None and not SLUG_RE.match(l["standard_slug"]):
                    self.err(p + ".standard_slug", "%r is not a valid slug" % l["standard_slug"])

    def sense(self, s, p, n_readings):
        if not self.keys(s, p, required=["def"],
                         optional=["register", "note", "examples", "synonyms", "antonyms", "related"]):
            return
        if "def" in s:
            self.lang_text(s["def"], p + ".def")
        if "register" in s:
            self.string(s["register"], p + ".register")
        if "note" in s:
            self.lang_text(s["note"], p + ".note")
        if "examples" in s:
            self.list_of(s["examples"], p + ".examples", self.example,
                         max_len=MAX_EXAMPLES, what="examples")
        for k in ("synonyms", "antonyms"):
            if k in s:
                self.list_of(s[k], "%s.%s" % (p, k), self.word_ref)
        if "related" in s:
            self.list_of(s["related"], p + ".related",
                         lambda w, q: self.word_ref(w, q, n_readings))

    def example(self, x, p):
        if self.keys(x, p, required=["text"], optional=["translit", "tr"]):
            if "text" in x:
                self.string(x["text"], p + ".text")
            if "translit" in x:
                self.string(x["translit"], p + ".translit", nullable=True)
            if "tr" in x:
                self.lang_text(x["tr"], p + ".tr")

    def word_ref(self, w, p, n_readings=None):
        """{form, note?} — plus `reading` (1-based, this entry) in `related`."""
        optional = ["note"] + (["reading"] if n_readings is not None else [])
        if not self.keys(w, p, required=["form"], optional=optional):
            return
        if "form" in w:
            self.string(w["form"], p + ".form")
        if "note" in w:
            self.lang_text(w["note"], p + ".note")
        if "reading" in w:
            r = w["reading"]
            if not isinstance(r, int) or isinstance(r, bool) or not 1 <= r <= n_readings:
                self.err(p + ".reading", "%r must be a reading number from 1 to %d" % (r, n_readings))

    def noun(self, n, p):
        if self.keys(n, p, required=[], optional=["singular", "dual", "plural", "dual_note"]):
            for k, v in n.items():
                self.string(v, "%s.%s" % (p, k), nullable=True)

    def verb(self, v, p):
        if not self.keys(v, p, required=[], optional=["persons", "tenses", "participles"]):
            return
        persons = v.get("persons")
        if "persons" in v:
            self.string_list(persons, p + ".persons")
        if "tenses" in v:
            if "persons" not in v:
                self.err(p + ".tenses", "tenses need a persons list")
            n = len(persons) if isinstance(persons, list) else None

            def tense(t, q):
                if self.keys(t, q, required=["name", "forms"], optional=[]):
                    if "name" in t:
                        self.string(t["name"], q + ".name")
                    if "forms" in t:
                        f = t["forms"]
                        if not isinstance(f, list):
                            self.err(q + ".forms", "expected a list, got %s" % _type(f))
                            return
                        if n is not None and len(f) != n:
                            self.err(q + ".forms", "%d forms for %d persons" % (len(f), n))
                        for i, s in enumerate(f):   # "" or null = no such form
                            self.string(s, "%s.forms[%d]" % (q, i), nullable=True, empty=True)
            self.list_of(v["tenses"], p + ".tenses", tense, nonempty=True)
        if "participles" in v:
            pt = v["participles"]
            if not isinstance(pt, dict):
                self.err(p + ".participles", "expected an object {name: form}, got %s" % _type(pt))
            else:
                for k, s in pt.items():
                    self.string(k, p + ".participles (key)")
                    self.string(s, "%s.participles.%s" % (p, k))

    def place(self, d, p):
        if self.keys(d, p, required=["place", "kind", "status"], optional=[]):
            if "place" in d:
                self.string(d["place"], p + ".place")
            if "kind" in d and d["kind"] not in PLACE_KINDS:
                self.err(p + ".kind", "%r is not one of %s" % (d["kind"], _one_of(PLACE_KINDS)))
            if "status" in d and d["status"] not in DIST_STATUS:
                self.err(p + ".status", "%r is not one of %s" % (d["status"], _one_of(DIST_STATUS)))

    def other_in(self, o, p):
        if self.keys(o, p, required=["dialects", "forms"], optional=[]):
            if "dialects" in o:
                if isinstance(o["dialects"], list) and o["dialects"]:
                    for i, c in enumerate(o["dialects"]):
                        self.dialect(c, "%s.dialects[%d]" % (p, i))
                else:
                    self.err(p + ".dialects", "expected a non-empty list of dialect codes")
            if "forms" in o:
                self.string_list(o["forms"], p + ".forms")

    def source(self, s, p):
        if self.keys(s, p, required=["text"], optional=["url"]):
            if "text" in s:
                self.string(s["text"], p + ".text")
            if "url" in s and self.string(s["url"], p + ".url"):
                if not URL_RE.match(s["url"]):
                    self.err(p + ".url", "%r is not an http(s) URL" % s["url"])


# ── small utilities ──────────────────────────────────────────────────────
def _type(v):
    return {dict: "an object", list: "a list", str: "a string", bool: "a boolean",
            int: "a number", float: "a number", type(None): "null"}.get(type(v), type(v).__name__)


def _one_of(values):
    return "{" + ", ".join(sorted(values)) + "}"


def _closest(word, candidates):
    """A likely intended key for a typo (edit distance <= 2)."""
    def dist(a, b):
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]
    best = min(candidates, key=lambda c: dist(word, c), default=None)
    return best if best is not None and dist(word, best) <= 2 else None


def parse(text):
    """JSON with duplicate keys rejected. Raises ValueError with a message."""
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates)
    except DuplicateKey as ex:
        raise ValueError(str(ex))
    except json.JSONDecodeError as ex:
        raise ValueError("invalid JSON at line %d column %d: %s" % (ex.lineno, ex.colno, ex.msg))


def validate_file(validator, path):
    name = os.path.basename(path)
    shown = os.path.relpath(path, HERE) if os.path.isabs(path) else path
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as ex:
        return ["%s: cannot read: %s" % (shown, ex)]
    if not name.endswith(".json"):
        return ["%s: entry files must end in .json" % shown]
    try:
        entry = parse(text)
    except ValueError as ex:
        return ["%s: %s" % (shown, ex)]
    return ["%s: %s" % (shown, m) for m in validator.validate(entry, name)]


def load_import_sources(path):
    with open(path, encoding="utf-8") as f:
        return set(json.load(f))


def default_validator():
    return Validator(load_dialect_codes(os.path.join(HERE, "dialects.tsv")),
                     load_etym_keys(os.path.join(HERE, "etym.json")),
                     os.path.join(HERE, "pictures"),
                     load_import_sources(os.path.join(HERE, "imports", "sources.json")))


# ── self-test ────────────────────────────────────────────────────────────
def selftest():
    v = Validator({"arq", "ary", "aeb", "arz"}, {"hbs"}, os.path.join(HERE, "pictures"), {"vicav-cairo"})
    base = {
        "schema": 1, "slug": "arq-ktb", "rasm": "كتب", "dialects": ["arq"],
        "status": "unreviewed",
        "readings": [{
            "form": "كْتَبْ", "pos": "verb", "root": "ك ت ب",
            "senses": [{"def": {"arb": "كَتَبَ."},
                        "examples": [{"text": "كْتَبْ سْمِيتَكْ.", "tr": {"eng": "Write your name."}}]}],
        }],
        "sources": [{"text": "native speaker"}],
    }

    def mutate(fn):
        e = json.loads(json.dumps(base))
        fn(e)
        return e

    def setp(path, value):
        def fn(e):
            o = e
            for k in path[:-1]:
                o = o[k]
            o[path[-1]] = value
        return fn

    def delp(path):
        def fn(e):
            o = e
            for k in path[:-1]:
                o = o[k]
            del o[path[-1]]
        return fn

    R = ["readings", 0]
    S = R + ["senses", 0]
    ex = {"text": "مثال"}
    cases = [
        ("schema 2",              setp(["schema"], 2),                         "$.schema"),
        ("missing rasm",          delp(["rasm"]),                              "missing required key 'rasm'"),
        ("slug vs file name",     setp(["slug"], "arq-ktb2"),                  "does not match the file name"),
        ("slug charset",          setp(["slug"], "Arq_ktb"),                   "must match"),
        ("unknown dialect",       setp(["dialects"], ["xxx"]),                 "not in dialects.tsv"),
        ("empty dialects",        setp(["dialects"], []),                      "at least one dialect"),
        ("bad status",            setp(["status"], "approved"),                "$.status"),
        ("bad pos",               setp(R + ["pos"], "verbe"),                  "$.readings[0].pos"),
        ("4 examples",            setp(S + ["examples"], [ex] * 4),            "4 examples, at most 3"),
        ("empty def",             setp(S + ["def"], {}),                       "needs at least one language"),
        ("bad language key",      setp(S + ["def"], {"ar": "كتب"}),            "not an ISO 639-3 code"),
        ("typo key",              setp(S + ["exemples"], []),                  "did you mean 'examples'"),
        ("unknown top key",       setp(["colour"], "red"),                     "unknown key 'colour'"),
        ("bad etym",              setp(["etym"], "nope"),                      "not a key in etym.json"),
        ("missing picture",       setp(["picture"], "no-such-picture"),        "does not exist"),
        ("bad dist status",       setp(R + ["distribution"],
                                       [{"place": "مصر", "kind": "دولة", "status": "common"}]),
                                                                               ".distribution[0].status"),
        ("related out of range",  setp(S + ["related"], [{"form": "x", "reading": 5}]),
                                                                               "reading number from 1 to 1"),
        ("bad root",              setp(R + ["root"], "كتب"),                   "separated by single spaces"),
        ("no sources",            setp(["sources"], []),                       "at least one item"),
        ("translation not keyed", setp(S + ["examples"], [{"text": "x", "tr": "Write"}]),
                                                                               "language-keyed text"),
        ("noun on a verb",        setp(R + ["noun"], {"plural": "x"}),         "only for pos noun"),
        ("other_in bad dialect",  setp(["other_in"], [{"dialects": ["zzz"], "forms": ["x"]}]),
                                                                               "not in dialects.tsv"),
        ("dialect_forms outside", setp(["dialect_forms"], {"arz": "x"}),       "not one of this entry's dialects"),
        ("unknown import source", setp(["imported"], {"source": "nope", "id": "1"}), "not a source in imports/sources.json"),
        ("import without id",     setp(["imported"], {"source": "vicav-cairo"}),  "missing required key 'id'"),
    ]
    failures = 0
    errs = v.validate(base, "arq-ktb.json")
    if errs:
        failures += 1
        print("FAIL the valid base entry was rejected:\n  " + "\n  ".join(errs))
    else:
        print("ok   the valid base entry passes")
    for name, fn, expect in cases:
        errs = v.validate(mutate(fn), "arq-ktb.json")
        hit = [m for m in errs if expect in m]
        if hit:
            print("ok   %-22s -> %s" % (name, hit[0]))
        else:
            failures += 1
            print("FAIL %-22s expected an error containing %r, got %r" % (name, expect, errs))
    for name, text, expect in [
        ("not JSON", '{"schema": 1,', "invalid JSON at line"),
        ("duplicate key", '{"schema": 1, "schema": 1}', "duplicate key 'schema'"),
    ]:
        try:
            parse(text)
            failures += 1
            print("FAIL %-22s was parsed" % name)
        except ValueError as ex:
            ok = expect in str(ex)
            failures += not ok
            print("%s %-22s -> %s" % ("ok  " if ok else "FAIL", name, ex))
    print("selftest: %s" % ("passed" if not failures else "%d failure(s)" % failures))
    return 1 if failures else 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    if any(a.startswith("-") for a in argv):
        print(__doc__.strip())
        return 2
    v = default_validator()
    if argv:
        files = argv
    else:
        d = os.path.join(HERE, "words")
        files = sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json")) \
            if os.path.isdir(d) else []
    errors = []
    for path in files:
        errors.extend(validate_file(v, path))
    for m in errors:
        print(m)
    bad = len({m.split(": ", 1)[0] for m in errors})
    print("%d file(s) checked, %s" % (len(files), "all valid" if not errors
                                       else "%d error(s) in %d file(s)" % (len(errors), bad)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
