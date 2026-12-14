#!/usr/bin/env python3
"""Import Arabic Wiktionary (ويكاموس) from the Wikimedia pages-articles dump.

    cd data && python3 -I imports/wiktionary_ar.py [--dry] [--sample] [source ...]

kaikki.org has no Arabic edition, so this reads the dump itself, with the
standard library only (bz2 + xml.etree.iterparse). Downloads are parsed, never
executed. Licence: Wiktionary text is CC BY-SA 4.0.

Sources: wiktionary-ar-arb for the Arabic sections, wiktionary-ar-<code> for
senses or sections of a dialect in dialects.tsv, one source per dialect so each
can be taken down on its own.

Conventions of this edition (worked out from the 2026-12-01 dump):
- language: H2 "== {{اللغة|عربية}} ==" (also "[[عربية]]", "عَرَبِيَّة" …); dialect
  sections "== {{اللغة|لهجة مغربية}} ==" etc. Pages with no H2 at all and an
  Arabic title are read as Arabic.
- head line: "'''كَلِمَة''' {{اسم}} {{مؤنث}} …"; the part of speech comes from its
  templates (verb templates are those in the template category "قوالب أفعال" …),
  else from an H3 heading (اسم، فعل، صفة …), else from verb-only page templates
  ({{صندوق معلومات فعل}}, {{تصريف|…}}, {{تص-…}}, «من باب …»).
- definitions: "# …" lines under المعاني / a part-of-speech heading; examples
  "#: …". Dialect senses: "# في {{عراقية}}: …", "# في {{مصرية}} و{{شامية}}: …";
  the label is taken off the text and the sense goes to that dialect.
  Labels that name no single dialect in dialects.tsv ({{عامية}}, {{لهجة سعودية}},
  {{لهجة يمنية}}) stay in the text, in arb.
- form-of: a definition that is only {{تكسير|…}}, {{مصدر|…}}, {{مؤنث سالم|…}},
  {{اسم فاعل|…}}, {{صيغة فعل|…}}, a conjugation template (مع-… مج-… أ-…) or
  "مؤنث [[…]]، الجمع [[…]]" is skipped; a page left with nothing is skipped.
  Many verb pages hold no definition in the wikitext at all: their senses come
  from Wikidata lexemes ({{معجمية|L…}}), which wikidata_lexemes.py imports.
- templates in definitions are expanded from their own source in the dump
  (redirects, includeonly, parameters, #if/#ifeq); one that cannot be (Lua
  modules such as {{قرآن}}, missing templates) drops the sense or example, so
  no template syntax reaches the text. References and citations are removed.
- root: {{تصريف|جذر=…}}, {{تص-<باب>|ف|ع|ل}}, {{جذر321|…}}, a root navigation
  template ({{ع م ل}}), {{مشتقة من/الجذر|…}} or a root category — only when
  they agree on one root.
- ipa: an explicit {{IPA|/…/}} or {{أصد|/…/}} (not the generated {{أصد-عر}}).
- noun.plural: linked words after "يجمع … على", "جمعه", "جمعها", "الجمع" in the
  head line, and pages whose definition is {{تكسير|<this word>}},
  {{مؤنث سالم|…}}, {{مذكر سالم|…}} or {{جمع|…}}.
"""
import bz2, collections, html, json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

CACHE = os.path.join(common.CACHE, "wiktionary-ar")
DUMP_DATE = "20261201"
DUMP = "arwiktionary-%s-pages-articles.xml.bz2" % DUMP_DATE
DUMP_URL = "https://dumps.wikimedia.org/arwiktionary/%s/%s" % (DUMP_DATE, DUMP)
RETRIEVED = "2026-12-13"
UA = "qamus-import/1.0"

ARABIC = re.compile("[ء-يٱ-ۓۺ-ۿݐ-ݿ]")
LATIN = re.compile(r"[A-Za-zÀ-ÿĀ-ž]")
MARKS = "ؐ-ًؚ-ٰٟۖ-ۭ"
MAX_EXAMPLE = 400

# H2 language headings (markup and marks removed) → dialect code
SECTION = {
    "عربية": "arb", "العربية": "arb", "بالعربية": "arb", "في اللغة العربية": "arb",
    "لهجة مغربية": "ary", "لهجة مصرية": "arz", "لهجة شامية": "apc", "لهجة ليبية": "ayl",
    "لهجة صعيدية": "aec", "عربية ليبية": "ayl", "العربية جنوب الشامية": "apc",
    "العربية الحجازية": "acw", "العربية الخليجية": "afb", "العربية الشامية": "apc",
}
# colloquial sections that name no single dialect: read as Arabic, sense register عامّي
COLLOQUIAL = {"عامية مشتركة", "عربية عامية", "العربية العامية"}

