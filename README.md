# Financial Disclosure Intelligence

An AI analyst for the official reports of 100 large companies listed in the United States. You ask an open question, for example "What should worry a lender to Boeing?". The analyst plans its own research, collects figures and report passages, and writes a short brief with a source for each statement. A second AI call and a set of code checks then test the title and every sentence. A sentence that fails is corrected once or taken out, and the page shows what was changed and why.

**[Open the public page](https://jabintasnimurmy.github.io/financial-disclosure-intelligence)** to watch six recorded research runs. No installation is needed.

**1. Ask a question in your own words**

![The start page with a question about Intel](docs/question.png)

**2. Read the finished brief, with the research steps on the left and the evidence on the right**

![The finished brief about Intel with sources, audit result and evidence](docs/research.png)

**3. See what the auditor corrected**

The first version placed the 20.9% growth next to the figure for March 2026. The growth compares September 2026 with a year before, so the sentence was rewritten.

![The auditor explains why a sentence was rejected and shows the corrected version](docs/correction.png)

## How a question is answered

1. **The planner** decides which figures and texts are needed. It reads what was found and can plan again, up to three rounds.
2. **The researcher** runs the plan with seven tools: figures over years or quarters, comparison, ranking, search in one report, search in all reports, changed wording at one company and changed wording at all companies.
3. **The writer** gets only the numbered evidence and writes a brief in which each sentence names its sources.
4. **The auditor** checks the title and each sentence. Code runs first and rejects a number that is not in the evidence, that belongs to another year or company, or that moves in the opposite direction. The remaining sentences go to a separate model call.
5. **The correction** gives a rejected sentence back to the writer once. If the new version fails as well, the sentence is taken out.

The steps are plain Python with JSON schemas for every model reply. No agent framework is used.

## Results

The final exam ran once, on 75 companies that were not used during development.

| Test | Result |
| --- | --- |
| Questions with a known answer | 173 of 175 right (98.9%), 0 wrong, 2 without an answer |
| Sentences with a planted mistake | 297 of 297 rejected |
| True sentences | 197 of 197 kept |

The questions ask for a yearly or quarterly figure, a change, a margin, a comparison, a ranking, or a company that is not in the collection. The planted mistakes are a wrong year, a wrong company, a wrong direction, a reversed meaning and a possible risk told as a fact. Code found 197 of them and the model found the other 100.

What these numbers do not say:

- The figures tool and the answer key use the same official data. The questions therefore test planning, choice of tool, writing and checking, not the data itself.
- The planted mistakes follow fixed patterns. A close reading of 12 practice briefs still found a few subtle mistakes that had passed, for example two products treated as one. Open briefs can contain mistakes, so every sentence links to its source.
- Both unanswered questions were about Procter & Gamble, which the planner did not recognise. The planner now gets the names of the companies in the question.
- Open questions about a company now also bring in the quarters after the last full year, because an answer from the annual report alone can be out of date. Both changes were made after the exam, and the result above was measured before them.

### Changes between two annual reports

The project compares the newest annual report of each company with the one of the year before. To measure this step, 1,592 changes were planted in the reports of 91 companies.

| Planted change | Found |
| --- | --- |
| A possible risk became real | 99.4% of 332 |
| Text was added | 85.1% of 342 |
| Text was removed | 77.3% of 348 |
| Harmless edits, such as another date or a synonym | 0% of 570, as intended |

### Search experiment

An earlier experiment on Databricks compared ways to find the right passage for 225 development questions. A search with the words of an accountant, joined with a search by meaning, had the right passage among the first five results for 96.0% of the questions. The built-in hybrid search reached 53.3%. With this search, GPT OSS 120B answered 96.9% of 732 separate test questions correctly. Without search it was 13.5%. The notebooks are in `databricks/`.

## Data

- Annual and quarterly reports and official figures from the US Securities and Exchange Commission (SEC EDGAR)
- About 43,000 report passages from 100 companies
- Figures by year and quarter, going back to 2017
- 3,503 explained changes between two annual reports

## Technology

| Part | Used |
| --- | --- |
| Model | GPT OSS 120B, served by Databricks |
| Search | Databricks AI Search, nomic-embed-text-v1.5 embeddings computed locally |
| Backend | Python 3.13, FastAPI, answers streamed step by step |
| Data | PyArrow and Parquet, lxml, Delta tables on Databricks |
| Interface | HTML, CSS and JavaScript without a framework |
| Operation | Docker Compose, pytest, GitHub Actions |

## Run it on your computer

You need Docker and a Databricks workspace. The free edition is enough, but its request limit makes some steps slow.

1. Copy the settings and fill in your name and email for the SEC, your Databricks address and a token.

   ```
   cp .env.example .env
   ```

2. Download and prepare the reports.

   ```
   docker compose build pipeline
   docker compose run --rm pipeline disclosure download
   docker compose run --rm pipeline disclosure prepare
   docker compose run --rm pipeline disclosure embed
   docker compose run --rm pipeline disclosure download added
   docker compose run --rm pipeline disclosure prepare added
   docker compose run --rm pipeline disclosure embed added
   docker compose run --rm pipeline disclosure history
   ```

3. Upload `companies`, `passages`, `figures`, `questions`, `passage_vectors` and `question_vectors` from `data/ready` to the volume `/Volumes/workspace/default/disclosure`. Run the notebooks `build_tables` and `build_search` from the folder `databricks/`.

4. Start the application and open http://localhost:8010.

   ```
   docker compose up -d --build app
   ```

The explained changes are part of this repository in `web/data`. To create them again, run the steps `previous`, `compare` and `explain`.

## Tests

```
docker compose run --rm pipeline pytest -q -p no:cacheprovider
```

The steps `practice` and `final` repeat the exam of the analyst, and `measure` repeats the test with planted changes. The results are saved in `results/`.

## Folders

| Folder | Content |
| --- | --- |
| `disclosure/` | Pipeline, tools, analyst, audit and web service |
| `databricks/` | Notebooks for the tables, the search index and the search experiment |
| `web/` | Interface, explained changes and the recorded research of the public page |
| `tests/` | Automated tests with small invented reports |
| `results/` | Measured results |

## Note

The analyst can be wrong. This project is not investment advice. The reports are public documents of the companies.

Released under the [MIT licence](LICENSE).
