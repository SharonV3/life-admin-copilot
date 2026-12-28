"""Transaction normalisation and analytics."""
import io, re
import pandas as pd

ALIASES = {"date": ["date","txn date","transaction date","value date"],
 "merchant": ["merchant","description","narration","payee","details"],
 "amount": ["amount","amount (inr)"], "debit": ["debit","withdrawal","withdrawal amt."],
 "credit": ["credit","deposit","deposit amt."], "currency": ["currency"], "type": ["type","dr/cr"]}
CATS = {"internet":"fibre|fiber|broadband|internet","utilities":"electric|water|gas",
 "subscription":"netflix|spotify|prime|stream","food":"cafe|restaurant|swiggy|zomato|grocer","rent":"rent"}

def money(v):
    s = re.sub(r"(?i)rs\.?|inr|usd|eur|[₹$€,\s]", "", str(v))
    neg = s.startswith("(") and s.endswith(")")
    try: x = float(s.strip("()"))
    except ValueError: return float("nan")
    return -x if neg else x

def load_csv(raw: bytes, name: str, dayfirst=True):
    """Return (rows, problems). Spending is positive, money received negative."""
    df = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    cols = {c.strip().lower(): c for c in df.columns}
    found = {k: cols[a] for k, v in ALIASES.items() for a in v if a in cols}
    if not {"date","merchant"} <= found.keys() or not {"amount","debit"} & found.keys():
        raise ValueError("CSV needs date, merchant/narration and amount or debit columns")
    get = lambda k: df[found[k]] if k in found else pd.Series("", index=df.index)
    if "amount" in found:
        amt = get("amount").map(money)
        amt = amt.where(~get("type").str.lower().str.startswith("cr"), -amt.abs())
    else:
        debit, credit = get("debit").map(money), get("credit").map(money)
        amt = debit.fillna(-credit)
    fmt = lambda s: "%Y-%m-%d" if re.match(r"\d{4}-", s) else None
    date = get("date").str.strip().map(lambda s: pd.to_datetime(
        s, format=fmt(s), dayfirst=dayfirst and not fmt(s), errors="coerce"))
    merchant = get("merchant").str.strip().str.replace(r"\s+", " ", regex=True)
    cat = merchant.map(lambda m: next((c for c, p in CATS.items() if re.search(p, m, re.I)), "other"))
    out = pd.DataFrame({"date": pd.to_datetime(date), "merchant": merchant, "amount": amt,
        "currency": get("currency").str.upper().replace("", "UNKNOWN"), "category": cat,
        "raw_date": get("date"), "raw_amount": get("amount" if "amount" in found else "debit"),
        "ambiguous_date": get("date").str.match(r"^(0?[1-9]|1[0-2])[/-](0?[1-9]|1[0-2])[/-]"),
        "source": name, "row": df.index + 2})
    bad = out.date.isna() | out.amount.isna() | (out.merchant == "")
    problems = [f"{name} row {r}: unreadable date, amount or merchant; skipped" for r in out[bad].row]
    return out[~bad].reset_index(drop=True), problems

def flag(df, ratio=2.0):
    """Flags only; nothing is deleted."""
    df = df.copy()
    key = [df.date, df.merchant.str.lower(), df.amount, df.currency]
    df["duplicate"] = df.groupby(key)["row"].transform("size") > 1
    g = df.groupby([df.merchant.str.lower(), df.currency]).amount
    df["unusual"] = (g.transform("size") >= 3) & (df.amount > ratio * g.transform("median"))
    return df

def monthly(df):
    d = df[df.amount > 0]
    return d.groupby([d.date.dt.strftime("%Y-%m").rename("month"), "currency"]).amount.sum().unstack(fill_value=0)

def changes(df, threshold=0.25):
    """Consecutive-calendar-month changes per merchant and currency."""
    out = []
    d = df[df.amount > 0]
    for (m, cur), g in d.groupby(["merchant","currency"]):
        s = g.groupby(g.date.dt.to_period("M")).amount.sum().sort_index()
        for prev, now in zip(s.index, s.index[1:]):
            pct = s[now] / s[prev] - 1
            if (now - prev).n == 1 and abs(pct) >= threshold:
                rows = g[g.date.dt.to_period("M").isin([prev, now])]
                out.append({"merchant": m, "currency": cur, "month": str(now), "from": s[prev], "to": s[now],
                    "pct": round(pct*100, 1), "evidence": [f"{r.source} row {r.row}" for r in rows.itertuples()]})
    return out

def recurring(df):
    """Same merchant in 3+ months with amounts within 10% of the median."""
    out = []
    for (m, cur), g in df[df.amount > 0].groupby(["merchant","currency"]):
        med = g.amount.median()
        if g.date.dt.to_period("M").nunique() >= 3 and ((g.amount - med).abs() <= .1*med).all():
            out.append({"merchant": m, "currency": cur, "typical": med,
                "evidence": [f"{r.source} row {r.row}" for r in g.itertuples()]})
    return out
