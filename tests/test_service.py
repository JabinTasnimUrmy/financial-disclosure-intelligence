import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from disclosure import settings
from disclosure.library import Library
from disclosure.service import create_app
from disclosure.verify import agrees, read_amount
from disclosure.warehouse import Warehouse

COMPANY = {
    "ticker": "TEST", "name": "Soci\u00e9t\u00e9 Exemple", "sector": "Technology", "period_end": "2025-12-31",
    "filed": "2026-02-01", "url": "https://www.sec.gov/test",
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "READY", tmp_path)
    monkeypatch.setattr(settings, "RUNS", tmp_path / "runs")
    passage = {"chunk_id": "T-1", "ticker": "TEST", "section": "8", "section_title": "Item 8. Financial Statements", "text": "Total assets | $284,668"}
    for name, content in {"companies": [COMPANY], "passages": [passage]}.items():
        pq.write_table(pa.Table.from_pylist(content), tmp_path / f"{name}.parquet")
    with TestClient(create_app(lambda: (Library(), Warehouse("example.com", ""), None))) as found:
        yield found


def test_the_page_and_its_data(client):
    assert "Financial Disclosure Intelligence" in client.get("/").text
    assert client.get("/web/studio/main.js").status_code == 200
    assert client.get("/api/companies").json() == [{name: COMPANY[name] for name in ("ticker", "name", "sector", "period_end")}]
    assert "284,668" in client.get("/api/passages/T-1").json()["text"]
    assert client.get("/api/passages/unknown").status_code == 404
    assert client.get("/api/investigations/unknown").status_code == 404
    assert client.post("/api/investigations", json={"question": "short"}).status_code == 422


def test_a_missing_token_is_explained(client):
    assert "DATABRICKS_TOKEN" in client.post("/api/investigations", json={"question": "How strong is this company?"}).text


def test_a_company_is_found_without_its_accents(client):
    assert [row["ticker"] for row in Library().find_companies("How strong is Societe Exemple?")] == ["TEST"]


@pytest.mark.parametrize(("quote", "printed", "actual", "right"), [
    ("revenue of $5.30 billion", "5.30", 5_297_000_000, True), ("revenue of $5.30 billion", "5.30", 5_310_000_000, False),
    ("more than $5 billion", "5", 5_310_000_000, True), ("about 12%", "12", 12.3, True), ("a margin of 14.6%", "14.6", 15.1, False),
])
def test_printed_amounts_are_compared_with_official_figures(quote, printed, actual, right):
    assert agrees(read_amount(quote, printed), actual) == right
