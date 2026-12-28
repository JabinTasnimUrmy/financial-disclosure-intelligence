import json
import time

import httpx

from disclosure import settings
from disclosure.answering import NUMBER, words

COLUMNS = ["chunk_id", "section", "search_text"]


class NotReady(Exception):
    pass


class Busy(Exception):
    pass


class Warehouse:
    def __init__(self, host, token, transport=None):
        self.ready = bool(host and token)
        host = host if host.startswith("http") else f"https://{host}"
        self.http = httpx.Client(
            base_url=host.rstrip("/"), headers={"Authorization": f"Bearer {token}"}, timeout=90, transport=transport
        )

    def send(self, path, body, attempts=3):
        if not self.ready:
            raise NotReady("DATABRICKS_HOST and DATABRICKS_TOKEN are missing in the file .env")
        for attempt in range(attempts):
            try:
                answer = self.http.post(path, json=body)
            except httpx.TransportError as error:
                raise Busy("Databricks cannot be reached. Check the internet connection and the address.") from error
            if answer.status_code == 200:
                return answer.json()
            if answer.status_code in (401, 403):
                raise NotReady("Databricks does not accept the token. Create a new one and write it in the file .env")
            if answer.status_code != 429 and answer.status_code < 500:
                raise NotReady(f"Databricks refused the request with status {answer.status_code}")
            if attempt + 1 < attempts:
                time.sleep(min(60, float(answer.headers.get("retry-after") or min(20, 2 ** (attempt + 1)))))
        raise Busy("The free Databricks account is at its limit. Wait a minute and ask again.")

    def ask_index(self, count, columns, ticker, **options):
        body = {"columns": columns, "num_results": count, **options}
        if ticker:
            body["filters_json"] = json.dumps({"ticker": ticker})
        answer = self.send(f"/api/2.0/vector-search/indexes/{settings.SEARCH_INDEX}/query", body)
        return [dict(zip(columns, row)) for row in answer.get("result", {}).get("data_array") or []]

    def by_plain_words(self, text, company):
        query = " ".join(dict.fromkeys(words(text) + NUMBER.findall(text)))
        return self.ask_index(50, COLUMNS, company["ticker"], query_type="FULL_TEXT", query_text=query)

    def by_meaning(self, vector, company):
        ticker = company["ticker"] if company else None
        return self.ask_index(50 if company else 80, COLUMNS, ticker, query_type="ANN", query_vector=vector)

    def ask_model(self, messages, schema, tokens=3000, attempts=3):
        return self.send("/ai-gateway/mlflow/v1/chat/completions", {
            "model": settings.ANSWER_MODEL, "max_tokens": tokens, "temperature": 0, "reasoning_effort": "low",
            "response_format": schema, "messages": messages,
        }, attempts)
