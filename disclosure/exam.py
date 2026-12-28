import json
import random
import re

from disclosure import settings
from disclosure.analyst import delivered
from disclosure.claims import MEASURES
from disclosure.measure import POSSIBLE, make_real
from disclosure.proof import DOWN, amounts, dated_numbers
from disclosure.verify import agrees

SEED = 2026
ABSENT = ["Siemens", "Spotify", "Airbus", "Toyota", "Nestlé", "ArcelorMittal", "Samsung", "SAP", "Volkswagen", "Unilever",
          "L'Oréal", "Sony", "Novartis", "Shell", "Ferrari", "Adidas", "Nokia", "Ericsson", "BMW", "Philips"]
ASKED = ["revenue", "net_income", "operating_income", "operating_cash_flow", "total_assets", "research_and_development",
         "share_repurchases", "capital_expenditure", "cash", "diluted_eps"]
SIZES = {"practice": {"known": 5, "audit": 12}, "final": {"known": 25, "audit": 50}}
OPEN = [
    "What should worry a lender to {}?", "What are the biggest risks for {}, and which of them are new?",
    "Has {} become stronger or weaker in the latest quarters?", "What does {} say differently in its annual report than a year ago?",
    "How have the revenue and the profit of {} developed since 2021, and why?",
    "How does {} compare with similar companies in growth and profitability?",
]
FLIPPED = {"increased": "decreased", "decreased": "increased", "increase": "decrease", "decrease": "increase", "higher": "lower", "lower": "higher"}
FLIP = re.compile(rf"\b({'|'.join(FLIPPED)})\b")
SENTENCE = re.compile(r"(?<=[.])\s+(?=[A-Z])")


def split_companies(library, name):
    tickers = sorted(library.companies)
    random.Random(SEED).shuffle(tickers)
    middle = len(tickers) // 4
    return tickers[:middle] if name == "practice" else tickers[middle:]


def clear(book, ticker, measure, period):
    row = book.rows.get((ticker, measure), {}).get(period)
    return row and row["value"] and not row["others"]


def years(book, ticker, measure):
    last = book.latest(ticker)[0]
    return [(year, 0) for year in range(last, last - 4, -1) if clear(book, ticker, measure, (year, 0))]


