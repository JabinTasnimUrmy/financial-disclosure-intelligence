import json

ACCESSION = "0000000001-26-000001"
ABOUT = {"ticker": "TEST", "name": "Test Corp", "period_end": "2025-12-31", "accession": ACCESSION}
FILLER = "The company describes its work in plain sentences. " * 30


def fact(tag, context, text, scale=6, sign="", unit="usd"):
    minus = f' sign="{sign}"' if sign else ""
    return (f'<ix:nonFraction name="us-gaap:{tag}" contextRef="{context}" unitRef="{unit}" scale="{scale}"{minus} '
            f'format="ixt:num-dot-decimal">{text}</ix:nonFraction>')


REPORT = f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:xbrli="http://www.xbrl.org/2003/instance">
<head><title>x</title></head><body>
<div style="display:none"><ix:header><ix:resources>
<xbrli:context id="y25"><xbrli:entity><xbrli:identifier>1</xbrli:identifier></xbrli:entity><xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="y24"><xbrli:period><xbrli:startDate>2024-01-01</xbrli:startDate><xbrli:endDate>2024-12-31</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="d25"><xbrli:period><xbrli:instant>2025-12-31</xbrli:instant></xbrli:period></xbrli:context>
<xbrli:context id="part"><xbrli:entity><xbrli:segment><xbrldi:explicitMember dimension="a">b</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>
</ix:resources></ix:header></div>
<table><tr><td>Item 1.</td><td>Business</td><td>4</td></tr><tr><td>Item 1A.</td><td>Risk Factors</td><td>9</td></tr><tr><td>Item 8.</td><td>Financial Statements</td><td>40</td></tr></table>
<div><span style="font-weight:700">Item 1.&#160;&#160;Business</span></div><p>{FILLER}</p>
<div>ITEM 1A. RISK FACTORS</div><div><div>{FILLER}</div><div>Export rules may reduce sales in China.</div></div>
<table><tr><td>Item 8.</td><td>Financial Statements</td></tr></table>
<p>{FILLER}</p>
<p>Consolidated Statements of Income (in millions)</p>
<table>
<tr><td></td><td>2025</td><td>2024</td></tr>
<tr><td>Revenue</td><td>$</td><td>{fact("Revenues", "y25", "1,250")}</td><td>$</td><td>{fact("Revenues", "y24", "1,000")}</td></tr>
<tr><td>Revenue of one segment</td><td>{fact("Revenues", "part", "900")}</td></tr>
<tr><td>Net loss</td><td>(</td><td>{fact("NetIncomeLoss", "y25", "40", sign="-")}</td><td>)</td><td>{fact("NetIncomeLoss", "y24", "15")}</td></tr>
<tr><td>Diluted earnings per share</td><td>{fact("EarningsPerShareDiluted", "y25", "0.42", scale=0, unit="eps")}</td></tr>
</table>
<p>At year end the company held cash of ${fact("CashAndCashEquivalentsAtCarryingValue", "d25", "3.5", scale=9)} billion.</p>
</body></html>""".encode()


def entry(value, end, start=None, accession=ACCESSION):
    return {"val": value, "end": end, "accn": accession, "form": "10-K"} | ({"start": start} if start else {})


FACTS = {
    "facts": {
        "us-gaap": {
            "Revenues": {"units": {"USD": [
                entry(1_250_000_000, "2025-12-31", "2025-01-01"),
                entry(400_000_000, "2025-12-31", "2025-10-01"),
                entry(1_000_000_000, "2024-12-31", "2024-01-01"),
                entry(999, "2025-12-31", "2025-01-01", "other"),
            ]}},
            "NetIncomeLoss": {"units": {"USD": [
                entry(-40_000_000, "2025-12-31", "2025-01-01"), entry(15_000_000, "2024-12-31", "2024-01-01")]}},
            "EarningsPerShareDiluted": {"units": {"USD/shares": [entry(0.42, "2025-12-31", "2025-01-01")]}},
            "CashAndCashEquivalentsAtCarryingValue": {"units": {"USD": [entry(3_500_000_000, "2025-12-31")]}},
        }
    }
}
FACTS_BYTES = json.dumps(FACTS).encode()
