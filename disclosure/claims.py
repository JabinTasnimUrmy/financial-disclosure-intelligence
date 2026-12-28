import re

MEASURES = {
    "revenue": "revenue", "net_income": "net income", "operating_income": "operating income",
    "research_and_development": "research and development expense", "income_tax": "income tax expense",
    "operating_cash_flow": "operating cash flow", "share_repurchases": "share repurchases",
    "stock_compensation": "stock-based compensation", "diluted_eps": "diluted earnings per share",
    "total_assets": "total assets", "total_equity": "shareholders' equity", "cash": "cash and cash equivalents",
    "goodwill": "goodwill", "inventory": "inventories", "gross_profit": "gross profit",
    "capital_expenditure": "capital expenditure", "free_cash_flow": "free cash flow", "dividends_paid": "dividends paid",
}


TEXT = {"type": "string"}


def list_schema(name, fields):
    entry = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name, "strict": True,
            "schema": {
                "type": "object", "properties": {name: {"type": "array", "items": entry}}, "required": [name],
                "additionalProperties": False,
            },
        },
    }


DATE = re.compile(
    r"\b(?:(?:19|20)\d{2}|(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{1,2}|\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)|"
    r"Q[1-4])\b"
)
