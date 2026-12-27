import os
from datetime import date, timedelta

import streamlit as st
from fpdf import FPDF
from google import genai

st.set_page_config(
    page_title="60-Second Painting Quote Engine",
    page_icon="🎨",
    layout="wide",
)


def get_gemini_client():
    api_key = (
        st.secrets.get("Gemini_API_Key")
        or st.secrets.get("GEMINI_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
    )
    return genai.Client(api_key=api_key) if api_key else None


def safe_pdf_text(text: str) -> str:
    """Strip/replace non-Latin1 characters so FPDF default fonts never crash."""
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
    pdf.set_fill_color(24, 54, 96)
    pdf.rect(0, 0, 210, 34, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_xy(12, 8)
    pdf.cell(0, 9, safe_pdf_text(brand["company"]), ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(12)
    pdf.cell(0, 6, safe_pdf_text(f"{brand['phone']}  |  {brand['email']}  |  {brand['city']}"), ln=True)

    # Proposal Meta
    pdf.set_text_color(30, 30, 30)
    pdf.ln(12)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, "PAINTING ESTIMATE & PROPOSAL", ln=True)
    pdf.set_font("Helvetica", "", 10)
    valid_until = (date.today() + timedelta(days=30)).strftime("%B %d, %Y")
    pdf.cell(100, 6, safe_pdf_text(f"Prepared For: {job['client_name']}"))
    pdf.cell(0, 6, f"Date: {date.today().strftime('%B %d, %Y')}", ln=True)
    pdf.cell(100, 6, safe_pdf_text(f"Property: {job['address']}"))
    pdf.cell(0, 6, f"Valid Until: {valid_until}", ln=True)
    pdf.ln(5)

    # Job Summary Box
    pdf.set_fill_color(242, 245, 250)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 8, "  Project Specifications", fill=True, ln=True)
    pdf.set_font("Helvetica", "", 10)
    specs = (
        f"Job Type: {job['job_type']}  |  Area: {job['sqft']:,} sq ft  |  "
        f"Coats: {job['coats']}  |  Paint Tier: {job['paint_tier']}\n"
        f"Prep Level: {job['prep_level']}  |  Extras: {', '.join(job['extras']) if job['extras'] else 'None'}"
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
        f"Hi {job['client_name']}, this is {brand['company']}! I just emailed over your painting estimate for "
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
    st.header("🏢 Contractor Settings")
    st.caption("Edit these to rebrand the app & PDF for any prospect in 2 seconds.")
    company_name = st.text_input("Company Name", value="River City Pro Painting")
    company_phone = st.text_input("Phone", value="(804) 555-0194")
    company_email = st.text_input("Email", value="estimates@rivercitypainting.com")
    company_city = st.text_input("Service Area", value="Richmond, VA")

    st.divider()
    st.subheader("💰 Pricing Guardrails")
    labor_rate = st.number_input("Loaded Labor Cost ($/hr per painter)", min_value=20.0, value=45.0, step=5.0)
    overhead_pct = st.slider("Business Overhead (%)", 5, 30, 15)
    target_margin = st.slider("Target Net Profit Margin (%)", 15, 55, 35)
    min_margin_warn = st.slider("Red-Flag Margin Floor (%)", 10, 40, 25)

brand_cfg = {
    "company": company_name,
    "phone": company_phone,
    "email": company_email,
    "city": company_city,
}

# ==========================================
# MAIN INTERFACE: 60-SECOND QUOTE FORM
# ==========================================
st.title(f"🎨 {company_name} — 60-Second Quote Engine")
st.caption("Plug in job specs on-site → check profit margin → download a client-ready PDF proposal in under a minute.")

c1, c2 = st.columns(2)
with c1:
    client_name = st.text_input("Client Name", value="Sarah Jenkins")
    job_type = st.selectbox("Job Type", ["Interior Painting", "Exterior Painting", "Kitchen Cabinets", "Commercial Interior"])
    sqft = st.number_input("Paintable Square Footage", min_value=100, max_value=20000, value=1800, step=100)
    prep_level = st.selectbox("Prep & Surface Repair Level", ["Light (Clean & Tape)", "Moderate (Patching & Caulking)", "Heavy (Scraping, Sanding & Priming)"])

with c2:
    address = st.text_input("Property Address", value="1420 Monument Ave, Richmond, VA")
    paint_tier = st.selectbox(
        "Paint Tier",
        [
            "Standard (Sherwin-Williams SuperPaint - $55/gal)",
            "Premium (Sherwin-Williams Duration - $75/gal)",
            "Ultra-Premium (Sherwin-Williams Emerald - $95/gal)",
        ],
        index=1,
    )
    coats = st.radio("Number of Coats", [1, 2, 3], index=1, horizontal=True)
    extras = st.multiselect(
        "Add-On Surfaces",
        ["Ceilings (+$0.65/sqft)", "Baseboards & Trim (+$350)", "Interior Doors (+$250)", "Accent Wall (+$200)"],
    )

# Smart Labor Estimator (editable by contractor)
prep_mult = {"Light (Clean & Tape)": 1.0, "Moderate (Patching & Caulking)": 1.25, "Heavy (Scraping, Sanding & Priming)": 1.55}[prep_level]
base_hrs = max(4, round((sqft / 150) * coats * prep_mult))
st.divider()
l1, l2 = st.columns(2)
crew_size = l1.slider("Crew Size (Painters)", 1, 6, 2)
est_hours = l2.number_input("Total Crew Hours (Auto-Estimated, Editable)", min_value=2, max_value=500, value=base_hrs, step=2)

# ==========================================
# INSTANT PRICING & MARGIN ENGINE
# ==========================================
gal_cost_map = {
    "Standard (Sherwin-Williams SuperPaint - $55/gal)": 55.0,
    "Premium (Sherwin-Williams Duration - $75/gal)": 75.0,
    "Ultra-Premium (Sherwin-Williams Emerald - $95/gal)": 95.0,
}
gal_price = gal_cost_map[paint_tier]
gallons_needed = max(2, int(round((sqft * coats) / 350.0)) + 1)
sundries_cost = round(gallons_needed * 14.0 + 45.0, 2)
materials_cost = round((gallons_needed * gal_price) + sundries_cost, 2)

labor_cost = round(est_hours * labor_rate, 2)

extras_price = 0.0
if "Ceilings (+$0.65/sqft)" in extras:
    extras_price += sqft * 0.65
if "Baseboards & Trim (+$350)" in extras:
    extras_price += 350.0
if "Interior Doors (+$250)" in extras:
    extras_price += 250.0
if "Accent Wall (+$200)" in extras:
    extras_price += 200.0

direct_cost = materials_cost + labor_cost + (extras_price * 0.45)
overhead_cost = direct_cost * (overhead_pct / 100.0)
total_cost = direct_cost + overhead_cost

# Target Price from Margin
total_price = round(total_cost / (1 - (target_margin / 100.0)), 2)
net_profit = round(total_price - total_cost, 2)
actual_margin = round((net_profit / total_price) * 100, 1) if total_price > 0 else 0.0

# 3-Tier Good / Better / Best Pricing
good_price = round(total_price * 0.90, 2)
better_price = total_price
best_price = round(total_price * 1.15, 2)

# Customer-facing billed split
materials_billed = round(materials_cost * 1.35, 2)
labor_billed = round(total_price - materials_billed, 2)

# Display Live KPIs
st.subheader("📊 Instant Job Profitability Check")
k1, k2, k3, k4 = st.columns(4)
k1.metric("Recommended Quote", f"${total_price:,.2f}")
k2.metric("Est. Net Profit", f"${net_profit:,.2f}", f"{actual_margin}% Margin")
k3.metric("Direct Job Cost", f"${direct_cost:,.2f}", f"{gallons_needed} gal paint")
k4.metric("Crew Duration", f"{round(est_hours / crew_size, 1)} hrs", f"{crew_size} painters")

if actual_margin < min_margin_warn:
    st.error(f"⚠️ LOW MARGIN ALERT: {actual_margin}% is below your {min_margin_warn}% floor. Raise price or reduce crew hours.")
else:
    st.success(f"✅ Healthy Margin ({actual_margin}%) — Ready to send to client.")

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
# 1-CLICK PROPOSAL & FOLLOW-UP SMS GENERATOR
# ==========================================
st.divider()
if st.button("🚀 Generate Branded PDF Proposal & Follow-Up Texts", type="primary", use_container_width=True):
    client = get_gemini_client()
    with st.spinner("Writing Scope of Work, building PDF proposal & drafting follow-up texts..."):
        scope_txt, sms1, sms2 = generate_ai_copy(client, brand_cfg, job_data, pricing_data)
        pdf_bytes = build_proposal_pdf(brand_cfg, job_data, pricing_data, scope_txt)

    st.download_button(
        label=f"📄 Download Proposal PDF for {client_name} (${total_price:,.0f})",
        data=pdf_bytes,
        file_name=f"Estimate_{client_name.replace(' ', '_')}.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
    )

    t1, t2 = st.columns(2)
    with t1:
        st.markdown("#### 📱 Same-Day Send Text (Copy-Paste)")
        st.code(sms1, language=None)
    with t2:
        st.markdown("#### 📱 48-Hour Follow-Up Text (Copy-Paste)")
        st.code(sms2, language=None)
