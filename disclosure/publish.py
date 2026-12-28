import json
from collections import Counter

from disclosure import settings
from disclosure.explain import MEANINGS
from disclosure.report import section_title

LEAST = 2


def findings_of(found):
    rows = []
    for change in found["candidates"]:
        answer = found.get("explained", {}).get(str(change["id"]))
        if answer and answer["importance"] >= LEAST:
            rows.append({
                "line": change["line"], "section": section_title(change["section"]) if change["section"] != "Front" else "Annual report",
                "old": change["old"], "new": change["new"], **answer,
            })
    return sorted(rows, key=lambda row: (-row["importance"], row["line"]))


def publish(companies, report=True):
    settings.FINDINGS.mkdir(parents=True, exist_ok=True)
    index, judged = [], 0
    for path in sorted(settings.CHANGES.glob("*.json")):
        found = json.loads(path.read_text())
        judged += len(found["candidates"]) if "explained" in found else 0
        ticker, company = found["ticker"], companies[found["ticker"]]
        before = json.loads((settings.PREVIOUS / ticker / "about.json").read_text())
        index.append({
            "ticker": ticker, "name": company["name"], "sector": company["sector"], "lines": found["lines"],
            "now": {"period_end": str(company["period_end"]), "url": company["url"]},
            "before": {"period_end": before["period_end"], "url": before["url"]}, "findings": findings_of(found), "waiting": "explained" not in found,
        })
    if not index:
        raise SystemExit("Nothing is compared yet. Run the compare step first.")
    index.sort(key=lambda row: row["name"].lower())
    target = settings.FINDINGS / "changes.json"
    totals = {
        "sentences": sum(len(row["lines"]) for row in index),
        "changed": sum(len(row["lines"]) - row["lines"].count("s") for row in index),
        "judged": judged, "shown": sum(len(row["findings"]) for row in index),
    }
    waiting = sum(row["waiting"] for row in index)
    note = f"The explanations of {waiting} of {len(index)} companies are still being written." if waiting else ""
    target.write_text(json.dumps({"meanings": MEANINGS, "note": note, "totals": totals, "companies": index}, ensure_ascii=False, separators=(",", ":")))
    if not report:
        return
    topics = Counter(topic for row in index for topic in {finding["topic"] for finding in row["findings"]})
    print(f"{sum(len(row['findings']) for row in index):,} changes of {len(index)} companies are published ({target.stat().st_size / 1e6:.1f} MB).")
    for topic, count in topics.most_common():
        print(f"{count:4} companies  {topic}")
