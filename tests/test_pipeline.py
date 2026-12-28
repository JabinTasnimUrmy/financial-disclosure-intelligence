
import httpx
import pyarrow.parquet as pq
import pytest

from disclosure import settings
from disclosure.prepare import prepare
from disclosure.questions import make_questions
from disclosure.sec import SecClient, download, latest_annual_report
from tests.sample import ACCESSION, FACTS_BYTES, REPORT

SUBMISSIONS = {
    "name": "Test Corp",
    "filings": {"recent": {
        "form": ["10-Q", "10-K/A", "10-K", "10-K"],
        "accessionNumber": ["1", "2", ACCESSION, "3"],
        "filingDate": ["2026-05-01", "2026-03-01", "2026-02-01", "2025-02-01"],
        "reportDate": ["2026-03-31", "2025-12-31", "2025-12-31", "2024-12-31"],
        "primaryDocument": ["q.htm", "a.htm", "report.htm", "old.htm"],
    }},
}


@pytest.fixture
def folders(tmp_path, monkeypatch):
    companies = tmp_path / "companies.csv"
    companies.write_text("ticker,name,fund_name,sector\nTEST/OLD,Test Company,TEST CORP,Technology\nGONE,Gone,GONE INC,Energy\n")
    monkeypatch.setattr(settings, "COMPANIES", companies)
    monkeypatch.setattr(settings, "RAW", tmp_path / "raw")
    monkeypatch.setattr(settings, "READY", tmp_path / "ready")
    return tmp_path


def client(calls):
    def answer(request):
        calls.append(str(request.url))
        assert request.headers["user-agent"] == "Test test@example.com"
        if calls.count(str(request.url)) == 1 and "companyfacts" in str(request.url):
            return httpx.Response(429)
        if "company_tickers" in str(request.url):
            return httpx.Response(200, json={"0": {"cik_str": 1, "ticker": "TEST", "title": "Test"}})
        if "submissions" in str(request.url):
            return httpx.Response(200, json=SUBMISSIONS)
        return httpx.Response(200, content=FACTS_BYTES if "companyfacts" in str(request.url) else REPORT)

    return SecClient("Test test@example.com", httpx.MockTransport(answer), pause=0.001)


def test_newest_original_report_is_chosen():
    assert latest_annual_report(SUBMISSIONS)["accessionNumber"] == ACCESSION


def test_contact_is_required():
    with pytest.raises(SystemExit):
        SecClient("nobody")


def test_download_waits_when_asked_and_continues_later(folders):
    calls = []
    assert download(client(calls)) == ["GONE"]
    assert sum("companyfacts" in call for call in calls) == 2
    again = []
    download(client(again))
    assert not any("Archives" in call for call in again)


def test_prepared_tables(folders):
    download(client([]))
    summary = prepare()
    assert summary["companies"] == 1 and summary["problems"] == []
    assert summary["figures"] == summary["figures_found_in_the_text"]
    questions = pq.read_table(folders / "ready" / "questions.parquet").to_pylist()
    passages = {row["chunk_id"] for row in pq.read_table(folders / "ready" / "passages.parquet").to_pylist()}
    assert all("Test Company" in row["question"] for row in questions if row["evidence"])
    change = next(row for row in questions if row["type"] == "change")
    assert change["answer"] == 25.0
    for row in questions:
        assert set(row["evidence"]) <= passages
        assert bool(row["evidence"]) == (row["type"] != "no_answer")


def test_one_company_is_never_in_both_groups_and_the_result_repeats():
    companies = [{"ticker": f"T{n}", "name": f"Company {n}"} for n in range(60)]
    figures = [
        {"ticker": f"T{n}", "measure": m, "label": m, "kind": "duration", "unit": "USD", "is_latest": year == 2025,
         "period_end": f"{year}-12-31", "value": 100.0 + n + year - 2024}
        for n in range(60) for m in ("a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k") for year in (2024, 2025)
    ]
    evidence = {(f["ticker"], f["measure"], f["period_end"]): ["x"] for f in figures}
    first = make_questions(companies, figures, evidence)
    assert first == make_questions(companies, figures, evidence)
    groups = {}
    for question in first:
        groups.setdefault(question["ticker"], set()).add(question["split"])
    assert all(len(found) == 1 for found in groups.values())
    assert sum(question["type"] == "value" for question in first) == 600
