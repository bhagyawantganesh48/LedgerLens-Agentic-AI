import sys, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/"src"))
import pandas as pd
import plotly.express as px
import streamlit as st
from ledgerlens.database.store import InvoiceStore
from ledgerlens.services.extraction import extract_text, parse_invoice_text, extract_with_groq
from ledgerlens.services.categorization import categorize_expense
from ledgerlens.services.detection import detect_anomalies, find_duplicates
from ledgerlens.services.validation import validate_invoice
from ledgerlens.services.rag import answer_finance_question
from ledgerlens.agents.tools import FinanceTools

st.set_page_config(page_title="LedgerLens", page_icon="◈", layout="wide")
PLOT_COLORS=["#0F766E","#38A89D","#A3C9A8","#E7B66A","#587A72","#D98B72","#8B9DA8"]
px.defaults.template="plotly_white"
px.defaults.color_discrete_sequence=PLOT_COLORS
st.markdown("""<style>
.stApp{background:#F3F6F2;color:#18312F}.block-container{padding-top:1.5rem;max-width:1500px}
[data-testid='stSidebar']{background:#123C36}[data-testid='stSidebar'] *{color:#F2F7F3}
[data-testid='stMetric']{background:#FFFFFF;border:1px solid #DCE7DF;border-radius:14px;padding:12px}
[data-testid='stMetricLabel']{color:#58766E}[data-testid='stMetricValue']{color:#123C36}
h1,h2,h3{letter-spacing:-.03em;color:#18312F}.stButton button{border-radius:8px;font-weight:600;border-color:#0F766E}
.stButton button[kind='primary']{background:#0F766E;color:white}.stButton button:hover{border-color:#0B5B55;color:#0B5B55}
[data-testid='stDataFrame']{border:1px solid #DCE7DF;border-radius:12px;overflow:hidden}
[data-testid='stFileUploader']{background:#FFFFFF;border:1px dashed #A9C4B5;border-radius:12px;padding:8px}
[data-testid='stAlert']{border-radius:10px}
</style>""",unsafe_allow_html=True)
@st.cache_resource
def store(): return InvoiceStore()
db=store(); rows=db.list()
with st.sidebar:
    st.markdown("# ◈ LedgerLens"); st.caption("Finance operations workspace")
    page=st.radio("Workspace",["Overview","Invoices","Upload & process","Review queue","Finance Assistant","Agent workspace","Reports & audit","n8n workflows"],label_visibility="collapsed")
    st.divider(); st.caption("Local-first • Human reviewed")
def money(v):
    try:return f"${float(v or 0):,.2f}"
    except:return "—"
if page=="Overview":
    st.title("Finance overview"); st.caption("A clear view of your invoice pipeline and spend.")
    df=pd.DataFrame(rows); total=sum(float(r.get("total_amount") or 0) for r in rows); needs=sum(r.get("status")=="needs_review" for r in rows); flagged=sum(bool(detect_anomalies(r,rows)) for r in rows)
    a,b,c,d=st.columns(4)
    for col,label,value in zip((a,b,c,d),("Invoices processed","Recorded spend","Needs review","Invoices flagged"),(str(len(rows)),money(total),str(needs),str(flagged))): col.metric(label,value)
    if df.empty: st.info("No invoice records yet. Upload one or more documents to start your ledger.")
    else:
        chart_df=df.assign(
            _amount=pd.to_numeric(df["total_amount"],errors="coerce").fillna(0.0),
            _category=df["category"].fillna("Other").replace("","Other"),
            _vendor=df["vendor_name"].fillna("Unknown").replace("","Unknown"),
        )
        left,right=st.columns(2)
        cats=chart_df.groupby("_category",dropna=False)["_amount"].sum().reset_index()
        vendors=(chart_df.groupby("_vendor",dropna=False)["_amount"].sum()
                 .sort_values(ascending=False).head(8).rename_axis("_vendor").reset_index(name="_amount"))
        with left: st.subheader("Spend by category"); st.plotly_chart(px.pie(cats,names="_category",values="_amount",hole=.55),use_container_width=True)
        with right: st.subheader("Top vendors"); st.plotly_chart(px.bar(vendors,x="_amount",y="_vendor",orientation="h",labels={"_amount":"Spend","_vendor":"Vendor"}),use_container_width=True)
        st.subheader("Recent invoices"); st.dataframe(df[["id","vendor_name","invoice_number","invoice_date","total_amount","currency","category","status"]].head(10),use_container_width=True,hide_index=True)
elif page=="Invoices":
    st.title("Invoice records"); st.caption("Search, inspect, and correct the normalized invoice ledger.")
    if rows:
        df=pd.DataFrame(rows); q=st.text_input("Search vendor, invoice number, or category")
        if q: df=df[df.astype(str).apply(lambda x:x.str.contains(q,case=False,na=False)).any(axis=1)]
        st.dataframe(df[["id","vendor_name","invoice_number","invoice_date","total_amount","currency","category","status","source_name"]],use_container_width=True,hide_index=True)
        iid=st.selectbox("Open invoice detail",[r["id"] for r in rows],format_func=lambda i:f"#{i} · {db.get(i)['vendor_name']} · {db.get(i)['invoice_number']}"); record=db.get(iid); st.json(json.loads(record["data_json"] or "{}")); st.markdown("**Explainable flags**"); st.write(detect_anomalies(record,rows) or "No automated flags")
        with st.expander("Correct record"):
            with st.form("edit"):
                vendor=st.text_input("Vendor",record["vendor_name"] or ""); number=st.text_input("Invoice number",record["invoice_number"] or ""); amount=st.number_input("Total",value=float(record["total_amount"] or 0),min_value=0.0)
                if st.form_submit_button("Save correction"): db.update(iid,{"vendor_name":vendor,"invoice_number":number,"total_amount":amount}); st.success("Record updated and logged."); st.rerun()
    else: st.info("No records yet. Process a document from Upload & process.")