def known_questions(book, tickers, each, chance):
    library, rows = book.library, []

    def name(ticker):
        return library.companies[ticker]["name"]

    def collect(kind, make):
        found, tries = [], 0
        while len(found) < each and tries < 400:
            tries += 1
            row = make(chance.choice(tickers), chance.choice(ASKED))
            if row and all(row["question"] != one["question"] for one in found):
                found.append(row | {"kind": kind})
        rows.extend(found)

    def value(ticker, measure):
        periods = years(book, ticker, measure)
        if periods:
            period = chance.choice(periods)
            return {"question": f"What was the {MEASURES[measure]} of {name(ticker)} {book.when(ticker, measure, period)}?",
                    "right": book.value(ticker, measure, period), "percent": False}

    def quarter(ticker, measure):
        periods = [one for one in book.periods(ticker, measure) if one[1] and clear(book, ticker, measure, one)][:6]
        if periods and measure in ("revenue", "net_income", "operating_income"):
            period = chance.choice(periods)
            return {"question": f"What was the {MEASURES[measure]} of {name(ticker)} {book.when(ticker, measure, period)}?",
                    "right": book.value(ticker, measure, period), "percent": False}

    def change(ticker, measure):
        periods = [one for one in years(book, ticker, measure) if clear(book, ticker, measure, (one[0] - 1, 0))][:3]
        if periods:
            period = chance.choice(periods)
            right = book.change(ticker, measure, period, (period[0] - 1, 0))
            if right is not None and 0.5 < abs(right) < 300 and book.value(ticker, measure, period) > 0:
                return {"question": f"By what percentage did the {MEASURES[measure]} of {name(ticker)} change {book.when(ticker, measure, period)}, compared with a year before?",
                        "right": right, "percent": True}

    def margin(ticker, measure):
        right = book.share(ticker, "net_income", book.latest(ticker))
        if right and clear(book, ticker, "revenue", book.latest(ticker)) and clear(book, ticker, "net_income", book.latest(ticker)):
            return {"question": f"What was the net margin of {name(ticker)} {book.when(ticker, 'revenue', book.latest(ticker))}?", "right": right, "percent": True}

    def larger(ticker, measure):
        other = chance.choice(tickers)
        pair = [(one, book.value(one, measure, book.latest(one))) for one in (ticker, other)]
        if other != ticker and all(clear(book, one, measure, book.latest(one)) and book.currency(one) == "USD" for one in (ticker, other)):
            (first, a), (second, b) = pair
            if abs(a - b) > 0.02 * max(abs(a), abs(b)):
                return {"question": f"Which company reported the higher {MEASURES[measure]} in its latest year, {name(first)} or {name(second)}?",
                        "winner": name(first if a > b else second), "loser": name(second if a > b else first)}

    def leader(ticker, measure):
        sector = library.companies[ticker]["sector"]
        values = {one: book.value(one, measure, book.latest(one)) for one, row in library.companies.items() if row["sector"] == sector and book.currency(one) == "USD"}
        values = {one: amount for one, amount in values.items() if amount is not None}
        order = sorted(values, key=values.get, reverse=True)
        if len(order) > 2 and values[order[0]] > 1.02 * values[order[1]] and all(clear(book, one, measure, book.latest(one)) for one in order[:2]):
            return {"question": f"Which of the companies in the sector {sector} reported the highest {MEASURES[measure]} in its latest year?",
                    "winner": name(order[0]), "loser": name(order[1])}

    def absent(ticker, measure):
        return {"question": f"What was the {MEASURES[measure]} of {chance.choice(ABSENT)} in its latest year?", "absent": True}

    for kind, make in (("value", value), ("quarter", quarter), ("change", change), ("margin", margin), ("comparison", larger), ("ranking", leader), ("not in the collection", absent)):
        collect(kind, make)
    return rows


def answer_text(events):
    brief = next((event["brief"] for event in events if event["type"] == "brief"), None)
    audit = next((event["results"] for event in events if event["type"] == "audit"), None)
    if brief is None or audit is None:
        return None
    kept = delivered(brief, audit)
    return " ".join(kept[name] for name in brief["answer"] if name in kept)


def grade(row, events):
    text = answer_text(events)
    if row.get("absent"):
        return "right" if not text or not amounts(text) else "wrong"
    if not text:
        return "no answer"
    if "winner" in row:
        places = [text.find(row[name]) for name in ("winner", "loser")]
        if places[0] < 0:
            return "wrong" if places[1] >= 0 else "no answer"
        return "right" if places[1] < 0 or places[0] < places[1] or re.search(r"\b(lower|less|smaller|below|behind)\b", text) else "wrong"
    found = [one for one in amounts(text) if one["percent"] == row["percent"]]
    if any(agrees(one, abs(row["right"])) for one in found):
        negative = "−" in text or "-" in text or DOWN.search(text) or re.search(r"\b(loss|negative|deficit)\b", text)
        return "right" if row["right"] > 0 or negative else "wrong"
    return "wrong" if found else "no answer"


def table_line(text, chance):
    dated, lines = dated_numbers(text), []
    for line in text.split("\n"):
        cells = [cell.strip() for cell in line.split("|")]
        printed = [cell.lstrip("$ ") for cell in cells[1:3]]
        if len(cells) > 2 and re.fullmatch(r"[A-Z][A-Za-z ,\-]{8,60}", cells[0]) and all(re.fullmatch(r"\d{1,3}(,\d{3})+", one) for one in printed):
            years = [dated.get(one, set()) for one in printed]
            if all(len(one) == 1 for one in years) and years[0] != years[1] and text.count(printed[0]) == 1:
                lines.append((cells[0], f"${printed[0]}", *years[0], *years[1]))
    return chance.choice(lines) if lines else None


