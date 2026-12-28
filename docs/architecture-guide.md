# Architecture guide: Life-Admin & Money Copilot

## Data flow
```
Upload --> validate (type, size) --+--> CSV --> pandas normalise --> flags, changes, recurring
                                   |                                   |
                                   |                                   +--> chart, answers, CSV export
                                   +--> PDF/image --> pypdf / OCR --> field extraction --> schema check
                                                        |
                                                        +--> reminders (stated or inferred)
                                                        +--> chunks + metadata --> keyword + vector index
                                                                                      |
                                          question --> retrieval --> evidence gate --+--> abstain
                                                                                     +--> passages (local)
                                                                                     +--> LLM --> citation check
```

## Step by step
1. Upload: app.py hashes each file, so an identical file is ingested once. Files over 10 MB, empty or malformed are reported.
2. Parsing: pypdf reads text page by page. A page with no text, or an image, goes to Tesseract OCR.
3. Cleaning: column aliases map to date, merchant, amount. Spending is positive. Original date and amount text is kept. Numeric dates are day-first by default and ambiguous ones are marked. Unreadable rows are listed, not guessed. Missing currency is UNKNOWN; currencies are never summed together.
4. Extraction: rules read only labelled values. Optional LLM JSON is validated with Pydantic and falls back to rules.
5. Indexing: blank lines and numbered headings bound chunks of about 700 characters that never cross pages. Metadata: source, page, doc_type, provider, date, version (content hash).
6. Retrieval: BM25-style keyword rank and trigram-vector rank are fused. A passage must contain at least half the question terms.
7. Answer: no passage means abstain without calling a model. The prompt allows only the evidence and separates inference. Answers with no or invalid citation numbers are discarded.
8. Outputs: matplotlib chart per currency, flags, reminders, CSV and text summary.

## Modules
- app.py: Streamlit UI, session state, question routing.
- copilot/data.py: CSV normalisation and analytics.
- copilot/docs.py: validation, OCR, chunking, extraction schema, reminders.
- copilot/rag.py: tokeniser, embedder, index.
- copilot/llm.py: provider adapters, grounding prompt, abstention.
- tests/test_core.py: offline tests with fake models. scripts/build.py: builds this PDF and the sample PDF.

## Design choices
Small functions instead of agents or a database. The embedder is any callable returning unit vectors, so a semantic model can replace it. The built-in one is fuzzy lexical matching, not semantic understanding. Money comparisons are computed by pandas, not by a model.

## Privacy boundaries
Data lives in the memory of one Streamlit session; the app writes no uploads or indexes to disk. Streamlit holds uploads in server memory. Remove all data or end the session to clear it. Local mode sends nothing to a model. Claude or Gemini receive the question and retrieved passages only after consent; full document text is sent only if the separate extraction box is ticked. CSV analytics stay local. Document text is never logged by the app. This is not a multi-user authenticated service: run it on your own machine.

## Failure handling
Per-file errors do not stop other files. Missing OCR gives an install message. API failures show a generic error; extraction falls back to rules. Citation checks confirm the number exists, not that the passage supports the claim, so read the source.

## Example trace
Question: "Does my policy cover screen damage?" The sample policy PDF is read, chunked and indexed. Terms become policy, cover, screen, damage. The screen section passes the evidence gate. Local mode shows it with filename and page; a provider answers from it with [1]. "Is flood protection included?" finds no qualifying passage, so the app abstains.

"Did my internet bill jump?" is routed to pandas: DemoNet Fibre rose from INR 1,000 (November) to INR 1,500 (December), 50 percent, citing the CSV rows.

## Run and test
```
pip install -r requirements.txt
streamlit run app.py
python -m pytest -q
python scripts/build.py
```
