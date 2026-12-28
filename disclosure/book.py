import re
from datetime import date

from disclosure.claims import MEASURES
from disclosure.verify import agrees, money, percent

BEFORE = re.compile(
    r"\b(sequential(ly)?|quarter[- ]over[- ]quarter|(previous|prior|preceding) quarter)\b", re.IGNORECASE
)
STOCKS = {"total_assets", "total_equity", "cash", "goodwill", "inventory"}
FILING = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{accession}-index.htm"


def long_date(text):
    day = date.fromisoformat(str(text))
    return f"{day.day} {day:%B %Y}"


class Book:
    def __init__(self, library):
        self.library, self.rows = library, {}
        for row in library.history:
            self.rows.setdefault((row["ticker"], row["measure"]), {})[row["fiscal_year"], row["quarter"]] = row
        known = {ticker for ticker, _ in self.rows}
        for row in library.figures:
            if row["ticker"] in known:
                continue
            end, company = str(row["period_end"]), library.companies[row["ticker"]]
            self.rows.setdefault((row["ticker"], row["measure"]), {})[int(end[:4]), 0] = {
                "period_end": end, "value": row["value"], "others": [], "derived": False, "form": "10-K",
                "filed": str(company["filed"]), "accession": row.get("accession", ""), "cik": company.get("cik", 0),
            }
        for ticker in {ticker for ticker, _ in self.rows}:
            self.add_free_cash_flow(ticker)

    def add_free_cash_flow(self, ticker):
        earned, spent = (self.rows.get((ticker, name), {}) for name in ("operating_cash_flow", "capital_expenditure"))
        self.rows[ticker, "free_cash_flow"] = {
            period: earned[period] | {"value": earned[period]["value"] - spent[period]["value"], "others": [], "derived": True}
            for period in earned if period in spent
        }

    def currency(self, ticker):
        return self.library.currency(ticker)

    def latest(self, ticker):
        return int(str(self.library.companies[ticker]["period_end"])[:4]), 0

    def value(self, ticker, measure, period):
        row = self.rows.get((ticker, measure), {}).get(period)
        return row["value"] if row else None

    def periods(self, ticker, measure):
        rows = self.rows.get((ticker, measure), {})
        return sorted(rows, key=lambda period: (rows[period]["period_end"], period[1] == 0), reverse=True)

    def fits(self, amount, ticker, measure, period):
        row = self.rows.get((ticker, measure), {}).get(period)
        values = [row["value"], *row["others"]] if row else []
        return next((value for value in values if agrees(amount, value)), None)

    def wanted(self, ticker, claim):
        rows, year, quarter = self.rows.get((ticker, claim["measure"]), {}), claim["year"], claim["quarter"]
        if not quarter:
            if not year:
                return [self.latest(ticker)] if self.latest(ticker) in rows else []
            found = [period for period in rows if not period[1] and self.is_year(rows[period], year)]
            return sorted(found, reverse=True)
        fiscal = [period for period in rows if period[1] == quarter and (not year or self.is_year_of(ticker, period, year))]
        if not year:
            return sorted(fiscal, reverse=True)[:1]
        calendar = [period for period in rows if period[1] and self.calendar_quarter(rows[period]) == (year, quarter)]
        return list(dict.fromkeys(sorted(fiscal, reverse=True) + calendar))

    def is_year(self, row, year):
        end = date.fromisoformat(row["period_end"])
        return year == end.year or (end.month <= 5 and year == end.year - 1)

    def is_year_of(self, ticker, period, year):
        month = date.fromisoformat(str(self.library.companies[ticker]["period_end"])).month
        return year == period[0] or (month <= 5 and year == period[0] - 1)

    def calendar_quarter(self, row):
        end = date.fromisoformat(row["period_end"])
        months = end.year * 12 + end.month - 1 - (end.day < 15)
        return months // 12, months % 12 // 3 + 1

    def earlier(self, period, claim):
        year, quarter = period
        if quarter and BEFORE.search(f"{claim['quote']} {claim['claim']}"):
            return (year, quarter - 1) if quarter > 1 else (year - 1, 4)
        return year - 1, quarter

    def when(self, ticker, measure, period):
        end = long_date(self.rows[ticker, measure][period]["period_end"])
        if measure in STOCKS:
            return f"on {end}"
        return f"in the {'quarter' if period[1] else 'year'} ended {end}"

    def fact(self, ticker, measure, period, value=None):
        row = self.rows[ticker, measure][period]
        value = row["value"] if value is None else value
        proof = [] if period[1] else self.library.evidence.get((ticker, measure, row["period_end"])) or []
        accession = row["accession"]
        return {
            "company": self.library.companies[ticker]["name"], "label": MEASURES[measure], "value": value,
            "period_end": row["period_end"], "when": self.when(ticker, measure, period),
            "shown": money(value, self.currency(ticker)), "passage": proof[0] if proof else None, "derived": row["derived"],
            "form": row["form"], "filed": long_date(row["filed"]) if row["filed"] else "",
            "url": FILING.format(cik=row["cik"], folder=accession.replace("-", ""), accession=accession) if accession else "",
        }

    def parts(self, ticker, measure, period):
        if measure != "free_cash_flow":
            return []
        return [self.fact(ticker, name, period) for name in ("operating_cash_flow", "capital_expenditure")]

    def share(self, ticker, measure, period):
        value, revenue = self.value(ticker, measure, period), self.value(ticker, "revenue", period)
        return value / revenue * 100 if value is not None and revenue and revenue > 0 and measure not in STOCKS | {"diluted_eps"} else None

    def change(self, ticker, measure, period, earlier):
        now, before = self.value(ticker, measure, period), self.value(ticker, measure, earlier)
        return (now / before - 1) * 100 if now is not None and before and before > 0 else None

    def amount(self, ticker, measure, basis, period):
        if basis == "share":
            return self.share(ticker, measure, period)
        if basis == "change":
            return self.change(ticker, measure, period, (period[0] - 1, period[1]))
        return self.value(ticker, measure, period)

    def show(self, ticker, amount, basis):
        return money(amount, self.currency(ticker)) if basis == "value" else percent(amount)

    def facts(self, ticker, measure, basis, period):
        found = [self.fact(ticker, measure, period)]
        if basis == "change":
            found.append(self.fact(ticker, measure, (period[0] - 1, period[1])))
        if basis == "share":
            found.append(self.fact(ticker, "revenue", period))
        return found
