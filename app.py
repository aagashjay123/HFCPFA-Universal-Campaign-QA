import json
from datetime import datetime

import pandas as pd
import streamlit as st

from engine import analyze_creative, extract_document_text, run_universal_qa, score_report

st.set_page_config(page_title="Campaign Guardian", page_icon="✓", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
:root {--cg-green:#067A46;--cg-dark:#034F2D;--cg-mint:#EAF7F0;--cg-soft:#F7FBF8;--cg-border:#DDEAE2;}
.block-container {max-width:1480px;padding-top:1.25rem;padding-bottom:4rem;}
[data-testid="stSidebar"] {background:linear-gradient(180deg,#F4FBF7 0%,#ECF7F0 100%);border-right:1px solid #DCEBE2;}
[data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3 {color:#034F2D;}
.cg-hero {background:linear-gradient(125deg,#034F2D 0%,#067A46 58%,#16A866 100%);border-radius:24px;padding:2rem 2.25rem;color:white;box-shadow:0 16px 45px rgba(3,79,45,.20);margin-bottom:1.4rem;}
.cg-hero h1 {font-size:2.45rem;line-height:1.05;margin:0 0 .55rem;font-weight:800;letter-spacing:-.03em;}
.cg-hero p {font-size:1.05rem;margin:0;opacity:.92;max-width:850px;}
.cg-pill {display:inline-block;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.25);padding:.3rem .75rem;border-radius:999px;font-size:.78rem;font-weight:700;margin-bottom:.9rem;}
.cg-section {background:white;border:1px solid var(--cg-border);border-radius:18px;padding:1.15rem 1.25rem;margin:.75rem 0 1.1rem;box-shadow:0 5px 20px rgba(3,79,45,.045);}
.cg-title {font-size:1.08rem;font-weight:800;color:#034F2D;margin-bottom:.15rem;}
.cg-sub {font-size:.88rem;color:#5E7467;margin-bottom:.8rem;}
div[data-testid="stMetric"] {background:white;border:1px solid var(--cg-border);border-radius:16px;padding:.8rem 1rem;box-shadow:0 4px 16px rgba(3,79,45,.04);}
.stButton>button {border-radius:12px;min-height:2.85rem;font-weight:750;}
.stButton>button[kind="primary"] {background:#067A46;border-color:#067A46;}
.stButton>button[kind="primary"]:hover {background:#034F2D;border-color:#034F2D;}
[data-testid="stFileUploader"] {border:1px dashed #8ABBA0;border-radius:16px;padding:.35rem;background:#F8FCF9;}
.status-approved {background:#E5F7ED;color:#045B35;border:1px solid #A9DDBE;padding:.8rem 1rem;border-radius:14px;font-weight:800;}
.status-review {background:#FFF8E5;color:#755500;border:1px solid #F0D88D;padding:.8rem 1rem;border-radius:14px;font-weight:800;}
.status-stop {background:#FDECEC;color:#8A1C1C;border:1px solid #EDB9B9;padding:.8rem 1rem;border-radius:14px;font-weight:800;}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="cg-hero">
  <div class="cg-pill">HFCA GROWTH • CREATIVE QUALITY CONTROL</div>
  <h1>Campaign Guardian</h1>
  <p>A universal campaign QA workspace for HelloFresh, Chef’s Plate and Factor. Validate creative files, promotional codes, user-supplied terms, required copy, spelling, QR codes and landing-page destinations.</p>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("## Campaign setup")
    brand = st.selectbox("Brand", ["HelloFresh", "Chef's Plate", "Factor"])
    channel = st.selectbox("Campaign channel", ["Direct Mail", "Email", "Paid Social", "Organic Social", "Insert / Flyer", "Landing Page", "Out-of-Home", "Other"])
    language = st.selectbox("Language", ["English", "French"])
    campaign_name = st.text_input("Campaign name", placeholder="e.g., September BAU Acquisition")
    audience = st.text_input("Audience", placeholder="e.g., New customers, ROC, mixed")

    st.divider()
    st.markdown("### Archive details")
    years = list(range(datetime.now().year + 1, 2023, -1))
    year = st.selectbox("Year", years, index=1 if len(years) > 1 else 0)
    months = ["January","February","March","April","May","June","July","August","September","October","November","December"]
    month = st.selectbox("Month", months, index=datetime.now().month - 1)
    version = st.text_input("Creative / version", placeholder="e.g., V2 Control")
    st.caption(f"Archive label: {year} / {month}" + (f" / {version}" if version else ""))

if "promo_code_count" not in st.session_state:
    st.session_state.promo_code_count = 1

st.markdown('<div class="cg-section"><div class="cg-title">1. Upload campaign creatives</div><div class="cg-sub">Upload one or many campaign assets. This version is not tied to a Backer/GC structure.</div>', unsafe_allow_html=True)
uploaded_files = st.file_uploader("Creative files", type=["pdf", "png", "jpg", "jpeg", "webp", "txt", "docx"], accept_multiple_files=True, label_visibility="collapsed")
st.markdown('</div>', unsafe_allow_html=True)

st.markdown('<div class="cg-section"><div class="cg-title">2. Promotional codes</div><div class="cg-sub">Enter every code that should appear in the campaign. Add as many fields as needed.</div>', unsafe_allow_html=True)
code_values = []
for index in range(st.session_state.promo_code_count):
    c1, c2 = st.columns([9, 1])
    with c1:
        value = st.text_input(f"Promo code {index + 1}", key=f"promo_code_{index}", placeholder="Enter expected code", label_visibility="collapsed").strip().upper()
        if value:
            code_values.append(value)
    with c2:
        if st.session_state.promo_code_count > 1 and st.button("−", key=f"remove_code_{index}", help="Remove this code", use_container_width=True):
            for j in range(index, st.session_state.promo_code_count - 1):
                st.session_state[f"promo_code_{j}"] = st.session_state.get(f"promo_code_{j+1}", "")
            st.session_state.pop(f"promo_code_{st.session_state.promo_code_count-1}", None)
            st.session_state.promo_code_count -= 1
            st.rerun()
if st.button("＋ Add another code", use_container_width=False):
    st.session_state.promo_code_count += 1
    st.rerun()
st.markdown('</div>', unsafe_allow_html=True)

st.markdown('<div class="cg-section"><div class="cg-title">3. Approved offer and required copy</div><div class="cg-sub">Define the campaign promise and any wording that must appear exactly.</div>', unsafe_allow_html=True)
offer_summary = st.text_area("Offer summary", placeholder="Example: Get up to 11 free meals plus free shipping and Free Sides for Life.", height=90)
required_copy = st.text_area("Required phrases — one per line", placeholder="new customers only\none offer per household\ncancel at any time", height=120)
st.markdown('</div>', unsafe_allow_html=True)

st.markdown('<div class="cg-section"><div class="cg-title">4. Approved terms and conditions</div><div class="cg-sub">Paste the approved T&Cs or upload a PDF, DOCX or TXT reference file.</div>', unsafe_allow_html=True)
tnc_expected = st.toggle("This campaign asset must contain legal / T&C copy", value=True)
tnc_upload = st.file_uploader("Upload approved T&Cs", type=["pdf", "docx", "txt"], accept_multiple_files=False)
tnc_pasted = st.text_area("Paste approved T&Cs", placeholder="Paste the complete approved English or French terms here...", height=230)
tnc_text = tnc_pasted
if tnc_upload is not None:
    uploaded_tnc_text = extract_document_text(tnc_upload.getvalue(), tnc_upload.name)
    if uploaded_tnc_text.strip():
        tnc_text = (tnc_pasted + "\n" + uploaded_tnc_text).strip()
        st.success(f"Loaded reference copy from {tnc_upload.name} ({len(uploaded_tnc_text.split())} words).")
    else:
        st.warning("The uploaded T&C file did not contain readable text. Paste the copy into the field above.")
st.markdown('</div>', unsafe_allow_html=True)

st.markdown('<div class="cg-section"><div class="cg-title">5. QR code and landing page</div><div class="cg-sub">Optional for channels that use a QR code or approved destination URL.</div>', unsafe_allow_html=True)
qr_expected = st.toggle("A QR code is required", value=(channel in {"Direct Mail", "Insert / Flyer", "Out-of-Home"}))
expected_url = st.text_input("Approved destination URL", placeholder="https://hellofresh.ca/mail", disabled=not qr_expected)
st.caption("Tracking URLs are allowed. Campaign Guardian follows redirects and validates the final destination.")
st.markdown('</div>', unsafe_allow_html=True)

run = st.button("Run Campaign QA", type="primary", use_container_width=True, disabled=not uploaded_files)

if run and uploaded_files:
    with st.status("Running campaign QA...", expanded=True) as status_box:
        analyses = []
        for file in uploaded_files:
            st.write(f"Scanning **{file.name}**")
            analyses.append(analyze_creative(file.getvalue(), file.name))
        required_phrases = [line.strip() for line in required_copy.splitlines() if line.strip()]
        checks, evidence = run_universal_qa(
            analyses=analyses,
            brand=brand,
            language=language,
            promo_codes=list(dict.fromkeys(code_values)),
            tnc_text=tnc_text,
            required_phrases=required_phrases,
            offer_summary=offer_summary,
            qr_expected=qr_expected,
            expected_url=expected_url,
            tnc_expected=tnc_expected,
        )
        category_scores, total_score, release_status = score_report(checks)
        status_box.update(label="QA complete", state="complete", expanded=False)

    st.markdown("## Campaign QA Results")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Overall QA score", f"{total_score}/100")
    m2.metric("Files reviewed", len(analyses))
    m3.metric("Codes checked", len(code_values))
    m4.metric("Issues requiring action", sum(c["status"] != "PASS" for c in checks))

    css_class = "status-approved" if release_status == "APPROVED" else ("status-review" if release_status == "REVIEW REQUIRED" else "status-stop")
    st.markdown(f'<div class="{css_class}">Release recommendation: {release_status}</div>', unsafe_allow_html=True)

    st.markdown("### Category scorecard")
    score_df = pd.DataFrame([{"Category": k, "Score": v, "Status": "PASS" if v == 100 else ("REVIEW" if v >= 65 else "FAIL")} for k, v in category_scores.items()])
    st.dataframe(score_df, use_container_width=True, hide_index=True, column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d%%")})

    detail_df = pd.DataFrame(checks)
    order = {"FAIL": 0, "REVIEW": 1, "PASS": 2}
    detail_df["_order"] = detail_df["status"].map(order)
    detail_df = detail_df.sort_values(["_order", "category", "check"]).drop(columns="_order")

    fail_count = sum(c["status"] == "FAIL" for c in checks)
    review_count = sum(c["status"] == "REVIEW" for c in checks)
    tabs = st.tabs([f"Action items ({fail_count + review_count})", "All checks", "Creative evidence", "Audit export"])

    with tabs[0]:
        action_df = detail_df[detail_df["status"] != "PASS"]
        if action_df.empty:
            st.success("No action items were identified.")
        else:
            st.dataframe(action_df, use_container_width=True, hide_index=True, column_config={"details": st.column_config.TextColumn("Details", width="large")})

    with tabs[1]:
        st.dataframe(detail_df, use_container_width=True, hide_index=True, column_config={"details": st.column_config.TextColumn("Details", width="large")})

    with tabs[2]:
        file_rows = [{"File": a["file_name"], "Pages": a["page_count"], "Extracted words": a["word_count"], "QR codes": len(a["qr_urls"]), "Extraction note": a["extraction_warning"] or "—"} for a in analyses]
        st.dataframe(pd.DataFrame(file_rows), use_container_width=True, hide_index=True)
        if evidence.get("detected_qr_urls"):
            st.markdown("**Detected QR destinations**")
            for url in evidence["detected_qr_urls"]:
                st.code(url)
        if evidence.get("redirect_chain"):
            st.markdown("**Redirect chain**")
            for url in evidence["redirect_chain"]:
                st.code(url)
        for a in analyses:
            with st.expander(f"Extracted text — {a['file_name']}"):
                st.text((a.get("text") or "No selectable text extracted.")[:40000])

    with tabs[3]:
        metadata = {
            "campaign_name": campaign_name,
            "brand": brand,
            "channel": channel,
            "language": language,
            "audience": audience,
            "archive_year": year,
            "archive_month": month,
            "creative_version": version,
            "promo_codes": code_values,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "score": total_score,
            "release_status": release_status,
        }
        payload = {"metadata": metadata, "category_scores": category_scores, "evidence": evidence, "checks": checks}
        safe_name = "_".join(x for x in [str(year), month, campaign_name or brand, version] if x).replace(" ", "_")
        d1, d2 = st.columns(2)
        d1.download_button("Download CSV report", detail_df.to_csv(index=False).encode("utf-8"), file_name=f"{safe_name}_campaign_qa.csv", mime="text/csv", use_container_width=True)
        d2.download_button("Download JSON audit", json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"), file_name=f"{safe_name}_campaign_qa.json", mime="application/json", use_container_width=True)

st.markdown("---")
st.caption("Campaign Guardian supports HelloFresh, Chef’s Plate and Factor across campaign channels. Automated checks support—not replace—final human, brand and legal approval.")