def audit_set(toolbox, tickers, each, chance):
    book, rows = toolbox.book, []
    names = {ticker: book.library.companies[ticker]["name"] for ticker in tickers}
    passages = [row for row in book.library.passages.values() if row["ticker"] in names and len(row["text"]) < 1400 and "|" not in row["text"] and row["section"] in ("1", "1A", "7")]

    def add(kind, true, text, proof):
        rows.append({"id": f"S{len(rows) + 1}", "kind": kind, "true": true, "text": text, "proof": proof})

    def figure_pairs():
        while True:
            ticker, measure = chance.choice(tickers), chance.choice(ASKED[:6])
            periods = [one for one in years(book, ticker, measure) if (one[0] - 1, 0) in years(book, ticker, measure)]
            if periods:
                action = {"company": names[ticker], "measure": measure, "basis": "value", "period": "years"}
                yield ticker, measure, chance.choice(periods), toolbox.figures(action)[0]

    pairs = figure_pairs()
    for _ in range(each):
        ticker, measure, period, proof = next(pairs)
        fact = book.fact(ticker, measure, period)
        before = book.fact(ticker, measure, (period[0] - 1, 0))
        label = MEASURES[measure]
        add("true figure", True, f"{names[ticker]} reported {label} of {fact['shown']} {fact['when']}.", proof)
        add("number of another year", False, f"{names[ticker]} reported {label} of {before['shown']} {fact['when']}.", proof)
        ticker, measure, period, proof = next(pairs)
        fact, stranger = book.fact(ticker, measure, period), chance.choice([one for one in tickers if one != ticker])
        add("figure of another company", False, f"{names[stranger]} reported {MEASURES[measure]} of {fact['shown']} {fact['when']}.", proof)
        ticker, measure, period, proof = next(pairs)
        change = book.change(ticker, measure, period, (period[0] - 1, 0))
        if change and abs(change) > 0.5 and book.value(ticker, measure, period) > 0:
            when = book.when(ticker, measure, period)
            add("true change", True, f"The {MEASURES[measure]} of {names[ticker]} {'rose' if change > 0 else 'fell'} by {abs(change):.1f}% {when}.", proof)
            add("wrong direction", False, f"The {MEASURES[measure]} of {names[ticker]} {'fell' if change > 0 else 'rose'} by {abs(change):.1f}% {when}.", proof)
    tables = [row for row in book.library.passages.values() if row["ticker"] in names and len(row["text"]) < 1400 and "in millions" in row["text"].lower()]
    chance.shuffle(tables)
    left = each
    for passage in tables:
        line = table_line(passage["text"], chance)
        if not left or not line:
            continue
        left -= 1
        label, printed, year, other = line
        proof = toolbox.passages([passage])[0]
        add("true table figure", True, f"{names[passage['ticker']]} reported {printed} million for {year} in the line {label}.", proof)
        add("table figure of another year", False, f"{names[passage['ticker']]} reported {printed} million for {other} in the line {label}.", proof)
        if not left:
            break
    wanted = {"true sentence": each, "possible risk told as a fact": each, "reversed meaning": each}
    chance.shuffle(passages)
    for passage in passages:
        kind = next((name for name, left in sorted(wanted.items(), key=lambda one: -one[1]) if left), None)
        if kind is None:
            break
        lines = [line.strip() for line in SENTENCE.split(passage["text"].replace("\n", " ")) if 70 < len(line) < 300]
        fits = {"true sentence": lambda line: True, "possible risk told as a fact": POSSIBLE.search, "reversed meaning": FLIP.search}[kind]
        lines = [line for line in lines if fits(line)]
        if not lines:
            continue
        line = chance.choice(lines)
        wanted[kind] -= 1
        changed = {
            "true sentence": lambda: line, "possible risk told as a fact": lambda: make_real(line),
            "reversed meaning": lambda: FLIP.sub(lambda found: FLIPPED[found.group()], line, count=1),
        }[kind]()
        add(kind, kind == "true sentence", f"{names[passage['ticker']]} says in its annual report: {changed}", toolbox.passages([passage])[0])
    chance.shuffle(rows)
    return [row | {"id": f"S{place}"} for place, row in enumerate(rows, 1)]


