"""All-Trades 60-Second Job Quote Engine (White-Label Edition).

Single-file drop-in replacement for the RVA Painting Quote app.py.
Supports 8 local contractor trades out of the box (Painting, Landscaping & Lawn,
Pressure Washing, Drywall & Interior, Roofing & Gutters, Fencing & Decking,
Flooring & Tile, and Handyman / Custom Trade) with:
  - PIN-protected client portal (configured via Streamlit Secrets)
  - 3-tier Good / Better / Best pricing matrix + editable Custom Pricing Matrix
  - Margin guardrails (Target %, Hard Floor %, Overhead %, Min Job, Deposit %)
  - Branded fpdf2 PDF proposal export
  - AI Scope Builder & Follow-Up SMS automation (google-genai Interactions API,
    with instant zero-key template fallback so demos always work)
  - White-label JSON config import/export + saved quote CSV log

Deploy free on Streamlit Community Cloud ($0 budget).
Optional Secrets (.streamlit/secrets.toml or Streamlit Cloud -> Settings -> Secrets):
  APP_PIN = "1234"          # Set "" to disable PIN screen
  GEMINI_API_KEY = "..."    # Optional free AI Studio key for AI scope/SMS polish
  COMPANY_NAME = ""         # Optional override on deploy
  DEFAULT_TRADE = ""        # Optional override (must match a trade key below)
"""

from __future__ import annotations

import copy
import csv
import hmac
import io
import json
import math
import os
import re
from datetime import date, timedelta
from typing import Any

import fpdf as _fpdf_mod
import pandas as pd
import streamlit as st
from fpdf import FPDF
from pydantic import BaseModel


# ===========================================================================
# 1. QUICK WHITE-LABEL CONFIG (EDIT ONLY THIS BLOCK WHEN CLONING A REPO)
# ===========================================================================

DEFAULT_CLIENT_CONFIG: dict[str, Any] = {
    "company_name": "River City Pro Painting",
    "tagline": "Fast, transparent proposals built for Central Virginia homes.",
    "default_trade": "Painting",
    "phone": "(804) 555-0148",
    "email": "quotes@rivercitypropainting.com",
    "service_area": "Richmond, Farmville & Central VA",
    "accent_hex": "#1E3A5F",
    "license_note": "",
    "quote_valid_days": 14,
    "deposit_pct": 30,
    "default_pin": "1234",
}

GEMINI_MODELS: list[str] = [
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]


# ===========================================================================
# 2. DEFAULT MULTI-TRADE CATALOG (2026 CENTRAL VIRGINIA BASELINES)
# ===========================================================================

