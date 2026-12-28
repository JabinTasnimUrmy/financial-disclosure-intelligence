import re
import unicodedata

import pyarrow.parquet as pq

from disclosure import settings

COLLECTIONS = ("", "added_")


def read(name, columns=None):
    rows = []
    for file_prefix in COLLECTIONS:
        path = settings.READY / f"{file_prefix}{name}.parquet"
        if path.exists():
            rows += pq.read_table(path, columns=columns).to_pylist()
    return rows


def without_accents(text):
    return "".join(letter for letter in unicodedata.normalize("NFD", text) if not unicodedata.combining(letter))


class Library:
    def __init__(self):
        self.companies = {row["ticker"]: row for row in read("companies")}
        self.figures = read("figures")
        self.history = read("history")
        self.passages = {row["chunk_id"]: row for row in read("passages")}
        self.evidence = {
            (row["ticker"], row["measure"], str(row["period_end"])): list(row["passages"] or [])
            for row in read("evidence")
        }
        self.patterns = [
            (re.compile(rf"(?<!\w){re.escape(without_accents(row['name']))}(?!\w)", re.IGNORECASE), row)
            for row in sorted(self.companies.values(), key=lambda row: -len(row["name"]))
        ]

    def overview(self):
        rows = [
            {"ticker": ticker, "name": row["name"], "sector": row["sector"], "period_end": str(row["period_end"])}
            for ticker, row in self.companies.items()
        ]
        return sorted(rows, key=lambda row: row["name"].lower())

    def find_companies(self, question):
        text, found = without_accents(question), []
        for pattern, company in self.patterns:
            match = pattern.search(text)
            if match:
                found.append((match.start(), company))
                text = pattern.sub(lambda hit: " " * len(hit.group()), text)
        return [company for _, company in sorted(found, key=lambda item: item[0])]

    def currency(self, ticker):
        return next(
            (row["unit"] for row in self.figures if row["ticker"] == ticker and row["measure"] == "total_assets"), "USD"
        )

    def owner(self, chunk_id):
        return self.passages.get(chunk_id, {}).get("ticker")

    def passage(self, chunk_id):
        row = self.passages.get(chunk_id)
        if row is None:
            return None
        company = self.companies[row["ticker"]]
        return {
            "id": chunk_id, "ticker": row["ticker"], "company": company["name"], "section": row["section_title"],
            "text": row["text"], "period_end": str(company["period_end"]), "url": company["url"],
        }
