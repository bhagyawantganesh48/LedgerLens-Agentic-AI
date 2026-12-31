import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from ledgerlens.services.extraction import parse_invoice_text
from ledgerlens.services.validation import validate_invoice, arithmetic_check
from ledgerlens.services.categorization import categorize_expense
from ledgerlens.services.detection import find_duplicates, detect_anomalies
from ledgerlens.database.store import InvoiceStore
from ledgerlens.agents.tools import FinanceTools
from ledgerlens.services.rag import answer_finance_question

def invoice(**kw):
    data={"vendor_name":"Northwind Cloud","invoice_number":"NW-42","invoice_date":"2025-01-02","subtotal":100,"tax_amount":8,"total_amount":108,"currency":"USD","category":"Software"}; data.update(kw); return data
def test_ocr_text_invoice_parsing():
    got=parse_invoice_text("Vendor: Northwind Cloud\nInvoice Number: NW-42\nInvoice Date: 2025-01-02\nSubtotal: $100.00\nTax: $8.00\nTotal: $108.00")
    assert got["vendor_name"]=="Northwind Cloud" and got["invoice_number"]=="NW-42" and got["total_amount"]==108
def test_required_validation():
    assert not validate_invoice(invoice())
    assert "Missing required field: vendor_name" in validate_invoice(invoice(vendor_name=None))
def test_arithmetic_check():
    assert arithmetic_check(invoice())["ok"] is True
    assert arithmetic_check(invoice(total_amount=105))["ok"] is False
def test_duplicate_detection():
    assert len(find_duplicates(invoice(),[dict(invoice(),id=7)]))==1
    assert find_duplicates(invoice(),[])==[]
def test_categorization():
    assert categorize_expense("Acme Cloud Hosting")=="Software"
    assert categorize_expense("Cornerstone Restaurant")=="Meals"
def test_anomaly_flags():
    codes={x["code"] for x in detect_anomalies(invoice(total_amount=0,invoice_date="2030-01-01"))}
    assert "nonpositive_total" in codes and "future_invoice_date" in codes
def test_null_vendor_is_safe_in_history_and_duplicates():
    row=invoice(vendor_name=None)
    assert detect_anomalies(row,[row])==[]
    assert find_duplicates(row,[dict(row,id=99)])==[]
def test_database_operations_and_audit():
    db=InvoiceStore(":memory:"); iid=db.add(invoice()); assert db.get(iid)["invoice_number"]=="NW-42"
    db.update(iid,{"total_amount":120}); assert db.get(iid)["total_amount"]==120
    assert any(x["action"]=="invoice_updated" for x in db.audit(iid))
def test_agent_tool_execution_and_stage_review():
    db=InvoiceStore(":memory:"); iid=db.add(invoice()); tool=FinanceTools(db)
    assert tool.run("calculate total spend")["result"]["total"]==108
    tool.stage(iid,{"total_amount":110}); assert db.get(iid)["total_amount"]==108 and db.reviews()[0]["status"]=="pending"
    db.decide_review(db.reviews()[0]["id"],True); assert db.get(iid)["total_amount"]==110
def test_agent_routes_vendor_spending_summary_before_total():
    db=InvoiceStore(":memory:"); db.add(invoice(vendor_name="CloudGrid Software",total_amount=200)); db.add(invoice(vendor_name="PaperCo Office",total_amount=50))
    result=FinanceTools(db).run("summarize spending by vendor")
    assert result["tool"]=="summarize_spending"
    assert result["result"]=={"CloudGrid Software":200.0,"PaperCo Office":50.0}
def test_batch_process_multiple_records():
    db=InvoiceStore(":memory:")
    for i in range(3): db.add(invoice(invoice_number=f"NW-{i}"))
    assert len(db.list())==3
def test_finance_assistant_total_vendor_category_invoice_and_duplicate_answers(tmp_path):
    records=[
        dict(invoice(vendor_name="CloudGrid Software",invoice_number="CG-9",total_amount=200,category="Software"),id=1,status="needs_review"),
        dict(invoice(vendor_name="PaperCo Office",invoice_number="PC-2",total_amount=50,category="Office supplies"),id=2,status="approved"),
        dict(invoice(vendor_name="PaperCo Office",invoice_number="PC-2",total_amount=50,category="Office supplies"),id=3,status="needs_review"),
    ]
    total=answer_finance_question("How much total spend?",records)
    assert "$300.00 USD" in total
    vendor=answer_finance_question("Summarize spend by vendor",records)
    assert "CloudGrid Software" in vendor and "$200.00 USD" in vendor
    category=answer_finance_question("Show spend by category",records)
    assert "Office supplies" in category and "$100.00 USD" in category
    specific=answer_finance_question("Tell me about CG-9",records)
    assert "CloudGrid Software" in specific and "CG-9" in specific
    flags=answer_finance_question("Explain duplicate and anomaly flags",records)
    assert "Possible duplicate" in flags and "PaperCo Office" in flags
def test_finance_assistant_retrieves_policy_and_has_useful_empty_answer(tmp_path):
    knowledge=tmp_path/"knowledge"; knowledge.mkdir()
    (knowledge/"expense_policy.txt").write_text("Travel expenses require receipts and manager review.")
    policy=answer_finance_question("What is the travel receipt policy?",[],knowledge)
    assert "require receipts" in policy
    empty=answer_finance_question("hello",[])
    assert "Try asking" in empty
