import csv
import json
import time

import httpx

from disclosure import settings

TICKERS = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
DOCUMENT = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{name}"


class SecClient:
    def __init__(self, contact, transport=None, pause=1 / settings.SEC_REQUESTS_PER_SECOND):
        if "@" not in contact:
            raise SystemExit("Write your name and email address as SEC_CONTACT in the file .env")
        self.pause = pause
        self.last = 0.0
        self.http = httpx.Client(
            headers={"User-Agent": contact, "Accept-Encoding": "gzip, deflate"},
            timeout=120,
            follow_redirects=True,
            transport=transport,
        )

    def get(self, url):
        for attempt in range(5):
            time.sleep(max(0.0, self.last + self.pause - time.monotonic()))
            self.last = time.monotonic()
            try:
                answer = self.http.get(url)
            except httpx.TransportError:
                time.sleep(self.pause * 10 * 2**attempt)
                continue
            if answer.status_code in (403, 429) or answer.status_code >= 500:
                time.sleep(self.pause * 10 * 2**attempt)
                continue
            answer.raise_for_status()
            return answer.content
        raise RuntimeError(f"No answer from {url}")


def read_companies(path=None):
    with (path or settings.COMPANIES).open(newline="") as file:
        return list(csv.DictReader(file))


def latest_annual_report(submissions):
    recent = submissions["filings"]["recent"]
    reports = [dict(zip(recent, values)) for values in zip(*recent.values())]
    annual = [report for report in reports if report["form"] == "10-K"]
    return max(annual, key=lambda report: report["filingDate"]) if annual else None


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    temporary.write_bytes(content)
    temporary.replace(path)


def download_company(client, company, ciks):
    names = company["ticker"].split("/")
    cik = int(company["cik"]) if company.get("cik") else next((ciks[name] for name in names if name in ciks), None)
    if cik is None:
        raise LookupError("ticker not found at the SEC")
    folder = settings.RAW / names[0]
    if (folder / "about.json").exists():
        return "already there"
    submissions = json.loads(client.get(SUBMISSIONS.format(cik=cik)))
    report = latest_annual_report(submissions)
    if report is None:
        raise LookupError("no annual report on form 10-K")
    url = DOCUMENT.format(cik=cik, folder=report["accessionNumber"].replace("-", ""), name=report["primaryDocument"])
    save(folder / "report.htm", client.get(url))
    save(folder / "facts.json", client.get(FACTS.format(cik=cik)))
    about = {
        "ticker": names[0],
        "cik": cik,
        "name": submissions["name"],
        "fund_name": company["fund_name"],
        "sector": company["sector"],
        "accession": report["accessionNumber"],
        "filed": report["filingDate"],
        "period_end": report["reportDate"],
        "url": url,
    }
    save(folder / "about.json", json.dumps(about, indent=2).encode())
    return f"report for the year to {report['reportDate']}"


def download(client, path=None):
    ciks = {}
    for entry in json.loads(client.get(TICKERS)).values():
        ciks.setdefault(entry["ticker"], entry["cik_str"])
    companies = read_companies(path)
    problems = []
    for number, company in enumerate(companies, 1):
        ticker = company["ticker"].split("/")[0]
        try:
            result = download_company(client, company, ciks)
        except (LookupError, RuntimeError, httpx.HTTPError) as error:
            result = f"PROBLEM: {error}"
            problems.append(ticker)
        print(f"{number:3}/{len(companies)}  {ticker:6} {result}", flush=True)
    print(f"\n{len(companies) - len(problems)} of {len(companies)} companies are ready.")
    if problems:
        print(f"With a problem: {', '.join(problems)}")
    return problems
