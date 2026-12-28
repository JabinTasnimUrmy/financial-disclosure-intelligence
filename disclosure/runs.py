import json
import re
import uuid
from datetime import datetime, timezone

from disclosure import settings
from disclosure.analyst import delivered

GOOD_NAME = re.compile(r"^[0-9a-f]{12}$")


def save(events):
    settings.RUNS.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex[:12]
    brief = next(event["brief"] for event in events if event["type"] == "brief")
    results = next(event["results"] for event in events if event["type"] == "audit")
    title = delivered(brief, results).get("T") or events[0]["question"]
    run = {"id": name, "question": events[0]["question"], "title": title, "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "events": events}
    (settings.RUNS / f"{name}.json").write_text(json.dumps(run, ensure_ascii=False))
    return name


def load(name):
    path = settings.RUNS / f"{name}.json"
    return json.loads(path.read_text()) if GOOD_NAME.match(name) and path.exists() else None


def recent(count=12):
    paths = sorted(settings.RUNS.glob("*.json"), key=lambda path: -path.stat().st_mtime)[:count]
    return [{key: run[key] for key in ("id", "question", "title", "date")} for run in (json.loads(path.read_text()) for path in paths)]


def evidence_of(run):
    kept = [one for event in run["events"] if event["type"] in ("start", "result") for one in event["evidence"]]
    return {"question": run["question"], "title": run["title"], "evidence": kept}


def record(names, companies):
    settings.RECORDED.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in names:
        run = load(name)
        if run is None:
            raise SystemExit(f"The research {name} does not exist.")
        rows.append({key: run[key] for key in ("id", "question", "title", "date")})
        (settings.RECORDED / f"{name}.json").write_text(json.dumps(run, ensure_ascii=False))
    (settings.RECORDED / "research.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    (settings.RECORDED / "companies.json").write_text(json.dumps(companies, ensure_ascii=False))
    print(f"{len(rows)} research runs are recorded for the public page.")
