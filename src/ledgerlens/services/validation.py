from decimal import Decimal, InvalidOperation
from typing import Any

REQUIRED_FIELDS = ("vendor_name", "invoice_number", "invoice_date", "total_amount", "currency")

def validate_invoice(data: dict[str, Any]) -> list[str]:
    errors = [f"Missing required field: {key}" for key in REQUIRED_FIELDS if data.get(key) in (None, "")]
    try:
        amount = Decimal(str(data.get("total_amount", "")))
        if amount < 0: errors.append("Total amount cannot be negative")
    except (InvalidOperation, ValueError):
        if data.get("total_amount") not in (None, ""): errors.append("Total amount must be numeric")
    return errors

def arithmetic_check(data: dict[str, Any], tolerance: float = 0.02) -> dict[str, Any]:
    try:
        subtotal = float(data["subtotal"]); tax = float(data.get("tax_amount", 0) or 0)
        total = float(data["total_amount"]); delta = round(subtotal + tax - total, 2)
        return {"ok": abs(delta) <= tolerance, "difference": delta, "explanation": "Subtotal plus tax matches total" if abs(delta) <= tolerance else f"Subtotal + tax differs from total by {delta:.2f}"}
    except (KeyError, TypeError, ValueError): return {"ok": None, "difference": None, "explanation": "Not enough numeric line-level data to check arithmetic"}
