import argparse
import time

from disclosure import settings


def download(collection):
    from disclosure import sec

    sec.download(sec.SecClient(settings.SEC_CONTACT), settings.ADDED_COMPANIES if collection == "added" else settings.COMPANIES)


def prepare(collection):
    from disclosure import prepare as steps

    {"main": steps.prepare, "added": steps.prepare_added}[collection]()


def embed(collection):
    from disclosure.embed import LocalModel
    from disclosure.embed import embed as run

    run(LocalModel(), "" if collection == "main" else f"{collection}_")


def link(collection):
    from disclosure.prepare import link_evidence

    link_evidence()


def history(collection):
    from disclosure.history import collect_history

    collect_history()


def companies_by_ticker():
    from disclosure.library import read

    return {row["ticker"]: row for row in read("companies")}


def previous(collection):
    from disclosure.previous import download_previous
    from disclosure.sec import SecClient

    download_previous(SecClient(settings.SEC_CONTACT))


def compare(collection):
    from disclosure.changes import compare_all
    from disclosure.embed import LocalModel
    from disclosure.publish import publish

    compare_all(LocalModel())
    publish(companies_by_ticker())


def keep_going(run, tries=40, pause=60):
    from disclosure.warehouse import Busy, NotReady

    for _ in range(tries):
        try:
            return run()
        except Busy:
            print("The free Databricks account is at its limit. The program waits a minute and continues.", flush=True)
            time.sleep(pause)
        except NotReady as error:
            raise SystemExit(f"Stopped: {error}") from error
    raise SystemExit("Stopped after many tries. Run the same command again to continue.")


def explain(collection):
    from disclosure.explain import explain_all
    from disclosure.publish import publish
    from disclosure.warehouse import Warehouse

    companies = companies_by_ticker()
    warehouse = Warehouse(settings.DATABRICKS_HOST, settings.DATABRICKS_TOKEN)
    keep_going(lambda: explain_all(warehouse, companies, lambda: publish(companies, False)))
    publish(companies)


def measure(collection):
    from disclosure.embed import LocalModel
    from disclosure.measure import measure as run
    from disclosure.warehouse import Warehouse

    run(LocalModel(), Warehouse(settings.DATABRICKS_HOST, settings.DATABRICKS_TOKEN), companies_by_ticker())


def exam(name):
    from disclosure.analyst import Analyst
    from disclosure.book import Book
    from disclosure.embed import LocalModel
    from disclosure.exam import Exam
    from disclosure.library import Library
    from disclosure.tools import Toolbox
    from disclosure.warehouse import Warehouse

    library, warehouse = Library(), Warehouse(settings.DATABRICKS_HOST, settings.DATABRICKS_TOKEN)
    analyst = Analyst(Toolbox(library, warehouse, LocalModel(), Book(library)), warehouse)
    keep_going(lambda: Exam(analyst, name).run())


def record(names):
    from disclosure.library import Library
    from disclosure.runs import record as run

    run(names, Library().overview())


STEPS = {
    "download": download, "prepare": prepare, "embed": embed, "link": link, "history": history,
    "previous": previous, "compare": compare, "explain": explain, "measure": measure,
    "practice": lambda collection: exam("practice"), "final": lambda collection: exam("final"),
}


def main():
    parser = argparse.ArgumentParser(prog="disclosure")
    parser.add_argument("step", choices=[*STEPS, "record"])
    parser.add_argument("collection", nargs="*", help="main or added for the first steps, the names of the research for record")
    chosen = parser.parse_args()
    if chosen.step == "record":
        return record(chosen.collection)
    collection = (chosen.collection or ["main"])[0]
    if collection not in ("main", "added"):
        parser.error("The collection is main or added.")
    STEPS[chosen.step](collection)


if __name__ == "__main__":
    main()