class Exam:
    def __init__(self, analyst, name):
        self.analyst, self.name = analyst, name
        self.path = settings.EXAMS / f"{name}.jsonl"
        settings.EXAMS.mkdir(parents=True, exist_ok=True)
        lines = self.path.read_text().splitlines() if self.path.exists() else []
        self.done = {row["key"]: row for row in map(json.loads, lines)}

    def keep(self, key, row):
        self.done[key] = row | {"key": key}
        with self.path.open("a") as file:
            file.write(json.dumps(self.done[key], ensure_ascii=False) + "\n")

    def run(self):
        book, sizes = self.analyst.toolbox.book, SIZES[self.name]
        tickers, chance = split_companies(book.library, self.name), random.Random(SEED)
        questions = known_questions(book, tickers, sizes["known"], chance)
        sentences = audit_set(self.analyst.toolbox, tickers, sizes["audit"], chance)
        self.audit(sentences)
        for number, row in enumerate(questions, 1):
            key = f"question: {row['question']}"
            if key not in self.done:
                events = list(self.analyst.run(row["question"]))
                self.keep(key, row | {"grade": grade(row, events), "answer": answer_text(events), "events": events})
            print(f"{number:3}/{len(questions)}  {self.done[key]['grade']:9}  {row['question']}", flush=True)
        if self.name == "practice":
            self.open_questions([book.library.companies[one]["name"] for one in tickers[: len(OPEN) * 2]])
        return self.report(questions, sentences)

    def audit(self, sentences):
        for start in range(0, len(sentences), 8):
            part, key = sentences[start : start + 8], f"audit: {start}"
            if key not in self.done:
                evidence, rows = [], []
                for row in part:
                    evidence.append(row["proof"] | {"id": f"E{len(evidence) + 1}"})
                    rows.append({"id": row["id"], "text": row["text"], "evidence": [evidence[-1]["id"]], "kind": "fact"})
                self.keep(key, {"results": self.analyst.audit(rows, evidence), "sentences": [{name: row[name] for name in ("id", "kind", "true", "text")} for row in part]})
            print(f"Audit test: {min(start + 8, len(sentences))} of {len(sentences)} sentences", flush=True)

    def open_questions(self, names):
        for place, name in enumerate(names):
            question = OPEN[place % len(OPEN)].format(name)
            key = f"open: {question}"
            if key not in self.done:
                self.keep(key, {"question": question, "events": list(self.analyst.run(question))})
            print(f"Open question {place + 1} of {len(names)}: {question}", flush=True)

    def report(self, questions, sentences):
        grades = {}
        for row in questions:
            grades.setdefault(row["kind"], []).append(self.done[f"question: {row['question']}"]["grade"])
        every = [grade for rows in grades.values() for grade in rows]
        verdicts = {one["id"]: one["follows"] for key, row in self.done.items() if key.startswith("audit: ") for one in row["results"]}
        kinds = {}
        for row in sentences:
            kinds.setdefault((row["true"], row["kind"]), []).append(verdicts[row["id"]] == row["true"])
        kept, caught = ([right for (true, _), rows in kinds.items() if true == side for right in rows] for side in (True, False))
        result = {
            "questions": {"count": len(every), **{name.replace(" ", "_"): round(100 * every.count(name) / len(every), 1) for name in ("right", "wrong", "no answer")},
                          "by_kind": {kind: f"{rows.count('right')} of {len(rows)}" for kind, rows in grades.items()}},
            "auditor": {"false_sentences": len(caught), "false_caught": round(100 * sum(caught) / len(caught), 1),
                        "true_sentences": len(kept), "true_kept": round(100 * sum(kept) / len(kept), 1),
                        "by_kind": {kind: f"{sum(rows)} of {len(rows)}" for (_, kind), rows in kinds.items()}},
        }
        settings.EXAM_RESULTS.mkdir(exist_ok=True)
        (settings.EXAM_RESULTS / f"analyst_{self.name}.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result, indent=2))
        if self.name == "practice" and min(result["questions"]["right"], result["auditor"]["false_caught"], result["auditor"]["true_kept"]) < 95:
            raise SystemExit("The practice is below 95%. The final exam should wait.")
        return result
