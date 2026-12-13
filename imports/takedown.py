#!/usr/bin/env python3
"""Remove everything one source contributed.

    python3 imports/takedown.py <source>          # delete its entries
    python3 imports/takedown.py <source> --list   # only list them
    python3 imports/takedown.py --counts          # entries per source

<source> is a key of imports/sources.json (or a prefix ending in '-', e.g.
'vicav-' for every VICAV dictionary). After deleting, also remove the source
from sources.json (and its importer) if it must not come back.
"""
import glob, json, os, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(os.path.dirname(HERE), "words")


def imported():
    for p in sorted(glob.glob(os.path.join(WORDS, "*.json"))):
        with open(p, encoding="utf-8") as f:
            m = json.load(f).get("imported")
        if m:
            yield p, m


def main(argv):
    if argv[:1] == ["--counts"]:
        c = collections.Counter(m["source"] for _, m in imported())
        for s, n in sorted(c.items()):
            print("%7d  %s" % (n, s))
        print("%7d  total" % sum(c.values()))
        return 0
    if not argv or argv[0].startswith("-"):
        print(__doc__.strip())
        return 2
    src, only_list = argv[0], "--list" in argv
    match = (lambda s: s.startswith(src)) if src.endswith("-") else (lambda s: s == src)
    hits = [(p, m) for p, m in imported() if match(m["source"])]
    for p, m in hits:
        if only_list:
            print(os.path.basename(p)[:-5], m["id"], m.get("url", ""))
        else:
            os.remove(p)
    print("%s %d entries from %s" % ("found" if only_list else "deleted", len(hits), src),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