elif page=="Upload & process":
    st.title("Upload & process invoices"); st.caption("PDF and image files are processed locally. Optional Groq extraction can improve field capture.")
    files=st.file_uploader("Choose invoice files",type=["pdf","png","jpg","jpeg","tif","tiff","bmp"],accept_multiple_files=True); use_ai=st.checkbox("Use Groq AI extraction when GROQ_API_KEY is configured",value=False)
    if st.button("Process batch",type="primary",disabled=not files):
        progress=st.progress(0); outcomes=[]
        for i,f in enumerate(files):
            try:
                content=f.getvalue()
                if len(content)>20*1024*1024: raise ValueError("File exceeds 20 MB limit")
                text=extract_text(content,f.name); data=extract_with_groq(text) if use_ai else parse_invoice_text(text); data["category"]=data.get("category") or categorize_expense(data.get("vendor_name") or "",text[:1000]); data["validation_errors"]=validate_invoice(data); dups=find_duplicates(data,db.list()); flags=detect_anomalies(data,db.list()); iid=db.add(data,f.name,text[:20000]); outcomes.append({"file":f.name,"id":iid,"validation":data["validation_errors"],"duplicates":dups,"flags":flags})
            except Exception as e: outcomes.append({"file":f.name,"error":str(e)})
            progress.progress((i+1)/len(files))
        st.session_state["batch_outcomes"]=outcomes
    for outcome in st.session_state.get("batch_outcomes",[]): st.write(outcome)
    st.warning("Automated flags are review signals only. They do not determine authenticity or authorize payment.")
elif page=="Review queue":
    st.title("Human review queue"); pending=[r for r in db.reviews() if r["status"]=="pending"]
    if not pending: st.info("Nothing waiting for review.")
    for item in pending:
        changes=json.loads(item["proposed_json"]); inv=db.get(item["invoice_id"])
        with st.expander(f"Proposed update · #{inv['id']} {inv['vendor_name']}"):
            st.write({"current":json.loads(inv["data_json"] or "{}"),"proposed":changes}); col1,col2=st.columns(2)
            if col1.button("Approve correction",key=f"approve{item['id']}"): db.decide_review(item["id"],True); st.rerun()
            if col2.button("Reject",key=f"reject{item['id']}"): db.decide_review(item["id"],False); st.rerun()
elif page=="Finance Assistant":
    st.title("Finance Assistant")
    st.caption("Ask about invoice totals, vendors, categories, individual invoice numbers, duplicate candidates, and anomaly flags. Answers use local invoice data and policy text under data/knowledge/.")
    header_left,header_right=st.columns([5,1])
    with header_left: st.caption("Example: ‘What is total spend by vendor?’ or ‘Explain anomaly flags for invoice CG-1005.’")
    with header_right:
        if st.button("Clear chat"):
            st.session_state["chat"]=[]
            st.rerun()
    for m in st.session_state.get("chat",[]): st.chat_message(m["role"]).write(m["content"])
    q=st.chat_input("Ask about invoices, vendors, or spending")
    if q: st.session_state.setdefault("chat",[]).append({"role":"user","content":q}); st.session_state["chat"].append({"role":"assistant","content":answer_finance_question(q,db.list())}); st.rerun()
elif page=="Agent workspace":
    st.title("Agentic AI workspace"); st.caption("Deterministic tools with visible tool selection. Proposed corrections remain pending human approval.")
    request=st.text_input("What would you like the agent to do?",placeholder="Summarize vendor spending, check invoice INV-104, or explain anomalies")
    if st.button("Run tool") and request:
        result=FinanceTools(db).run(request); st.markdown(f"**Selected tool:** `{result['tool']}`"); st.json(result["result"]); st.info("Tool activity is shown above. Findings are informational and never authorize a payment.")
    st.subheader("Stage a proposed correction")
    if rows:
        with st.form("stage"):
            iid=st.selectbox("Invoice ID",[r["id"] for r in rows]); field=st.selectbox("Field",["vendor_name","invoice_number","invoice_date","total_amount","category"]); value=st.text_input("Proposed value")
            if st.form_submit_button("Send to human review"):
                try: value=float(value) if field=="total_amount" else value; FinanceTools(db).stage(iid,{field:value}); st.success("Staged for review; invoice unchanged.")
                except Exception as e: st.error(str(e))
elif page=="Reports & audit":
    st.title("Reports & audit trail")
    if rows:
        df=pd.DataFrame(rows); st.dataframe(df,use_container_width=True,hide_index=True); st.download_button("Download invoice CSV",df.to_csv(index=False),"ledgerlens-invoices.csv","text/csv"); audit=pd.DataFrame(db.audit()); st.subheader("Audit events"); st.dataframe(audit,use_container_width=True,hide_index=True); st.download_button("Download audit CSV",audit.to_csv(index=False),"ledgerlens-audit.csv","text/csv")
    else: st.info("Reports appear after invoice processing.")
elif page=="n8n workflows":
    st.title("n8n workflow integration"); st.caption("Download and import workflow templates, then set credentials and endpoint values in n8n.")
    for path in sorted(Path("workflows").glob("*.json")): st.download_button(f"Download {path.name}",path.read_bytes(),path.name,"application/json",key=path.name)
    st.markdown("Templates demonstrate webhook intake and human review notifications. Configure the webhook URL, authentication, and LedgerLens endpoint in your n8n instance before activation.")
