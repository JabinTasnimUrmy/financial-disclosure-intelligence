import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from disclosure import settings
from disclosure.embed import embed, normalise


@pytest.fixture
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "READY", tmp_path / "ready")
    monkeypatch.setattr(settings, "VECTORS", tmp_path / "vectors")
    monkeypatch.setattr(settings, "TEXTS_PER_SAVE", 8)
    settings.READY.mkdir()
    write("companies", [{"ticker": "TEST", "name": "Test Company", "period_end": "2025-12-31"}])
    write("questions", [{"question_id": f"q{number}", "question": f"Question {number}?"} for number in range(3)])
    write_passages([f"Passage {number}{'.' * number}" for number in range(30)])


def write(name, rows):
    pq.write_table(pa.Table.from_pylist(rows), settings.READY / f"{name}.parquet")


def write_passages(texts):
    write("passages", [
        {"chunk_id": f"p{number}", "ticker": "TEST", "section_title": "Business", "text": text}
        for number, text in enumerate(texts)
    ])


class Model:
    def __init__(self, stop_at=None):
        self.sent = []
        self.stop_at = stop_at

    def embed(self, texts):
        if len(self.sent) == self.stop_at:
            raise KeyboardInterrupt
        self.sent.append(texts)
        return [[3.0 * len(text), 4.0 * len(text), float(len(text) % 7)] for text in texts]


def expected(text):
    vector = np.array([3.0 * len(text), 4.0 * len(text), float(len(text) % 7)])
    return pytest.approx(vector / np.linalg.norm(vector), abs=1e-6)


def vectors(name):
    return {row["id"]: row["vector"] for row in pq.read_table(settings.READY / f"{name}_vectors.parquet").to_pylist()}


def test_every_text_receives_its_own_vector(folders):
    model = Model()
    embed(model)
    context = "search_document: Test Company, annual report for the fiscal year ended December 31, 2025. Business\n"
    assert vectors("question")["q2"] == expected("search_query: Question 2?")
    found = vectors("passage")
    assert len(found) == 30
    for number in range(30):
        assert found[f"p{number}"] == expected(f"{context}Passage {number}{'.' * number}")


def test_work_continues_after_a_stop(folders):
    with pytest.raises(KeyboardInterrupt):
        embed(Model(stop_at=3))
    model = Model()
    embed(model)
    assert sum(map(len, model.sent)) == 30 - 16
    assert len(vectors("passage")) == 30
    model = Model()
    embed(model)
    assert model.sent == []


def test_only_changed_passages_are_done_again(folders):
    embed(Model())
    write_passages(["A different text"] + [f"Passage {number}{'.' * number}" for number in range(1, 30)])
    model = Model()
    embed(model)
    assert sum(map(len, model.sent)) == 1
    assert len(vectors("passage")) == 30


def test_an_empty_vector_is_refused():
    with pytest.raises(ValueError):
        normalise([0.0, 0.0])
