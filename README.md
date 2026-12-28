# Personal Life-Admin & Money Copilot
## Install and run (Python 3.11+)
```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```
Tests: `python -m pytest -q`. Rebuild PDFs: `python scripts/build.py`.

## Providers
Pick `local`, `claude` or `gemini` in the sidebar and tick the consent box.
- Claude: set `ANTHROPIC_API_KEY`; model from `CLAUDE_MODEL` (default `claude-sonnet-5-6`).
- Gemini: set `GEMINI_API_KEY`; model from `GEMINI_MODEL` (default `gemini-pro-latest`, an alias that can change). Gemini 2.5 Pro is being retired; check Google's model list and pin an ID your account can use.

Availability and billing depend on your account. Local mode retrieves passages and computes analytics; it does not generate answers.

## Inputs
CSV (date, merchant/narration, amount or debit/credit, optional currency), PDF, PNG, JPG; 10 MB each. Try the files in `samples/`.

## OCR (optional)
Install Tesseract and Poppler (`brew install tesseract poppler`, or `apt install tesseract-ocr poppler-utils`) and put them on PATH.

## Privacy
Uploads stay in session memory; "Remove all data" resets. See docs/architecture-guide.md for what providers receive.

## Troubleshooting
- "No readable text" or OCR message: install the OCR tools.
- Provider error: check key, model ID, billing.
- Wrong dates: toggle day-first.

## Limitations
English labels only; rules extract few layouts; built-in vectors are not semantic; no persistence; no duplicate check for different files with similar content; return and warranty dates need a labelled purchase or delivery date in the same page.
