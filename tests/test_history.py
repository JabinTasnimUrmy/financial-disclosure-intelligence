import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from disclosure import settings
from disclosure.book import Book
from disclosure.history import read_history
from disclosure.library import Library
from disclosure.tools import Toolbox

ABOUT = {"ticker": "A", "cik": 7, "accession": "0000000007-26-000001", "period_end": "2025-12-31"}
QUARTERS = [("2025-01-01", "2025-03-31"), ("2025-04-01", "2025-06-30"), ("2025-07-01", "2025-09-30"), ("2025-10-01", "2025-12-31")]


def entry(start, end, value, form="10-Q", accession="0000000007-25-000009", filed="2025-11-01"):
    return {"start": start, "end": end, "val": value, "form": form, "accn": accession, "filed": filed}


def flow(quarters, direct):
    rows, total = [], 0
    for place, ((start, end), value) in enumerate(zip(QUARTERS, quarters)):
        total += value
        if place == 3:
            rows.append(entry("2025-01-01", end, total, "10-K", ABOUT["accession"], "2026-02-01"))
        else:
            rows += [entry("2025-01-01", end, total)] + ([entry(start, end, value)] if direct else [])
    rows.append(entry("2024-01-01", "2024-12-31", total / 2, "10-K", ABOUT["accession"], "2026-02-01"))
    rows.append(entry("2024-07-01", "2024-09-30", quarters[2] / 2))
    rows.append(entry("2026-01-01", "2026-03-31", quarters[0] * 3, filed="2026-04-20"))
    return {"units": {"USD": rows}}


@pytest.fixture
def book(tmp_path, monkeypatch):
    concepts = {
        "Revenues": flow([10e9, 11e9, 12e9, 14e9], True), "NetIncomeLoss": flow([1e9, 1e9, 3e9, 2e9], True),
        "NetCashProvidedByUsedInOperatingActivities": flow([2e9, 3e9, 4e9, 5e9], False),
        "PaymentsToAcquirePropertyPlantAndEquipment": flow([1e9, 1e9, 1e9, 1e9], False),
        "OperatingIncomeLoss": flow([2e9, 2e9, 6e9, 3e9], True),
        "Assets": {"units": {"USD": [
            {"end": "2025-12-31", "val": 90e9, "form": "10-K", "accn": ABOUT["accession"], "filed": "2026-02-01"},
            {"end": "2025-09-30", "val": 80e9, "form": "10-Q", "accn": "0000000007-25-000009", "filed": "2025-11-01"},
        ]}},
    }
    monkeypatch.setattr(settings, "READY", tmp_path)
    rows = read_history(json.loads(json.dumps({"facts": {"us-gaap": concepts}})), ABOUT, {})
    company = ABOUT | {"name": "Alpha", "sector": "Energy", "filed": "2026-02-01", "url": "https://www.sec.gov/test"}
    for name, content in {"history": rows, "companies": [company]}.items():
        pq.write_table(pa.Table.from_pylist(content), tmp_path / f"{name}.parquet")
    return Book(Library())


def test_quarters_are_read_or_calculated(book):
    assert book.value("A", "revenue", (2025, 0)) == 47e9
    assert book.value("A", "revenue", (2025, 4)) == 14e9
    assert [book.value("A", "operating_cash_flow", (2025, quarter)) for quarter in (1, 2, 3, 4)] == [2e9, 3e9, 4e9, 5e9]
    assert book.value("A", "free_cash_flow", (2025, 3)) == 3e9
    assert book.value("A", "total_assets", (2025, 3)) == 80e9
    assert book.value("A", "revenue", (2026, 1)) == 30e9


def test_newer_quarters_come_with_the_years(book):
    tools = Toolbox(book.library, None, None, book)
    action = {"company": "Alpha", "measure": "revenue", "basis": "value", "period": "years"}
    years, quarters = tools.figures(action | {"newest": True})
    assert (years["quarters"], quarters["quarters"]) == (False, True)
    assert years["points"][-1]["end"] == "2025-12-31" and quarters["points"][-1]["end"] == "2026-03-31"
    assert len(tools.figures(action)) == 1
