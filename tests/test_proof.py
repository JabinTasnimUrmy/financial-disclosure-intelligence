import json

import pytest

from disclosure import settings
from disclosure.exam import Exam, grade
from disclosure.proof import problem

POINTS = [
    {"end": "2024-12-31", "value": 2.35e12, "change": None}, {"end": "2025-12-31", "value": 2.66e12, "change": 13.2},
]
SERIES = {
    "kind": "series", "title": "Alpha: total assets", "basis": "value", "points": POINTS,
    "text": "Alpha: total assets\non 31 December 2024: $2.35 trillion\non 31 December 2025: $2.66 trillion (+13.2% against a year before)",
}


@pytest.mark.parametrize(("text", "reason"), [
    ("Alpha had total assets of $2.66 trillion on 31 December 2025.", ""),
    ("Total assets rose 13.2% to $2.66 trillion in 2025.", ""),
    ("In 2025 total assets reached $2.66 trillion, up from $2.35 trillion a year before.", ""),
    ("Alpha had total assets of $2.35 trillion on 31 December 2025.", "another period"),
    ("Alpha sells the H20 chip and had COVID-19 income in 2025.", ""),
    ("Total assets fell 13.2% in 2025.", "opposite direction"),
    ("Beta had total assets of $2.66 trillion on 31 December 2025.", "not about Beta"),
    ("Alpha had total assets of $2.71 trillion on 31 December 2025.", "not in its evidence"),
])
def test_code_finds_wrong_figures(text, reason):
    found = problem(text, [SERIES], ["Alpha", "Beta"])
    assert reason in found if reason else found == ""


PASSAGE = {
    "kind": "passage", "title": "Alpha, Item 8. Financial Statements",
    "text": "We had contract liabilities of $171.8 million and $206.8 million as of December 31, 2025 and 2024, respectively, for services.\n"
            "(in millions) | 2025 | 2024 | Change\nInterest expense | $1,024 | $977 | 5%",
}


@pytest.mark.parametrize(("text", "right"), [
    ("Contract liabilities were $171.8 million in 2025.", True), ("Contract liabilities were $206.8 million in 2025.", False),
    ("Contract liabilities fell to $171.8 million in 2025 from $206.8 million.", True),
    ("Interest expense was $977 million in 2024.", True), ("Interest expense was $977 million in 2025.", False),
    ("Interest expense was $1.0 billion in 2025.", True),
])
def test_numbers_in_texts_belong_to_their_year(text, right):
    assert (problem(text, [PASSAGE]) == "") == right


def test_a_negative_change_is_not_a_wrong_direction():
    falling = SERIES | {"points": [POINTS[0], POINTS[1] | {"change": -4.0}], "text": SERIES["text"].replace("+13.2%", "-4.0%")}
    assert problem("The change turned negative with -4.0% in 2025 after earlier growth.", [falling]) == ""
    assert problem("Total assets grew by 4.0% in 2025.", [falling])


def events(text, follows=True):
    return [{"type": "brief", "brief": {"title": "Alpha", "answer": ["S1"], "sentences": [{"id": "S1", "text": text}]}},
            {"type": "audit", "results": [{"id": "S1", "follows": follows}]}]


@pytest.mark.parametrize(("row", "found", "result"), [
    ({"right": 2.66e12, "percent": False}, events("Total assets were $2.66 trillion."), "right"),
    ({"right": 2.66e12, "percent": False}, events("Total assets were $2.35 trillion."), "wrong"),
    ({"right": 2.66e12, "percent": False}, events("Total assets were $2.66 trillion.", False), "no answer"),
    ({"right": -5.1, "percent": True}, events("Revenue fell 5.1%."), "right"),
    ({"right": -5.1, "percent": True}, events("Revenue grew 5.1%."), "wrong"),
    ({"winner": "Alpha", "loser": "Beta"}, events("Alpha is ahead of Beta."), "right"),
    ({"winner": "Alpha", "loser": "Beta"}, events("Beta is ahead."), "wrong"),
    ({"absent": True}, [{"type": "problem", "detail": "No evidence."}], "right"),
])
def test_answers_are_graded(row, found, result):
    assert grade(row, found) == result


def test_a_stopped_exam_continues(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "EXAMS", tmp_path)
    Exam(None, "practice").keep("audit: 0", {"results": []})
    assert json.loads((tmp_path / "practice.jsonl").read_text())["key"] == "audit: 0"
    assert "audit: 0" in Exam(None, "practice").done