# dialect label templates (after redirects) → code; sub-variety argument → code
DIALECT = {
    "لهجة عراقية": "acm", "لهجة مصرية": "arz", "لهجة شامية": "apc", "نجدية": "ars",
    "لهجة خليجية": "afb", "لهجة مغربية": "ary", "لهجة عمانية": "acx", "لهجة سودانية": "apd",
    "لهجة ليبية": "ayl", "لهجة حجازية": "acw", "فلسطينية": "apc", "لهجة فلسطينية": "apc",
    "لهجة تونسية": "aeb", "لهجة جزائرية": "arq", "لهجة لبنانية": "apc", "لهجة سورية": "apc",
    "لهجة أردنية": "apc", "لهجة كويتية": "afb", "لهجة بحرانية": "abv", "لهجة حسانية": "mey",
}
SUBVARIETY = {("لهجة مصرية", "صعيدية"): "aec"}
DIALECT_ALIAS = {"عراقية": "لهجة عراقية", "مصرية": "لهجة مصرية", "شامية": "لهجة شامية",
                 "مغربية": "لهجة مغربية", "خليجية": "لهجة خليجية", "حجازية": "لهجة حجازية",
                 "ليبية": "لهجة ليبية", "سودانية": "لهجة سودانية", "عمانية": "لهجة عمانية",
                 "تونسية": "لهجة تونسية", "جزائرية": "لهجة جزائرية"}

# part of speech from head-line templates
NOUN_T = {"اسم", "مذكر", "مؤنث", "مفرد مذكر", "مفرد مؤنث", "مفرد", "مذكر مؤنثه", "مؤنث مذكره",
          "اسم جنس جمعي", "اسم جنس افرادي", "اسم جنس إفرادي", "مف-مذ", "مف-مؤ", "لا جمع",
          "اسم آلة", "اسم مكان", "اسم مصدر", "اسم زمان ومكان", "لا يذكر", "اسم علم", "علم",
          "مصدر", "مصدر فعل", "اسم فاعل", "اسم مفعول", "اسم زمان", "اسم هيئة", "اسم مرة"}
ADJ_T = {"صفة", "صفة مشبهة", "مبالغة", "نسبة", "مفاضلة", "لا يؤنث", "لايؤنث"}
PART_T = {"حرف جر", "حرف جواب", "حرف عطف", "ضمير", "حرف", "اسم إشارة", "اسم موصول",
          "حرف نفي", "حرف نداء", "أداة", "حرف استفهام", "اسم استفهام", "أداة استفهام", "اسم شرط"}
PHRASE_T = {"كلمتين", "كلمتين2", "ثلاث كلمات", "مركب"}
VERB_T = {"فعل", "متعد", "لازم"}
VERB_TPL_CATS = ("قوالب أفعال", "قوالب تصنيف الأفعال")
# part of speech from H3 headings
POS_H3 = {"اسم": "noun", "اسم علم": "noun", "مصدر": "noun", "فعل": "verb", "صفة": "adjective",
          "الصفة": "adjective", "حال": "particle", "ظرف": "particle", "حرف جر": "particle",
          "حرف": "particle", "ضمير": "particle", "أداة": "particle", "حرف عطف": "particle",
          "اسم إشارة": "particle", "اسم موصول": "particle", "حرف جواب": "particle",
          "عبارة": "phrase", "تعبير": "phrase", "مثل": "phrase"}
MEANING_H3 = {"المعاني", "معاني", "المعنى", "المعانى", "معنى", "الكلمة"}
# a definition that is only one of these is a pointer to another word
POINTER_T = {"تكسير", "مصدر", "مصدر فعل", "مؤنث سالم", "مذكر سالم", "اسم فاعل", "اسم مفعول",
             "جمع", "جمع - مفردها", "صيغة فعل", "مثنى", "تصغير", "مؤنث", "مذكر", "مفرد"}
POINTER_T_RE = re.compile(r"^(مع|مج|أ|مثنى|مض|ما|أمر)-")
PLURAL_T = {"تكسير", "مؤنث سالم", "مذكر سالم", "جمع", "جمع - مفردها"}
DROP_T = re.compile(r"^(مرجع:|استشهاد|cite|Cite|مراجع$|-$|ترجمات|t\+?$|أيضا$|ويكيبيديا$|wikipedia$)")
ROOT_LETTERS = "ء-غف-يٱ"
ROOTISH = re.compile(r"^[%s](?: [%s]){1,5}$" % (ROOT_LETTERS, ROOT_LETTERS))


