import json, re, os
from .categorization import categorize_expense
from .validation import validate_invoice

def extract_text(content: bytes, filename: str) -> str:
    ext=os.path.splitext(filename.lower())[1]
    if ext==".pdf":
        try:
            import fitz
            doc=fitz.open(stream=content,filetype="pdf"); text="\n".join(p.get_text() for p in doc)
            if text.strip(): return text
            try:
                import pytesseract
                from PIL import Image
                import io
                return "\n".join(pytesseract.image_to_string(Image.open(io.BytesIO(p.get_pixmap().tobytes("png")))) for p in doc)
            except Exception: return ""
        except Exception as e: raise ValueError("Could not read PDF") from e
    if ext in {".png",".jpg",".jpeg",".tif",".tiff",".bmp"}:
        try:
            from PIL import Image
            import pytesseract, io
            return pytesseract.image_to_string(Image.open(io.BytesIO(content)))
        except Exception as e: raise RuntimeError("Image OCR needs Pillow, pytesseract, and the Tesseract binary") from e
    raise ValueError("Unsupported file type. Upload PDF, PNG, JPG, TIFF, or BMP.")

def parse_invoice_text(text: str) -> dict:
    def find(pattern):
        m=re.search(pattern,text,re.I|re.M); return m.group(1).strip() if m else None
    vendor=find(r"(?:vendor|supplier|from)\s*[:#-]\s*([^\n]+)")
    number=find(r"(?:invoice\s*(?:number|no\.?|#))\s*[:#-]?\s*([A-Z0-9-]+)")
    dt=find(r"(?:invoice\s*date|date)\s*[:#-]?\s*(\d{4}-\d{2}-\d{2})")
    total=find(r"\b(?:grand\s*total|total\s*due|total)\b\s*[:$ ]+\$?\s*([\d,]+\.\d{2})")
    subtotal=find(r"subtotal\s*[:$ ]+\$?\s*([\d,]+\.\d{2})")
    tax=find(r"(?:tax|vat)\s*[:$ ]+\$?\s*([\d,]+\.\d{2})")
    def num(v): return float(v.replace(",","")) if v else None
    result={"vendor_name":vendor,"invoice_number":number,"invoice_date":dt,"total_amount":num(total),"subtotal":num(subtotal),"tax_amount":num(tax),"currency":"USD","category":categorize_expense(vendor or "",text[:1000]),"validation_errors":[]}
    result["validation_errors"]=validate_invoice(result); return result

def extract_with_groq(text: str) -> dict:
    key=os.getenv("GROQ_API_KEY")
    if not key:
        try:
            import streamlit as st
            key=st.secrets.get("GROQ_API_KEY")
        except Exception:
            key=None
    if not key: raise RuntimeError("GROQ_API_KEY is not configured")
    try:
        from openai import OpenAI
        client=OpenAI(api_key=key,base_url=os.getenv("GROQ_BASE_URL","https://api.groq.com/openai/v1"))
        response=client.chat.completions.create(model=os.getenv("GROQ_MODEL","llama-3.3-70b-versatile"),temperature=0,response_format={"type":"json_object"},messages=[{"role":"system","content":"Extract invoice fields as JSON. Keys: vendor_name, invoice_number, invoice_date, due_date, subtotal, tax_amount, total_amount, currency. Use null when unknown. Do not infer authenticity."},{"role":"user","content":text[:20000]}])
        return json.loads(response.choices[0].message.content)
    except Exception as e: raise RuntimeError("Groq extraction failed; check credentials and model configuration") from e
