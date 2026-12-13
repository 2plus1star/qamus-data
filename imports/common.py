"""Shared code for the importers in this directory.

Every imported entry carries `"imported": {"source": <id>, "id": <the source's
own id>, "url": …}`, with <id> a key of sources.json. That is what makes an
import reversible: `python3 imports/takedown.py <source>` deletes every entry
from one source, and re-running an importer replaces its own entries only.

An importer builds complete entries (without `slug`) and calls write(). Slugs
follow SCHEMA.md (`<home dialect>-<transliterated rasm>`, then -2, -3 …) and,
once given, are kept on re-import: the (source, id) pair finds the old file.
Standard library only.
"""
import fcntl, glob, json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORDS = os.path.join(ROOT, "words")
CACHE = os.path.join(HERE, "cache")          # downloads; gitignored
sys.path.insert(0, ROOT)
import validate  # noqa: E402

TASHKEEL = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
TR = {
    "ء": "", "آ": "a", "أ": "a", "إ": "i", "ٱ": "a", "ا": "a", "ؤ": "w", "ئ": "y",
    "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "dh",
    "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z",
    "ع": "e", "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n",
    "ه": "h", "ة": "a", "و": "w", "ى": "a", "ي": "y",
    "پ": "p", "چ": "ch", "ژ": "zh", "ڤ": "v", "ڥ": "v", "ڨ": "g", "گ": "g", "ڭ": "g",
    "ک": "k", "ی": "y", "ۍ": "y", "ې": "e", "ے": "e", "ٹ": "t", "ڈ": "d", "ڑ": "r",
    "ں": "n", "ھ": "h", "ہ": "h", "ۃ": "a", "ڢ": "f", "ڡ": "f", "ٯ": "q", "ۏ": "w",
    "ﻻ": "la", "ﻷ": "la", "ﻹ": "li", "ﻵ": "la",
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
}


def translit(s):
    """Same as translit() in the site's functions/lib/entry.js (keep in step)."""
    out = ""
    for ch in TASHKEEL.sub("", unicodedata.normalize("NFC", s)):
        if ch in TR:
            out += TR[ch]
        elif re.match(r"[a-z0-9]", ch):
            out += ch
        elif re.match(r"[A-Z]", ch):
            out += ch.lower()
        elif re.match(r"[\s\-_]", ch):
            out += "-"
    out = re.sub(r"-+", "-", out).strip("-")
    if len(out) > 40:
        out = out[:40].rstrip("-")
    return out or "w"


def strip_marks(s):
    return TASHKEEL.sub("", s)


def sources():
    with open(os.path.join(HERE, "sources.json"), encoding="utf-8") as f:
        return json.load(f)


def register(source, meta):
    """Add or update one source in sources.json (under the lock, so parallel
    importers don't overwrite each other). meta: name, url, licence,
    licence_url, retrieved (YYYY-MM-DD), credit (shown in each entry's
    credits), cite (the sources[].text of each entry)."""
    need = {"name", "url", "licence", "retrieved", "credit", "cite"}
    if not need <= set(meta):
        raise ValueError("register(%r): missing %s" % (source, sorted(need - set(meta))))
    p = os.path.join(HERE, "sources.json")
    with open(os.path.join(HERE, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        d[source] = meta
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            f.write(json.dumps(dict(sorted(d.items())), ensure_ascii=False, indent=2) + "\n")
        os.replace(p + ".tmp", p)                  # atomic: readers never see half a file


def clean(s):
    """Collapse whitespace, drop control and bidi characters; None if empty."""
    if s is None:
        return None
    s = re.sub(r"[‎‏‪-‮⁦-⁩﻿]", "", s)
    s = re.sub(r"[\x00-\x09\x0b-\x1f\x7f]", " ", s)
    s = "\n".join(re.sub(r"\s+", " ", l).strip() for l in s.split("\n")).strip()
    return s or None


KEY_ORDER = ["schema", "slug", "rasm", "dialects", "status", "dialect_forms", "registers",
             "notes", "readings_note", "readings", "other_in", "other_note", "concept",
             "lookalikes", "picture", "etym", "sources", "credits", "imported"]


def _dump(e):
    o = {k: e[k] for k in KEY_ORDER if k in e}
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def write(source, entries, dry=False):
    """Make words/ hold exactly `entries` for `source`: write new and changed
    files, delete this source's files that are no longer imported. Entries from
    other sources and hand-made entries are never touched. Returns a summary."""
    if source not in sources():
        raise SystemExit("%r is not in imports/sources.json" % source)
    v = validate.default_validator()
    os.makedirs(WORDS, exist_ok=True)
    with open(os.path.join(HERE, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)           # importers may run in parallel
        taken, mine = set(), {}
        for p in glob.glob(os.path.join(WORDS, "*.json")):
            slug = os.path.basename(p)[:-5]
            taken.add(slug)
            with open(p, encoding="utf-8") as f:
                m = json.load(f).get("imported")
            if m and m.get("source") == source:
                mine[m["id"]] = slug
        seen, written, same, bad = set(), 0, 0, []
        for e in entries:
            m = e.get("imported") or {}
            if m.get("source") != source or not m.get("id"):
                raise ValueError("entry without imported.source=%r and an id: %r" % (source, e.get("rasm")))
            if m["id"] in seen:
                raise ValueError("duplicate id %r in %s" % (m["id"], source))
            seen.add(m["id"])
            slug = mine.get(m["id"])
            if slug is None:
                base = "%s-%s" % (e["dialects"][0], translit(e["rasm"]))
                slug, i = base, 1
                while slug in taken:
                    i += 1
                    slug = "%s-%d" % (base, i)
                taken.add(slug)
            e = dict(e, schema=1, slug=slug)
            errs = v.validate(e, slug + ".json")
            if errs:
                bad.append((m["id"], errs))
                if m["id"] not in mine:
                    taken.discard(slug)
                continue
            text = _dump(e)
            p = os.path.join(WORDS, slug + ".json")
            if os.path.exists(p) and open(p, encoding="utf-8").read() == text:
                same += 1
                continue
            written += 1
            if not dry:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
        gone = [s for i, s in mine.items() if i not in seen]
        if not dry:
            for s in gone:
                os.remove(os.path.join(WORDS, s + ".json"))
    for i, errs in bad[:20]:
        print("  skipped %s: %s" % (i, "; ".join(errs[:3])), file=sys.stderr)
    r = {"source": source, "entries": len(entries) - len(bad), "written": written,
         "unchanged": same, "removed": len(gone), "invalid": len(bad), "dry": dry}
    print(r)
    return r