class Unexpandable(Exception):
    pass


def fetch():
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, DUMP)
    if not os.path.exists(p):
        print("downloading", DUMP_URL, file=sys.stderr)
        req = urllib.request.Request(DUMP_URL, headers={"User-Agent": UA})
        with urllib.request.urlopen(req) as r, open(p + ".part", "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        os.replace(p + ".part", p)
    return p


def tname(s):
    s = re.sub(r"[_\s]+", " ", s).strip()
    s = re.sub(r"^(قالب|Template)\s*:\s*", "", s, flags=re.I)
    return s[:1].upper() + s[1:] if s else s


# ---------------------------------------------------------------- templates

def split_args(s):
    """Split on top-level '|' (not inside [[…]] or {{…}})."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(s):
        two = s[i:i + 2]
        if two in ("[[", "{{"):
            depth += 1; cur += two; i += 2; continue
        if two in ("]]", "}}") and depth:
            depth -= 1; cur += two; i += 2; continue
        if s[i] == "|" and depth == 0:
            out.append(cur); cur = ""; i += 1; continue
        cur += s[i]; i += 1
    out.append(cur)
    return out


MISSING = "\ufffcMISSING\ufffc"
INNER_T = re.compile(r"(?<!\{)\{\{(?!\{)([^{}]*)\}\}")
PARAM = re.compile(r"\{\{\{([^{}|]*)(?:\|([^{}]*))?\}\}\}")


class Expander:
    def __init__(self, templates, page):
        self.T, self.page = templates, page

    def resolve(self, name):
        for _ in range(4):
            t = self.T.get(name)
            if t is None:
                return name, None
            m = re.match(r"\s*#(?:تحويل|REDIRECT)\s*\[\[\s*(?:قالب|Template)\s*:\s*([^\]|#]+)", t, re.I)
            if not m:
                return name, t
            name = tname(m.group(1))
        return name, None

    def body(self, name):
        name, t = self.resolve(name)
        if t is None:
            raise Unexpandable(name)
        t = re.sub(r"<noinclude>.*?(</noinclude>|<noinclude\s*/>|$)", "", t, flags=re.S)
        m = re.search(r"<onlyinclude>(.*?)</onlyinclude>", t, re.S)
        if m:
            t = m.group(1)
        return re.sub(r"</?includeonly>", "", t)

    def call(self, inner, depth):
        parts = split_args(inner)
        head = parts[0].strip()
        if head.startswith("#"):
            fn, _, first = head.partition(":")
            fn = fn.strip().lower()
            args = [first] + parts[1:]
            if fn == "#if":
                a = args + ["", "", ""]
                return (a[1] if a[0].strip() else a[2]).strip()
            if fn == "#ifeq":
                a = args + ["", "", "", ""]
                return (a[2] if a[0].strip() == a[1].strip() else a[3]).strip()
            raise Unexpandable(fn)
        if head in ("PAGENAME", "اسم_الصفحة", "اسم الصفحة"):
            return self.page
        if head in ("NAMESPACE",):
            return ""
        if head in ("NAMESPACENUMBER",):
            return "0"
        name = tname(head)
        if DROP_T.match(name):
            return ""
        args, n = {}, 0
        for p in parts[1:]:
            k, eq, v = p.partition("=")
            if eq and "[[" not in k and "{{" not in k and k.strip():
                args[k.strip()] = v.strip()
            else:
                n += 1
                args[str(n)] = p.strip()
        body = self.body(name)
        for _ in range(50):
            m = PARAM.search(body)
            if not m:
                break
            k, dflt = m.group(1).strip(), m.group(2)
            if k in args:
                v = args[k]
            elif dflt is not None:
                v = dflt
            else:
                v = MISSING          # MediaWiki keeps "{{{1}}}"; harmless in an untaken #if branch
            body = body[:m.start()] + v + body[m.end():]
        if "{{{" in body:
            raise Unexpandable("params of " + name)
        out = self.expand(body, depth + 1)
        if MISSING in out:
            raise Unexpandable("missing argument of " + name)
        return out

    def expand(self, s, depth=0):
        if depth > 8:
            raise Unexpandable("depth")
        for _ in range(200):
            m = INNER_T.search(s)
            if not m:
                break
            s = s[:m.start()] + self.call(m.group(1), depth) + s[m.end():]
        if "{{" in s or "}}" in s:
            raise Unexpandable("braces")
        return s


def strip_markup(s):
    s = re.sub(r"<!--.*?(-->|$)", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*/>", "", s)
    s = re.sub(r"<ref[^>]*>.*?(</ref>|$)", "", s, flags=re.S | re.I)
    s = re.sub(r"<templatestyles[^>]*/?>", "", s)
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.I)
    s = re.sub(r"</?[a-zA-Z][^<>]*>", "", s)
    s = re.sub(r"\[\[\s*(?:تصنيف|Category|ملف|File|صورة|Image)\s*:[^\[\]]*\]\]", "", s, flags=re.I)
    # signatures: [[مستخدم:X|X]] ([[نقاش المستخدم:X|نقاش]]), ~~~~
    s = re.sub(r"\[\[\s*(?:مستخدم|User|نقاش المستخدم|نقاش مستخدم|User talk)\s*:[^\[\]]*\]\]\s*(?:\(\s*\))?", "", s, flags=re.I)
    s = re.sub(r"~{3,5}", "", s)
    s = re.sub(r"\[\[[a-z\-]{2,12}:[^\[\]]*\]\]", "", s)                 # interwiki
    s = re.sub(r"\[\[\s*:?[^\[\]|]*\|([^\[\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[\[\s*:?([^\[\]|]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\]", "", s)
    s = re.sub(r"'''?", "", s)
    s = re.sub(r"__[A-Z]+__", "", s)
    s = html.unescape(s).replace(" ", " ")
    return s


LEFTOVER = re.compile(r"\{\{|\}\}|\[\[|\]\]|\||<|>|''|https?://|^[#*:;]|#|^=|=$|===")


def tidy(s):
    s = common.clean((s or "").replace("\n", " ")) or ""
    s = re.sub(r"\s*#:\s*$", "", s)
    s = re.sub(r"\[\(([^()\[\]]*)\)\]", r"(\1)", s)
    s = re.sub(r"\(\s*\)", "", s)
    s = re.sub(r"\(\(([^()]*)\)\)", r"(\1)", s)
    s = re.sub(r"\s+([.،,؛:!؟)])", r"\1", s)
    s = re.sub(r"([(])\s+", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = s.strip(" ،,؛;")
    return s


def render(raw, exp):
    """wikitext → plain text, or None when it can't be done cleanly."""
    raw = re.sub(r"<ref[^>]*/>", "", raw)
    raw = re.sub(r"<ref[^>]*>.*?(</ref>|$)", "", raw, flags=re.S | re.I)
    raw = re.sub(r"<!--.*?(-->|$)", "", raw, flags=re.S)
    try:
        s = exp.expand(raw)
    except Unexpandable as e:
        stats_unexp[str(e)] += 1
        return None
    s = tidy(strip_markup(s))
    if not s or LEFTOVER.search(s):
        return None
    return s


# ---------------------------------------------------------------- page parsing

def norm(s):
    s = re.sub("[%sـ]" % MARKS, "", s)
    s = re.sub("[أإآٱ]", "ا", s).replace("ی", "ي")
    return re.sub(r"[\s\.\?؟!،,…]", "", s)


def has_arabic_only(s):
    return bool(s) and bool(ARABIC.search(s)) and not LATIN.search(s)


def heading_text(h):
    h = re.sub(r"\{\{\s*(?:اللغة|لغة|اللّغة)\s*\|\s*([^{}|]*)\}\}", r"\1", h)
    h = strip_markup(h)
    h = common.strip_marks(h).replace("ّ", "")
    return re.sub(r"\s+", " ", h).strip(" :=")


OTHER_LANG = re.compile("فارسي|إنجليزي|انجليزي|إنكليزي|فرنسي|تركي|أردي|كردي|عبري|ملايو|ألماني|إسباني")
H2 = re.compile(r"^==(?!=)\s*(.*?)\s*==\s*$", re.M)
H3 = re.compile(r"^(===+)\s*(.*?)\s*\1\s*$")


def sections(title, text):
    """→ [(code, anchor, colloquial, body)] for the Arabic sections of a page."""
    ms = list(H2.finditer(text))
    out = []
    if not ms:
        # no language heading: read as Arabic unless it is plainly another language
        if ARABIC.search(title) and not OTHER_LANG.search(text) and not re.search("[پچژگکی]", text):
            out.append(("arb", None, False, text))
        return out
    for i, m in enumerate(ms):
        h = heading_text(m.group(1))
        body = text[m.end():ms[i + 1].start() if i + 1 < len(ms) else len(text)]
        if h in SECTION:
            out.append((SECTION[h], h, False, body))
        elif h in COLLOQUIAL:
            out.append(("arb", h, True, body))
    return out


def tpl_names(line):
    return [tname(split_args(m.group(1))[0]) for m in INNER_T.finditer(line)]


_verb_tpl = {}


def is_verb_template(name, T):
    if name not in _verb_tpl:
        t = T.get(name) or ""
        r = re.match(r"\s*#(?:تحويل|REDIRECT)\s*\[\[\s*(?:قالب|Template)\s*:\s*([^\]|#]+)", t, re.I)
        if r:
            t = T.get(tname(r.group(1))) or ""
        _verb_tpl[name] = any(c in t for c in VERB_TPL_CATS) or "[[تصنيف:أفعال]]" in t
    return _verb_tpl[name]


def pos_of_head(line, T):
    for n in tpl_names(line):
        # verb templates first: {{ظرف}} is the conjugation class ظَرُفَ يَظْرُفُ, not "adverb"
        if n in VERB_T or is_verb_template(n, T):
            return "verb"
        if n in PHRASE_T:
            return "phrase"
        if n in NOUN_T:
            return "noun"
        if n in ADJ_T:
            return "adjective"
        if n in PART_T:
            return "particle"
    plain = common.strip_marks(strip_markup(re.sub(r"\{\{[^{}]*\}\}", " ", line)))
    plain = re.sub(r"^\W*[^\s]+\s*", "", plain)        # the head word itself
    for w, p in (("اسم علم", "noun"), ("اسم", "noun"), ("مصدر", "noun"), ("فعل", "verb"),
                 ("صفة", "adjective"), ("حرف", "particle"), ("ظرف", "particle"),
                 ("ضمير", "particle")):
        if re.match(r"^\(?\s*%s(\s|$|\)|،|,|\.)" % w, plain):
            return p
    return None


def head_form(line, title):
    m = re.search(r"'''(.*?)'''", line)
    if not m:
        return None
    f = common.clean(strip_markup(m.group(1)))
    if f and has_arabic_only(f) and norm(f) == norm(title):
        return f
    return None


PL_PHRASE = re.compile(r"(?:يُ?جْ?مَ?عُ?[^\[\]{}.]{0,30}?عَ?لَ?ى|جَ?مْ?عُ?هُ?ا?|الْ?جَ?مْ?عُ?)\s*:?\s*"
                       r"((?:\[\[[^\[\]]+\]\](?:\s*(?:و|،|,)\s*)?)+)")


def head_plurals(line):
    out = []
    for m in PL_PHRASE.finditer(line):
        for l in re.findall(r"\[\[([^\[\]]+)\]\]", m.group(1)):
            w = common.clean(l.split("|")[-1])
            if w and has_arabic_only(w) and " " not in w and w not in out:
                out.append(w)
    return out


ROOT_SRC = [
    re.compile(r"\{\{\s*تصريف\s*\|[^{}]*?جذر\s*=\s*([^|{}]+)"),
    re.compile(r"\{\{\s*(?:جذر|جدر)\d+\s*\|\s*([^{}]+?)\s*\}\}"),
    re.compile(r"\{\{\s*مشتقة من/الجذر\s*\|\s*([^|{}]+)"),
    re.compile(r"\[\[\s*تصنيف\s*:\s*([%s](?: [%s]){1,5})\s*(?:\|[^\]]*)?\]\]" % (ROOT_LETTERS, ROOT_LETTERS)),
    re.compile(r"\{\{\s*([%s](?: [%s]){1,5})\s*\}\}" % (ROOT_LETTERS, ROOT_LETTERS)),
    re.compile(r"\{\{\s*تص-(?:ش|نصر|قطع|ضرب|فرح|افعل|افتعل|تفعل|انفعل|استفعل|فاعل|تفاعل|فعلل|كرم|فتح)"
               r"\s*\|\s*([%s])\s*\|\s*([%s])\s*\|\s*([%s])\s*[|}]" % (ROOT_LETTERS, ROOT_LETTERS, ROOT_LETTERS)),
]


def root_of(body):
    roots = set()
    for rx in ROOT_SRC:
        for m in rx.finditer(body):
            g = m.groups()
            if len(g) > 1:
                letters = list(g)
            else:
                v = common.strip_marks(g[0]).replace("|", " ")
                letters = re.findall(r"[%s]" % ROOT_LETTERS, v)
            r = " ".join(letters)
            if ROOTISH.match(r):
                roots.add(r)
    return roots.pop() if len(roots) == 1 else None


IPA = re.compile(r"\{\{\s*(?:IPA|أصد)\s*\|\s*([^{}|]+)")


def ipa_of(body):
    for m in IPA.finditer(body):
        i = common.clean(m.group(1).strip().strip("/[]").strip())
        if i and not ARABIC.search(i):
            return i
    return None


LABEL = re.compile(r"^\s*(?:[^{}\[\]:#]{0,30}:\s*)?في\s+((?:\{\{[^{}]+\}\}\s*(?:و|،|,)?\s*)+)\s*:\s*")
PAREN_LABEL = re.compile(r"\(\s*(\{\{[^{}]+\}\})\s*\)")


def dialect_of_tpl(t, T):
    parts = split_args(t.strip("{}"))
    n = tname(parts[0])
    n = DIALECT_ALIAS.get(n, n)
    n2, _ = Expander(T, "").resolve(n)
    for cand in (n, n2):
        if cand in DIALECT:
            sub = parts[1].strip() if len(parts) > 1 else ""
            return SUBVARIETY.get((cand, sub), DIALECT[cand])
    return None


def route(line, T):
    """→ (dialect codes or None, line without the label)"""
    m = LABEL.match(line)
    if m:
        codes = [dialect_of_tpl(t, T) for t in re.findall(r"\{\{[^{}]+\}\}", m.group(1))]
        if codes and all(codes):
            return list(dict.fromkeys(codes)), line[m.end():]
        return None, line
    m = PAREN_LABEL.search(line)
    if m:
        c = dialect_of_tpl(m.group(1), T)
        if c:
            return [c], (line[:m.start()] + line[m.end():])
    return None, line


TEXT_POINTER = re.compile(
    r"^(?:هو\s+|هي\s+)?(?:مؤنث|مذكر|جمع|مفرد|مثنى|مصدر|تصغير|صيغة)\b[^\[\]]{0,20}\[\[[^\[\]]+\]\]"
    r"(?:\s*[،,]?\s*(?:و)?\s*(?:الجمع|جمعه|جمعها|المؤنث|مؤنثه|المذكر)\s*:?\s*\[\[[^\[\]]+\]\])*[\s.]*$")


# "صيغة المضارع المتكلم للفعل رأى", "شكل آخر لـ«برتقال»", "تهجئة أخرى لـ…"
TEXT_POINTER2 = re.compile(r"^(?:صيغة\s[^.،]{0,40}?\s(?:للفعل|لكلمة|للكلمة|من الفعل)|"
                           r"(?:شكل|تهجئة|كتابة|صيغة|رسم) (?:آخر|أخرى) (?:ل|من))\s*ـ?\s*[\"«]?\S+[\"»]?\s*\.?$")


def pointer_line(raw):
    """A definition that only points at another word (form-of)."""
    s = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?(</ref>|$)", "", raw, flags=re.S).strip()
    m = re.fullmatch(r"\{\{([^{}]*)\}\}[\s.]*", s)
    if m:
        n = tname(split_args(m.group(1))[0])
        return n in POINTER_T or bool(POINTER_T_RE.match(n)), n, m.group(1)
    t = common.strip_marks(strip_markup(s)).strip()
    return bool(TEXT_POINTER.match(s) or TEXT_POINTER2.match(t)), None, None


def parse_section(title, body, code, colloquial, T, plurals):
    """→ (list of (dialects, reading), why-nothing)"""
    exp = Expander(T, title)
    # {{تص-…}} tables also stand on noun pages (a masdar's root family): not verb evidence
    page_verb = bool(re.search(r"\{\{\s*(صندوق معلومات فعل|تصريف\s*\|)", body)) \
        or "[[تصنيف:أفعال]]" in body
    blocks, cur, h3, h3pos = [], None, None, None
    for line in body.split("\n"):
        m = H3.match(line)
        if m:
            h = heading_text(m.group(2))
            h3 = h
            h3pos = POS_H3.get(h) or ("verb" if h.startswith("من باب") else None)
            if h3pos or h in MEANING_H3:
                cur = None
            continue
        in_meaning = h3 is None or h3 in MEANING_H3 or h3pos is not None
        if not in_meaning:
            continue
        if re.match(r"^\*?\s*'''", line) or line.startswith("{{النوع"):
            cur = {"head": line, "defs": [], "h3pos": h3pos}
            blocks.append(cur)
            continue
        if re.match(r"^#(?![#:*])", line):
            if cur is None:
                cur = {"head": "", "defs": [], "h3pos": h3pos}
                blocks.append(cur)
            cur["defs"].append({"raw": line[1:].strip(), "ex": []})
        elif re.match(r"^#[:*]", line) and cur and cur["defs"]:
            cur["defs"][-1]["ex"].append(line)
    if not any(b["defs"] for b in blocks):
        if "صيغة فعل" in body:
            return [], "conjugated verb form (form-of)"
        if re.search(r"\{\{\s*معجمية\s*\|", body):
            return [], "senses only on Wikidata ({{معجمية}})"
        if re.search(r"^\{\{\s*أيضا", body.strip()) and "#" not in body:
            return [], "see-also stub"
        return [], "no definition"
    out, why = [], collections.Counter()
    ipa, root = ipa_of(body), root_of(body)
    n_readings = sum(1 for b in blocks if b["defs"])
    for b in blocks:
        pos = pos_of_head(b["head"], T) if b["head"] else None
        if pos and page_verb and pos == "particle":
            stats_conflict[(title, pos)] += 1
        pos = pos or b["h3pos"] or ("verb" if page_verb else None)
        form = head_form(b["head"], title) if b["head"] else None
        form = form or title
        by_dialect = collections.OrderedDict()
        for d in b["defs"]:
            raw = d["raw"]
            if not raw.strip(" .:"):
                continue
            is_ptr, _, _ = pointer_line(raw)
            if is_ptr:
                why["form-of"] += 1
                continue
            codes, raw = route(raw, T)
            text = render(raw, exp)
            if not text or not ARABIC.search(text):
                why["definition not renderable"] += 1
                continue
            sense = {"def": {"arb": text}}
            if colloquial:
                sense["register"] = "عامّي"
            exs = []
            for e in d["ex"]:
                if e.startswith("#*"):
                    continue
                t = render(e[2:].strip(), exp)
                t = t.strip("«»\"' ") if t else t
                if t and NOTE_LINE.match(t):
                    continue
                if t and has_arabic_only(t) and len(t) <= MAX_EXAMPLE and {"text": t} not in exs:
                    exs.append({"text": t})
                if len(exs) == 3:
                    break
            if exs:
                sense["examples"] = exs
            key = tuple(codes) if codes else (code,)
            lst = by_dialect.setdefault(key, [])
            if all(sense["def"] != s["def"] for s in lst):
                lst.append(sense)
        if not by_dialect:
            continue
        if not pos:
            why["no part of speech"] += 1
            continue
        if " " in common.strip_marks(title).strip() and pos != "noun":
            pos = "phrase"
        for key, senses in by_dialect.items():
            r = {"form": form, "pos": pos}
            own = key == (code,)
            if own and ipa and n_readings == 1:      # the page's IPA is for its one word
                r["ipa"] = ipa
            if own and root:
                r["root"] = root
            if own and pos in ("noun", "adjective"):
                pl = head_plurals(b["head"]) if b["head"] else []
                for p in plurals.get(form, []) + plurals.get(title, []):
                    if p not in pl:
                        pl.append(p)
                if pl:
                    r["noun"] = {"plural": "، ".join(pl)}
            r["senses"] = senses
            out.append((list(key), r))
    if not out:
        return [], (why.most_common(1)[0][0] if why else "no definition")
    return out, None


# ---------------------------------------------------------------- dump reading

stats_unexp = collections.Counter()
stats_conflict = collections.Counter()
# "#:" lines that are notes, not examples
NOTE_LINE = re.compile(r"^(مرادف|مرادفات|المرادف|ضد|الضد|صيغة أخرى|صيغ أخرى|ترجمة حرفية|الترجمة الحرفية|"
                       r"ترجمة|انظر|ملاحظة|ملحوظة|المعنى|الجمع|المفرد|المؤنث|النطق|الأصل)\s*:")


def read_dump(path):
    """→ templates {name: text}, pages [(title, text)] worth parsing, counts"""
    T, pages, c = {}, [], collections.Counter()
    for _, el in ET.iterparse(bz2.open(path), events=("end",)):
        if el.tag.rsplit("}", 1)[-1] != "page":
            continue
        ns = el.find("{*}ns").text
        title = el.find("{*}title").text or ""
        textel = el.find("{*}revision/{*}text")
        text = (textel.text if textel is not None else "") or ""
        red = el.find("{*}redirect") is not None
        el.clear()
        if ns == "10":
            T[tname(title)] = text
            continue
        if ns != "0":
            continue
        if red:
            c["redirect"] += 1
            continue
        if not ARABIC.search(title):
            continue
        # conjugated verb forms: every definition is {{صيغة فعل|…}}
        defs = re.findall(r"^#(?![#:*])(.*)$", text, re.M)
        if defs and all("صيغة فعل" in d for d in defs):
            c["page: conjugated verb form"] += 1
            continue
        pages.append((title, text))
    return T, pages, c


def plural_pointers(pages, T):
    """{singular: [plural page, …]} from pages whose definition is {{تكسير|sg}} …"""
    out = collections.defaultdict(list)
    for title, text in pages:
        for code, _, _, body in sections(title, text):
            if code != "arb":
                continue
            for m in re.finditer(r"^#(?![#:*])(.*)$", body, re.M):
                is_ptr, n, inner = pointer_line(m.group(1).strip())
                if is_ptr and n:
                    nn = Expander(T, title).resolve(n)[0]
                    if n in PLURAL_T or nn in PLURAL_T:
                        a = split_args(inner)
                        if len(a) > 1:
                            sg = common.clean(strip_markup(a[1]))
                            w = common.clean(title)
                            if sg and has_arabic_only(sg) and has_arabic_only(w) and w not in out[sg]:
                                out[sg].append(w)
    return out


def source_meta(code):
    name = {r.split("\t")[0]: r.split("\t")[1] for r in
            open(os.path.join(common.ROOT, "dialects.tsv"), encoding="utf-8").read().splitlines()
            if r.split("\t")[0]}.get(code, code)
    return {
        "name": "Arabic Wiktionary (ويكاموس) — %s" % name,
        "url": "https://ar.wiktionary.org/",
        "licence": "CC BY-SA 4.0",
        "licence_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "retrieved": RETRIEVED,
        "credit": "Arabic Wiktionary (imported)",
        "cite": "Arabic Wiktionary (ويكاموس), %s, dump %s, CC BY-SA 4.0" % (name, DUMP_DATE),
        "note": "parsed from the Wikimedia dump %s" % DUMP,
    }


def build():
    path = fetch()
    T, pages, skipped = read_dump(path)
    plurals = plural_pointers(pages, T)
    groups = collections.OrderedDict()
    for title, text in pages:
        secs = sections(title, text)
        if not secs:
            skipped["page: no Arabic section"] += 1
            continue
        got = False
        for code, anchor, colloquial, body in secs:
            res, why = parse_section(title, body, code, colloquial, T, plurals)
            if not res:
                skipped["section: " + why] += 1
                continue
            got = True
            rasm = common.strip_marks(title).strip()
            for dialects, r in res:
                g = groups.setdefault((tuple(dialects), rasm),
                                      {"page": title, "anchor": anchor, "readings": []})
                if r not in g["readings"]:
                    g["readings"].append(r)
        if got:
            skipped["page: imported"] += 1
    entries = collections.defaultdict(list)
    for (dialects, rasm), g in groups.items():
        url = "https://ar.wiktionary.org/wiki/%s" % urllib.parse.quote(g["page"].replace(" ", "_"))
        if g["anchor"]:
            url += "#" + urllib.parse.quote(g["anchor"].replace(" ", "_"))
        source = "wiktionary-ar-" + dialects[0]
        entries[source].append({
            "rasm": rasm,
            "dialects": list(dialects),
            "status": "unreviewed",
            "readings": g["readings"],
            "sources": [{"text": source_meta(dialects[0])["cite"], "url": url}],
            "credits": [source_meta(dialects[0])["credit"]],
            "imported": {"source": source, "id": "%s:%s" % ("+".join(dialects), rasm), "url": url},
        })
    print("wiktionary-ar: %d pages read, %s" % (len(pages), dict(skipped.most_common())), file=sys.stderr)
    print("  head line says particle on a verb page: %s" % sorted(stats_conflict)[:40], file=sys.stderr)
    print("  templates not expandable (senses/examples dropped): %s"
          % dict(stats_unexp.most_common(12)), file=sys.stderr)
    return entries


def main(argv):
    dry = "--dry" in argv
    sample = "--sample" in argv
    want = [a for a in argv if not a.startswith("--")]
    entries = build()
    known = [s for s in common.sources() if s.startswith("wiktionary-ar-")]
    for source in sorted(set(entries) | set(known)):
        if want and source not in want and source.rsplit("-", 1)[1] not in want:
            continue
        es = entries.get(source, [])
        print("%s: %d entries" % (source, len(es)), file=sys.stderr)
        if sample:
            import random
            random.seed(source)
            for e in random.sample(es, min(15, len(es))):
                print(json.dumps(e, ensure_ascii=False))
            continue
        if es:
            common.register(source, source_meta(source.rsplit("-", 1)[1]))
        common.write(source, es, dry=dry)


if __name__ == "__main__":
    main(sys.argv[1:])
