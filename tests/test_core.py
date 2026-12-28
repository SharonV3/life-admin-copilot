from pathlib import Path
import pytest
from copilot import data, docs, llm, rag
S = Path(__file__).parent.parent / "samples"
load = lambda: data.load_csv((S/"transactions.csv").read_bytes(), "transactions.csv")[0]

def test_normalise():
    df, bad = data.load_csv(b"Date,Narration,Debit,Credit\n03/04/2026,A,\"1,200\",\n05/04/2026,B,,50\nx,C,1,\n", "a.csv")
    assert list(df.amount) == [1200, -50] and df.date[0].month == 4 and len(bad) == 1
    assert df.ambiguous_date.all()

def test_flags_changes_recurring():
    df = data.flag(load())
    assert df.duplicate.sum() == 2 and len(df) == 11
    assert data.changes(df)[0]["pct"] == 50.0
    assert [r["merchant"] for r in data.recurring(df)] == ["StreamBox"]
    big = df.iloc[[0,0,0]].assign(amount=[10,10,100])
    assert data.flag(big).unusual.tolist() == [False, False, True]

def test_extraction_validation_and_fallback():
    text = "Provider: DemoNet\nAmount Due: INR 1,499\nDue date: 2026-12-30"
    f, method = llm.extract_fields(text, lambda s,u: '{"doc_type":"bill","due_date":"soon"}')
    assert method.startswith("rules") and f.amount == 1499 and f.due_date == "2026-12-30"
    f, method = llm.extract_fields(text, lambda s,u: '{"doc_type":"bill"}')
    assert method == "llm"

def index():
    return rag.Index(docs.chunk("policy.pdf", ["Policy DEMO-1\nAccidental screen damage is covered once a year."]))

def test_retrieval_citation_abstention():
    text, hits = llm.answer("Does my policy cover screen damage?", index(), lambda s,u: "Yes, once a year [1].")
    assert hits[0]["source"] == "policy.pdf" and hits[0]["page"] == 1
    def never(s,u): raise AssertionError("must not call")
    assert llm.answer("Is flood protection included?", index(), never) == (llm.ABSTAIN, [])
    assert llm.answer("screen damage", index(), lambda s,u: "Yes [9]")[0] == llm.ABSTAIN

def test_bad_files_and_reminders():
    for name, raw in [("a.exe",b"x"),("a.pdf",b""),("a.pdf",b"junk")]:
        with pytest.raises(ValueError): docs.read_pages(name, raw)
    r = docs.reminders("r.pdf", ["Purchase date: 2026-12-01\nReturns within 30 days"])
    assert r[0]["date"] == "2026-12-31" and r[0]["basis"].startswith("INFERRED")

def test_sample_pdf():
    pages = docs.read_pages("policy.pdf", (S/"policy.pdf").read_bytes())
    assert rag.Index(docs.chunk("policy.pdf", pages)).search("screen damage cover")
