import json
from collections import Counter

import pyarrow as pa
import pyarrow.parquet as pq

from disclosure import settings
from disclosure.chunks import make_chunks
from disclosure.figures import MEASURES, find_evidence, read_figures
from disclosure.questions import make_questions
from disclosure.report import ReportReader, facts_of_report, mark_sections
from disclosure.sec import read_companies


def write(name, rows):
    settings.READY.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), settings.READY / f"{name}.parquet")


def read_company(folder):
    about = json.loads((folder / "about.json").read_text())
    reader = ReportReader((folder / "report.htm").read_bytes())
    blocks = mark_sections(reader.read(), about.get("form", "10-K"))
    chunks = make_chunks(blocks, about)
    figures, unclear = read_figures(json.loads((folder / "facts.json").read_text()), about)
    if not figures:
        figures, unclear = read_figures(facts_of_report(reader, about), about)
    evidence = {
        (figure["ticker"], figure["measure"], figure["period_end"]): find_evidence(figure, chunks) for figure in figures
    }
    return about, chunks, figures, evidence, unclear


def prepare():
    names = {company["ticker"].split("/")[0]: company for company in read_companies()}
    return prepare_reports(existing(settings.RAW / ticker for ticker in sorted(names)), names)


def prepare_added():
    names = {company["ticker"]: company for company in read_companies(settings.ADDED_COMPANIES)}
    return prepare_reports(
        existing(settings.RAW / ticker for ticker in sorted(names)), names, "added_",
        target={"value": 24, "change": 12, "no_answer": 4}, prefix="A", split="added",
    )


def existing(folders):
    return [folder for folder in folders if (folder / "about.json").exists()]


def evidence_rows(evidence):
    return [
        {"ticker": ticker, "measure": measure, "period_end": end, "passages": passages}
        for (ticker, measure, end), passages in evidence.items()
    ]


def link_evidence():
    found = {}
    names = {company["ticker"].split("/")[0] for company in read_companies()}
    for folder in existing(settings.RAW / ticker for ticker in sorted(names)):
        found |= read_company(folder)[3]
    write("evidence", evidence_rows(found))
    print(f"{sum(bool(passages) for passages in found.values()):,} of {len(found):,} figures are linked to a passage.")


def prepare_reports(folders, names, file_prefix="", **options):
    companies, all_chunks, all_figures, all_evidence = [], [], [], {}
    unclear_count, problems = Counter(), []
    for folder in folders:
        try:
            about, chunks, figures, evidence, unclear = read_company(folder)
        except Exception as error:
            problems.append(f"{folder.name}: {type(error).__name__} {error}")
            print(f"{folder.name:6} PROBLEM: {type(error).__name__} {error}", flush=True)
            continue
        sections = {chunk["section"] for chunk in chunks}
        with_proof = sum(bool(proof) for proof in evidence.values())
        known = names.get(folder.name, about)
        about |= {"name": known["name"], "sector": known.get("sector", about.get("sector"))}
        about |= {"chunks": len(chunks), "figures": len(figures), "figures_with_proof": with_proof}
        companies.append(about)
        all_chunks += chunks
        all_figures += figures
        all_evidence |= evidence
        unclear_count.update(unclear)
        expected = ("20-F 3", "20-F 4", "20-F 5") if about.get("form") == "20-F" else ("1", "1A", "7")
        missing = [section for section in expected if section not in sections and "Report" not in sections]
        if not sections & {"8", "FS"}:
            missing.append("financial statements")
        note = f"  missing sections: {', '.join(missing)}" if missing else ""
        print(f"{folder.name:6} {len(chunks):5} passages  {with_proof:3} of {len(figures):3} figures found{note}", flush=True)
    if not companies:
        raise SystemExit("No reports found. Run the download first.")
    questions = make_questions(companies, all_figures, all_evidence, **options)
    write(f"{file_prefix}companies", companies)
    write(f"{file_prefix}passages", [{key: chunk[key] for key in chunk if key != "facts"} for chunk in all_chunks])
    write(f"{file_prefix}figures", all_figures)
    write(f"{file_prefix}questions", questions)
    write(f"{file_prefix}evidence", evidence_rows(all_evidence))
    proof = sum(bool(found) for found in all_evidence.values())
    summary = {
        "companies": len(companies),
        "passages": len(all_chunks),
        "figures": len(all_figures),
        "figures_found_in_the_text": proof,
        "unclear_figures_left_out": dict(unclear_count),
        "questions": len(questions),
        "questions_by_type": dict(Counter(question["type"] for question in questions)),
        "questions_by_split": dict(Counter(question["split"] for question in questions)),
        "measures": len(MEASURES),
        "problems": problems,
    }
    (settings.READY / f"{file_prefix}summary.json").write_text(json.dumps(summary, indent=2))
    print("\n" + json.dumps(summary, indent=2))
    return summary
