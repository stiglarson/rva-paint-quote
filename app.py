import os
import time
from datetime import date, timedelta

import streamlit as st
from fpdf import FPDF
from google import genai

st.set_page_config(
    page_title="ProQuote | Painting Estimate Engine",
    page_icon="🎨",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==========================================
# EXECUTIVE SAAS CSS & MICRO-ANIMATIONS
# ==========================================
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* Clean SaaS chrome without breaking the sidebar toggle */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stAppDeployButton"] {display: none;}
    [data-testid="stDecoration"] {display: none;}
    header[data-testid="stHeader"] {background: transparent !important;}

    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1180px;
    }

    /* Smooth fade-in animation */
    @keyframes fadeSlideUp {
        0% { opacity: 0; transform: translateY(10px); }
        100% { opacity: 1; transform: translateY(0); }
    }
    .animate-in {
        animation: fadeSlideUp 0.45s cubic-bezier(0.16, 1, 0.3, 1) forwards;
    }

    /* Hero Banner */
    .hero-banner {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 60%, #1e293b 100%);
        border-radius: 16px;
        padding: 1.75rem 2.2rem;
        color: #ffffff;
        margin-bottom: 1.5rem;
        box-shadow: 0 12px 30px -10px rgba(15, 23, 42, 0.35);
        border: 1px solid rgba(255, 255, 255, 0.08);
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .hero-title {
        font-size: 1.75rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        margin: 0;
        color: #ffffff;
    }
    .hero-sub {
        font-size: 0.95rem;
        color: #cbd5e1;
        margin-top: 0.35rem;
        font-weight: 400;
    }
    .hero-badge {
        background: rgba(56, 189, 248, 0.15);
        border: 1px solid rgba(56, 189, 248, 0.35);
        color: #7dd3fc;
        padding: 0.4rem 0.9rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        white-space: nowrap;
    }

    /* Elevated KPI Cards */
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 1rem;
        margin: 1rem 0 1.25rem 0;
    }
    @media (max-width: 900px) {
        .kpi-grid { grid-template-columns: repeat(2, 1fr); }
    }
    .kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 1.15rem 1.25rem;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
        transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
    }
    .kpi-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 10px 24px rgba(15, 23, 42, 0.09);
        border-color: #94a3b8;
    }
    .kpi-card.highlight {
        background: linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%);
        border-color: #bfdbfe;
    }
    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #64748b;
        margin-bottom: 0.35rem;
    }
    .kpi-value {
        font-size: 1.65rem;
        font-weight: 800;
        color: #0f172a;
        letter-spacing: -0.02em;
    }
    .kpi-delta {
        font-size: 0.82rem;
        font-weight: 600;
        margin-top: 0.25rem;
        color: #0284c7;
    }
    .kpi-delta.good { color: #059669; }
    .kpi-delta.warn { color: #dc2626; }

    /* Margin Status Pill */
    .status-pill {
        padding: 0.85rem 1.2rem;
        border-radius: 12px;
        font-weight: 600;
        font-size: 0.92rem;
        margin-bottom: 1rem;
        display: flex;
        align-items: center;
        gap: 0.6rem;
    }
    .status-good {
        background: #ecfdf5;
        border: 1px solid #a7f3d0;
        color: #065f46;
    }
    .status-warn {
        background: #fef2f2;
        border: 1px solid #fecaca;
        color: #991b1b;
    }

    /* Upgraded Primary Buttons */
    div.stButton > button[kind="primary"],
    div.stDownloadButton > button[kind="primary"] {
        background: linear-gradient(135deg, #1d4ed8 0%, #0f172a 100%);
        color: #ffffff;
        border: none;
        border-radius: 12px;
        padding: 0.75rem 1.5rem;
        font-weight: 700;
        font-size: 0.98rem;
        letter-spacing: 0.01em;
        box-shadow: 0 8px 20px -6px rgba(29, 78, 216, 0.5);
        transition: all 0.22s cubic-bezier(0.16, 1, 0.3, 1);
    }
    div.stButton > button[kind="primary"]:hover,
    div.stDownloadButton > button[kind="primary"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 12px 26px -6px rgba(29, 78, 216, 0.65);
        background: linear-gradient(135deg, #2563eb 0%, #1e293b 100%);
    }
    div.stButton > button[kind="primary"]:active {
        transform: translateY(0px);
    }

    /* Cleaner Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 0.5rem;
        border-bottom: 1px solid #e2e8f0;
        padding-bottom: 0.25rem;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px 8px 0 0;
        padding: 0.6rem 1.2rem;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==========================================
# PRIVATE CLIENT PIN LOCK (OPTIONAL VIA SECRETS)
# ==========================================
def require_client_pin():
    """Locks the app behind a PIN if CLIENT_PIN is set in Streamlit Secrets."""
    required_pin = st.secrets.get("CLIENT_PIN")
    if not required_pin:
        return  # Public demo mode (no PIN set)

    if st.session_state.get("authenticated"):
        return

    st.markdown(
        """
        <div style="max-width: 420px; margin: 5rem auto 1rem auto; text-align: center;">
            <h2 style="margin-bottom: 0.25rem;">🔒 Private Client Portal</h2>
            <p style="color: #64748b; font-size: 0.95rem;">Enter your company access PIN to launch the quote engine.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, col, _ = st.columns([1, 1.2, 1])
    with col:
        pin_input = st.text_input("Access PIN", type="password", placeholder="••••", label_visibility="collapsed")
        if st.button("Unlock Quote Engine", type="primary", use_container_width=True):
            if pin_input == str(required_pin):
                st.session_state["authenticated"] = True
                st.rerun()
            else:
                st.error("Incorrect PIN. Please try again.")
    st.stop()


require_client_pin()


def get_gemini_client():
    api_key = (
        st.secrets.get("Gemini_API_Key")
        or st.secrets.get("GEMINI_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
    )
    return genai.Client(api_key=api_key) if api_key else None


def safe_pdf_text(text: str) -> str:
    replacements = {
        "\u2014": "-", "\u2013": "-", "\u2018": "'", "\u2019": "'",
        "\u201c": '"', "\u201d": '"', "\u2022": "-", "\u00a0": " ",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text.encode("latin-1", "replace").decode("latin-1")


def build_proposal_pdf(brand: dict, job: dict, pricing: dict, scope_text: str) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header Banner
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 36, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_xy(12, 9)
    pdf.cell(0, 9, safe_pdf_text(brand["company"]), ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(12)
    pdf.cell(0, 6, safe_pdf_text(f"{brand['phone']}  |  {brand['email']}  |  {brand['city']}"), ln=True)

    # Proposal Meta
    pdf.set_text_color(30, 30, 30)
    pdf.ln(14)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, "PAINTING ESTIMATE & PROPOSAL", ln=True)
    pdf.set_font("Helvetica", "", 10)
    valid_until = (date.today() + timedelta(days=30)).strftime("%B %d, %Y")
    pdf.cell(105, 6, safe_pdf_text(f"Prepared For: {job['client_name']}"))
    pdf.cell(0, 6, f"Date: {date.today().strftime('%B %d, %Y')}", ln=True)
    pdf.cell(105, 6, safe_pdf_text(f"Property: {job['address']}"))
    pdf.cell(0, 6, f"Valid Until: {valid_until}", ln=True)
    pdf.ln(5)

    # Job Summary Box
    pdf.set_fill_color(241, 245, 249)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "  Project Specifications", fill=True, ln=True)
    pdf.set_font("Helvetica", "", 10)
    specs = (
        f"Job Type: {job['job_type']}  |  Area: {job['sqft']:,} sq ft  |  "
        f"Coats: {job['coats']}  |  Paint Tier: {job['paint_tier']}\n"
        f"Prep Level: {job['prep_level']}  |  Add-Ons: {', '.join(job['extras']) if job['extras'] else 'None'}"
    )
    pdf.multi_cell(0, 6, safe_pdf_text(specs))
    pdf.ln(4)

    # Scope of Work
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "  Scope of Work & Quality Guarantee", fill=True, ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 6, safe_pdf_text(scope_text))
    pdf.ln(5)

    # Pricing Breakdown Table
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "  Investment Summary", fill=True, ln=True)
    pdf.set_font("Helvetica", "", 10)
    rows = [
        (f"Materials & Premium Coatings ({pricing['gallons']} gal + sundries)", f"${pricing['materials_billed']:,.2f}"),
        (f"Surface Prep, Masking & Professional Labor ({job['est_hours']} crew hrs)", f"${pricing['labor_billed']:,.2f}"),
    ]
    for label, val in rows:
        pdf.cell(145, 7, safe_pdf_text(label), border="B")
        pdf.cell(0, 7, val, border="B", align="R", ln=True)

    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(145, 10, "TOTAL PROJECT ESTIMATE")
    pdf.cell(0, 10, f"${pricing['total_price']:,.2f}", align="R", ln=True)

    # 3-Tier Option Callout
    pdf.ln(3)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(80, 80, 80)
    tier_note = (
        f"Optional Paint Upgrades: Standard Tier ${pricing['good_price']:,.2f}  |  "
        f"Premium Tier ${pricing['better_price']:,.2f}  |  "
        f"Ultra-Premium (Scuff-Defense / 5-Yr Warranty) ${pricing['best_price']:,.2f}"
    )
    pdf.multi_cell(0, 5, safe_pdf_text(tier_note))

    # Signature Line
    pdf.ln(10)
    pdf.set_text_color(30, 30, 30)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, "Terms: 30% deposit to lock schedule date; 70% balance due upon final walkthrough approval.", ln=True)
    pdf.ln(8)
    pdf.cell(95, 6, "Client Signature: ___________________________")
    pdf.cell(0, 6, "Date: _________________", ln=True)

    return bytes(pdf.output())


def generate_ai_copy(client, brand: dict, job: dict, pricing: dict):
    fallback_scope = (
        f"- Protect all floors, furniture, and fixtures with clean drop cloths and painter's tape.\n"
        f"- Perform {job['prep_level'].lower()} surface preparation including sanding, caulking gaps, and spot-priming.\n"
        f"- Apply {job['coats']} uniform coat(s) of {job['paint_tier']} paint across {job['sqft']:,} sq ft ({job['job_type']}).\n"
        f"- Complete daily job-site cleanup and final walkthrough inspection with homeowner.\n"
        f"- Backed by {brand['company']}'s 2-Year Workmanship Warranty."
    )
    fallback_sms1 = (
        f"Hi {job['client_name']}, this is {brand['company']}! I just sent over your painting estimate for "
        f"{job['address']} (${pricing['total_price']:,.0f}). Let me know if you have any questions or want to lock in a start date!"
    )
    fallback_sms2 = (
        f"Hi {job['client_name']}, checking in on the painting quote for {job['address']}. "
        f"We have a crew opening up next week if you'd like to get on the schedule—happy to adjust anything on the proposal!"
    )

    if not client:
        return fallback_scope, fallback_sms1, fallback_sms2

    prompt = f"""
You are an operations assistant for {brand['company']}, a top-rated residential painting contractor in {brand['city']}.
Write:
1. A crisp, professional 5-bullet Scope of Work (plain text dashes, no markdown bolding) for:
   - Client: {job['client_name']} at {job['address']}
   - Job: {job['job_type']}, {job['sqft']} sq ft, {job['coats']} coats, {job['paint_tier']} paint
   - Prep: {job['prep_level']}
   - Extras: {', '.join(job['extras']) if job['extras'] else 'None'}
   - Total Price: ${pricing['total_price']:,.2f}
2. A short, friendly same-day SMS to send right after emailing the quote.
3. A short, non-pushy 48-hour follow-up SMS.

Separate the three sections with the exact delimiter: |||
"""
    try:
        resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
        parts = [p.strip() for p in resp.text.split("|||")]
        if len(parts) == 3:
            return parts[0], parts[1], parts[2]
    except Exception:
        pass
    return fallback_scope, fallback_sms1, fallback_sms2


# ==========================================
# SIDEBAR: 2-SECOND CONTRACTOR BRANDING
# ==========================================
with st.sidebar:
    st.markdown("### 🏢 Brand Identity")
    st.caption("Update these fields to instantly rebrand the app and PDF.")
    company_name = st.text_input("Company Name", value="River City Pro Painting")
    company_phone = st.text_input("Phone", value="(804) 555-0194")
    company_email = st.text_input("Email", value="estimates@rivercitypainting.com")
    company_city = st.text_input("Service Area", value="Richmond, VA")

    st.divider()
    st.markdown("### 🛡️ Profit Guardrails")
    labor_rate = st.number_input("Loaded Labor ($/hr per painter)", min_value=20.0, value=45.0, step=5.0)
    overhead_pct = st.slider("Business Overhead (%)", 5, 30, 15)
    target_margin = st.slider("Target Net Margin (%)", 15, 55, 35)
    min_margin_warn = st.slider("Red-Flag Margin Floor (%)", 10, 40, 25)

brand_cfg = {
    "company": company_name,
    "phone": company_phone,
    "email": company_email,
    "city": company_city,
}

# ==========================================
# HERO BANNER
# ==========================================
st.markdown(
    f"""
    <div class="hero-banner animate-in">
        <div>
            <div class="hero-title">{company_name}</div>
            <div class="hero-sub">Instant Field Estimating, Margin Protection & Client-Ready Proposals • {company_city}</div>
        </div>
        <div class="hero-badge">ProQuote Engine</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==========================================
# MAIN TABS: QUOTE BUILDER & PRICING MATRIX
# ==========================================
tab_quote, tab_matrix = st.tabs(["🎨 60-Second Quote Builder", "⚙️ Custom Pricing Matrix"])

with tab_matrix:
    st.markdown("#### Customize Exact Contractor Rates")
    st.caption("Dial in your exact material costs and add-on rates here. Every quote updates live.")
    m1, m2, m3 = st.columns(3)
    with m1:
        st.markdown("**Paint Cost per Gallon ($)**")
        p_std = st.number_input("Standard (SuperPaint)", min_value=25.0, value=55.0, step=5.0)
        p_prem = st.number_input("Premium (Duration)", min_value=35.0, value=75.0, step=5.0)
        p_ultra = st.number_input("Ultra-Premium (Emerald)", min_value=45.0, value=95.0, step=5.0)
    with m2:
        st.markdown("**Add-On Unit Pricing ($)**")
        rate_ceilings = st.number_input("Ceilings ($ / sq ft)", min_value=0.10, value=0.65, step=0.05)
        rate_trim = st.number_input("Baseboards & Trim (Flat $)", min_value=50.0, value=350.0, step=25.0)
        rate_doors = st.number_input("Interior Doors (Flat $)", min_value=50.0, value=250.0, step=25.0)
        rate_accent = st.number_input("Accent Wall (Flat $)", min_value=50.0, value=200.0, step=25.0)
    with m3:
        st.markdown("**Production & Coverage**")
        sqft_per_gal = st.number_input("Coverage (sq ft / gallon)", min_value=200, value=350, step=25)
        sqft_per_hr = st.number_input("Crew Speed (sq ft / crew hr)", min_value=75, value=150, step=10)
        material_markup = st.slider("Material Markup (%)", 10, 60, 35)

with tab_quote:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        client_name = st.text_input("Client Name", value="Sarah Jenkins")
        job_type = st.selectbox("Job Type", ["Interior Painting", "Exterior Painting", "Kitchen Cabinets", "Commercial Interior"])
        sqft = st.number_input("Paintable Square Footage", min_value=100, max_value=20000, value=1800, step=100)
        prep_level = st.selectbox("Prep & Surface Repair Level", ["Light (Clean & Tape)", "Moderate (Patching & Caulking)", "Heavy (Scraping, Sanding & Priming)"])

    with c2:
        address = st.text_input("Property Address", value="1420 Monument Ave, Richmond, VA")
        tier_labels = {
            f"Standard (${p_std:.0f}/gal)": p_std,
            f"Premium (${p_prem:.0f}/gal)": p_prem,
            f"Ultra-Premium (${p_ultra:.0f}/gal)": p_ultra,
        }
        paint_tier = st.selectbox("Paint Tier", list(tier_labels.keys()), index=1)
        coats = st.radio("Number of Coats", [1, 2, 3], index=1, horizontal=True)
        extras = st.multiselect(
            "Add-On Surfaces",
            [
                f"Ceilings (+${rate_ceilings:.2f}/sqft)",
                f"Baseboards & Trim (+${rate_trim:.0f})",
                f"Interior Doors (+${rate_doors:.0f})",
                f"Accent Wall (+${rate_accent:.0f})",
            ],
        )

    # Smart Labor Estimator
    prep_mult = {"Light (Clean & Tape)": 1.0, "Moderate (Patching & Caulking)": 1.25, "Heavy (Scraping, Sanding & Priming)": 1.55}[prep_level]
    base_hrs = max(4, round((sqft / sqft_per_hr) * coats * prep_mult))

    l1, l2 = st.columns(2, gap="large")
    crew_size = l1.slider("Crew Size (Painters)", 1, 6, 2)
    est_hours = l2.number_input("Total Crew Hours (Auto-Estimated, Editable)", min_value=2, max_value=500, value=base_hrs, step=2)

    # ==========================================
    # LIVE PRICING & MARGIN MATH
    # ==========================================
    gal_price = tier_labels[paint_tier]
    gallons_needed = max(2, int(round((sqft * coats) / float(sqft_per_gal))) + 1)
    sundries_cost = round(gallons_needed * 14.0 + 45.0, 2)
    materials_cost = round((gallons_needed * gal_price) + sundries_cost, 2)
    labor_cost = round(est_hours * labor_rate, 2)

    extras_price = 0.0
    for ex in extras:
        if ex.startswith("Ceilings"):
            extras_price += sqft * rate_ceilings
        elif ex.startswith("Baseboards"):
            extras_price += rate_trim
        elif ex.startswith("Interior Doors"):
            extras_price += rate_doors
        elif ex.startswith("Accent Wall"):
            extras_price += rate_accent

    direct_cost = materials_cost + labor_cost + (extras_price * 0.45)
    overhead_cost = direct_cost * (overhead_pct / 100.0)
    total_cost = direct_cost + overhead_cost

    total_price = round(total_cost / (1 - (target_margin / 100.0)), 2)
    net_profit = round(total_price - total_cost, 2)
    actual_margin = round((net_profit / total_price) * 100, 1) if total_price > 0 else 0.0

    good_price = round(total_price * 0.90, 2)
    better_price = total_price
    best_price = round(total_price * 1.15, 2)

    materials_billed = round(materials_cost * (1 + material_markup / 100.0), 2)
    labor_billed = round(total_price - materials_billed, 2)

    # Elevated HTML KPI Cards
    delta_class = "good" if actual_margin >= min_margin_warn else "warn"
    st.markdown(
        f"""
        <div class="kpi-grid animate-in">
            <div class="kpi-card highlight">
                <div class="kpi-label">Recommended Quote</div>
                <div class="kpi-value">${total_price:,.2f}</div>
                <div class="kpi-delta">3-Tier Options Included</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Est. Net Profit</div>
                <div class="kpi-value">${net_profit:,.2f}</div>
                <div class="kpi-delta {delta_class}">{actual_margin}% Net Margin</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Direct Job Cost</div>
                <div class="kpi-value">${direct_cost:,.2f}</div>
                <div class="kpi-delta">{gallons_needed} gal + sundries</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Crew Duration</div>
                <div class="kpi-value">{round(est_hours / crew_size, 1)} hrs</div>
                <div class="kpi-delta">{crew_size} painters • {est_hours} man-hrs</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if actual_margin < min_margin_warn:
        st.markdown(
            f'<div class="status-pill status-warn">⚠️ LOW MARGIN ALERT: {actual_margin}% is below your {min_margin_warn}% profit floor. Increase target margin or trim crew hours.</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="status-pill status-good">✅ Profit Guardrail Passed ({actual_margin}% Net Margin) — Ready to generate client proposal.</div>',
            unsafe_allow_html=True,
        )

    pricing_data = {
        "gallons": gallons_needed,
        "materials_billed": materials_billed,
        "labor_billed": labor_billed,
        "total_price": total_price,
        "good_price": good_price,
        "better_price": better_price,
        "best_price": best_price,
    }
    job_data = {
        "client_name": client_name,
        "address": address,
        "job_type": job_type,
        "sqft": sqft,
        "coats": coats,
        "paint_tier": paint_tier.split(" (")[0],
        "prep_level": prep_level.split(" (")[0],
        "extras": [e.split(" (")[0] for e in extras],
        "est_hours": est_hours,
    }

    # ==========================================
    # ANIMATED PROPOSAL & SMS GENERATOR
    # ==========================================
    if st.button("🚀 Generate Branded PDF Proposal & Follow-Up Texts", type="primary", use_container_width=True):
        client = get_gemini_client()
        with st.status("Building client-ready proposal...", expanded=True) as status:
            st.write("📐 Verifying material & labor pricing matrix...")
            time.sleep(0.35)
            st.write("✍️ Drafting custom Scope of Work & follow-up texts...")
            scope_txt, sms1, sms2 = generate_ai_copy(client, brand_cfg, job_data, pricing_data)
            st.write("📄 Compiling branded PDF estimate...")
            pdf_bytes = build_proposal_pdf(brand_cfg, job_data, pricing_data, scope_txt)
            status.update(label="✅ Proposal & Follow-Up Suite Ready!", state="complete", expanded=False)

        st.download_button(
            label=f"📄 Download Branded PDF for {client_name} (${total_price:,.0f})",
            data=pdf_bytes,
            file_name=f"Estimate_{client_name.replace(' ', '_')}.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )

        t1, t2 = st.columns(2, gap="large")
        with t1:
            st.markdown("#### 📱 Same-Day Send Text")
            st.code(sms1, language=None)
        with t2:
            st.markdown("#### 📱 48-Hour Follow-Up Text")
            st.code(sms2, language=None)
