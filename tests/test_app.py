from pathlib import Path
from streamlit.testing.v1 import AppTest
from copilot import docs
ROOT = Path(__file__).parent.parent

def test_main_flow():
    app = AppTest.from_file(str(ROOT/"app.py"), default_timeout=60)
    files = {}
    for n in ["transactions.csv", "internet_bill.pdf", "policy.pdf"]:
        raw = (ROOT/"samples"/n).read_bytes()
        files[n] = {"name": n, "raw": raw, "pages": None if n.endswith("csv") else docs.read_pages(n, raw)}
    app.session_state["files"] = files
    app.run()
    for q in ["Did my internet bill jump this month?", "When is this bill due?",
              "Does my policy cover screen damage?", "Which subscriptions recur?"]:
        app.text_input[0].set_value(q).run()
        assert not app.exception and not app.error
        shown = " ".join([t.value for t in app.text] + [j.value for j in app.json])
        print(q, shown[:160].replace("\n", " "))
