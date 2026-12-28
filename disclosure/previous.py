import json
from datetime import date

import httpx

from disclosure import settings
from disclosure.sec import DOCUMENT, SUBMISSIONS, save

OLDER = "https://data.sec.gov/submissions/{name}"


def annual_reports(table):
    rows = (dict(zip(table, values)) for values in zip(*table.values()))
    return [row for row in rows if row["form"] == "10-K" and row["primaryDocument"]]


def year_before(reports, period_end):
    end = date.fromisoformat(period_end)
    fits = [row for row in reports if row["reportDate"] and 340 <= (end - date.fromisoformat(row["reportDate"])).days <= 390]
    return max(fits, key=lambda row: row["filingDate"]) if fits else None


def find_report(client, about):
    filings = json.loads(client.get(SUBMISSIONS.format(cik=about["cik"])))["filings"]
    found = year_before(annual_reports(filings["recent"]), about["period_end"])
    for part in filings.get("files", []):
        if found:
            break
        if part["filingTo"] >= str(int(about["period_end"][:4]) - 1):
            found = year_before(annual_reports(json.loads(client.get(OLDER.format(name=part["name"])))), about["period_end"])
    return found


def download_previous(client):
    folders = sorted(path.parent for path in settings.RAW.glob("*/about.json"))
    problems = []
    for number, folder in enumerate(folders, 1):
        target = settings.PREVIOUS / folder.name
        result = "already there"
        if not (target / "about.json").exists():
            try:
                about = json.loads((folder / "about.json").read_text())
                report = find_report(client, about)
                if report is None:
                    raise LookupError("no report of the year before")
                url = DOCUMENT.format(cik=about["cik"], folder=report["accessionNumber"].replace("-", ""), name=report["primaryDocument"])
                save(target / "report.htm", client.get(url))
                facts = {"ticker": about["ticker"], "filed": report["filingDate"], "period_end": report["reportDate"], "url": url}
                save(target / "about.json", json.dumps(facts, indent=2).encode())
                result = f"report for the year to {report['reportDate']}"
            except (LookupError, RuntimeError, httpx.HTTPError) as error:
                result = f"PROBLEM: {error}"
                problems.append(folder.name)
        print(f"{number:3}/{len(folders)}  {folder.name:6} {result}", flush=True)
    print(f"\n{len(folders) - len(problems)} of {len(folders)} reports of the year before are ready.")
    if problems:
        print(f"With a problem: {', '.join(problems)}")
