import re
from ..services.detection import detect_anomalies
from ..services.validation import validate_invoice

class FinanceTools:
    def __init__(self, store): self.store=store
    def run(self, request: str) -> dict:
        q=request.lower(); rows=self.store.list()
        if "anomal" in q or "flag" in q:
            return {"tool":"explain_anomalies","result":[{"id":r["id"],"flags":detect_anomalies(r,rows)} for r in rows]}
        if "valid" in q or "check" in q:
            return {"tool":"validate_invoice","result":[{"id":r["id"],"errors":validate_invoice(r)} for r in rows]}
        if "vendor" in q or "category" in q or "summar" in q:
            field="category" if "category" in q else "vendor_name"; sums={}
            for r in rows: sums[r.get(field) or "Unknown"]=sums.get(r.get(field) or "Unknown",0)+float(r.get("total_amount") or 0)
            return {"tool":"summarize_spending","result":sums}
        if any(w in q for w in ("total","sum","spend","how much")):
            nums=[float(x.get("total_amount") or 0) for x in rows]; return {"tool":"calculate_totals","result":{"invoice_count":len(rows),"total":round(sum(nums),2)}}
        match=re.search(r"(?:invoice|record)\s*(?:#|number)?\s*([A-Za-z0-9-]+)",request,re.I)
        found=[r for r in rows if match and (match.group(1).lower() in str(r.get("invoice_number","")).lower() or match.group(1)==str(r.get("id")))]
        if not found:
            term=request.lower().replace("find","").replace("search","").strip()
            found=[r for r in rows if term and term in str(r.get("vendor_name","")).lower()]
        return {"tool":"search_invoices","result":found[:25]}
    def stage(self, invoice_id: int, changes: dict): self.store.stage_correction(invoice_id,changes); return {"tool":"stage_correction","result":"Proposed correction queued for human review; no record changed."}