def _default_trade_catalog() -> dict[str, dict[str, Any]]:
    return {
        "Painting": {
            "brand": {
                "company_name": "River City Pro Painting",
                "tagline": "Crisp lines, thorough prep, and lasting finishes across RVA.",
                "accent_hex": "#1E3A5F",
                "phone": "(804) 555-0148",
                "email": "quotes@rivercitypropainting.com",
                "service_area": "Richmond, Farmville & Central VA",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 12.0,
                "target_margin_pct": 42.0,
                "floor_margin_pct": 32.0,
                "min_job_price": 450.0,
                "mobilization_fee": 95.0,
                "waste_pct": 8.0,
                "crew_size": 2,
                "hours_per_day": 7.5,
                "default_unit_qty": 1800.0,
                "qty_step": 50.0,
                "stories_label": "Height / Access Level",
                "default_warranty": "2-Year Workmanship Warranty",
            },
            "services": [
                {"service": "Interior Walls & Ceilings", "unit": "sq ft", "labor_rate": 1.35, "material_rate": 0.42, "prod_rate": 180.0},
                {"service": "Exterior Siding & Trim", "unit": "sq ft", "labor_rate": 1.60, "material_rate": 0.52, "prod_rate": 140.0},
                {"service": "Cabinet Refinishing", "unit": "lin ft", "labor_rate": 26.00, "material_rate": 7.50, "prod_rate": 6.0},
                {"service": "Deck / Fence Staining", "unit": "sq ft", "labor_rate": 1.25, "material_rate": 0.55, "prod_rate": 160.0},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (SuperPaint)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "2-Year Limited",
                    "highlights": "Light patching, spot priming, 2 finish coats Sherwin-Williams SuperPaint.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Duration)",
                    "labor_mult": 1.08,
                    "material_mult": 1.35,
                    "warranty": "4-Year Workmanship",
                    "highlights": "Full caulking/prep, high-build primer where needed, 2 coats Duration.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Emerald)",
                    "labor_mult": 1.16,
                    "material_mult": 1.75,
                    "warranty": "7-Year Workmanship",
                    "highlights": "Detailed surface restoration, fine-finish spray/back-roll, Emerald topcoat.",
                },
            ],
            "addons": [
                {"addon": "Trim / Baseboard Painting", "unit": "lin ft", "cost": 2.10, "hours_per_unit": 0.04},
                {"addon": "Ceiling Painting", "unit": "sq ft", "cost": 0.95, "hours_per_unit": 0.01},
                {"addon": "Drywall Patching / Prep Block", "unit": "spot", "cost": 65.00, "hours_per_unit": 0.75},
                {"addon": "Furniture Move & Heavy Masking", "unit": "room", "cost": 85.00, "hours_per_unit": 0.75},
                {"addon": "Wallpaper Removal", "unit": "sq ft", "cost": 1.85, "hours_per_unit": 0.03},
            ],
            "exclusions": [
                "Hidden rot, structural wood, or active moisture leaks discovered after prep begins.",
                "Lead-safe containment/testing fees beyond specified scope on pre-1978 structures.",
                "Color changes requested after paint purchase or first coat application.",
            ],
        },
        "Landscaping & Lawn": {
            "brand": {
                "company_name": "Apex Grounds & Turf",
                "tagline": "Reliable curb appeal, clean bed lines, and zero mess left behind.",
                "accent_hex": "#2D5A27",
                "phone": "(804) 555-0192",
                "email": "estimates@apexgroundsva.com",
                "service_area": "Richmond, Farmville & Central VA",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 14.0,
                "target_margin_pct": 44.0,
                "floor_margin_pct": 33.0,
                "min_job_price": 325.0,
                "mobilization_fee": 85.0,
                "waste_pct": 10.0,
                "crew_size": 3,
                "hours_per_day": 7.5,
                "default_unit_qty": 1200.0,
                "qty_step": 50.0,
                "stories_label": "Slope / Yard Access",
                "default_warranty": "30-Day Plant & Install Check",
            },
            "services": [
                {"service": "Mulch & Bed Renovation", "unit": "sq ft", "labor_rate": 0.34, "material_rate": 0.30, "prod_rate": 320.0},
                {"service": "Sod Install & Grading", "unit": "sq ft", "labor_rate": 0.85, "material_rate": 0.90, "prod_rate": 180.0},
                {"service": "Seasonal Cleanup & Pruning", "unit": "sq ft", "labor_rate": 0.28, "material_rate": 0.08, "prod_rate": 380.0},
                {"service": "Paver Patio / Walkway", "unit": "sq ft", "labor_rate": 6.40, "material_rate": 5.10, "prod_rate": 28.0},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (Essential)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "30-Day Install",
                    "highlights": "Clean weed pull, standard hardwood mulch/base, blown-off hard surfaces.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Curb Appeal+)",
                    "labor_mult": 1.12,
                    "material_mult": 1.30,
                    "warranty": "90-Day Guarantee",
                    "highlights": "Deep spade-cut edging, pre-emergent treatment, triple-shred premium material.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Signature)",
                    "labor_mult": 1.24,
                    "material_mult": 1.65,
                    "warranty": "1-Year Warranty",
                    "highlights": "Soil amendments, commercial fabric/steel edging, priority seasonal follow-up.",
                },
            ],
            "addons": [
                {"addon": "Extra Mulch / Gravel", "unit": "cu yd", "cost": 68.00, "hours_per_unit": 0.6},
                {"addon": "Shrub / Ornamental Install", "unit": "plant", "cost": 55.00, "hours_per_unit": 0.4},
                {"addon": "Deep Spade / Stone Edging", "unit": "lin ft", "cost": 3.50, "hours_per_unit": 0.05},
                {"addon": "Green Waste Haul-Off", "unit": "load", "cost": 140.00, "hours_per_unit": 1.0},
            ],
            "exclusions": [
                "Underground utility/irrigation line damage if unmarked prior to digging.",
                "Ongoing watering or lawn care post-install unless on a maintenance plan.",
                "Rock excavation, drainage re-engineering, or permit fees unless listed.",
            ],
        },
        "Pressure Washing": {
            "brand": {
                "company_name": "Monument Soft Wash",
                "tagline": "Safe low-pressure house washing and commercial-grade flatwork restoration.",
                "accent_hex": "#0E7490",
                "phone": "(804) 555-0167",
                "email": "hello@monumentsoftwash.com",
                "service_area": "Richmond, Midlothian & Short Pump",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 12.0,
                "target_margin_pct": 48.0,
                "floor_margin_pct": 36.0,
                "min_job_price": 225.0,
                "mobilization_fee": 75.0,
                "waste_pct": 5.0,
                "crew_size": 1,
                "hours_per_day": 7.0,
                "default_unit_qty": 1800.0,
                "qty_step": 100.0,
                "stories_label": "Stories / Roof Reach",
                "default_warranty": "1-Year Algae-Free Spot Touch-Up",
            },
            "services": [
                {"service": "Driveway / Concrete Flatwork", "unit": "sq ft", "labor_rate": 0.14, "material_rate": 0.04, "prod_rate": 750.0},
                {"service": "House Exterior Soft Wash", "unit": "sq ft", "labor_rate": 0.13, "material_rate": 0.05, "prod_rate": 800.0},
                {"service": "Roof Soft Wash", "unit": "sq ft", "labor_rate": 0.19, "material_rate": 0.08, "prod_rate": 550.0},
                {"service": "Deck / Patio Restore", "unit": "sq ft", "labor_rate": 0.28, "material_rate": 0.10, "prod_rate": 380.0},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (Wash & Rinse)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "30-Day Clean",
                    "highlights": "Pre-wet plants, standard detergent wash, thorough rinse of target surface.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Soft Wash + Post)",
                    "labor_mult": 1.15,
                    "material_mult": 1.35,
                    "warranty": "6-Month Algae Guard",
                    "highlights": "Biodegradable pretreat, low-pressure algae kill, spot rust/oil lift & rinse.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Restore + Seal)",
                    "labor_mult": 1.30,
                    "material_mult": 1.90,
                    "warranty": "18-Month Guard",
                    "highlights": "Deep organic/stain treatment, window rinse-down, breathable penetrating sealer.",
                },
            ],
            "addons": [
                {"addon": "Oil / Rust Stain Treatment", "unit": "spot", "cost": 45.00, "hours_per_unit": 0.35},
                {"addon": "Gutter Brightening (Outside)", "unit": "lin ft", "cost": 1.40, "hours_per_unit": 0.02},
                {"addon": "Exterior Window Spot Rinse", "unit": "window", "cost": 8.00, "hours_per_unit": 0.08},
                {"addon": "Concrete Penetrating Seal", "unit": "sq ft", "cost": 0.48, "hours_per_unit": 0.004},
            ],
            "exclusions": [
                "Oxidation removal on heavily chalked vinyl or aluminum siding unless added.",
                "Pre-existing failed mortar, loose caulk, or flaking paint exposed by cleaning.",
                "Customer must provide working outdoor water spigot (min 5 GPM recommended).",
            ],
        },
        "Drywall & Interior": {
            "brand": {
                "company_name": "James River Drywall",
                "tagline": "Dust-controlled hanging, invisible patches, and paint-ready smooth ceilings.",
                "accent_hex": "#475569",
                "phone": "(804) 555-0134",
                "email": "bids@jamesriverdrywall.com",
                "service_area": "Richmond, Chesterfield & Henrico",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 12.0,
                "target_margin_pct": 42.0,
                "floor_margin_pct": 32.0,
                "min_job_price": 400.0,
                "mobilization_fee": 90.0,
                "waste_pct": 12.0,
                "crew_size": 2,
                "hours_per_day": 7.5,
                "default_unit_qty": 800.0,
                "qty_step": 50.0,
                "stories_label": "Ceiling Height / Access",
                "default_warranty": "2-Year Tape & Joint Warranty",
            },
            "services": [
                {"service": "Drywall Hang & Finish", "unit": "sq ft", "labor_rate": 1.12, "material_rate": 0.56, "prod_rate": 135.0},
                {"service": "Patch / Water Damage Repair", "unit": "sq ft", "labor_rate": 1.85, "material_rate": 0.65, "prod_rate": 65.0},
                {"service": "Popcorn Ceiling Removal", "unit": "sq ft", "labor_rate": 1.15, "material_rate": 0.28, "prod_rate": 150.0},
                {"service": "Skim Coat & Smooth Wall", "unit": "sq ft", "labor_rate": 1.45, "material_rate": 0.38, "prod_rate": 115.0},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (Level 3-4)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "1-Year Joint",
                    "highlights": "Floor protection, standard tape/mud 3-coat finish, sanded paint-ready.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Level 4 + Prime)",
                    "labor_mult": 1.12,
                    "material_mult": 1.25,
                    "warranty": "2-Year Joint",
                    "highlights": "Zip-wall dust barrier, fine sand, PVA drywall primer coat included.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Level 5 HEPA)",
                    "labor_mult": 1.28,
                    "material_mult": 1.55,
                    "warranty": "5-Year Workmanship",
                    "highlights": "Full skim coat Level 5 finish for raking light, HEPA vacuum sand & prime.",
                },
            ],
            "addons": [
                {"addon": "High-Ceiling Scaffold Setup", "unit": "room", "cost": 180.00, "hours_per_unit": 1.5},
                {"addon": "Texture Matching Blend", "unit": "zone", "cost": 115.00, "hours_per_unit": 1.0},
                {"addon": "Moisture-Resistant Green/Purple Board", "unit": "sheet", "cost": 22.00, "hours_per_unit": 0.1},
                {"addon": "Debris Bag & Haul-Off", "unit": "load", "cost": 125.00, "hours_per_unit": 0.75},
            ],
            "exclusions": [
                "Plumbing/roof leak remediation causing water damage prior to drywall install.",
                "Framing rot, electrical rewiring, or asbestos testing on older ceilings.",
                "Finish paint color coats beyond specified primer.",
            ],
        },
        "Roofing & Gutters": {
            "brand": {
                "company_name": "Commonwealth Roof & Gutter",
                "tagline": "Built for Virginia storms. Clean job sites, magnetic nail sweep, zero shortcuts.",
                "accent_hex": "#7C2D12",
                "phone": "(804) 555-0155",
                "email": "inspections@cwroofgutter.com",
                "service_area": "Central Virginia",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 14.0,
                "target_margin_pct": 42.0,
                "floor_margin_pct": 30.0,
                "min_job_price": 550.0,
                "mobilization_fee": 150.0,
                "waste_pct": 12.0,
                "crew_size": 4,
                "hours_per_day": 8.0,
                "default_unit_qty": 1600.0,
                "qty_step": 100.0,
                "stories_label": "Pitch / Stories Factor",
                "default_warranty": "10-Year Workmanship Warranty",
            },
            "services": [
                {"service": "Architectural Shingle Roof", "unit": "sq ft", "labor_rate": 2.30, "material_rate": 3.15, "prod_rate": 220.0},
                {"service": "Metal Roof System", "unit": "sq ft", "labor_rate": 3.45, "material_rate": 4.95, "prod_rate": 140.0},
                {"service": "Roof Repair & Flashing", "unit": "sq ft", "labor_rate": 3.20, "material_rate": 1.65, "prod_rate": 65.0},
                {"service": "Seamless Gutter Install", "unit": "lin ft", "labor_rate": 4.50, "material_rate": 5.50, "prod_rate": 42.0},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (30-Yr System)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "5-Yr Workmanship",
                    "highlights": "Tear-off 1 layer, synthetic underlayment, architectural shingles, nail sweep.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Impact + Ice/Water)",
                    "labor_mult": 1.08,
                    "material_mult": 1.24,
                    "warranty": "10-Yr Workmanship",
                    "highlights": "Upgraded ice & water shield valleys, starter strip, high-wind ridge cap.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Designer/Seam)",
                    "labor_mult": 1.20,
                    "material_mult": 1.55,
                    "warranty": "15-Yr Workmanship",
                    "highlights": "Class 4 impact or standing-seam spec, full metal drip/flashing refresh.",
                },
            ],
            "addons": [
                {"addon": "Extra Tear-Off Layer", "unit": "sq ft", "cost": 0.95, "hours_per_unit": 0.01},
                {"addon": "Rotten OSB Sheathing Swap", "unit": "sheet", "cost": 95.00, "hours_per_unit": 0.5},
                {"addon": "Gutter Guards", "unit": "lin ft", "cost": 7.50, "hours_per_unit": 0.06},
                {"addon": "Pipe Boot / Chimney Flashing", "unit": "unit", "cost": 165.00, "hours_per_unit": 1.0},
            ],
            "exclusions": [
                "Concealed structural framing, truss, or rotten decking beyond allowance.",
                "Interior drywall/paint damage from prior leaks or active weather.",
                "Municipal permit fees or HOA engineering stamps unless itemized.",
            ],
        },
        "Fencing & Decking": {
            "brand": {
                "company_name": "Old Dominion Deck & Fence",
                "tagline": "Straight posts, heavy-duty fasteners, and outdoor builds made to last.",
                "accent_hex": "#5C4033",
                "phone": "(804) 555-0181",
                "email": "builds@olddominiondeck.com",
                "service_area": "Richmond, Powhatan & Farmville",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 13.0,
                "target_margin_pct": 42.0,
                "floor_margin_pct": 31.0,
                "min_job_price": 650.0,
                "mobilization_fee": 135.0,
                "waste_pct": 10.0,
                "crew_size": 3,
                "hours_per_day": 8.0,
                "default_unit_qty": 250.0,
                "qty_step": 10.0,
                "stories_label": "Elevation / Grade Complexity",
                "default_warranty": "3-Year Structural Workmanship",
            },
            "services": [
                {"service": "New Deck Build", "unit": "sq ft", "labor_rate": 8.00, "material_rate": 7.80, "prod_rate": 16.0},
                {"service": "Deck Resurfacing & Rails", "unit": "sq ft", "labor_rate": 4.90, "material_rate": 5.30, "prod_rate": 24.0},
                {"service": "Privacy Fence Install", "unit": "lin ft", "labor_rate": 12.50, "material_rate": 13.50, "prod_rate": 12.0},
                {"service": "Fence / Deck Repair", "unit": "lin ft", "labor_rate": 8.50, "material_rate": 6.00, "prod_rate": 16.0},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (PT Pine)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "2-Yr Workmanship",
                    "highlights": "Ground-contact pressure-treated pine, concrete footings, coated screws.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Cedar / Hybrid)",
                    "labor_mult": 1.12,
                    "material_mult": 1.38,
                    "warranty": "5-Yr Workmanship",
                    "highlights": "Cedar decking/pickets, upgraded post caps, hidden fasteners where compatible.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Composite/Vinyl)",
                    "labor_mult": 1.25,
                    "material_mult": 1.85,
                    "warranty": "10-Yr Workmanship",
                    "highlights": "Low-maintenance capped composite or vinyl panels, metal balusters, fascia.",
                },
            ],
            "addons": [
                {"addon": "Walk Gate / Double Gate", "unit": "gate", "cost": 295.00, "hours_per_unit": 2.0},
                {"addon": "Deck Stair Risers", "unit": "step", "cost": 115.00, "hours_per_unit": 0.75},
                {"addon": "Old Structure Tear-Out", "unit": "lin ft", "cost": 6.50, "hours_per_unit": 0.12},
                {"addon": "Extra Deep Footing / Rock Dig", "unit": "post", "cost": 85.00, "hours_per_unit": 0.6},
            ],
            "exclusions": [
                "Property survey pins, HOA architectural approvals, or county permit fees.",
                "Heavy rock drilling or unmarked private lines (VA 811 covers public utilities).",
                "Natural checking/warping inherent to wood products after install.",
            ],
        },
        "Flooring & Tile": {
            "brand": {
                "company_name": "Capital City Surfaces",
                "tagline": "Tight seams, flat subfloors, and clean transitions room to room.",
                "accent_hex": "#334155",
                "phone": "(804) 555-0123",
                "email": "quotes@capitalcitysurfaces.com",
                "service_area": "Richmond & Surrounding Counties",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 12.0,
                "target_margin_pct": 40.0,
                "floor_margin_pct": 30.0,
                "min_job_price": 500.0,
                "mobilization_fee": 95.0,
                "waste_pct": 10.0,
                "crew_size": 2,
                "hours_per_day": 7.5,
                "default_unit_qty": 900.0,
                "qty_step": 50.0,
                "stories_label": "Floor Level / Carry Distance",
                "default_warranty": "2-Year Installation Warranty",
            },
            "services": [
                {"service": "LVP / Laminate Flooring", "unit": "sq ft", "labor_rate": 1.75, "material_rate": 2.10, "prod_rate": 125.0},
                {"service": "Hardwood Sand & Refinish", "unit": "sq ft", "labor_rate": 2.35, "material_rate": 0.85, "prod_rate": 105.0},
                {"service": "Tile / Backsplash Install", "unit": "sq ft", "labor_rate": 6.10, "material_rate": 4.20, "prod_rate": 32.0},
                {"service": "Epoxy Garage Floor", "unit": "sq ft", "labor_rate": 1.95, "material_rate": 1.85, "prod_rate": 160.0},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (Builder-Grade)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "1-Yr Install",
                    "highlights": "Standard underlayment/thin-set, clean layout, matching basic transitions.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Pro 20-mil / Porcelain)",
                    "labor_mult": 1.10,
                    "material_mult": 1.32,
                    "warranty": "3-Yr Install",
                    "highlights": "Commercial wear layer / porcelain upgrade, thorough floor prep & sealing.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Wide-Plank / Poly)",
                    "labor_mult": 1.22,
                    "material_mult": 1.70,
                    "warranty": "5-Yr Install",
                    "highlights": "Wide-plank acoustic or UV polyaspartic topcoat, flush vents & custom trim.",
                },
            ],
            "addons": [
                {"addon": "Old Flooring Demo & Haul", "unit": "sq ft", "cost": 1.45, "hours_per_unit": 0.015},
                {"addon": "Stair Tread Cladding / Finish", "unit": "step", "cost": 95.00, "hours_per_unit": 0.75},
                {"addon": "Self-Leveling Subfloor Pour", "unit": "bag", "cost": 72.00, "hours_per_unit": 0.4},
                {"addon": "Quarter-Round / Shoe Mold", "unit": "lin ft", "cost": 3.25, "hours_per_unit": 0.03},
            ],
            "exclusions": [
                "Hidden subfloor rot, mold remediation, or asbestos vinyl tile abatement.",
                "Appliance gas/plumbing disconnects beyond standard slide-out.",
                "Major appliance/pool-table/piano moving unless specified.",
            ],
        },
        "Handyman / Custom Trade": {
            "brand": {
                "company_name": "Fan District Home Services",
                "tagline": "Reliable punch-list pros for electrical, plumbing, trim, and custom repairs.",
                "accent_hex": "#0F766E",
                "phone": "(804) 555-0176",
                "email": "dispatch@fandistricthome.com",
                "service_area": "Richmond & Farmville",
                "license_note": "",
            },
            "settings": {
                "overhead_pct": 12.0,
                "target_margin_pct": 45.0,
                "floor_margin_pct": 33.0,
                "min_job_price": 195.0,
                "mobilization_fee": 75.0,
                "waste_pct": 5.0,
                "crew_size": 1,
                "hours_per_day": 7.5,
                "default_unit_qty": 6.0,
                "qty_step": 1.0,
                "stories_label": "Job Complexity / Access",
                "default_warranty": "1-Year Service Guarantee",
            },
            "services": [
                {"service": "General Hourly / Punch-List", "unit": "hr", "labor_rate": 62.00, "material_rate": 14.00, "prod_rate": 1.0},
                {"service": "Carpentry / Trim Repair", "unit": "hr", "labor_rate": 68.00, "material_rate": 22.00, "prod_rate": 1.0},
                {"service": "Fixture / Hardware Swap", "unit": "unit", "labor_rate": 85.00, "material_rate": 45.00, "prod_rate": 0.75},
                {"service": "Custom Specialty Trade Job", "unit": "unit", "labor_rate": 110.00, "material_rate": 60.00, "prod_rate": 0.5},
            ],
            "tiers": [
                {
                    "tier": "Standard",
                    "package_name": "Standard (Essential Fix)",
                    "labor_mult": 1.00,
                    "material_mult": 1.00,
                    "warranty": "90-Day Service",
                    "highlights": "Code-compliant repair using standard hardware, site swept clean.",
                },
                {
                    "tier": "Premium",
                    "package_name": "Premium (Pro Hardware)",
                    "labor_mult": 1.12,
                    "material_mult": 1.35,
                    "warranty": "1-Yr Service",
                    "highlights": "Upgraded commercial-grade fixtures/fasteners plus preventative check.",
                },
                {
                    "tier": "Ultra-Premium",
                    "package_name": "Ultra-Premium (Concierge)",
                    "labor_mult": 1.25,
                    "material_mult": 1.70,
                    "warranty": "2-Yr Priority",
                    "highlights": "Priority scheduling, full multi-point home checklist, premium materials.",
                },
            ],
            "addons": [
                {"addon": "Parts / Materials Allowance", "unit": "pack", "cost": 75.00, "hours_per_unit": 0.25},
                {"addon": "Same-Week Rush Dispatch", "unit": "job", "cost": 120.00, "hours_per_unit": 0.0},
                {"addon": "Trash / Old Unit Disposal", "unit": "load", "cost": 65.00, "hours_per_unit": 0.4},
                {"addon": "Store Pickup / Specialty Run", "unit": "trip", "cost": 45.00, "hours_per_unit": 0.75},
            ],
            "exclusions": [
                "Licensed-only panel/main-line/permit work where specialty pull is required.",
                "Hidden behind-wall damage uncovered after opening surfaces.",
                "Specialty manufacturer defects on customer-supplied equipment.",
            ],
        },
    }


