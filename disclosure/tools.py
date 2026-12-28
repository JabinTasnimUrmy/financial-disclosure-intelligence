import json
import math
import re

from disclosure import settings
from disclosure.answering import words
from disclosure.book import STOCKS, long_date
from disclosure.claims import MEASURES
from disclosure.library import without_accents
from disclosure.reading import choose_passages
from disclosure.verify import capital, percent

TOOLS = {
    "figures": "one measure of one company over time, with its growth and its share of revenue. Fill company, measure, period and basis",
    "compare": "one measure of several companies side by side. Fill companies, measure and basis",
    "ranking": "the companies with the highest or lowest measure. Fill measure, basis, order, sector (or empty) and limit",
    "read_report": "passages of the latest annual report of one company. Fill company and query",
    "read_all_reports": "passages about a topic in the annual reports of all companies. Fill query",
    "changes": "what one company says differently in its annual report than a year before. Fill company and topic (or empty)",
    "changes_everywhere": "which companies changed their text about a topic. Fill topic",
}
QUARTERLY = re.compile(r"quarter|\bq[1-4]\b", re.IGNORECASE)
BASES = {"value": "", "change": ", change in a year", "share": ", share of revenue"}
MOST_PASSAGES, LONGEST_PASSAGE = 4, 1500


class NothingFound(LookupError):
    pass


