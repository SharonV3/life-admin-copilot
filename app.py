import hashlib, re
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from copilot import data, docs, llm, rag

load_dotenv()
st.set_page_config(page_title="Life-Admin & Money Copilot", layout="wide")
st.title("Life-Admin & Money Copilot")
ss = st.session_state
ss.setdefault("files", {}); ss.setdefault("n", 0)

with st.sidebar:
    provider = st.selectbox("Provider", ["local","claude","gemini"])
    ok = provider == "local" or st.checkbox(f"I agree to send retrieved text and questions to {provider}", key=provider)
    use_llm = st.checkbox("Also send full document text for field extraction", disabled=provider == "local" or not ok)
    dayfirst = st.checkbox("Dates are day-first (DD/MM)", True)
    ups = st.file_uploader("CSV, PDF, PNG, JPG (max 10 MB)", type=["csv","pdf","png","jpg","jpeg"],
                           accept_multiple_files=True, key=f"up{ss.n}")
    if st.button("Remove all data"):
        ss.files = {}; ss.n += 1; st.rerun()

try:
    model = llm.make_llm(provider) if ok else None
except Exception as e:
    model = None; st.error(str(e))

for u in ups or []:
    raw = u.getvalue(); h = hashlib.sha256(raw).hexdigest()
    if h in ss.files: continue
    try:
        with st.spinner(f"Reading {u.name}"):
            if len(raw) > docs.MAX_BYTES: raise ValueError("File exceeds 10 MB")
            ss.files[h] = {"name": u.name, "raw": raw,
                           "pages": None if u.name.lower().endswith(".csv") else docs.read_pages(u.name, raw)}
    except Exception as e:
        st.error(f"{u.name}: {e}")

frames, chunks, rem, fields = [], [], [], []
for f in ss.files.values():
    if f["pages"] is None:
        try:
            df, problems = data.load_csv(f["raw"], f["name"], dayfirst)
            frames.append(df)
            for p in problems: st.warning(p)
        except Exception as e:
            st.error(f"{f['name']}: {e}")
    else:
        chunks += docs.chunk(f["name"], f["pages"]); rem += docs.reminders(f["name"], f["pages"])
        key = f"fields-{provider if use_llm else 'local'}"
        if key not in f:
            f[key] = llm.extract_fields("\n".join(f["pages"]), model if use_llm else None)
        fields.append({"source": f["name"], "method": f[key][1], **f[key][0].model_dump()})
df = data.flag(pd.concat(frames, ignore_index=True)) if frames else pd.DataFrame()
if not ss.files: st.info("Upload files to begin. Try the synthetic files in samples/.")

ask, spend, quality, alerts, export = st.tabs(["Ask","Spending","Data quality","Reminders","Export"])
with ask:
    q = st.text_input("Question")
    if q:
        if not df.empty and re.search(r"jump|increase|went up", q, re.I):
            hits = [c for c in data.changes(df) if "internet" not in q.lower() or re.search(data.CATS["internet"], c["merchant"], re.I)]
            st.write("Computed from transactions (changes of 25% or more):")
            st.write(hits or "No qualifying change found between consecutive months in the uploaded data.")
        elif not df.empty and re.search(r"recur|subscription", q, re.I):
            st.write("Recurring payments (not necessarily subscriptions):")
            st.write(data.recurring(df) or "None found with 3 or more months of data.")
        else:
            try:
                with st.spinner("Searching"):
                    text, hits = llm.answer(q, rag.Index(chunks), model)
                st.text(text)
                for i, h in enumerate(hits, 1):
                    with st.expander(f"[{i}] {h['source']}, page {h['page']}"): st.text(h["text"])
            except Exception as e:
                st.error(f"Provider request failed ({type(e).__name__}). Check key and model ID.")
with spend:
    if df.empty or data.monthly(df).empty: st.info("No spending data yet.")
    else:
        table = data.monthly(df)
        for cur in table:  # never add different currencies together
            fig, ax = plt.subplots(figsize=(7,3)); table[cur].plot.bar(ax=ax); ax.set_ylabel(cur)
            st.pyplot(fig); plt.close(fig)
with quality:
    if df.empty: st.info("No transactions yet.")
    else:
        st.caption("Duplicate: same date, merchant, amount, currency. Unusual: over 2x merchant median (3+ rows). Flags are not proof of fraud.")
        st.dataframe(df[df.duplicate | df.unusual | df.ambiguous_date]); st.write(data.changes(df))
with alerts:
    st.caption("Review each date against its source before relying on it.")
    st.dataframe(pd.DataFrame(rem)) if rem else st.info("No supported dates found.")
    if fields: st.subheader("Extracted fields"); st.dataframe(pd.DataFrame(fields))
with export:
    if df.empty and not rem: st.info("Nothing to export yet.")
    else:
        safe = df.copy()
        for c in safe.select_dtypes("object"):
            safe[c] = safe[c].map(lambda v: "'"+v if isinstance(v,str) and v[:1] in "=+-@" and c != "raw_amount" else v)
        if not df.empty: st.download_button("Cleaned transactions CSV", safe.to_csv(index=False), "transactions.csv")
        summary = "Spending by month\n" + (data.monthly(df).to_string() if not df.empty else "none")
        summary += "\n\nReminders\n" + "\n".join(f"{r['date']} {r['kind']} ({r['basis']}; {r['source']})" for r in rem)
        st.download_button("Summary", summary, "summary.txt")
