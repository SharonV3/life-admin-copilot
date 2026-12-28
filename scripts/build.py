from pathlib import Path
from reportlab.platypus import SimpleDocTemplate, Paragraph, Preformatted
from reportlab.lib.styles import getSampleStyleSheet
from xml.sax.saxutils import escape
root = Path(__file__).parent.parent
S = getSampleStyleSheet(); S["Code"].fontSize = 7; S["Code"].leftIndent = 0

def build(lines, out):
    story, code = [], None
    for line in lines:
        if line.startswith("```"):
            if code is None: code = []
            else: story.append(Preformatted("\n".join(code), S["Code"])); code = None
        elif code is not None: code.append(line)
        elif line.startswith("## "): story.append(Paragraph(escape(line[3:]), S["Heading2"]))
        elif line.startswith("# "): story.append(Paragraph(escape(line[2:]), S["Title"]))
        elif line: story.append(Paragraph(escape(line), S["BodyText"]))
    SimpleDocTemplate(str(out), leftMargin=48, rightMargin=48).build(story)

build((root/"docs/architecture-guide.md").read_text().splitlines(), root/"docs/architecture-guide.pdf")
build(["# Synthetic gadget insurance policy", "Insurer: Example Mutual (fictional)", "## 1. Screen cover",
       "This policy covers accidental screen damage once per policy year.", "## 2. Exclusions",
       "Theft is excluded."], root/"samples/policy.pdf")
build(["# Synthetic internet bill", "Provider: DemoNet", "Bill date: 2026-12-20", "Amount Due: INR 1500",
       "Due date: 2027-01-05"], root/"samples/internet_bill.pdf")