class Toolbox:
    def __init__(self, library, warehouse, model, book):
        self.library, self.warehouse, self.model, self.book = library, warehouse, model, book
        self.tickers = {without_accents(row["name"]).lower(): ticker for ticker, row in library.companies.items()}
        self.changed, self.loaded = {}, None

    def ticker(self, name):
        name = str(name or "").strip()
        known = self.tickers.get(without_accents(name).lower())
        if known or not name:
            return known
        if name.upper() in self.library.companies:
            return name.upper()
        found = self.library.find_companies(name)
        return found[0]["ticker"] if found else None

    def company(self, name):
        ticker = self.ticker(name)
        if ticker is None:
            raise NothingFound(f"{name or 'The company'} is not in the collection.")
        return self.library.companies[ticker]

    def measure(self, action):
        if action.get("measure") not in MEASURES:
            raise NothingFound("This figure is not available.")
        basis = action.get("basis") if action.get("basis") in BASES else "value"
        if basis == "share" and (action["measure"] in STOCKS or action["measure"] == "revenue"):
            basis = "value"
        return action["measure"], basis

    def describe(self, action):
        tool, company = action.get("tool"), action.get("company")
        name = MEASURES.get(action.get("measure"), "")
        return {
            "figures": f"{capital(name)} of {company}, {'quarters' if QUARTERLY.search(str(action.get('period'))) else 'years'}",
            "compare": f"{capital(name)} of {', '.join(map(str, action.get('companies') or []))}",
            "ranking": f"Ranking by {name}{', ' + action['sector'] if action.get('sector') else ''}",
            "read_report": f"{company}: {action.get('query')}", "read_all_reports": f"All reports: {action.get('query')}",
            "changes": f"New wording at {company}{': ' + action['topic'] if action.get('topic') else ''}",
            "changes_everywhere": f"New wording everywhere: {action.get('topic')}",
        }.get(tool, "Unknown step")

    def use(self, action):
        steps = {
            "figures": self.figures, "compare": self.compare, "ranking": self.ranking, "read_report": self.read_report,
            "read_all_reports": self.read_all_reports, "changes": self.changes, "changes_everywhere": self.changes_everywhere,
        }
        if action.get("tool") not in steps:
            raise NothingFound("This step does not exist.")
        return steps[action["tool"]](action)

    def figures(self, action):
        company, (measure, basis) = self.company(action.get("company")), self.measure(action)
        ticker, quarters = company["ticker"], bool(QUARTERLY.search(str(action.get("period"))))
        periods = [one for one in self.book.periods(ticker, measure) if bool(one[1]) == quarters]
        points = []
        for period in periods[: 8 if quarters else 6]:
            value = self.book.amount(ticker, measure, basis, period)
            if value is None:
                continue
            fact = self.book.fact(ticker, measure, period)
            points.append({
                "end": fact["period_end"], "when": fact["when"], "value": value, "shown": self.book.show(ticker, value, basis),
                "change": self.book.change(ticker, measure, period, (period[0] - 1, period[1])) if basis == "value" else None,
                "share": self.book.share(ticker, measure, period) if basis == "value" and measure != "revenue" else None,
                "url": fact["url"], "form": fact["form"], "derived": fact["derived"],
            })
        if not points:
            raise NothingFound(f"No clear {MEASURES[measure]} was found for {company['name']}.")
        points.reverse()
        title = f"{company['name']}: {MEASURES[measure]}{BASES[basis]}"
        lines = [
            f"{point['when']}: {point['shown']}{self.beside(point)}" for point in points
        ]
        series = {"kind": "series", "title": title, "points": points, "basis": basis, "quarters": quarters, "text": f"{title}\n" + "\n".join(lines)}
        return [series, *self.newer_quarters(action, points[-1]["end"])] if action.get("newest") and not quarters else [series]

    def newer_quarters(self, action, end):
        try:
            series = self.figures(action | {"period": "quarters", "newest": False})
        except NothingFound:
            return []
        return series if series[0]["points"][-1]["end"] > end else []

    def beside(self, point):
        parts = []
        if point["change"] is not None:
            parts.append(f"{'+' if point['change'] > 0 else ''}{point['change']:.1f}% against a year before")
        if point["share"] is not None:
            parts.append(f"{percent(point['share'])} of revenue")
        return f" ({', '.join(parts)})" if parts else ""

    def rows(self, tickers, measure, basis):
        found = []
        for ticker in tickers:
            value = self.book.amount(ticker, measure, basis, self.book.latest(ticker))
            if value is None or (basis == "value" and self.book.currency(ticker) != "USD"):
                continue
            fact = self.book.fact(ticker, measure, self.book.latest(ticker))
            found.append({
                "ticker": ticker, "name": self.library.companies[ticker]["name"], "value": value,
                "shown": self.book.show(ticker, value, basis), "when": fact["when"], "url": fact["url"],
            })
        return found

    def table(self, title, rows, left_out=()):
        lines = [f"{place}. {row['name']}: {row['shown']} ({row['when']})" for place, row in enumerate(rows, 1)]
        if left_out:
            lines.append(f"No clear figure: {', '.join(left_out)}")
        return [{"kind": "table", "title": title, "rows": rows, "text": f"{title}\n" + "\n".join(lines)}]

    def compare(self, action):
        measure, basis = self.measure(action)
        tickers = list(dict.fromkeys(filter(None, map(self.ticker, action.get("companies") or []))))[:10]
        rows = sorted(self.rows(tickers, measure, basis), key=lambda row: -row["value"])
        if not rows:
            raise NothingFound("None of these companies reports this figure clearly.")
        found = {row["ticker"] for row in rows}
        left_out = [self.library.companies[ticker]["name"] for ticker in tickers if ticker not in found]
        return self.table(f"{capital(MEASURES[measure])}{BASES[basis]}, latest year", rows, left_out)

    def ranking(self, action):
        measure, basis = self.measure(action)
        sector = str(action.get("sector") or "").lower()
        tickers = [ticker for ticker, row in self.library.companies.items() if not sector or row["sector"].lower() == sector]
        lowest = action.get("order") == "lowest"
        rows = sorted(self.rows(tickers, measure, basis), key=lambda row: row["value"], reverse=not lowest)
        if not rows:
            raise NothingFound("No company of this group reports this figure clearly.")
        limit = action.get("limit") if isinstance(action.get("limit"), int) else 8
        group = f" in the sector {action['sector']}" if sector else ""
        title = f"{'Lowest' if lowest else 'Highest'} {MEASURES[measure]}{BASES[basis]}{group}, {len(rows)} companies compared"
        return self.table(title, rows[: min(max(limit, 3), 12)])

    def passages(self, rows):
        found = []
        for row in rows:
            known = self.library.passage(row["chunk_id"])
            if known is None:
                continue
            text = known["text"] if len(known["text"]) <= LONGEST_PASSAGE else known["text"][:LONGEST_PASSAGE].rsplit(" ", 1)[0] + " …"
            title = f"{known['company']}, {known['section']}"
            found.append({
                "kind": "passage", "title": title, "passage": text, "url": known["url"], "ticker": known["ticker"], "period_end": known["period_end"],
                "text": f"{title}, annual report for the year ended {long_date(known['period_end'])}\n{text}",
            })
        return found

    def vector(self, query):
        return [float(number) for number in self.model.embed([settings.QUERY_PREFIX + query])[0]]

    def search_here(self, query, ticker):
        own = [row for row in self.library.passages.values() if row["ticker"] == ticker]
        texts = [set(words(row["text"])) for row in own]
        wanted = {word for word in words(query) if len(word) > 2}
        weight = {word: math.log(1 + len(own) / (1 + sum(word in text for text in texts))) for word in wanted}
        points = [sum(weight[word] for word in wanted & text) for text in texts]
        best = sorted(range(len(own)), key=lambda place: -points[place])[:MOST_PASSAGES]
        return [own[place] for place in best if points[place] > 0]

    def read_report(self, action):
        company, query = self.company(action.get("company")), str(action.get("query") or "").strip()
        if not query:
            raise NothingFound("The search has no words.")
        rows = choose_passages(self.warehouse.by_plain_words(query, company), self.warehouse.by_meaning(self.vector(query), company))
        found = self.passages(rows[:MOST_PASSAGES] or self.search_here(query, company["ticker"]))
        if not found:
            raise NothingFound(f"Nothing was found in the report of {company['name']}.")
        return found

    def read_all_reports(self, action):
        query = str(action.get("query") or "").strip()
        if not query:
            raise NothingFound("The search has no words.")
        seen, rows = set(), []
        for row in self.warehouse.by_meaning(self.vector(query), None):
            owner = self.library.owner(row["chunk_id"])
            if owner and owner not in seen:
                seen.add(owner)
                rows.append(row)
        found = self.passages(rows[:6])
        if not found:
            raise NothingFound("No passage was found.")
        return found

    def load_changes(self):
        path = settings.FINDINGS / "changes.json"
        if path.exists() and self.loaded != path.stat().st_mtime:
            self.loaded = path.stat().st_mtime
            self.changed = {row["ticker"]: row for row in json.loads(path.read_text())["companies"]}
        return self.changed

    def show_change(self, company, finding):
        title = f"{company['name']}: {finding['headline']}"
        text = f"{title}\nReport for {long_date(company['before']['period_end'])}: {finding['old'] or 'nothing similar'}\nReport for {long_date(company['now']['period_end'])}: {finding['new'] or 'nothing similar any more'}"
        return {
            "kind": "change", "title": title, "old": finding["old"], "new": finding["new"], "why": finding["why"],
            "before": company["before"], "now": company["now"], "section": finding["section"], "url": company["now"]["url"], "text": text,
        }

    def changes(self, action):
        company = self.company(action.get("company"))
        row = self.load_changes().get(company["ticker"])
        if not row or row.get("waiting"):
            raise NothingFound(f"The two annual reports of {company['name']} are not compared yet.")
        if not row["findings"]:
            raise NothingFound(f"No important change of wording was found at {company['name']}.")
        topic = str(action.get("topic") or "").lower()
        chosen = [one for one in row["findings"] if topic and topic in f"{one['topic']} {one['headline']} {one['why']}".lower()]
        kept = []
        for finding in chosen or row["findings"]:
            text = finding["new"] or finding["old"]
            if not any(text[:300] in f"{one['old']} {one['new']}" for one in kept):
                kept.append(finding)
        return [self.show_change(row, finding) for finding in kept[:5]]

    def changes_everywhere(self, action):
        topic = str(action.get("topic") or "").lower().strip()
        words = [word for word in topic.replace(",", " ").split() if len(word) > 2 and word not in ("and", "the", "for")]
        found = []
        for row in self.load_changes().values():
            for finding in row["findings"]:
                text = f"{finding['topic']} {finding['headline']} {finding['why']}".lower()
                hits = 3 * (topic in finding["topic"].lower()) + sum(word in text for word in words)
                if hits:
                    found.append((hits, finding["importance"], row, finding))
        if not words or not found:
            raise NothingFound("No company changed its text about this.")
        found.sort(key=lambda one: (-one[0], -one[1]))
        firms, chosen = {one[2]["ticker"] for one in found}, {}
        for _, _, row, finding in found:
            chosen.setdefault(row["ticker"], (row, finding))
        rows = [{"ticker": ticker, "name": row["name"], "shown": finding["headline"], "why": finding["why"], "url": row["now"]["url"]} for ticker, (row, finding) in list(chosen.items())[:10]]
        title = f"{len(firms)} of {len(self.changed)} companies changed their text about {action['topic']}"
        lines = [f"{row['name']}: {row['shown']}. {row['why']}" for row in rows]
        return [{"kind": "list", "title": title, "rows": rows, "text": f"{title}\n" + "\n".join(lines)}] + [self.show_change(*one) for one in list(chosen.values())[:2]]
