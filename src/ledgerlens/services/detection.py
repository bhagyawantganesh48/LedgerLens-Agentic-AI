from datetime import date
from .validation import arithmetic_check

def _text(value) -> str:
    return "" if value is None else str(value).strip()

def find_duplicates(invoice: dict, existing: list[dict]) -> list[dict]:
    out=[]
    for row in existing:
        row_vendor=_text(row.get("vendor_name")).casefold(); invoice_vendor=_text(invoice.get("vendor_name")).casefold()
        row_number=_text(row.get("invoice_number")).casefold(); invoice_number=_text(invoice.get("invoice_number")).casefold()
        exact = bool(row_vendor and invoice_vendor and row_number and invoice_number and row_number == invoice_number and row_vendor == invoice_vendor)
        near = bool(row_vendor and invoice_vendor and row_vendor == invoice_vendor and str(row.get("total_amount")) == str(invoice.get("total_amount")) and row.get("invoice_date") == invoice.get("invoice_date"))
        if exact or near: out.append({"invoice_id": row.get("id"), "reason": "same vendor and invoice number" if exact else "same vendor, date, and amount"})
    return out

def detect_anomalies(invoice: dict, history: list[dict] | None = None) -> list[dict]:
    flags=[]
    if not invoice.get("invoice_number"): flags.append({"code":"missing_invoice_number","severity":"high","explanation":"Invoice number is missing."})
    try:
        amount=float(invoice.get("total_amount", 0))
        if amount <= 0: flags.append({"code":"nonpositive_total","severity":"high","explanation":"Total is zero or negative."})
    except (ValueError, TypeError): flags.append({"code":"invalid_total","severity":"high","explanation":"Total amount is not numeric."}); amount=0
    check=arithmetic_check(invoice)
    if check["ok"] is False: flags.append({"code":"arithmetic_mismatch","severity":"medium","explanation":check["explanation"]})
    if invoice.get("invoice_date"):
        try:
            d=date.fromisoformat(str(invoice["invoice_date"])[:10])
            if d > date.today(): flags.append({"code":"future_invoice_date","severity":"medium","explanation":"Invoice date is in the future."})
        except ValueError: flags.append({"code":"invalid_invoice_date","severity":"medium","explanation":"Invoice date could not be parsed as ISO date."})
    amounts=[]
    vendor=_text(invoice.get("vendor_name")).casefold()
    for row in history or []:
        if vendor and _text(row.get("vendor_name")).casefold()==vendor:
            try: amounts.append(float(row.get("total_amount")))
            except (ValueError,TypeError): pass
    if len(amounts)>=3:
        avg=sum(amounts)/len(amounts)
        if avg and amount > avg*3: flags.append({"code":"vendor_amount_spike","severity":"medium","explanation":f"Amount is over 3x the vendor's historical average ({avg:.2f}). Review context."})
    return flags
