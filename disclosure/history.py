import json
from datetime import date, timedelta

from disclosure import settings
from disclosure.figures import IFRS_TAGS, MEASURES, choose_currency

EXTRA = {
    "gross_profit": ("duration", "USD", ["GrossProfit"], ["GrossProfit"]),
    "capital_expenditure": (
        "duration", "USD", ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
        ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"],
    ),
    "dividends_paid": (
        "duration", "USD", ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"],
        ["DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities"],
    ),
}
PERIODIC = {"10-K", "10-Q", "20-F", "40-F"}
FIRST_YEAR = 2018
CLOSE = 0.05


def days(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days + 1


def next_day(day):
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def near(first, second, room=6):
    return abs((date.fromisoformat(first) - date.fromisoformat(second)).days) <= room


def latest_values(concept, unit):
    found = {}
    for entry in sorted(concept.get("units", {}).get(unit, []), key=lambda entry: entry["filed"]):
        found.setdefault((entry.get("start"), entry["end"]), []).append(entry)
    for period, entries in found.items():
        found[period] = [entry for entry in entries if entry["form"].split("/")[0] in PERIODIC] or entries
    return {
        period: {
            "value": float(entries[-1]["val"]), "accession": entries[-1]["accn"], "form": entries[-1]["form"],
            "filed": entries[-1]["filed"], "others": sorted({float(entry["val"]) for entry in entries[:-1]} - {float(entries[-1]["val"])}),
        }
        for period, entries in found.items()
    }


def fiscal_years(concepts):
    years = {}
    for concept in concepts.values():
        for entries in concept.get("units", {}).values():
            for entry in entries:
                if entry.get("start") and entry.get("form") in ("10-K", "20-F") and 350 <= days(entry["start"], entry["end"]) <= 378:
                    years[entry["end"], entry["start"]] = years.get((entry["end"], entry["start"]), 0) + 1
    chosen = []
    for (end, start), count in sorted(years.items(), key=lambda item: -item[1]):
        if count >= 5 and all(abs(days(end, other)) > 300 for _, other in chosen):
            chosen.append((start, end))
    chosen.sort()
    if chosen:
        start = next_day(chosen[-1][1])
        chosen.append((start, (date.fromisoformat(start) + timedelta(days=363)).isoformat()))
    return chosen


def place_in_year(period, years):
    start, end = period
    for first, last in years:
        if first <= end and (end <= last or near(end, last)):
            quarter = min(4, max(1, round(days(first, end) / days(first, last) * 4)))
            whole = near(end, last) and end != years[-1][1]
            return (first, last), quarter, whole
    return None, 0, False


def flows(values, years, additive):
    found, running = {}, {}
    for period, entry in values.items():
        if period[0] is None:
            continue
        year, quarter, whole = place_in_year(period, years)
        if year is None:
            continue
        size = days(*period)
        if near(period[0], year[0]):
            running[year, quarter] = entry
            if whole and size > 340:
                found[year, 0] = entry | {"end": period[1]}
        if 70 <= size <= 125 and quarter:
            found[year, quarter] = entry | {"end": period[1]}
        elif near(period[0], year[0]) and quarter:
            running[year, quarter] = entry | {"end": period[1]}
    if additive:
        for (year, quarter), entry in running.items():
            earlier = running.get((year, quarter - 1))
            if (year, quarter) not in found and quarter > 1 and earlier and "end" in entry:
                found[year, quarter] = entry | {"value": entry["value"] - earlier["value"], "others": [], "derived": True}
    return found


def stocks(values, years):
    found = {}
    for (start, end), entry in values.items():
        if start is not None:
            continue
        year, quarter, whole = place_in_year((end, end), years)
        if year is None:
            continue
        found[year, quarter] = entry | {"end": end}
        if whole:
            found[year, 0] = entry | {"end": end}
    return found


def choose(options, preferred, largest):
    periods = {}
    for tag, found in options.items():
        for period, entry in found.items():
            periods.setdefault(period, []).append((tag, entry))
    chosen = {}
    for period, entries in periods.items():
        main = next((entry for tag, entry in entries if tag == preferred), None)
        if main is None:
            main = max((entry for _, entry in entries), key=lambda entry: entry["value"]) if largest else entries[0][1]
        others = set(main["others"]) | {entry["value"] for _, entry in entries}
        room = abs(main["value"]) * CLOSE
        chosen[period] = main | {"others": sorted(main["others"] + [one for one in others - set(main["others"]) if one != main["value"] and abs(one - main["value"]) <= room])}
    return chosen


def read_history(facts, about, preferred):
    european = "ifrs-full" in facts["facts"]
    concepts = facts["facts"].get("ifrs-full" if european else "us-gaap", {})
    currency, years = choose_currency(concepts, about), fiscal_years(concepts)
    measures = {name: (kind, unit, tags, IFRS_TAGS[name]) for name, (_, kind, unit, tags) in MEASURES.items()} | EXTRA
    rows = []
    for measure, (kind, unit, tags, european_tags) in measures.items():
        options = {}
        for tag in european_tags if european else tags:
            values = latest_values(concepts.get(tag, {}), unit.replace("USD", currency))
            options[tag] = stocks(values, years) if kind == "instant" else flows(values, years, measure != "diluted_eps")
        tag = (preferred.get(measure) or ":").split(":")[1]
        for (year, quarter), entry in choose(options, tag, measure == "revenue").items():
            fiscal_year = int(year[1][:4])
            if fiscal_year < FIRST_YEAR:
                continue
            rows.append({
                "ticker": about["ticker"], "measure": measure, "kind": kind, "fiscal_year": fiscal_year, "quarter": quarter,
                "period_end": entry["end"], "value": entry["value"], "others": [float(one) for one in entry["others"]],
                "derived": bool(entry.get("derived")), "currency": currency, "form": entry["form"], "filed": entry["filed"],
                "accession": entry["accession"], "cik": int(about["cik"]),
            })
    return rows


def collect_history():
    import pyarrow.parquet as pq

    from disclosure.prepare import write

    preferred = {}
    for path in sorted(settings.READY.glob("*figures.parquet")):
        for row in pq.read_table(path).to_pylist():
            if row["is_latest"]:
                preferred.setdefault(row["ticker"], {})[row["measure"]] = row["tag"]
    rows, problems = [], []
    for ticker in sorted(preferred):
        folder = settings.RAW / ticker if (settings.RAW / ticker / "facts.json").exists() else None
        if folder is None:
            problems.append(ticker)
            continue
        about = json.loads((folder / "about.json").read_text())
        rows += read_history(json.loads((folder / "facts.json").read_text()), about, preferred[ticker])
    if not rows:
        raise SystemExit("No figures found. Run the prepare step first.")
    write("history", rows)
    quarters = sum(row["quarter"] > 0 for row in rows)
    print(f"{len(rows):,} official figures of {len({row['ticker'] for row in rows})} companies, {quarters:,} of them for a quarter.")
    if problems:
        print(f"Without data: {', '.join(problems)}")
