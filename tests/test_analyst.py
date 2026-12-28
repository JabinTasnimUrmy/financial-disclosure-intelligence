import json

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient

from disclosure import settings
from disclosure.library import Library
from disclosure.runs import record
from disclosure.service import create_app
from disclosure.warehouse import Warehouse

RISK = "Our largest customer accounts for 40% of revenue. The loss of this customer may harm our business."


class Model:
    def embed(self, texts):
        return [[0.1] for _ in texts]


def action(tool, **fields):
    return {"tool": tool, "company": "", "companies": [], "measure": "", "basis": "value", "period": "years", "query": "",
            "topic": "", "sector": "", "order": "highest", "limit": 0} | fields


def said(text, *evidence):
    return {"text": text, "evidence": list(evidence), "kind": "fact"}


PLAN = {"thinking": "I look at size and customers.", "enough": False, "actions": [
    action("figures", company="Alpha", measure="revenue"), action("read_report", company="Alpha", query="largest customer"),
    action("changes", company="Alpha"), action("figures", company="Gamma", measure="revenue"),
    action("ranking", measure="revenue", sector="Energy"), action("changes_everywhere", topic="Lawsuits and investigations"),
]}
ENOUGH = {"thinking": "", "enough": True, "actions": []}
BRIEF = {
    "title": "Alpha depends on one customer.", "answer": [said("Revenue was $155.24 billion.", "E1"), said("One customer brings 40% of revenue [E2].", "E2")],
    "sections": [{"heading": "Risks", "sentences": [said("The customer has left.", "E2"), said("Revenue was $170 billion.", "E1"), said("It is a great company.")], "show": ["E1", "E99"]}],
    "missing": [], "next_questions": ["Who are the rivals of Alpha?"],
}
CORRECTION = {"sentences": [{"id": "S3", "text": "The loss of this customer may harm Alpha [E2].", "evidence": ["E2"]}]}
CHECKED = {"results": [{"id": "S3", "follows": True, "reason": ""}]}
AUDIT = {"results": [{"id": "T", "follows": True, "reason": ""}, {"id": "S1", "follows": True, "reason": ""}, {"id": "S2", "follows": True, "reason": ""}, {"id": "S3", "follows": False, "reason": "The loss is only possible."}]}


@pytest.fixture
def app(tmp_path, monkeypatch):
    for name in ("READY", "FINDINGS", "RUNS"):
        monkeypatch.setattr(settings, name, tmp_path / name)
    (tmp_path / "READY").mkdir()
    (tmp_path / "FINDINGS").mkdir()
    base = {"sector": "Energy", "period_end": "2025-12-31", "filed": "2026-03-01", "url": "https://www.sec.gov/test"}
    rows = {
        "companies": [base | {"ticker": "A", "name": "Alpha"}, base | {"ticker": "B", "name": "Beta"}],
        "figures": [{"ticker": ticker, "measure": "revenue", "label": "revenue", "unit": "USD", "is_latest": True, "period_end": "2025-12-31", "value": value} for ticker, value in (("A", 155.237e9), ("B", 200e9))],
        "passages": [{"chunk_id": "A-1", "ticker": "A", "section": "1A", "section_title": "Item 1A. Risk Factors", "text": RISK}],
        "evidence": [{"ticker": "A", "measure": "revenue", "period_end": "2025-12-31", "passages": ["A-1"]}],
    }
    for name, content in rows.items():
        pq.write_table(pa.Table.from_pylist(content), tmp_path / "READY" / f"{name}.parquet")
    finding = {"line": 1, "section": "Item 1A. Risk Factors", "old": "We may face claims.", "new": "We have faced claims.", "importance": 4,
               "meaning": "happened", "topic": "Lawsuits and investigations", "headline": "Claims are now a fact", "why": "The wording has changed."}
    report = {"period_end": "2025-12-31", "url": "https://www.sec.gov/test"}
    company = {"ticker": "A", "name": "Alpha", "sector": "Energy", "now": report, "before": report | {"period_end": "2024-12-31"}, "findings": [finding]}
    (tmp_path / "FINDINGS" / "changes.json").write_text(json.dumps({"companies": [company]}))

    def start(replies, in_index=True):
        sent = []

        def respond(request):
            body = json.loads(request.content)
            if request.url.path.endswith("/query"):
                return httpx.Response(200, json={"result": {"data_array": [["A-1", "1A", RISK, 1.0]] if in_index else []}})
            sent.append(body)
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(replies.pop(0))}}]})

        client = TestClient(create_app(lambda: (Library(), Warehouse("example.com", "token", httpx.MockTransport(respond)), Model())))
        client.sent = sent
        return client

    return start


def ask(client, question="How dependent is Alpha on its customers?", follows=None):
    answer = client.post("/api/investigations", json={"question": question, "follows": follows})
    return [json.loads(line) for line in answer.text.splitlines()]