DIFFICULTY_MULTIPLIERS: dict[str, float] = {
    "Light / Easy Access (1.00x)": 1.00,
    "Standard Residential (1.10x)": 1.10,
    "Heavy Prep / Tight Space (1.25x)": 1.25,
    "Extreme / Historic Detail (1.45x)": 1.45,
}

HEIGHT_MULTIPLIERS: dict[str, float] = {
    "Single Story / Flat (1.00x)": 1.00,
    "2 Stories / Moderate Slope (1.15x)": 1.15,
    "3+ Stories / Steep Pitch (1.35x)": 1.35,
}


# ===========================================================================
# 3. SAFE SECRETS, FORMATTING & PDF HELPERS
# ===========================================================================

def _get_secret(key: str, default: str = "") -> str:
    env_val = os.getenv(key)
    if env_val is not None:
        return env_val.strip()
    try:
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    cleaned = (hex_str or "#1E3A5F").strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        return (30, 58, 95)
    return tuple(int(cleaned[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _pdf_safe(text: Any) -> str:
    """Sanitize Unicode punctuation/emojis so fpdf2 core fonts never crash."""
    s = str(text if text is not None else "")
    replacements = {
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "--", "\u2022": "-", "\u2026": "...",
        "\u00a0": " ", "\u2192": "->", "\u00d7": "x",
    }
    for bad, good in replacements.items():
        s = s.replace(bad, good)
    return s.encode("latin-1", "replace").decode("latin-1")


def _pdf_bytes(pdf: FPDF) -> bytes:
    """Return raw PDF bytes cleanly on both fpdf2 (>=2.7) and legacy fpdf 1.7."""
    ver = str(getattr(_fpdf_mod, "__version__", "2"))
    if ver.startswith("1"):
        return str(pdf.output(dest="S")).encode("latin-1")
    raw = pdf.output()
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    return str(raw).encode("latin-1")


def _pdf_cell(pdf: FPDF, w: float, h: float, text: str, border: int = 0, ln: int = 0, align: str = "L", fill: bool = False) -> None:
    safe = _pdf_safe(text)
    if hasattr(pdf, "new_x"):
        try:
            if ln == 1:
                pdf.cell(w, h, text=safe, border=border, align=align, fill=fill, new_x="LMARGIN", new_y="NEXT")
            else:
                pdf.cell(w, h, text=safe, border=border, align=align, fill=fill)
            return
        except TypeError:
            pass
    pdf.cell(w, h, txt=safe, border=border, ln=ln, align=align, fill=fill)


def _pdf_multicell(pdf: FPDF, w: float, h: float, text: str, border: int = 0, align: str = "L", fill: bool = False) -> None:
    safe = _pdf_safe(text)
    try:
        pdf.multi_cell(w, h, text=safe, border=border, align=align, fill=fill)
    except TypeError:
        pdf.multi_cell(w, h, txt=safe, border=border, align=align, fill=fill)


# ===========================================================================
# 4. PRICING ENGINE (SINGLE SOURCE OF TRUTH FOR ALL TRADES)
# ===========================================================================

def compute_trade_quote(
    service_row: dict[str, Any],
    qty: float,
    difficulty_mult: float,
    height_mult: float,
    tiers: list[dict[str, Any]],
    selected_addons: list[dict[str, Any]],
    settings: dict[str, Any],
    manual_price_override: float = 0.0,
    discount_pct: float = 0.0,
    recommended_tier_name: str = "Premium",
) -> dict[str, Any]:
    """Calculate Good / Better / Best quotes, margins, crew duration, and guardrails."""
    overhead_pct = float(settings.get("overhead_pct", 12.0))
    target_margin_pct = min(float(settings.get("target_margin_pct", 42.0)), 85.0)
    floor_margin_pct = float(settings.get("floor_margin_pct", 30.0))
    min_job_price = float(settings.get("min_job_price", 250.0))
    mobilization_fee = float(settings.get("mobilization_fee", 0.0))
    waste_mult = 1.0 + float(settings.get("waste_pct", 8.0)) / 100.0
    crew_size = max(1, int(settings.get("crew_size", 2)))
    hours_per_day = max(1.0, float(settings.get("hours_per_day", 7.5)))

    base_labor_rate = float(service_row.get("labor_rate", 0.0))
    base_mat_rate = float(service_row.get("material_rate", 0.0))
    prod_rate = max(0.05, float(service_row.get("prod_rate", 1.0)))

    addon_cost = sum(float(a["qty"]) * float(a["cost"]) for a in selected_addons)
    addon_hours = sum(float(a["qty"]) * float(a["hours_per_unit"]) for a in selected_addons)

    tier_results: list[dict[str, Any]] = []
    for t in tiers:
        t_lab_m = float(t.get("labor_mult", 1.0))
        t_mat_m = float(t.get("material_mult", 1.0))

        labor_cost = qty * base_labor_rate * t_lab_m * difficulty_mult * height_mult
        material_cost = qty * base_mat_rate * t_mat_m * waste_mult
        direct_cost = labor_cost + material_cost + addon_cost + mobilization_fee
        loaded_cost = direct_cost * (1.0 + overhead_pct / 100.0)

        target_price = loaded_cost / (1.0 - target_margin_pct / 100.0)
        raw_price = max(min_job_price, target_price)
        final_price = round(raw_price / 5.0) * 5.0

        if manual_price_override > 0 and t["tier"] == recommended_tier_name:
            final_price = float(manual_price_override)
        elif discount_pct > 0:
            final_price = round(final_price * (1.0 - discount_pct / 100.0) / 5.0) * 5.0

        gross_profit = final_price - loaded_cost
        margin_pct = (gross_profit / final_price * 100.0) if final_price > 0 else 0.0

        total_labor_hours = (qty / prod_rate) * difficulty_mult * height_mult * t_lab_m + addon_hours
        crew_days_raw = total_labor_hours / (crew_size * hours_per_day)
        crew_days = max(0.5, math.ceil(crew_days_raw * 2.0) / 2.0)

        if margin_pct < floor_margin_pct:
            status = "BELOW FLOOR"
        elif margin_pct < target_margin_pct - 2.0:
            status = "WATCH"
        else:
            status = "HEALTHY"

        tier_results.append({
            "tier": t["tier"],
            "package_name": t["package_name"],
            "warranty": t.get("warranty", ""),
            "highlights": t.get("highlights", ""),
            "labor_cost": round(labor_cost, 2),
            "material_cost": round(material_cost, 2),
            "addon_cost": round(addon_cost, 2),
            "mobilization_fee": round(mobilization_fee, 2),
            "direct_cost": round(direct_cost, 2),
            "loaded_cost": round(loaded_cost, 2),
            "quote_price": round(final_price, 2),
            "gross_profit": round(gross_profit, 2),
            "margin_pct": round(margin_pct, 1),
            "labor_hours": round(total_labor_hours, 1),
            "crew_days": crew_days,
            "status": status,
        })

    rec = next(
        (r for r in tier_results if r["tier"] == recommended_tier_name),
        tier_results[min(1, len(tier_results) - 1)],
    )
    return {
        "tiers": tier_results,
        "recommended": rec,
        "target_margin_pct": target_margin_pct,
        "floor_margin_pct": floor_margin_pct,
        "crew_size": crew_size,
    }


# ===========================================================================
# 5. SCOPE & SMS BUILDER (AI VIA GOOGLE-GENAI + ZERO-KEY FALLBACK)
# ===========================================================================

class ProposalCopySchema(BaseModel):
    scope_bullets: list[str]
    sms_initial: str
    sms_followup_48h: str
    sms_closeout_7d: str


def build_deterministic_copy(
    brand: dict[str, Any],
    trade: str,
    service_row: dict[str, Any],
    qty: float,
    client_name: str,
    client_address: str,
    addons: list[dict[str, Any]],
    rec: dict[str, Any],
    walkthrough_notes: str,
    valid_days: int,
    deposit_pct: int,
) -> dict[str, Any]:
    """Instant, polished scope + follow-up SMS templates when no API key is active."""
    first = (client_name or "there").strip().split()[0]
    area = client_address.strip() or brand.get("service_area", "your property")
    unit = service_row["unit"]
    svc = service_row["service"]
    company = brand["company_name"]
    phone = brand["phone"]

    bullets = [
        f"Mobilize {company} crew to {area} and protect adjacent finishes, landscaping, and walkways prior to starting.",
        f"Complete {svc} covering approximately {qty:,.0f} {unit} using {rec['package_name']} specifications.",
    ]
    if addons:
        addon_str = ", ".join(f"{a['addon']} ({a['qty']:g} {a['unit']})" for a in addons)
        bullets.append(f"Perform itemized add-ons: {addon_str}.")
    if walkthrough_notes.strip():
        bullets.append(f"Site-specific attention: {walkthrough_notes.strip().rstrip('.')}.")
    bullets.extend([
        f"Final walkthrough inspection with homeowner, full cleanup/debris removal, and {rec['warranty']} coverage.",
        f"Pricing valid for {valid_days} days; {deposit_pct}% deposit locks preferred crew dates (~{rec['crew_days']:g} day(s)).",
    ])

    sms_initial = (
        f"Hi {first}, this is {company}! Your {trade} proposal for {svc} is ready. "
        f"Our recommended {rec['package_name']} option is ${rec['quote_price']:,.0f} "
        f"(est. {rec['crew_days']:g} day(s), {rec['warranty']}). "
        f"Happy to send the Good/Better/Best PDF -- want to review quick questions today? {phone}"
    )
    sms_48h = (
        f"Hey {first}, quick check-in from {company} on your {svc} estimate (${rec['quote_price']:,.0f} recommended tier). "
        f"We have an opening coming up next week if you want to lock a spot before the {valid_days}-day quote expires."
    )
    sms_7d = (
        f"Hi {first}, circling back one last time on your {svc} quote with {company}. "
        f"If timing changed or you'd prefer the Standard option to fit budget, just reply here and I'll adjust it in 60 seconds."
    )
    return {
        "scope_bullets": bullets,
        "sms_initial": sms_initial,
        "sms_followup_48h": sms_48h,
        "sms_closeout_7d": sms_7d,
        "source": "Smart Template (Zero-Key)",
    }


def generate_ai_copy(
    api_key: str,
    model_name: str,
    brand: dict[str, Any],
    trade: str,
    service_row: dict[str, Any],
    qty: float,
    client_name: str,
    client_address: str,
    addons: list[dict[str, Any]],
    rec: dict[str, Any],
    walkthrough_notes: str,
    valid_days: int,
    deposit_pct: int,
) -> dict[str, Any]:
    """Generate polished contractor scope bullets + 3 SMS follow-ups via Interactions API."""
    from google import genai  # lazy import so app boots instantly

    client = genai.Client(api_key=api_key.strip())
    addon_summary = (
        ", ".join(f"{a['addon']} ({a['qty']:g} {a['unit']})" for a in addons)
        if addons
        else "None"
    )
    prompt = (
        f"Company: {brand['company_name']} ({brand.get('service_area', 'Central VA')})\n"
        f"Trade: {trade}\n"
        f"Service: {service_row['service']} -- {qty:,.0f} {service_row['unit']}\n"
        f"Recommended Tier: {rec['package_name']} at ${rec['quote_price']:,.0f} "
        f"(est. {rec['crew_days']:g} crew day(s), warranty: {rec['warranty']})\n"
        f"Tier Specs: {rec['highlights']}\n"
        f"Add-ons: {addon_summary}\n"
        f"Client: {client_name or 'Homeowner'} at {client_address or 'local property'}\n"
        f"Contractor raw walkthrough notes: {walkthrough_notes or 'Standard clean residential job.'}\n"
        f"Terms: valid {valid_days} days, {deposit_pct}% deposit to schedule.\n\n"
        "Write:\n"
        "- scope_bullets: 5-6 crisp, concrete proposal scope statements (no fluff, no promises beyond specs).\n"
        "- sms_initial: Friendly 1-2 sentence text sending the quote price & recommended tier.\n"
        "- sms_followup_48h: Natural low-pressure 48-hour follow-up text mentioning schedule availability.\n"
        "- sms_closeout_7d: Helpful 7-day check-in offering to adjust tier/timing."
    )
    interaction = client.interactions.create(
        model=model_name,
        system_instruction=(
            "You write high-converting, honest residential contractor proposals and SMS follow-ups. "
            "Never invent licenses, permits, or warranties not listed. Keep texts human and concise."
        ),
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": ProposalCopySchema.model_json_schema(),
        },
        generation_config={"thinking_level": "low"},
    )
    parsed = ProposalCopySchema.model_validate_json(interaction.output_text)
    out = parsed.model_dump()
    out["source"] = f"Gemini AI ({model_name})"
    return out


# ===========================================================================
# 6. BRANDED PDF PROPOSAL GENERATOR (fpdf2)
# ===========================================================================

def build_proposal_pdf(
    brand: dict[str, Any],
    trade: str,
    quote_id: str,
    client_name: str,
    client_address: str,
    client_phone: str,
    client_email: str,
    service_row: dict[str, Any],
    qty: float,
    addons: list[dict[str, Any]],
    calc: dict[str, Any],
    scope_bullets: list[str],
    exclusions: list[str],
    valid_days: int,
    deposit_pct: int,
) -> bytes:
    r, g, b = _hex_to_rgb(brand.get("accent_hex", "#1E3A5F"))
    today = date.today()
    valid_until = today + timedelta(days=int(valid_days))

    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.set_margins(15, 14, 15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    printable_w = 185.9  # Letter width (215.9) - 30mm margins

    # --- Brand Header Band ---
    pdf.set_fill_color(r, g, b)
    pdf.rect(0, 0, 215.9, 34, style="F")
    pdf.set_xy(15, 8)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    _pdf_cell(pdf, 125, 8, brand.get("company_name", "Contractor Proposal"), ln=0)

    pdf.set_font("Helvetica", "B", 10)
    _pdf_cell(pdf, printable_w - 125, 8, f"PROPOSAL #{quote_id}", ln=1, align="R")

    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_x(15)
    _pdf_cell(pdf, 125, 5.5, brand.get("tagline", ""), ln=0)
    pdf.set_font("Helvetica", "", 9)
    _pdf_cell(pdf, printable_w - 125, 5.5, f"Issued: {today.strftime('%b %d, %Y')}", ln=1, align="R")

    pdf.set_x(15)
    contact_line = f"{brand.get('phone', '')}  |  {brand.get('email', '')}  |  {brand.get('service_area', '')}"
    _pdf_cell(pdf, 125, 5.5, contact_line, ln=0)
    _pdf_cell(pdf, printable_w - 125, 5.5, f"Valid Until: {valid_until.strftime('%b %d, %Y')}", ln=1, align="R")

    # --- Client & Project Summary ---
    pdf.set_y(40)
    pdf.set_text_color(30, 41, 59)
    pdf.set_fill_color(244, 246, 249)
    pdf.rect(15, 40, printable_w, 22, style="F")

    pdf.set_xy(18, 43)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(100, 116, 139)
    _pdf_cell(pdf, 90, 4.5, "PREPARED FOR", ln=0)
    _pdf_cell(pdf, 88, 4.5, "PROJECT OVERVIEW", ln=1)

    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_x(18)
    _pdf_cell(pdf, 90, 5.5, client_name or "Valued Homeowner", ln=0)
    _pdf_cell(pdf, 88, 5.5, f"{trade} - {service_row['service']}", ln=1)

    pdf.set_font("Helvetica", "", 9)
    pdf.set_x(18)
    addr_txt = client_address or brand.get("service_area", "")
    _pdf_cell(pdf, 90, 4.8, addr_txt, ln=0)
    _pdf_cell(pdf, 88, 4.8, f"Measured Scope: {qty:,.1f} {service_row['unit']}", ln=1)

    pdf.set_x(18)
    c_contact = "  |  ".join(x for x in (client_phone, client_email) if x.strip()) or "-"
    _pdf_cell(pdf, 90, 4.8, c_contact, ln=0)
    rec = calc["recommended"]
    _pdf_cell(pdf, 88, 4.8, f"Est. Duration: {rec['crew_days']:g} day(s) ({calc['crew_size']}-person crew)", ln=1)

    # --- 3-Tier Good / Better / Best Comparison ---
    pdf.set_y(68)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(r, g, b)
    _pdf_cell(pdf, printable_w, 7, "PROJECT OPTIONS (SELECT ONE)", ln=1)

    col_w = [48, 69, 34, 34.9]
    pdf.set_fill_color(r, g, b)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9)
    headers = ["Package Tier", "Specifications Included", "Warranty", "Investment"]
    for w, h_txt in zip(col_w, headers):
        _pdf_cell(pdf, w, 7.5, h_txt, border=1, ln=0, align=("R" if h_txt == "Investment" else "L"), fill=True)
    pdf.ln(7.5)

    pdf.set_text_color(30, 41, 59)
    for t in calc["tiers"]:
        is_rec = t["tier"] == rec["tier"]
        pdf.set_fill_color(234, 241, 248) if is_rec else pdf.set_fill_color(255, 255, 255)
        y_start = pdf.get_y()
        spec_txt = _pdf_safe(t["highlights"])
        lines_est = max(2, math.ceil(len(spec_txt) / 42.0))
        row_h = max(14.5, lines_est * 4.7 + 4.5)

        if is_rec:
            pdf.rect(15, y_start, printable_w, row_h, style="F")

        pdf.set_xy(15, y_start + 1.5)
        pdf.set_font("Helvetica", "B", 9)
        badge = "\n[RECOMMENDED]" if is_rec else ""
        _pdf_multicell(pdf, col_w[0], 4.6, f"{t['package_name']}{badge}", border=0, fill=False)
        pdf.rect(15, y_start, col_w[0], row_h, style="D")

        pdf.set_xy(15 + col_w[0], y_start + 1.5)
        pdf.set_font("Helvetica", "", 8.5)
        _pdf_multicell(pdf, col_w[1], 4.5, spec_txt, border=0, fill=False)
        pdf.rect(15 + col_w[0], y_start, col_w[1], row_h, style="D")

        pdf.set_xy(15 + col_w[0] + col_w[1], y_start)
        pdf.set_font("Helvetica", "", 8.5)
        _pdf_cell(pdf, col_w[2], row_h, t["warranty"], border=1, ln=0, align="C", fill=False)

        pdf.set_font("Helvetica", "B", 11)
        _pdf_cell(pdf, col_w[3], row_h, f"${t['quote_price']:,.2f}", border=1, ln=0, align="R", fill=False)

        pdf.set_y(y_start + row_h)

    # --- Add-Ons Included ---
    if addons:
        pdf.ln(5)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(r, g, b)
        _pdf_cell(pdf, printable_w, 6.5, "INCLUDED ADD-ONS & LINE ITEMS", ln=1)
        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 9)
        for a in addons:
            _pdf_cell(pdf, printable_w, 5.2, f"- {a['addon']}  ({a['qty']:g} {a['unit']})", ln=1)

    # --- Scope of Work ---
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(r, g, b)
    _pdf_cell(pdf, printable_w, 6.5, "SCOPE OF WORK", ln=1)
    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "", 9)
    for b_txt in scope_bullets:
        _pdf_multicell(pdf, printable_w, 5.0, f"- {b_txt}")
        pdf.ln(0.8)

    # --- Exclusions & Terms ---
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(r, g, b)
    _pdf_cell(pdf, printable_w, 6, "EXCLUSIONS & PAYMENT TERMS", ln=1)
    pdf.set_text_color(71, 85, 105)
    pdf.set_font("Helvetica", "", 8.5)
    for ex in exclusions:
        _pdf_multicell(pdf, printable_w, 4.6, f"- {ex}")
    dep_amt = rec["quote_price"] * (deposit_pct / 100.0)
    pdf.ln(1.5)
    _pdf_multicell(
        pdf, printable_w, 4.6,
        f"Payment Schedule: {deposit_pct}% deposit (${dep_amt:,.2f} on recommended tier) due upon "
        f"scheduling; remaining balance due upon final walkthrough completion. "
        f"Proposal valid through {valid_until.strftime('%b %d, %Y')}."
    )

    if brand.get("license_note", "").strip():
        pdf.ln(1.5)
        pdf.set_font("Helvetica", "I", 8.2)
        _pdf_cell(pdf, printable_w, 4.5, brand["license_note"].strip(), ln=1)

    # --- Signature Block ---
    if pdf.get_y() > 235:
        pdf.add_page()
    pdf.ln(10)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 9.5)
    _pdf_cell(pdf, printable_w, 6, "PROPOSAL ACCEPTANCE", ln=1)
    pdf.set_font("Helvetica", "", 8.5)
    _pdf_cell(pdf, 120, 5, "Selected Tier: [ ] Standard   [ ] Premium   [ ] Ultra-Premium", ln=1)
    pdf.ln(6)
    pdf.line(15, pdf.get_y(), 110, pdf.get_y())
    pdf.line(125, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(1.5)
    _pdf_cell(pdf, 110, 4.5, "Client Signature", ln=0)
    _pdf_cell(pdf, 75, 4.5, "Date", ln=1)

    return _pdf_bytes(pdf)


# ===========================================================================
# 7. STREAMLIT UI & STATE INITIALIZATION
# ===========================================================================

st.set_page_config(
    page_title="All-Trades 60-Second Quote Engine",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def init_state() -> None:
    if "catalog" not in st.session_state:
        st.session_state.catalog = _default_trade_catalog()
    if "active_trade" not in st.session_state:
        secret_trade = _get_secret("DEFAULT_TRADE", DEFAULT_CLIENT_CONFIG["default_trade"])
        st.session_state.active_trade = (
            secret_trade if secret_trade in st.session_state.catalog else "Painting"
        )
        secret_co = _get_secret("COMPANY_NAME", "")
        if secret_co:
            st.session_state.catalog[st.session_state.active_trade]["brand"]["company_name"] = secret_co
    if "saved_quotes" not in st.session_state:
        st.session_state.saved_quotes = []
    if "quote_counter" not in st.session_state:
        st.session_state.quote_counter = 1001
    if "last_copy" not in st.session_state:
        st.session_state.last_copy = None
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False


def render_pin_gate() -> bool:
    configured_pin = _get_secret("APP_PIN", DEFAULT_CLIENT_CONFIG["default_pin"])
    if configured_pin == "":
        return True
    if st.session_state.authenticated:
        return True

    st.markdown("<div style='height: 45px;'></div>", unsafe_allow_html=True)
    _, center, _ = st.columns([1.2, 1.6, 1.2])
    with center:
        with st.container(border=True):
            st.subheader("🔒 Client Quote Portal")
            st.caption("Enter your team PIN to access pricing matrices and proposal exports.")
            pin_try = st.text_input("Access PIN", type="password", placeholder="Enter PIN...")
            if st.button("Unlock Portal", type="primary", width="stretch"):
                if hmac.compare_digest(pin_try.strip(), configured_pin):
                    st.session_state.authenticated = True
                    st.rerun()
                else:
                    st.error("Incorrect PIN. Try again.")
            if configured_pin == "1234" and _get_secret("APP_MODE", "client").lower() == "demo":
                st.caption("Demo PIN active (`1234`). Override `APP_PIN` in Streamlit Secrets for live clients.")
    return False


IS_DEMO = _get_secret("APP_MODE", "client").lower() == "demo"
ALLOW_TRADE_SWITCH = IS_DEMO or (_get_secret("ALLOW_TRADE_SWITCH", "false").lower() == "true")

init_state()
if not render_pin_gate():
    st.stop()


# --- Sidebar: Brand & Demo Switcher ---
trade_names = list(st.session_state.catalog.keys())
api_key_default = _get_secret("GEMINI_API_KEY", _get_secret("GOOGLE_API_KEY", ""))
default_model = _get_secret("GEMINI_MODEL", GEMINI_MODELS[0])
if default_model not in GEMINI_MODELS:
    default_model = GEMINI_MODELS[0]

with st.sidebar:
    if IS_DEMO:
        st.title("🛠️ Multi-Trade Engine")
        st.caption("Demo Mode (Internal Controls Visible)")
    else:
        preview_brand = st.session_state.catalog[st.session_state.active_trade]["brand"]
        st.title(preview_brand["company_name"])
        st.caption("Quote & Proposal Portal")

    if ALLOW_TRADE_SWITCH:
        selected_trade = st.selectbox(
            "Active Trade Preset",
            options=trade_names,
            index=trade_names.index(st.session_state.active_trade)
            if st.session_state.active_trade in trade_names
            else 0,
        )
        if selected_trade != st.session_state.active_trade:
            st.session_state.active_trade = selected_trade
            st.session_state.last_copy = None
            st.rerun()
    else:
        selected_trade = st.session_state.active_trade

    t_data = st.session_state.catalog[st.session_state.active_trade]
    brand = t_data["brand"]
    settings = t_data["settings"]

    st.markdown(f"**Service Area:** {brand['service_area']}")

    if IS_DEMO:
        st.divider()
        api_key = st.text_input(
            "Gemini API Key (Optional)",
            value=api_key_default,
            type="password",
            help="Leave blank to use instant built-in scope & SMS templates ($0 zero-key mode).",
        )
        gemini_model = st.selectbox(
            "AI Model",
            options=GEMINI_MODELS,
            index=GEMINI_MODELS.index(default_model),
        )
        if api_key.strip():
            st.success("AI Scope Writer Ready", icon="✨")
        else:
            st.info("Running Zero-Key Smart Templates")
    else:
        # Read silently from Streamlit Secrets / env vars — never expose to client
        api_key = api_key_default
        gemini_model = default_model

    st.divider()
    valid_days = int(st.number_input("Quote Valid (Days)", min_value=1, max_value=90, value=int(DEFAULT_CLIENT_CONFIG["quote_valid_days"])))
    deposit_pct = int(st.number_input("Deposit Required (%)", min_value=0, max_value=100, value=int(DEFAULT_CLIENT_CONFIG["deposit_pct"]), step=5))
    if _get_secret("APP_PIN", DEFAULT_CLIENT_CONFIG["default_pin"]) != "":
        if st.button("Lock Portal", width="stretch"):
            st.session_state.authenticated = False
            st.rerun()


# --- Brand Banner ---
accent_hex = brand.get("accent_hex", "#1E3A5F")
st.markdown(
    f"""
    <div style="background: linear-gradient(120deg, {accent_hex} 0%, #0F172A 100%);
                padding: 1.15rem 1.4rem; border-radius: 12px; color: white; margin-bottom: 1rem;">
      <div style="font-size: 0.78rem; letter-spacing: 0.08em; opacity: 0.85; text-transform: uppercase;">
        {selected_trade} · 60-Second Quote Portal
      </div>
      <div style="font-size: 1.65rem; font-weight: 800; line-height: 1.2; margin-top: 2px;">
        {brand['company_name']}
      </div>
      <div style="font-size: 0.92rem; opacity: 0.9; margin-top: 3px;">
        {brand['tagline']} -- {brand['service_area']}
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)


tab_quote, tab_matrix, tab_log = st.tabs([
    "⚡ Quote Builder",
    "🧮 Pricing & Branding",
    "📋 Saved Quotes & Loom Demo" if IS_DEMO else "📋 Saved Quotes",
])


# ===========================================================================
# TAB 1: QUOTE BUILDER
# ===========================================================================

with tab_quote:
    services_list = t_data["services"]
    tiers_list = t_data["tiers"]
    addons_list = t_data["addons"]

    left_col, right_col = st.columns([1.05, 1.35], gap="large")

    with left_col:
        st.subheader("1. Job & Client Details")
        c1, c2 = st.columns(2)
        client_name = c1.text_input("Client Name", placeholder="e.g., Sarah Jenkins")
        client_phone = c2.text_input("Client Phone", placeholder="(804) 555-0100")
        c3, c4 = st.columns(2)
        client_address = c3.text_input("Address / Neighborhood", placeholder="e.g., The Fan, Richmond")
        client_email = c4.text_input("Client Email", placeholder="sarah@email.com")

        svc_names = [s["service"] for s in services_list]
        chosen_svc_name = st.selectbox("Service Type", options=svc_names)
        service_row = next(s for s in services_list if s["service"] == chosen_svc_name)

        q1, q2 = st.columns([1.2, 1.0])
        qty = q1.number_input(
            f"Measured Quantity ({service_row['unit']})",
            min_value=1.0,
            value=float(settings["default_unit_qty"]),
            step=float(settings["qty_step"]),
        )
        crew_size_live = q2.number_input(
            "Crew Size",
            min_value=1,
            max_value=12,
            value=int(settings["crew_size"]),
        )

        m1, m2 = st.columns(2)
        diff_label = m1.selectbox("Prep / Difficulty", options=list(DIFFICULTY_MULTIPLIERS.keys()), index=1)
        height_label = m2.selectbox(settings.get("stories_label", "Height / Access"), options=list(HEIGHT_MULTIPLIERS.keys()), index=0)

        with st.expander("➕ Trade Add-Ons & Line Items", expanded=False):
            chosen_addons: list[dict[str, Any]] = []
            for idx, ad in enumerate(addons_list):
                ac1, ac2 = st.columns([1.6, 1.0])
                checked = ac1.checkbox(
                    f"{ad['addon']} (${ad['cost']:,.2f}/{ad['unit']})",
                    key=f"ad_chk_{selected_trade}_{idx}",
                )
                ad_qty = ac2.number_input(
                    f"Qty ({ad['unit']})",
                    min_value=0.0,
                    value=1.0 if checked else 0.0,
                    step=1.0,
                    disabled=not checked,
                    key=f"ad_qty_{selected_trade}_{idx}",
                    label_visibility="collapsed",
                )
                if checked and ad_qty > 0:
                    chosen_addons.append({
                        "addon": ad["addon"],
                        "unit": ad["unit"],
                        "qty": ad_qty,
                        "cost": float(ad["cost"]),
                        "hours_per_unit": float(ad["hours_per_unit"]),
                    })

        with st.expander("🛡️ Margin Guardrail & Price Override", expanded=False):
            g1, g2, g3 = st.columns(3)
            rec_tier_choice = g1.selectbox(
                "Recommended Tier",
                options=[t["tier"] for t in tiers_list],
                index=min(1, len(tiers_list) - 1),
            )
            discount_pct = g2.number_input("Discount (%)", min_value=0.0, max_value=40.0, value=0.0, step=1.0)
            manual_override = g3.number_input(
                "Override Rec. Price ($)",
                min_value=0.0,
                value=0.0,
                step=25.0,
                help="Leave 0 to price automatically from Target Margin %.",
            )

        walkthrough_notes = st.text_area(
            "Site Walkthrough Notes (feeds Scope & SMS)",
            placeholder="e.g., Dog in backyard, wants completion before next Friday, north wall shows mildew/peeling...",
            height=80,
        )

    live_settings = dict(settings)
    live_settings["crew_size"] = int(crew_size_live)
    calc = compute_trade_quote(
        service_row=service_row,
        qty=float(qty),
        difficulty_mult=DIFFICULTY_MULTIPLIERS[diff_label],
        height_mult=HEIGHT_MULTIPLIERS[height_label],
        tiers=tiers_list,
        selected_addons=chosen_addons,
        settings=live_settings,
        manual_price_override=float(manual_override),
        discount_pct=float(discount_pct),
        recommended_tier_name=rec_tier_choice,
    )
    rec = calc["recommended"]

    with right_col:
        st.subheader("2. Live Quote & Margin Guardrails")

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Recommended Quote", f"${rec['quote_price']:,.0f}", rec["tier"])
        k2.metric("Gross Margin", f"{rec['margin_pct']:.1f}%", f"${rec['gross_profit']:,.0f} profit")
        k3.metric("Crew Duration", f"{rec['crew_days']:g} day(s)", f"{rec['labor_hours']:.1f} labor hrs")
        k4.metric("Deposit Due", f"${rec['quote_price'] * deposit_pct / 100:,.0f}", f"{deposit_pct}% to lock")

        if rec["status"] == "BELOW FLOOR":
            st.error(
                f"🚨 Margin Guardrail Alert: **{rec['margin_pct']:.1f}%** is below your "
                f"**{calc['floor_margin_pct']:.0f}% floor**. Raise price or trim discount before sending."
            )
        elif rec["status"] == "WATCH":
            st.warning(
                f"⚠️ Margin Watch: **{rec['margin_pct']:.1f}%** sits between floor "
                f"({calc['floor_margin_pct']:.0f}%) and target ({calc['target_margin_pct']:.0f}%)."
            )
        else:
            st.success(
                f"✅ Margin Guardrail Healthy: **{rec['margin_pct']:.1f}%** meets/beats target "
                f"({calc['target_margin_pct']:.0f}%)."
            )

        tier_cols = st.columns(len(calc["tiers"]))
        for col, t in zip(tier_cols, calc["tiers"]):
            with col:
                with st.container(border=True):
                    badge = " ⭐ RECOMMENDED" if t["tier"] == rec["tier"] else ""
                    st.markdown(f"**{t['package_name']}**{badge}")
                    st.markdown(f"### ${t['quote_price']:,.0f}")
                    st.caption(f"Margin: **{t['margin_pct']:.1f}%** · {t['crew_days']:g}d · {t['warranty']}")
                    st.write(t["highlights"])

        with st.expander("Cost Breakdown (Internal Only -- Never Shown on PDF)", expanded=False):
            cost_df = pd.DataFrame([
                {
                    "Tier": t["package_name"],
                    "Labor ($)": f"${t['labor_cost']:,.0f}",
                    "Materials ($)": f"${t['material_cost']:,.0f}",
                    "Add-Ons ($)": f"${t['addon_cost']:,.0f}",
                    "Mob. Fee ($)": f"${t['mobilization_fee']:,.0f}",
                    "Loaded Cost ($)": f"${t['loaded_cost']:,.0f}",
                    "Quote ($)": f"${t['quote_price']:,.0f}",
                    "Margin %": f"{t['margin_pct']:.1f}%",
                }
                for t in calc["tiers"]
            ])
            st.dataframe(cost_df, width="stretch", hide_index=True)

        st.divider()
        st.subheader("3. Scope Builder, Follow-Up SMS & PDF Export")

        b1, b2 = st.columns(2)
        gen_copy_btn = b1.button(
            "✨ Generate Scope & Follow-Up Texts" if api_key.strip() else "⚡ Refresh Scope & Follow-Up Texts",
            type="primary",
            width="stretch",
        )
        save_quote_btn = b2.button("💾 Save Quote to Log", width="stretch")

        default_copy = build_deterministic_copy(
            brand=brand, trade=selected_trade, service_row=service_row, qty=float(qty),
            client_name=client_name, client_address=client_address, addons=chosen_addons,
            rec=rec, walkthrough_notes=walkthrough_notes, valid_days=valid_days, deposit_pct=deposit_pct,
        )
        if gen_copy_btn:
            if api_key.strip():
                try:
                    with st.spinner("Drafting polished scope & follow-up texts with Gemini..."):
                        st.session_state.last_copy = generate_ai_copy(
                            api_key=api_key, model_name=gemini_model, brand=brand,
                            trade=selected_trade, service_row=service_row, qty=float(qty),
                            client_name=client_name, client_address=client_address,
                            addons=chosen_addons, rec=rec, walkthrough_notes=walkthrough_notes,
                            valid_days=valid_days, deposit_pct=deposit_pct,
                        )
                    st.success(f"Generated via {st.session_state.last_copy['source']}" if IS_DEMO else "Scope and follow-up texts updated.")
                except Exception as exc:
                    if IS_DEMO:
                        st.warning(f"AI call hit an issue ({exc}). Using instant smart template instead.")
                    else:
                        st.info("Generated scope and follow-up texts using standard templates.")
                    st.session_state.last_copy = default_copy
            else:
                st.session_state.last_copy = default_copy

        active_copy = st.session_state.last_copy if st.session_state.last_copy else default_copy

        quote_id = f"Q-{st.session_state.quote_counter}"
        pdf_bytes = build_proposal_pdf(
            brand=brand, trade=selected_trade, quote_id=quote_id,
            client_name=client_name, client_address=client_address,
            client_phone=client_phone, client_email=client_email,
            service_row=service_row, qty=float(qty), addons=chosen_addons,
            calc=calc, scope_bullets=active_copy["scope_bullets"],
            exclusions=t_data["exclusions"], valid_days=valid_days, deposit_pct=deposit_pct,
        )
        safe_name = re.sub(r"[^a-zA-Z0-9]+", "_", (client_name or "proposal").strip()).strip("_") or "proposal"
        st.download_button(
            label=f"📄 Download Branded PDF Proposal ({quote_id}_{safe_name}.pdf)",
            data=pdf_bytes,
            file_name=f"{quote_id}_{safe_name}.pdf",
            mime="application/pdf",
            width="stretch",
        )

        if save_quote_btn:
            st.session_state.saved_quotes.insert(0, {
                "quote_id": quote_id,
                "date": date.today().isoformat(),
                "trade": selected_trade,
                "company": brand["company_name"],
                "client": client_name or "Unnamed Lead",
                "phone": client_phone,
                "service": service_row["service"],
                "qty": f"{qty:g} {service_row['unit']}",
                "rec_tier": rec["package_name"],
                "price": rec["quote_price"],
                "margin_pct": rec["margin_pct"],
                "status": rec["status"],
            })
            st.session_state.quote_counter += 1
            st.success(f"Saved **{quote_id}** to Tab 3 (Saved Quotes Log).")

        with st.expander("📋 Copy-Paste Follow-Up SMS Sequence", expanded=True):
            sms_tabs = st.tabs(["Instant Send", "48-Hr Bump", "7-Day Check-In"])
            with sms_tabs[0]:
                st.code(active_copy["sms_initial"], language=None)
            with sms_tabs[1]:
                st.code(active_copy["sms_followup_48h"], language=None)
            with sms_tabs[2]:
                st.code(active_copy["sms_closeout_7d"], language=None)
            if IS_DEMO:
                st.caption(f"Copy source: {active_copy.get('source', 'Smart Template')}")


# ===========================================================================
# TAB 2: CUSTOM PRICING MATRIX & WHITE-LABEL SETTINGS
# ===========================================================================

with tab_matrix:
    st.subheader(f"Customize Pricing & Branding -- {selected_trade}")
    st.caption(
        "Any edit below updates Tab 1 quotes and PDF proposals immediately. "
        "Download the JSON config at the bottom to clone/save setups per client."
    )

    with st.expander("🏢 Company Branding & Guardrails", expanded=True):
        bc1, bc2, bc3 = st.columns(3)
        brand["company_name"] = bc1.text_input("Company Name", value=brand["company_name"])
        brand["phone"] = bc2.text_input("Phone", value=brand["phone"])
        brand["email"] = bc3.text_input("Email", value=brand["email"])

        bc4, bc5, bc6 = st.columns([1.4, 1.2, 0.6])
        brand["service_area"] = bc4.text_input("Service Area", value=brand["service_area"])
        brand["license_note"] = bc5.text_input(
            "License / Cert Footnote (Optional)",
            value=brand.get("license_note", ""),
            placeholder="e.g., VA Class C Licensed & Insured | EPA RRP Certified",
        )
        brand["accent_hex"] = bc6.color_picker("Accent Color", value=brand.get("accent_hex", "#1E3A5F"))
        brand["tagline"] = st.text_input("Header Tagline", value=brand["tagline"])

        sc1, sc2, sc3, sc4, sc5 = st.columns(5)
        settings["overhead_pct"] = sc1.number_input("Overhead %", 0.0, 45.0, float(settings["overhead_pct"]), 1.0)
        settings["target_margin_pct"] = sc2.number_input("Target Margin %", 10.0, 80.0, float(settings["target_margin_pct"]), 1.0)
        settings["floor_margin_pct"] = sc3.number_input("Floor Margin %", 5.0, 75.0, float(settings["floor_margin_pct"]), 1.0)
        settings["min_job_price"] = sc4.number_input("Min Job ($)", 0.0, 5000.0, float(settings["min_job_price"]), 25.0)
        settings["mobilization_fee"] = sc5.number_input("Mob. Fee ($)", 0.0, 1000.0, float(settings["mobilization_fee"]), 10.0)

    st.markdown("**Service Rates** *(per unit direct cost before overhead & margin)*")
    edited_services = st.data_editor(
        pd.DataFrame(t_data["services"]),
        num_rows="dynamic",
        width="stretch",
        key=f"svc_ed_{selected_trade}",
    )

    st.markdown("**Good / Better / Best Tier Multipliers & Specs**")
    edited_tiers = st.data_editor(
        pd.DataFrame(t_data["tiers"]),
        num_rows="fixed",
        width="stretch",
        key=f"tier_ed_{selected_trade}",
    )

    st.markdown("**Optional Add-On Catalog**")
    edited_addons = st.data_editor(
        pd.DataFrame(t_data["addons"]),
        num_rows="dynamic",
        width="stretch",
        key=f"addon_ed_{selected_trade}",
    )

    exclusions_text = st.text_area(
        "Proposal Exclusions (one per line)",
        value="\n".join(t_data["exclusions"]),
        height=95,
    )

    if st.button("Apply Matrix Changes", type="primary"):
        clean_svcs = [r for r in edited_services.to_dict("records") if str(r.get("service", "")).strip()]
        clean_ads = [r for r in edited_addons.to_dict("records") if str(r.get("addon", "")).strip()]
        if clean_svcs:
            t_data["services"] = clean_svcs
        t_data["tiers"] = edited_tiers.to_dict("records")
        t_data["addons"] = clean_ads
        t_data["exclusions"] = [ln.strip() for ln in exclusions_text.splitlines() if ln.strip()]
        st.session_state.last_copy = None
        st.success(f"Updated pricing matrix for **{selected_trade}**!")
        st.rerun()

    if ALLOW_TRADE_SWITCH:
        st.divider()
        st.markdown("**Add a Brand-New Trade Preset** *(Electrical, Plumbing, HVAC, Concrete, Tree Service, etc.)*")
        nt1, nt2, nt3 = st.columns([1.4, 1.4, 0.8])
        new_trade_name = nt1.text_input("New Trade Name", placeholder="e.g., Concrete & Masonry")
        new_brand_name = nt2.text_input("Contractor Brand Name", placeholder="e.g., Shockoe Slip Concrete")
        if nt3.button("Create Preset", width="stretch"):
            nt_clean = new_trade_name.strip()
            if nt_clean and nt_clean not in st.session_state.catalog:
                cloned = copy.deepcopy(t_data)
                if new_brand_name.strip():
                    cloned["brand"]["company_name"] = new_brand_name.strip()
                st.session_state.catalog[nt_clean] = cloned
                st.session_state.active_trade = nt_clean
                st.success(f"Created trade preset **{nt_clean}** -- customize its rates above!")
                st.rerun()
            elif nt_clean in st.session_state.catalog:
                st.warning("That trade name already exists.")

    st.divider()
    ex1, ex2 = st.columns(2)
    export_payload = json.dumps(
        st.session_state.catalog if ALLOW_TRADE_SWITCH else {selected_trade: t_data},
        indent=2,
    )
    ex1.download_button(
        "⬇️ Download Full Multi-Trade Config JSON" if IS_DEMO else "⬇️ Backup Pricing Settings",
        data=export_payload,
        file_name="all_trades_config.json" if IS_DEMO else "pricing_settings_backup.json",
        mime="application/json",
        width="stretch",
    )
    uploaded_cfg = ex2.file_uploader(
        "Upload Client Config JSON" if IS_DEMO else "Restore Pricing Settings Backup",
        type=["json"],
        label_visibility="collapsed",
    )
    if uploaded_cfg is not None:
        try:
            loaded_cfg = json.loads(uploaded_cfg.read().decode("utf-8"))
            if isinstance(loaded_cfg, dict) and loaded_cfg:
                if ALLOW_TRADE_SWITCH:
                    st.session_state.catalog = loaded_cfg
                    st.session_state.active_trade = next(iter(loaded_cfg.keys()))
                else:
                    st.session_state.catalog.update(loaded_cfg)
                    if selected_trade not in loaded_cfg:
                        st.session_state.active_trade = next(iter(loaded_cfg.keys()))
                st.success("Pricing settings restored!" if not IS_DEMO else "Loaded custom client config JSON!")
                st.rerun()
        except Exception as exc:
            st.error(f"Invalid config JSON: {exc}")


# ===========================================================================
# TAB 3: SAVED QUOTES LOG & 45-SECOND LOOM DEMO SCRIPT
# ===========================================================================

with tab_log:
    st.subheader("Saved Quotes Log (This Session)")
    if st.session_state.saved_quotes:
        log_df = pd.DataFrame(st.session_state.saved_quotes)
        st.dataframe(log_df, width="stretch", hide_index=True)

        total_pipe = sum(float(q["price"]) for q in st.session_state.saved_quotes)
        avg_margin = sum(float(q["margin_pct"]) for q in st.session_state.saved_quotes) / len(st.session_state.saved_quotes)
        lm1, lm2, lm3 = st.columns(3)
        lm1.metric("Saved Quotes", len(st.session_state.saved_quotes))
        lm2.metric("Pipeline Quoted", f"${total_pipe:,.0f}")
        lm3.metric("Avg Margin", f"{avg_margin:.1f}%")

        csv_buf = io.StringIO()
        writer = csv.DictWriter(csv_buf, fieldnames=list(st.session_state.saved_quotes[0].keys()))
        writer.writeheader()
        writer.writerows(st.session_state.saved_quotes)
        st.download_button(
            "⬇️ Export Quote Log CSV",
            data=csv_buf.getvalue().encode("utf-8"),
            file_name="saved_quotes_log.csv",
            mime="text/csv",
        )
    else:
        st.info("Click **Save Quote to Log** in Tab 1 to track estimates and export CSVs.")

    if IS_DEMO:
        st.divider()
        st.subheader(f"🎥 45-Second Loom Outreach Script ({brand['company_name']})")
        st.code(
            f'"Hey [Owner Name] -- quick 45-second mockup I built for {brand["company_name"]}.\n\n'
            f"Instead of losing evenings writing quotes by hand, you punch in the job size for "
            f"{selected_trade.lower()}, pick difficulty + add-ons, and it spits out Good/Better/Best "
            f"pricing with your margin guardrail already locked in--so you never accidentally underbid.\n\n"
            f"One click downloads a clean branded PDF proposal plus your follow-up text messages.\n\n"
            f"I'm a local student setting these up for Central VA shops for a flat one-time fee--no "
            f'monthly SaaS contract. Want me to send over your live test link with your exact rates plugged in?"',
            language=None,
        )

