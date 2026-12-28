from datetime import date

MEASURES = {
    "revenue": ("revenue", "duration", "USD", ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
                                                "RevenuesNetOfInterestExpense", "SalesRevenueNet"]),
    "net_income": ("net income", "duration", "USD", ["NetIncomeLoss"]),
    "operating_income": ("operating income", "duration", "USD", ["OperatingIncomeLoss"]),
    "research_and_development": ("research and development expense", "duration", "USD",
                                 ["ResearchAndDevelopmentExpense"]),
    "income_tax": ("income tax expense", "duration", "USD", ["IncomeTaxExpenseBenefit"]),
    "operating_cash_flow": ("net cash provided by operating activities", "duration", "USD",
                            ["NetCashProvidedByUsedInOperatingActivities"]),
    "share_repurchases": ("cash paid to repurchase common stock", "duration", "USD",
                          ["PaymentsForRepurchaseOfCommonStock"]),
    "stock_compensation": ("stock-based compensation expense", "duration", "USD", ["ShareBasedCompensation"]),
    "diluted_eps": ("diluted earnings per share", "duration", "USD/shares", ["EarningsPerShareDiluted"]),
    "total_assets": ("total assets", "instant", "USD", ["Assets"]),
    "total_equity": ("total shareholders' equity", "instant", "USD", ["StockholdersEquity"]),
    "cash": ("cash and cash equivalents", "instant", "USD", ["CashAndCashEquivalentsAtCarryingValue"]),
    "goodwill": ("goodwill", "instant", "USD", ["Goodwill"]),
    "inventory": ("inventories", "instant", "USD", ["InventoryNet"]),
}

WITH_MINORITY = {
    "net_income": ("ProfitLoss", "net income attributable to the company's shareholders"),
    "total_equity": ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                     "shareholders' equity excluding noncontrolling interests"),
}

IFRS_TAGS = {
    "revenue": ["Revenue", "RevenueFromContractsWithCustomers"],
    "net_income": ["ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
    "operating_income": ["ProfitLossFromOperatingActivities"],
    "research_and_development": ["ResearchAndDevelopmentExpense"],
    "income_tax": ["IncomeTaxExpenseContinuingOperations"],
    "operating_cash_flow": ["CashFlowsFromUsedInOperatingActivities"],
    "share_repurchases": ["PaymentsToAcquireOrRedeemEntitysShares"],
    "stock_compensation": ["AdjustmentsForSharebasedPayments"],
    "diluted_eps": ["DilutedEarningsLossPerShare", "BasicAndDilutedEarningsLossPerShare"],
    "total_assets": ["Assets"],
    "total_equity": ["EquityAttributableToOwnersOfParent", "Equity"],
    "cash": ["CashAndCashEquivalents"],
    "goodwill": ["Goodwill"],
    "inventory": ["Inventories"],
}
IFRS_WITH_MINORITY = {"net_income": "ProfitLoss", "total_equity": "Equity"}
CURRENCIES = ("USD", "EUR")


def years_apart(first, second):
    return (date.fromisoformat(first) - date.fromisoformat(second)).days / 365.25


def values_in_report(concept, unit, accession, kind):
    found = {}
    for entry in concept.get("units", {}).get(unit, []):
        if entry["accn"] != accession:
            continue
        if kind == "duration":
            if "start" not in entry or not 0.95 < years_apart(entry["end"], entry["start"]) < 1.03:
                continue
        found.setdefault(entry["end"], set()).add(entry["val"])
    return {end: values.pop() for end, values in found.items() if len(values) == 1}


def choose_currency(concepts, about):
    for currency in CURRENCIES:
        if about["period_end"] in values_in_report(concepts.get("Assets", {}), currency, about["accession"], "instant"):
            return currency
    return CURRENCIES[0]


def read_figures(facts, about):
    european = "ifrs-full" in facts["facts"]
    prefix = "ifrs-full" if european else "us-gaap"
    concepts = facts["facts"].get(prefix, {})
    currency = choose_currency(concepts, about)
    figures, unclear = [], []
    for measure, (label, kind, unit, tags) in MEASURES.items():
        unit = unit.replace("USD", currency)
        tags = IFRS_TAGS[measure] if european else tags
        options = {tag: values_in_report(concepts.get(tag, {}), unit, about["accession"], kind) for tag in tags}
        options = {tag: values for tag, values in options.items() if about["period_end"] in values}
        if not european and len({values[about["period_end"]] for values in options.values()}) > 1:
            unclear.append(measure)
            continue
        if not options:
            continue
        tag, values = next(iter(options.items()))
        if measure in WITH_MINORITY:
            other, exact_label = WITH_MINORITY[measure]
            other = IFRS_WITH_MINORITY[measure] if european else other
            with_minority = values_in_report(concepts.get(other, {}), unit, about["accession"], kind)
            if with_minority.get(about["period_end"], values[about["period_end"]]) != values[about["period_end"]]:
                label = exact_label
        for end, value in values.items():
            distance = years_apart(about["period_end"], end)
            if -0.01 < distance < 0.01 or 0.95 < distance < 1.05:
                figures.append(
                    {
                        "ticker": about["ticker"],
                        "measure": measure,
                        "label": label,
                        "tag": f"{prefix}:{tag}",
                        "unit": unit,
                        "kind": kind,
                        "period_end": end,
                        "is_latest": distance < 0.5,
                        "value": float(value),
                        "accession": about["accession"],
                    }
                )
    return figures, unclear


def find_evidence(figure, chunks):
    return [
        chunk["chunk_id"]
        for chunk in chunks
        if any(
            fact["tag"] == figure["tag"]
            and fact["end"] == figure["period_end"]
            and abs(fact["value"] - figure["value"]) <= abs(figure["value"]) * 1e-6
            and (figure["kind"] == "instant") == (fact["start"] is None)
            and (fact["start"] is None or 0.95 < years_apart(fact["end"], fact["start"]) < 1.03)
            for fact in chunk["facts"]
        )
    ]
