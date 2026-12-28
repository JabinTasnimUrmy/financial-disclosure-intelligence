from disclosure.chunks import MAX_LETTERS, make_chunks, split_text
from disclosure.figures import find_evidence, read_figures
from disclosure.report import ReportReader, mark_sections
from tests.sample import ABOUT, FACTS, REPORT


def chunks():
    return make_chunks(mark_sections(ReportReader(REPORT).read()), ABOUT)


def test_contents_table_is_not_taken_for_a_section():
    order = list(dict.fromkeys(chunk["section"] for chunk in chunks()))
    assert order == ["Front", "1", "1A", "8"]


def test_text_belongs_to_its_section():
    found = [chunk for chunk in chunks() if "Export rules" in chunk["text"]]
    assert [chunk["section_title"] for chunk in found] == ["Item 1A. Risk Factors"]


def test_table_rows_stay_readable_and_keep_their_caption():
    table = next(chunk for chunk in chunks() if "Net loss" in chunk["text"])
    assert "Revenue | $1,250 | $1,000" in table["text"]
    assert "Net loss | (40)" in table["text"]
    assert table["text"].startswith("Consolidated Statements of Income")


def test_hidden_header_is_left_out():
    assert not any("2025-01-01" in chunk["text"] for chunk in chunks())


def test_figures_come_only_from_the_right_report_and_full_years():
    figures, unclear = read_figures(FACTS, ABOUT)
    values = {(figure["measure"], figure["period_end"][:4]): figure["value"] for figure in figures}
    assert values["revenue", "2025"] == 1_250_000_000
    assert values["revenue", "2024"] == 1_000_000_000
    assert values["net_income", "2025"] == -40_000_000
    assert values["cash", "2025"] == 3_500_000_000
    assert unclear == []


def test_two_different_revenue_figures_are_left_out():
    other = {"units": {"USD": [{"val": 7, "start": "2025-01-01", "end": "2025-12-31", "accn": ABOUT["accession"]}]}}
    concepts = FACTS["facts"]["us-gaap"] | {"RevenueFromContractWithCustomerExcludingAssessedTax": other}
    figures, unclear = read_figures({"facts": {"us-gaap": concepts}}, ABOUT)
    assert unclear == ["revenue"]
    assert "revenue" not in {figure["measure"] for figure in figures}


def test_every_figure_is_found_in_the_right_passage():
    passages = chunks()
    texts = {chunk["chunk_id"]: chunk["text"] for chunk in passages}
    for figure in read_figures(FACTS, ABOUT)[0]:
        proof = find_evidence(figure, passages)
        assert proof, figure
        if figure["measure"] == "cash":
            assert "3.5 billion" in texts[proof[0]]


def test_long_text_is_cut_without_losing_words():
    text = "One sentence with seven words in it. " * 400
    parts = split_text(text)
    assert max(map(len, parts)) <= MAX_LETTERS
    assert " ".join(parts).split() == text.split()


def test_label_says_when_minority_owners_are_left_out():
    whole = {"units": {"USD": [{"val": -30_000_000, "start": "2025-01-01", "end": "2025-12-31",
                                "accn": ABOUT["accession"]}]}}
    figures, _ = read_figures({"facts": {"us-gaap": FACTS["facts"]["us-gaap"] | {"ProfitLoss": whole}}}, ABOUT)
    label = next(figure["label"] for figure in figures if figure["measure"] == "net_income")
    assert label == "net income attributable to the company's shareholders"


def test_statements_after_the_exhibit_list_get_their_own_section():
    fact = {"tag": "x", "start": None, "end": "2025-12-31", "value": 1.0}
    blocks = [
        {"kind": "text", "text": "Item 15. Exhibits", "facts": []},
        {"kind": "text", "text": "List of exhibits. " * 100, "facts": []},
        {"kind": "table", "rows": ["Assets | 1", "Cash | 2"], "text": "Assets | 1\nCash | 2", "facts": [fact] * 5},
        {"kind": "text", "text": "Note 1", "facts": []},
    ]
    assert [block["section"] for block in mark_sections(blocks)] == ["15", "15", "FS", "FS"]
