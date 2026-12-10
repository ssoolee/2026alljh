"""data/text/*.json → functions/index.db (챗봇 검색용 SQLite FTS5 색인) + functions/docs.json."""
import json, math, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "functions"
PER = 50  # build.py와 같아야 함 (한 HTML에 담는 쪽 수)


def main():
    cat = json.loads((ROOT / "data" / "catalog.json").read_text(encoding="utf-8"))
    docs, rows = {}, []
    for d in cat["docs"]:
        txt = json.loads((ROOT / "data" / "text" / f"{d['id']}.json").read_text(encoding="utf-8"))
        pdf = next((f for f in d["files"] if f["ext"] == "pdf"), None)
        docs[d["id"]] = {
            "title": d["title"], "category": d["category"], "year": d["year"],
            "unit": txt.get("unit") or "쪽", "pages": len(txt["pages"]),
            "pdf": pdf["key"] if pdf else None,
        }
        for n, t in enumerate(txt["pages"], 1):
            t = (t or "").strip()
            if len(t) > 20:
                rows.append((d["id"], n, t))

    db = OUT / "index.db"
    db.unlink(missing_ok=True)
    c = sqlite3.connect(db)
    c.execute("CREATE VIRTUAL TABLE pages USING fts5(doc UNINDEXED, page UNINDEXED, body, tokenize='unicode61')")
    c.executemany("INSERT INTO pages VALUES (?,?,?)", rows)
    c.commit()
    c.execute("INSERT INTO pages(pages) VALUES('optimize')")
    c.commit()
    c.execute("VACUUM")
    c.close()
    (OUT / "docs.json").write_text(json.dumps({"per": PER, "docs": docs}, ensure_ascii=False), encoding="utf-8")
    print(f"index: {len(rows)} pages, {db.stat().st_size / 1e6:.1f}MB")


if __name__ == "__main__":
    main()
