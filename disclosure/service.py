import json
from contextlib import asynccontextmanager
from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from disclosure import runs, settings
from disclosure.analyst import Analyst
from disclosure.book import Book
from disclosure.embed import LocalModel
from disclosure.library import Library
from disclosure.tools import Toolbox
from disclosure.warehouse import Busy, NotReady, Warehouse


class Research(BaseModel):
    question: str = Field(min_length=10, max_length=500)
    follows: str | None = Field(default=None, max_length=12)


def build_parts():
    return Library(), Warehouse(settings.DATABRICKS_HOST, settings.DATABRICKS_TOKEN), LocalModel()


def create_app(build=build_parts):
    state, lock = {}, Lock()

    @asynccontextmanager
    async def lifespan(app):
        parts = build()
        state.update(library=parts[0], warehouse=parts[1])
        state["analyst"] = Analyst(Toolbox(*parts, Book(parts[0])), parts[1])
        yield

    app = FastAPI(title="Financial Disclosure Intelligence", version="2.0.0", lifespan=lifespan)

    @app.get("/api/health")
    def health():
        return {"companies": len(state["library"].companies), "databricks": state["warehouse"].ready}

    @app.get("/api/companies")
    def companies():
        return state["library"].overview()

    @app.get("/api/passages/{chunk_id}")
    def passage(chunk_id: str):
        found = state["library"].passage(chunk_id)
        if found is None:
            raise HTTPException(404, "This passage is not in the collection.")
        return found

    @app.get("/api/investigations")
    def investigations():
        return runs.recent()

    @app.get("/api/investigations/{name}")
    def investigation(name: str):
        found = runs.load(name)
        if found is None:
            raise HTTPException(404, "This investigation does not exist.")
        return found

    @app.post("/api/investigations")
    def investigate(body: Research):
        before = runs.load(body.follows) if body.follows else None

        def events():
            seen = []
            earlier = runs.evidence_of(before) if before else None
            try:
                with lock:
                    for event in state["analyst"].run(" ".join(body.question.split()), earlier):
                        seen.append(event)
                        yield json.dumps(event) + "\n"
                        if event["type"] == "done":
                            yield json.dumps({"type": "saved", "id": runs.save(seen)}) + "\n"
            except (Busy, NotReady) as error:
                yield json.dumps({"type": "problem", "detail": str(error)}) + "\n"

        return StreamingResponse(events(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"})

    @app.get("/", include_in_schema=False)
    def start():
        return RedirectResponse("/web/")

    app.mount("/web", StaticFiles(directory=settings.WEB, html=True), name="web")
    return app


app = create_app()
