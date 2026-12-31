"""Local, evidence-grounded finance question answering.

This module deliberately works without network access or model credentials. It
retrieves invoice rows and policy text, then answers supported finance intents
with deterministic calculations instead of inventing facts.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from .detection import detect_anomalies, find_duplicates

_STOP={"what","which","when","where","who","how","much","many","is","are","was","were","the","a","an","of","for","to","in","on","by","did","do","does","we","our","show","tell","me","please","about","all","this","that","with","and","or","invoice","invoices","record","records"}

def _tokens(text: str) -> set[str]:
    return {x for x in re.findall(r"[a-z0-9][a-z0-9_-]*",text.lower()) if len(x)>1 and x not in _STOP}

def _amount(row: dict[str, Any]) -> float | None:
    try: return float(row.get("total_amount"))
    except (TypeError,ValueError): return None

def _currency(row: dict[str, Any]) -> str:
    return str(row.get("currency") or "Unspecified")

def _money(value: float, currency: str) -> str:
    return f"{currency} {value:,.2f}" if currency != "USD" else f"${value:,.2f} USD"

def _key(row: dict[str, Any], field: str) -> str:
    value=row.get(field)
    return str(value).strip() if value not in (None, "") else "Unknown"

def _invoice_label(row: dict[str, Any]) -> str:
    return f"{_key(row,'vendor_name')} · invoice {_key(row,'invoice_number')} (record #{row.get('id','?')})"

def _group_totals(rows: list[dict[str, Any]], field: str) -> dict[str, dict[str,float]]:
    grouped: dict[str,dict[str,float]]=defaultdict(lambda:defaultdict(float))
    for row in rows:
        amount=_amount(row)
        if amount is not None: grouped[_key(row,field)][_currency(row)]+=amount
    return grouped

def _summary(rows: list[dict[str, Any]], field: str, label: str) -> str:
    if not rows: return "I couldn't find invoices to summarize. Upload invoice records first."
    grouped=_group_totals(rows,field)
    if not grouped: return "I found invoice records, but none has a usable total amount."
    lines=[]
    ordered=sorted(grouped.items(),key=lambda item:sum(item[1].values()),reverse=True)
    for name, currencies in ordered:
        amounts=", ".join(_money(v,c) for c,v in sorted(currencies.items()))
        lines.append(f"• {name}: {amounts}")
    return f"Spend by {label} ({len(rows)} invoice record(s); currencies kept separate):\n"+"\n".join(lines)

def _total(rows: list[dict[str, Any]]) -> str:
    totals=defaultdict(float); count=0
    for row in rows:
        amount=_amount(row)
        if amount is not None: totals[_currency(row)]+=amount; count+=1
    if not count: return f"There are {len(rows)} invoice record(s), but none has a usable total amount."
    parts=", ".join(_money(value,currency) for currency,value in sorted(totals.items()))
    return f"Total recorded spend across {count} invoice(s): {parts}."

def _policy_hits(question: str, docs_dir: str | Path) -> list[str]:
    q=_tokens(question)
    if not q: return []
    root=Path(docs_dir)
    if not root.exists(): return []
    hits=[]
    for path in root.glob("*.txt"):
        try: text=path.read_text(encoding="utf-8",errors="ignore")
        except OSError: continue
        chunks=[chunk.strip() for chunk in re.split(r"\n\s*\n",text) if chunk.strip()]
        for chunk in chunks:
            words=_tokens(chunk); overlap=len(q & words)
            if overlap: hits.append((overlap/max(1,len(q)),path.name,chunk[:1000]))
    hits.sort(key=lambda x:x[0],reverse=True)
    return [f"{name}: {chunk}" for _,name,chunk in hits[:4]]

def answer_finance_question(question: str, invoices: list[dict], docs_dir="data/knowledge") -> str:
    """Answer common finance questions using retrieved records and calculations."""
    q=question.strip(); ql=q.casefold()
    if not q: return "Ask about invoice totals, vendor or category spend, a specific invoice, or anomaly flags."

    # Match exact invoice numbers first, including questions without the word invoice.
    numbered=[]
    for row in invoices:
        number=_key(row,"invoice_number")
        if number!="Unknown" and re.search(rf"(?<![a-z0-9]){re.escape(number.casefold())}(?![a-z0-9])",ql): numbered.append(row)
    if not numbered:
        m=re.search(r"(?:invoice|record)\s*(?:number|no\.?|#)?\s*([a-z0-9][a-z0-9_-]+)",ql)
        if m:
            term=m.group(1)
            numbered=[r for r in invoices if term in _key(r,"invoice_number").casefold() or term==str(r.get("id"))]
    if numbered:
        details=[]
        for row in numbered[:10]:
            amount=_amount(row); fields=[_invoice_label(row),f"date {_key(row,'invoice_date')}",f"status {_key(row,'status')}",f"category {_key(row,'category')}"]
            if amount is not None: fields.append(f"total {_money(amount,_currency(row))}")
            if row.get("due_date"): fields.append(f"due {_key(row,'due_date')}")
            details.append(" · ".join(fields))
        return "Invoice record(s) found:\n"+"\n".join(f"• {x}" for x in details)

    if any(word in ql for word in ("anomal", "duplicate", "flag", "outlier", "mismatch")):
        flagged=[]
        for row in invoices:
            flags=detect_anomalies(row,invoices)
            others=[candidate for candidate in invoices if candidate.get("id")!=row.get("id")]
            duplicates=find_duplicates(row,others)
            flags.extend({"severity":"medium","explanation":f"Possible duplicate of record #{item.get('invoice_id')}: {item['reason']}"} for item in duplicates)
            if flags: flagged.append((row,flags))
        if not flagged: return "I checked the invoice records and found no automated anomaly flags. These checks do not establish authenticity or fraud."
        lines=[]
        for row,flags in flagged:
            explanations="; ".join(f"{flag['severity']}: {flag['explanation']}" for flag in flags)
            lines.append(f"• {_invoice_label(row)} — {explanations}")
        return f"Automated review flags for {len(flagged)} record(s):\n"+"\n".join(lines)+"\n\nThese are review signals only; they do not establish authenticity or fraud."

    wants_category="categor" in ql or "class" in ql
    wants_vendor="vendor" in ql or "supplier" in ql
    wants_group=any(word in ql for word in ("by ","breakdown","summar","compare","top "))
    if wants_category and wants_group: return _summary(invoices,"category","category")
    if wants_vendor and wants_group: return _summary(invoices,"vendor_name","vendor")

    # If a vendor name is present in the question, answer for that vendor.
    vendors={_key(row,"vendor_name").casefold():_key(row,"vendor_name") for row in invoices if _key(row,"vendor_name")!="Unknown"}
    matched_vendors=[(folded,name) for folded,name in vendors.items() if folded in ql]
    if matched_vendors:
        _,name=max(matched_vendors,key=lambda pair:len(pair[0]))
        selected=[r for r in invoices if _key(r,"vendor_name").casefold()==name.casefold()]
        if any(word in ql for word in ("spend","spent","total","amount","paid","cost")):
            return f"{name}: "+_total(selected)
        return "Matching invoices for "+name+":\n"+"\n".join(f"• {_invoice_label(r)} — {_money(_amount(r),_currency(r)) if _amount(r) is not None else 'total unavailable'}" for r in selected[:15])

    if "how many" in ql or "count" in ql or "number of invoice" in ql:
        return f"There are {len(invoices)} invoice record(s) in the ledger."
    if any(word in ql for word in ("total","spend","spent","sum","paid","cost","how much")):
        return _total(invoices)

    qtokens=_tokens(q)
    ranked=[]
    for row in invoices:
        searchable=" ".join(str(row.get(k) or "") for k in ("vendor_name","invoice_number","invoice_date","due_date","category","status","currency"))
        overlap=qtokens & _tokens(searchable)
        if overlap: ranked.append((len(overlap)/max(1,len(qtokens)),row))
    ranked.sort(key=lambda item:item[0],reverse=True)
    if ranked:
        matches=[row for _,row in ranked[:10]]
        return "I found these relevant invoice records:\n"+"\n".join(f"• {_invoice_label(row)} — {_money(_amount(row),_currency(row)) if _amount(row) is not None else 'total unavailable'}" for row in matches)
    policies=_policy_hits(q,docs_dir)
    if policies: return "Relevant finance policy text:\n"+"\n".join(f"• {item}" for item in policies)
    return "I couldn't find evidence for that question in the current invoice records or policy files. Try asking for total spend, spend by vendor/category, an invoice number, or anomaly flags."