def test_the_analyst_researches_writes_and_is_audited(app):
    with app([PLAN, ENOUGH, BRIEF, AUDIT, CORRECTION, CHECKED]) as client:
        found = ask(client)
        evidence = [one for event in found if event["type"] == "result" for one in event["evidence"]]
        assert [one["kind"] for one in evidence] == ["series", "passage", "change", "table", "list"]
        assert [one["id"] for one in evidence] == ["E1", "E2", "E3", "E4", "E5"]
        assert next(event["text"] for event in found if event["type"] == "result" and event["id"] == "1.4") == "Gamma is not in the collection."
        brief = next(event["brief"] for event in found if event["type"] == "brief")
        assert brief["sentences"][1]["text"] == "One customer brings 40% of revenue." and brief["sections"][0]["show"] == ["E1"]
        audit = next(event["results"] for event in found if event["type"] == "audit")
        assert [(one["follows"], one["by"]) for one in audit] == [(True, "auditor")] * 4 + [(False, "code")] * 2
        assert audit[3]["corrected"] == {"text": "The loss of this customer may harm Alpha.", "evidence": ["E2"]}
        assert found[-1]["type"] == "saved"
        assert client.get("/api/investigations").json()[0]["title"] == "Alpha depends on one customer"
        saved = client.get(f"/api/investigations/{found[-1]['id']}").json()
        assert [event["type"] for event in saved["events"]] == [event["type"] for event in found[:-1]]
        assert client.get("/api/investigations/..%2Fsecret").status_code == 404


def test_the_next_question_keeps_the_evidence(app):
    with app([PLAN, ENOUGH, BRIEF, AUDIT, CORRECTION, CHECKED, ENOUGH, BRIEF, AUDIT, CORRECTION, CHECKED]) as client:
        first = ask(client)[-1]["id"]
        second = ask(client, "And who are the rivals of Alpha?", first)
        assert len(second[0]["evidence"]) == 5
        assert "Earlier question: How dependent is Alpha" in client.sent[6]["messages"][1]["content"]


def test_nothing_is_written_without_evidence(app):
    with app([ENOUGH]) as client:
        assert ask(client, "What is the weather in Dhaka today?")[-1]["type"] == "problem"
        assert len(client.sent) == 1


def test_reports_outside_the_index_are_searched_here(app):
    plan = PLAN | {"actions": [action("read_report", company="Alpha", query="largest customer")]}
    with app([plan, ENOUGH, BRIEF, AUDIT, CORRECTION, CHECKED], in_index=False) as client:
        assert ask(client)[4]["evidence"][0]["passage"] == RISK


def test_brief_uses_plain_hyphens_and_spaces(app):
    brief = BRIEF | {"title": "Export\u2011control risk", "answer": [said("Revenue was $155.24\u202fbillion.", "E1")]}
    with app([PLAN, ENOUGH, brief, AUDIT, CORRECTION, CHECKED]) as client:
        rows = [json.loads(line) for line in client.post("/api/investigations", json={"question": "How strong is Alpha?"}).text.splitlines()]
    found = next(row["brief"] for row in rows if row["type"] == "brief")
    assert found["title"] == "Export-control risk"
    assert found["sentences"][0]["text"] == "Revenue was $155.24 billion."


def test_a_title_that_fails_twice_is_replaced_by_the_question(app):
    audit = {"results": [row | {"follows": row["id"] != "T"} for row in AUDIT["results"]]}
    with app([PLAN, ENOUGH, BRIEF, audit, {"sentences": []}]) as client:
        ask(client)
        assert client.get("/api/investigations").json()[0]["title"] == "How dependent is Alpha on its customers?"


@pytest.mark.parametrize(("period", "quarters"), [("Q3 2025", True), ("latest quarter", True), ("2021-2023", False), ("", False)])
def test_quarters_are_understood_in_any_form(app, period, quarters):
    plan = PLAN | {"actions": [action("figures", company="Alpha", measure="revenue", period=period)]}
    with app([plan, ENOUGH, BRIEF, AUDIT, CORRECTION, CHECKED]) as client:
        step = next(event for event in ask(client) if event["type"] == "action")
        assert step["text"].endswith("quarters" if quarters else "years")


def test_the_planner_is_told_which_companies_the_question_names(app):
    with app([PLAN, ENOUGH, BRIEF, AUDIT, CORRECTION, CHECKED]) as client:
        ask(client)
        assert "names: Alpha." in client.sent[0]["messages"][-1]["content"]


def test_research_can_be_recorded_for_the_public_page(app, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RECORDED", tmp_path / "recorded")
    with app([PLAN, ENOUGH, BRIEF, AUDIT, CORRECTION, CHECKED]) as client:
        name = next(event["id"] for event in ask(client) if event["type"] == "saved")
        record([name], Library().overview())
    assert json.loads((tmp_path / "recorded" / "research.json").read_text())[0]["id"] == name
    assert json.loads((tmp_path / "recorded" / f"{name}.json").read_text())["events"][0]["type"] == "start"
