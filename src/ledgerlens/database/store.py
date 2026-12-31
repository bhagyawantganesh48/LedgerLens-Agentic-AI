import json, os, sqlite3
from pathlib import Path
from datetime import datetime, timezone
import uuid
DEFAULT_DB = os.getenv("LEDGERLENS_DB_PATH", "data/ledgerlens.sqlite3")
class InvoiceStore:
    def __init__(self, path: str = DEFAULT_DB):
        self.path=path
        self._memory_uri=f"file:ledgerlens-{uuid.uuid4().hex}?mode=memory&cache=shared" if path == ":memory:" else None
        self._keeper=sqlite3.connect(self._memory_uri,uri=True) if self._memory_uri else None
        if path != ":memory:": Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._init()
    def connect(self):
        db=sqlite3.connect(self._memory_uri,uri=True) if self._memory_uri else sqlite3.connect(self.path); db.row_factory=sqlite3.Row; return db
    def _init(self):
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, vendor_name TEXT, invoice_number TEXT, invoice_date TEXT, due_date TEXT, subtotal REAL, tax_amount REAL, total_amount REAL, currency TEXT, category TEXT, status TEXT DEFAULT 'needs_review', source_name TEXT, raw_text TEXT, data_json TEXT, created_at TEXT); CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, invoice_id INTEGER, action TEXT, details TEXT, created_at TEXT); CREATE TABLE IF NOT EXISTS review_queue(id INTEGER PRIMARY KEY, invoice_id INTEGER, proposed_json TEXT, status TEXT DEFAULT 'pending', created_at TEXT);''')
    def add(self, data: dict, source_name="", raw_text="") -> int:
        with self.connect() as db:
            cur=db.execute("INSERT INTO invoices(vendor_name,invoice_number,invoice_date,due_date,subtotal,tax_amount,total_amount,currency,category,status,source_name,raw_text,data_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(data.get("vendor_name"),data.get("invoice_number"),data.get("invoice_date"),data.get("due_date"),data.get("subtotal"),data.get("tax_amount"),data.get("total_amount"),data.get("currency","USD"),data.get("category","Other"),data.get("status","needs_review"),source_name,raw_text,json.dumps(data),datetime.now(timezone.utc).isoformat()))
            iid=cur.lastrowid; db.execute("INSERT INTO audit_log(invoice_id,action,details,created_at) VALUES(?,?,?,?)",(iid,"invoice_created",json.dumps({"source":source_name}),datetime.now(timezone.utc).isoformat())); return iid
    def list(self):
        with self.connect() as db: return [dict(r) for r in db.execute("SELECT * FROM invoices ORDER BY created_at DESC")]
    def get(self, invoice_id):
        with self.connect() as db:
            r=db.execute("SELECT * FROM invoices WHERE id=?",(invoice_id,)).fetchone(); return dict(r) if r else None
    def update(self, invoice_id, changes: dict):
        old=self.get(invoice_id)
        if not old: raise KeyError(invoice_id)
        data=json.loads(old["data_json"] or "{}"); data.update(changes)
        allowed={k:data.get(k) for k in ["vendor_name","invoice_number","invoice_date","due_date","subtotal","tax_amount","total_amount","currency","category","status"]}
        with self.connect() as db:
            db.execute("UPDATE invoices SET vendor_name=:vendor_name,invoice_number=:invoice_number,invoice_date=:invoice_date,due_date=:due_date,subtotal=:subtotal,tax_amount=:tax_amount,total_amount=:total_amount,currency=:currency,category=:category,status=:status,data_json=:data_json WHERE id=:id",{**allowed,"id":invoice_id,"data_json":json.dumps(data)})
            db.execute("INSERT INTO audit_log(invoice_id,action,details,created_at) VALUES(?,?,?,?)",(invoice_id,"invoice_updated",json.dumps(changes),datetime.now(timezone.utc).isoformat()))
    def stage_correction(self, invoice_id, changes):
        with self.connect() as db:
            db.execute("INSERT INTO review_queue(invoice_id,proposed_json,created_at) VALUES(?,?,?)",(invoice_id,json.dumps(changes),datetime.now(timezone.utc).isoformat()))
            db.execute("INSERT INTO audit_log(invoice_id,action,details,created_at) VALUES(?,?,?,?)",(invoice_id,"correction_staged",json.dumps(changes),datetime.now(timezone.utc).isoformat()))
    def reviews(self):
        with self.connect() as db: return [dict(r) for r in db.execute("SELECT * FROM review_queue ORDER BY created_at DESC")]
    def decide_review(self, review_id, approve):
        with self.connect() as db:
            row=db.execute("SELECT * FROM review_queue WHERE id=?",(review_id,)).fetchone()
            if not row: raise KeyError(review_id)
            if approve:
                self.update(row["invoice_id"],json.loads(row["proposed_json"]))
            db.execute("UPDATE review_queue SET status=? WHERE id=?",("approved" if approve else "rejected",review_id))
    def audit(self, invoice_id=None):
        with self.connect() as db:
            q="SELECT * FROM audit_log"+(" WHERE invoice_id=?" if invoice_id is not None else "")+" ORDER BY id DESC"
            return [dict(r) for r in db.execute(q, (invoice_id,) if invoice_id is not None else ())]
