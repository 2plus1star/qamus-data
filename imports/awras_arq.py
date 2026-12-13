"""Import awras/algerian-darija-dictionary-v1 (Hugging Face) into words/.

Licence: the dataset card (https://huggingface.co/datasets/awras/algerian-darija-dictionary-v1,
README front matter) says `license: cc-by-4.0`. The card itself warns that the data
"contains noise and spam" and "is not yet 100% accurate".

Columns: word (Arabic script), french_writing (Latin spelling; not imported, as
`translit` stays absent), definition (Arabic), example (Arabic). The parquet
file is read through the Hugging Face dataset viewer's JSON rows API (standard
library only), 100 rows per request, cached in cache/awras-arq/rows.json.

    python3 -I imports/awras_arq.py [--dry]
"""
import json, os, re, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

SOURCE = "awras-arq"
DATASET = "awras/algerian-darija-dictionary-v1"
PAGE = "https://huggingface.co/datasets/" + DATASET
API = ("https://datasets-server.huggingface.co/rows?dataset=" + DATASET
       + "&config=default&split=train&offset=%d&length=100")
UA = "qamus-import/1.0"
CACHE = os.path.join(common.CACHE, SOURCE)

META = {
    "name": "Algerian Darija Dictionary v1 (awras, Hugging Face)",
    "url": PAGE,
    "licence": "CC BY 4.0",
    "licence_url": "https://creativecommons.org/licenses/by/4.0/",
    "retrieved": "2026-12-12",
    "credit": "awras Algerian Darija Dictionary (imported)",
    "cite": "awras, Algerian Darija Dictionary v1 (Hugging Face), CC BY 4.0",
}


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:
            if i == 4:
                raise
            time.sleep(5 * (i + 1))


def download():
    p = os.path.join(CACHE, "rows.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    os.makedirs(CACHE, exist_ok=True)
    rows, off, total = [], 0, None
    while total is None or off < total:
        d = get_json(API % off)
        total = d["num_rows_total"]
        for r in d["rows"]:
            rows.append(dict(r["row"], row_idx=r["row_idx"]))
        off += 100
        time.sleep(1)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    return rows


AR = re.compile(r"[ء-يٱ-ۓ]")
LATIN = re.compile(r"[A-Za-z]")
ONLY_AR = re.compile(r"^[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿\s\-]+$")
NOTE_POS = {"arb": "قِسمُ الكلام غيرُ مذكورٍ في المصدر.",
            "eng": "Part of speech not given by the source."}


def para(s):
    s = common.clean(s)
    return re.sub(r"\n{2,}", "\n", s) if s else None


def main():
    dry = "--dry" in sys.argv
    rows = download()
    skipped = {"word not in Arabic script": 0, "no Arabic definition": 0}
    groups, order = {}, []
    for r in rows:
        word = common.clean(r.get("word"))
        if not word or not ONLY_AR.match(word) or not AR.search(word):
            skipped["word not in Arabic script"] += 1
            continue
        d = para(r.get("definition"))
        if not d or not AR.search(d):
            skipped["no Arabic definition"] += 1
            continue
        rasm = re.sub(r"\s+", " ", common.strip_marks(word)).strip()
        key = "arq:" + rasm
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((r, word, d))

    entries = []
    for key in order:
        readings, rorder = {}, []
        for r, word, d in sorted(groups[key], key=lambda t: t[0]["row_idx"]):
            if word not in readings:
                rd = {"form": word, "pos": "phrase" if " " in word else "noun", "senses": []}
                if " " not in word:
                    rd["pos_note"] = NOTE_POS
                readings[word] = rd
                rorder.append(word)
            s = {"def": {"arb": d}}
            ex = para(r.get("example"))
            if ex and AR.search(ex):
                s["examples"] = [{"text": ex}]
            if s not in readings[word]["senses"]:
                readings[word]["senses"].append(s)
        rasm = key.split(":", 1)[1]
        entries.append({
            "rasm": rasm,
            "dialects": ["arq"],
            "status": "unreviewed",
            "readings": [readings[w] for w in rorder],
            "sources": [{"text": META["cite"], "url": PAGE}],
            "credits": [META["credit"]],
            "imported": {"source": SOURCE, "id": key, "url": PAGE},
        })
    print("rows: %d, skipped: %s, entries: %d" % (len(rows), skipped, len(entries)), file=sys.stderr)
    common.register(SOURCE, META)
    common.write(SOURCE, entries, dry=dry)


if __name__ == "__main__":
    main()
