import json
import random

import httpx
import pytest

from disclosure import settings
from disclosure.changes import compare_reports
from disclosure.explain import accept, explain_company
from disclosure.measure import look_up, plant
from disclosure.previous import year_before
from disclosure.publish import publish
from disclosure.sentences import mark_risks, split_sentences
from disclosure.warehouse import Warehouse


def rows(*texts):
    return [{"section": "1A", "paragraph": place, "text": text} for place, text in enumerate(texts)]


SAME = [
    "We sell our products through distributors in many regions of the world.",
    "Our employees work in offices, laboratories and factories.",
    "Competition in our markets is intense and new rivals appear regularly.",
]
OLD = rows(
    SAME[0], "We may face shortages of key components from our suppliers.", SAME[1],
    "We plan to expand our joint venture for battery cells in Hungary with our longstanding partner.", SAME[2],
    "As of March 1, 2025, we had 1,000 stores.",
)
NEW = rows(
    SAME[2], SAME[0], "We have experienced shortages of key components from our suppliers.", SAME[1],
    "Newly announced tariffs on imported goods significantly increase the cost of our products.",
    "As of March 2, 2026, we had 1,050 stores.",
)


def test_only_real_changes_are_found():
    found = compare_reports(OLD, NEW)
    kinds = {row["kind"]: row for row in found["candidates"]}
    assert set(kinds) == {"edited", "new", "removed"} and len(found["candidates"]) == 3
    assert "may face" in kinds["edited"]["old"] and "have experienced" in kinds["edited"]["new"]
    assert "tariffs" in kinds["new"]["new"] and "Hungary" in kinds["removed"]["old"]
    assert sorted(found["lines"]) == sorted("ssssenr")
    assert {found["lines"][row["line"]] for row in found["candidates"]} == {"e", "n", "r"}


def test_sentences_with_the_same_meaning_are_paired():
    class Model:
        def embed(self, texts):
            return [[1.0, 0.0] if "battery" in text or "accumulator" in text else [0.0, 1.0] for text in texts]

    old, new = rows("The battery supply agreement ended last spring for us."), rows("Our accumulator contract finished some months ago already.")
    assert {row["kind"] for row in compare_reports(old, new)["candidates"]} == {"new", "removed"}
    assert [row["kind"] for row in compare_reports(old, new, Model())["candidates"]] == ["edited"]


def test_short_forms_do_not_end_a_sentence():
    text = "The U.S. Department of Commerce acted. Example Inc. Holdings replied; It was brief. The case closed."
    assert split_sentences(text) == [
        "The U.S. Department of Commerce acted.", "Example Inc. Holdings replied; It was brief.", "The case closed.",
    ]


def test_the_report_of_the_year_before_is_chosen():
    reports = [{"reportDate": end, "filingDate": end} for end in ("2026-01-31", "2025-02-01", "2024-02-03")]
    assert year_before(reports, "2026-01-31")["reportDate"] == "2025-02-01"
    assert year_before(reports[:1], "2026-01-31") is None


CHANGE = {"id": 1, "kind": "edited", "line": 2, "section": "1A", "score": 5, "old": "We may face 3 claims.", "new": "We have faced 3 claims."}
ANSWER = {"id": 1, "importance": 4, "meaning": "happened", "topic": "Lawsuits and investigations", "headline": "Claims are now a fact.", "why": "The report now says that 3 claims were faced."}


def test_an_explanation_with_an_invented_number_is_not_shown():
    assert accept(CHANGE, ANSWER)["importance"] == 4
    assert accept(CHANGE, ANSWER | {"why": "There were 7 claims."})["importance"] == 0
    assert accept(CHANGE, ANSWER | {"importance": 9}) is None
    assert accept(CHANGE | {"kind": "new"}, ANSWER | {"meaning": "softer"})["meaning"] == "appeared"


def test_explained_changes_are_published(tmp_path, monkeypatch):
    for name in ("CHANGES", "PREVIOUS", "FINDINGS"):
        monkeypatch.setattr(settings, name, tmp_path / name)
    (tmp_path / "CHANGES").mkdir()
    (tmp_path / "PREVIOUS" / "A").mkdir(parents=True)
    (tmp_path / "PREVIOUS" / "A" / "about.json").write_text(json.dumps({"period_end": "2024-12-31", "url": "https://www.sec.gov/old"}))
    company = {"ticker": "A", "name": "Alpha", "sector": "Energy", "period_end": "2025-12-31", "url": "https://www.sec.gov/new"}
    replies = [{"changes": []}, {"changes": [ANSWER]}]

    def respond(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(replies.pop(0))}}]})

    warehouse = Warehouse("example.com", "token", httpx.MockTransport(respond))
    explained = explain_company(warehouse, company, "2024-12-31", [CHANGE])
    found = {"ticker": "A", "lines": "sse", "candidates": [CHANGE], "explained": {str(key): value for key, value in explained.items()}}
    (tmp_path / "CHANGES" / "A.json").write_text(json.dumps(found))
    publish({"A": company})
    result = json.loads((tmp_path / "FINDINGS" / "changes.json").read_text())["companies"][0]
    assert result["findings"][0]["headline"] == "Claims are now a fact" and result["before"]["period_end"] == "2024-12-31"
    assert result["findings"][0]["section"] == "Item 1A. Risk Factors"


def test_nothing_is_published_without_explanations(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CHANGES", tmp_path)
    monkeypatch.setattr(settings, "FINDINGS", tmp_path / "web")
    with pytest.raises(SystemExit):
        publish({})


def test_risks_are_found_without_item_numbers():
    risk = [{"kind": "text", "text": f"Risk number {place} may harm our business in many countries. " * 20} for place in range(20)]
    blocks = [{"kind": "text", "text": text} for text in ("OVERVIEW", "RISK FACTORS")] + risk + [{"kind": "text", "text": "PROPERTIES"}]
    marked = mark_risks([block | {"section": "Front"} for block in blocks])
    assert [block["section"] for block in marked] == ["Front"] + ["1A"] * 21 + ["Front"]


def test_planted_changes_can_be_measured():
    risks = [
        "We may face shortages of silicon wafers that delay deliveries to our largest automotive customers.",
        "Our banks could become unwilling to renew the credit lines that finance new office buildings.",
        "Several hospitals might suffer long outages of our software during national health emergencies.",
        "The pension fund may incur heavy losses when interest rates change faster than planned.",
    ]
    routine = [f"For example, our {word} products approximately doubled their share in several regions during 2025." for word in ("small", "large", "green", "white", "heavy", "light", "early", "later")]
    foreign = [f"Foreign text {word} describes dairy farms, vineyards, orchards, tractors, harvests, irrigation, soil and livestock {word}." for word in ("one", "two", "three", "four", "five", "six")]
    base = rows(*risks, *routine)
    old, new, planted = plant(base, base, rows(*foreign), random.Random(1))
    names = {change["name"] for change in planted}
    assert names == {"happened", "reworded", "new date", "added", "dropped"}
    candidates = compare_reports(old, new)["candidates"]
    happened = [change for change in planted if change["name"] == "happened"]
    assert len(happened) == 4 and all("have " in change["new"] for change in happened)
    assert all(look_up(change, candidates) for change in happened)
    assert not any(look_up(change, candidates) for change in planted if change["name"] in ("reworded", "new date"))
