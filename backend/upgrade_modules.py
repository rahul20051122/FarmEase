"""
FarmEase Upgrade Modules
Provides SQLite migrations and API endpoints for:
- Secure role-based admin & user workspace endpoints
- Live Dashboard stats & Activity logging
- Weather Forecast & Agricultural Alerts
- Farmer Income & Expense Tracker (strict per-user isolation)
- Smart Irrigation Advisory & History
- Farmer Community (Posts, Comments, Likes, Reports, Moderation)
- Centralized Notification Center
- Government Schemes & Eligibility Checker
- Agricultural Waste Marketplace Listings & Order Tracking
- Saved Crop Recommendations & User/Admin Dashboards
"""

import os
import re
import io
import csv
import json
import secrets
import urllib.request
import urllib.parse
from datetime import datetime
from flask import Blueprint, request, jsonify, Response

upgrade_bp = Blueprint("upgrade_bp", __name__)


def clean_env_key(name):
    val = (os.environ.get(name) or "").strip()
    if not val or val.startswith("your_") or val.endswith("_here"):
        return ""
    return val


def normalize_indian_phone(raw):
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def is_valid_indian_phone(digits):
    return bool(re.match(r"^[6-9]\d{9}$", digits)) and len(set(digits)) > 1


def mask_phone(digits):
    if len(digits) == 10:
        return f"+91 {digits[:2]}XXXX{digits[-4:]}"
    return digits


# ─── Database Hooks (bound from app.py) ──────────────────────
_get_db = None
_get_user_from_token = None
_create_token = None
_hash_password = None


def bind_helpers(get_db_fn, get_user_fn, create_token_fn, hash_password_fn):
    global _get_db, _get_user_from_token, _create_token, _hash_password
    _get_db = get_db_fn
    _get_user_from_token = get_user_fn
    _create_token = create_token_fn
    _hash_password = hash_password_fn


def _auth_user():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    if not token:
        return None
    return _get_user_from_token(token)


def log_activity(conn, user_id, actor_name, actor_role, action, details=""):
    try:
        conn.execute(
            """INSERT INTO activity_logs (user_id, actor_name, actor_role, action, details)
               VALUES (?, ?, ?, ?, ?)""",
            (user_id, actor_name or "Guest", actor_role or "visitor", action, details),
        )
    except Exception:
        pass


def push_notification(conn, user_id, category, title, message):
    try:
        conn.execute(
            """INSERT INTO user_notifications (user_id, category, title, message, is_read)
               VALUES (?, ?, ?, ?, 0)""",
            (user_id, category, title, message),
        )
    except Exception:
        pass


# ─── Non-Destructive Schema Migrations ───────────────────────
def run_upgrade_migrations(conn):
    # 1. Extend users table for session audit & department without collecting Aadhaar
    cur = conn.execute("PRAGMA table_info(users)")
    existing_user_cols = {row["name"] for row in cur.fetchall()}
    for col_name, col_def in [
        ("department", "TEXT DEFAULT ''"),
        ("last_login_at", "TEXT DEFAULT ''"),
        ("login_count", "INTEGER DEFAULT 0"),
    ]:
        if col_name not in existing_user_cols:
            try:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")
            except Exception:
                pass

    # Scrub any legacy Aadhaar values if present from prior revisions
    if "aadhaar_hash" in existing_user_cols:
        try:
            conn.execute("UPDATE users SET aadhaar_hash = '', aadhaar_masked = '' WHERE aadhaar_hash != '' OR aadhaar_masked != ''")
        except Exception:
            pass

    # 2. Extend listings table for Waste Marketplace rich fields
    cur = conn.execute("PRAGMA table_info(listings)")
    existing_listing_cols = {row["name"] for row in cur.fetchall()}
    for col_name, col_def in [
        ("item_type", "TEXT DEFAULT 'Crop Residue'"),
        ("unit", "TEXT DEFAULT 'Tons'"),
        ("grade", "TEXT DEFAULT ''"),
        ("farmer_name", "TEXT DEFAULT ''"),
        ("farmer_phone", "TEXT DEFAULT ''"),
        ("emoji", "TEXT DEFAULT '🌾'"),
        ("bg_class", "TEXT DEFAULT 'bg-amber-50'"),
    ]:
        if col_name not in existing_listing_cols:
            try:
                conn.execute(f"ALTER TABLE listings ADD COLUMN {col_name} {col_def}")
            except Exception:
                pass

    # 3. Waste Marketplace Orders
    conn.execute("""
        CREATE TABLE IF NOT EXISTS waste_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_number TEXT UNIQUE NOT NULL,
            listing_id INTEGER NOT NULL,
            seller_id INTEGER NOT NULL,
            buyer_id INTEGER NOT NULL,
            buyer_name TEXT NOT NULL,
            buyer_phone TEXT NOT NULL,
            item_title TEXT NOT NULL,
            requested_qty REAL NOT NULL,
            unit TEXT DEFAULT 'Tons',
            unit_price REAL NOT NULL,
            total_amount REAL NOT NULL,
            notes TEXT DEFAULT '',
            status TEXT DEFAULT 'REQUESTED',
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (listing_id) REFERENCES listings(id),
            FOREIGN KEY (seller_id) REFERENCES users(id),
            FOREIGN KEY (buyer_id) REFERENCES users(id)
        )
    """)

    # 4. Farm Finance Records (strictly per-user)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS farm_finance_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            record_type TEXT NOT NULL,
            category TEXT NOT NULL,
            crop_name TEXT DEFAULT '',
            season TEXT DEFAULT 'Kharif',
            amount REAL NOT NULL,
            record_date TEXT NOT NULL,
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # 5. Smart Irrigation Logs
    conn.execute("""
        CREATE TABLE IF NOT EXISTS irrigation_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            crop_name TEXT NOT NULL,
            soil_type TEXT NOT NULL,
            farm_acres REAL NOT NULL,
            method TEXT NOT NULL,
            recommended_liters REAL NOT NULL,
            water_saved_liters REAL DEFAULT 0,
            weather_note TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            logged_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # 6. Farmer Community Tables
    conn.execute("""
        CREATE TABLE IF NOT EXISTS community_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            category TEXT DEFAULT 'Experience',
            crop_tag TEXT DEFAULT 'General',
            content TEXT NOT NULL,
            likes_count INTEGER DEFAULT 0,
            comments_count INTEGER DEFAULT 0,
            reports_count INTEGER DEFAULT 0,
            status TEXT DEFAULT 'ACTIVE',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS community_comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (post_id) REFERENCES community_posts(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS community_likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(post_id, user_id),
            FOREIGN KEY (post_id) REFERENCES community_posts(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS community_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            reporter_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            status TEXT DEFAULT 'OPEN',
            admin_notes TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (post_id) REFERENCES community_posts(id),
            FOREIGN KEY (reporter_id) REFERENCES users(id)
        )
    """)

    # 7. Notification Center (user_id NULL = broadcast to all)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER DEFAULT NULL,
            category TEXT DEFAULT 'system',
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notification_reads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            notification_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            read_at TEXT DEFAULT (datetime('now')),
            UNIQUE(notification_id, user_id)
        )
    """)

    # 8. Saved Recommendations
    conn.execute("""
        CREATE TABLE IF NOT EXISTS saved_recommendations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            crop_name TEXT NOT NULL,
            soil_type TEXT DEFAULT '',
            season TEXT DEFAULT '',
            state TEXT DEFAULT '',
            district TEXT DEFAULT '',
            summary TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # 9. Government Schemes Registry
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schemes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            short_desc TEXT NOT NULL,
            benefits TEXT NOT NULL,
            eligibility_rules TEXT NOT NULL,
            min_land_acres REAL DEFAULT 0,
            max_land_acres REAL DEFAULT 999,
            target_roles TEXT DEFAULT 'farmer',
            documents TEXT NOT NULL,
            apply_steps TEXT NOT NULL,
            official_url TEXT NOT NULL,
            verified_source TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # 10. Activity Logs
    conn.execute("""
        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER DEFAULT NULL,
            actor_name TEXT DEFAULT 'System',
            actor_role TEXT DEFAULT 'system',
            action TEXT NOT NULL,
            details TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    # Indexes
    conn.execute("CREATE INDEX IF NOT EXISTS idx_finance_user ON farm_finance_records(user_id, record_date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_irrigation_user ON irrigation_logs(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_community_status ON community_posts(status, id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_waste_orders_parties ON waste_orders(buyer_id, seller_id)")

    # Seed verified Government Schemes if empty
    if conn.execute("SELECT COUNT(*) FROM schemes").fetchone()[0] == 0:
        schemes_seed = [
            (
                "PM-KISAN Samman Nidhi",
                "Income Support",
                "Direct annual income support of ₹6,000 in three equal ₹2,000 installments for landholding farmer families.",
                "₹6,000 per year transferred via DBT into Aadhaar-seeded bank accounts (₹2,000 every 4 months).",
                "Cultivable landholding farmer families across India (subject to exclusion criteria for institutional landholders and income-tax payers).",
                0.0, 999.0, "farmer",
                "Aadhaar Card, Land Ownership Record (RoR/Khatauni), Aadhaar-linked Bank Account, Active Mobile Number (for e-KYC).",
                "1) Visit pmkisan.gov.in or nearest CSC.\n2) Complete mandatory e-KYC with Aadhaar OTP/biometric.\n3) Submit land record details under New Farmer Registration.",
                "https://pmkisan.gov.in/",
                "Department of Agriculture & Farmers Welfare (pmkisan.gov.in)"
            ),
            (
                "PM-KUSUM (Solar Agriculture Pumps)",
                "Solar & Energy",
                "Subsidy support for standalone solar water pumps (Component-B) and solarization of grid-connected pumps (Component-C).",
                "Up to 60% combined Central + State government subsidy (and up to 30% bank loan support) on standalone solar pumps (up to 7.5 HP standard; state norms vary).",
                "Individual farmers, FPOs, water user associations, and panchayats with agricultural land and irrigation need.",
                0.25, 999.0, "farmer",
                "Aadhaar Card, Land Record / 7-12 Extract, Bank Passbook, Passport Photo, Existing Pump/Borewell Details (if Component-C).",
                "1) Apply only through your State Nodal Agency portal listed on pmkusum.mnre.gov.in.\n2) Verify vendor empanelment and submit farmer share after sanction.",
                "https://pmkusum.mnre.gov.in/",
                "Ministry of New and Renewable Energy (mnre.gov.in)"
            ),
            (
                "PMFBY (Pradhan Mantri Fasal Bima Yojana)",
                "Crop Insurance",
                "Yield-based and weather-indexed crop insurance protecting farmers against natural calamities, pests, and post-harvest losses.",
                "Comprehensive crop loss coverage; farmer premium capped at 2% for Kharif, 1.5% for Rabi, and 5% for commercial/horticultural crops (rest subsidized).",
                "All farmers (loanee & non-loanee, sharecroppers/tenant farmers where notified by state) growing notified crops in notified areas.",
                0.0, 999.0, "farmer",
                "Aadhaar Card, Bank Passbook, Land Record / Tenancy Agreement, Sowing Certificate / Patwari Report.",
                "1) Apply via pmfby.gov.in, CSC, or bank branch before the seasonal cut-off date.\n2) Report crop loss within 72 hours via the Crop Insurance App or helpline 14447.",
                "https://pmfby.gov.in/",
                "Ministry of Agriculture & Farmers Welfare (pmfby.gov.in)"
            ),
            (
                "PMKSY – Per Drop More Crop (Micro Irrigation)",
                "Irrigation",
                "Financial assistance for installing Drip and Sprinkler micro-irrigation systems to reduce water use and increase yield.",
                "Subsidy pattern typically 55% for Small & Marginal farmers and 45% for other farmers (exact percentage varies by state top-ups).",
                "Farmers owning or leasing agricultural land with a valid water source.",
                0.2, 12.5, "farmer",
                "Aadhaar Card, Land Record, Bank Account Details, Water Source Proof, Quotation from Registered Micro-Irrigation Vendor.",
                "1) Register on your State Agriculture/Horticulture Micro-Irrigation portal or pmksy.gov.in.\n2) After field inspection, install approved drip/sprinkler equipment.",
                "https://pmksy.gov.in/",
                "Pradhan Mantri Krishi Sinchayee Yojana (pmksy.gov.in)"
            ),
            (
                "Soil Health Card (SHC) Scheme",
                "Soil & Inputs",
                "Free/nominal soil sample testing across 12 parameters (NPK, pH, EC, Organic Carbon, micronutrients) with crop-wise fertilizer advice.",
                "Reduces unnecessary urea/DAP costs by providing scientific crop-specific soil nutrient dosage recommendations.",
                "All farmers across India.",
                0.0, 999.0, "farmer",
                "Aadhaar Card / Mobile Number, Farm Survey/Khasra Number, Soil Sample from Field.",
                "1) Contact your nearest Krishi Vigyan Kendra (KVK) or State Soil Testing Lab.\n2) View and download Soil Health Card reports via soilhealth.dac.gov.in.",
                "https://soilhealth.dac.gov.in/",
                "Ministry of Agriculture (soilhealth.dac.gov.in)"
            ),
            (
                "Kisan Credit Card (KCC) & Modified Interest Subvention",
                "Credit & Loans",
                "Short-term working capital crop loans at subsidized interest rates for seeds, fertilizers, pesticides, and allied activities.",
                "Up to ₹3 lakh short-term crop loan at 7% base interest, reduced to 4% effective interest for prompt repayment (3% prompt repayment incentive).",
                "All individual/joint farmers, owner-cultivators, tenant farmers, oral lessees, and SHGs/JLGs.",
                0.0, 999.0, "farmer",
                "Aadhaar Card, PAN (for higher limits), Land Ownership/Tenancy Proof, Passport Photo, Bank KYC.",
                "1) Apply at any Cooperative Bank, RRB, or Scheduled Commercial Bank branch or via JanSamarth portal.\n2) Submit land & crop sowing details for sanction.",
                "https://www.jansamarth.in/",
                "RBI / NABARD / Dept. of Financial Services"
            ),
            (
                "e-NAM (National Agriculture Market)",
                "Market Access",
                "Pan-India electronic trading portal networking APMC mandis for transparent price discovery and online payment.",
                "Direct bidding access across mandis, assaying quality checks, and direct bank settlement without opaque middleman deductions.",
                "Farmers, FPOs, and licensed traders/buyers.",
                0.0, 999.0, "farmer",
                "Aadhaar Card / Voter ID, Bank Passbook & IFSC, Mobile Number.",
                "1) Register online at enam.gov.in or at your local APMC e-NAM helpdesk.\n2) Bring produce for quality assaying and e-bidding.",
                "https://enam.gov.in/",
                "Small Farmers Agribusiness Consortium (enam.gov.in)"
            ),
        ]
        conn.executemany(
            """INSERT INTO schemes (name, category, short_desc, benefits, eligibility_rules,
               min_land_acres, max_land_acres, target_roles, documents, apply_steps, official_url, verified_source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            schemes_seed,
        )

    # Seed initial waste residue listings if residue listings don't exist yet in `listings`
    residue_count = conn.execute(
        "SELECT COUNT(*) FROM listings WHERE item_type != '' AND category IN ('Crop Straw', 'Husk & Shells', 'Stalks & Bagasse')"
    ).fetchone()[0]
    if residue_count == 0:
        seed_listings = [
            (1, "Baled Paddy Straw (Grade A)", "250", "2200", "Crop Straw", "Karnal, Haryana",
             "Tightly baled, moisture < 12%, ready for bio-coal & pellet plants.", "Paddy Straw Bales", "Tons",
             "Moisture < 12% • Tightly Baled", "Ramesh Kumar", "+91 9812345670", "📦", "bg-amber-50"),
            (2, "Fine Shredded Wheat Straw", "120", "3400", "Crop Straw", "Sehore, Madhya Pradesh",
             "Suitable for mushroom cultivation substrate and cattle feed fodder.", "Wheat Straw (Bhusa)", "Tons",
             "Clean Dry Shred", "Suresh Patel", "+91 9845612340", "🌾", "bg-orange-50"),
            (1, "Dry Sugarcane Trash & Bagasse", "180", "1950", "Stalks & Bagasse", "Kolhapur, Maharashtra",
             "High calorific value biomass for industrial boiler furnaces and paper pulp.", "Sugarcane Bagasse", "Tons",
             "Boiler Ready", "Venkatesh Rao", "+91 9876543210", "🌿", "bg-emerald-50"),
            (1, "Chopped Dry Cotton Stalks", "145", "2100", "Stalks & Bagasse", "Adilabad, Telangana",
             "Dense woody cotton stalks suitable for briquetting, particle board, and biochar.", "Cotton Stalks (Kapas)", "Tons",
             "Sun-Dried • Woody", "Narsimha Reddy", "+91 9701234567", "🌱", "bg-lime-50"),
            (2, "Milled Dry Rice Husk (Bhusi)", "160", "2600", "Husk & Shells", "Amritsar, Punjab",
             "Clean silica-rich rice husk for biomass boilers and poultry bedding.", "Rice Husk (Bhusi)", "Tons",
             "Moisture < 10%", "Harpreet Singh", "+91 9815544332", "🍚", "bg-yellow-50"),
            (1, "Coconut Shell & Coir Husk Waste", "75", "3100", "Husk & Shells", "Pollachi, Tamil Nadu",
             "Hard coconut shells and fibrous coir waste for charcoal and cocopeat.", "Coconut Coir & Shells", "Tons",
             "Charcoal & Cocopeat Grade", "Murugan S.", "+91 9443322110", "🥥", "bg-stone-100"),
        ]
        conn.executemany(
            """INSERT INTO listings (user_id, crop, quantity, price, category, location, notes,
               item_type, unit, grade, farmer_name, farmer_phone, emoji, bg_class)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            seed_listings,
        )

    # Seed Community Posts if empty
    if conn.execute("SELECT COUNT(*) FROM community_posts").fetchone()[0] == 0:
        conn.execute(
            """INSERT INTO community_posts (user_id, title, category, crop_tag, content, likes_count, comments_count)
               VALUES
               (1, 'Saved ₹18,000/acre using Paddy Straw Baling instead of burning', 'Experience', 'Paddy',
                'This Kharif season in West Godavari we baled 22 tons of paddy straw and sold it directly to a biomass unit for ₹2,150/ton. Zero smoke and healthier soil for the Rabi pulse crop!', 14, 1),
               (2, 'Best preventive spray for Wheat Yellow Rust in cool morning dew?', 'Question', 'Wheat',
                'Seeing initial pale yellow streaks on two plots after foggy mornings. Should I start with Trichoderma/sour buttermilk or Propiconazole right away?', 9, 1)"""
        )
        conn.execute(
            """INSERT INTO community_comments (post_id, user_id, content)
               VALUES
               (1, 2, 'Great initiative! Happy Seeder + baling really improves soil organic carbon too.'),
               (2, 1, 'If stripes are already visible on >5% leaves, Propiconazole 25% EC @ 1ml/L stops spread fast; consult your local KVK for confirmation.')"""
        )

    # Seed Notification Center broadcasts if empty
    if conn.execute("SELECT COUNT(*) FROM user_notifications").fetchone()[0] == 0:
        conn.executemany(
            """INSERT INTO user_notifications (user_id, category, title, message)
               VALUES (NULL, ?, ?, ?)""",
            [
                ("scheme", "PM-KISAN e-KYC & Bank Seeding Check",
                 "Ensure Aadhaar seeding and e-KYC are completed on pmkisan.gov.in before installment release."),
                ("weather", "Check 7-Day Weather Before Spraying",
                 "Use the new Weather & Alerts tab before scheduling foliar pesticide or urea sprays."),
                ("marketplace", "Zero Stubble Burning Biomass Demand Active",
                 "Industrial pellet buyers are procuring dry paddy straw bales & cotton stalks in the Waste Market."),
            ],
        )


@upgrade_bp.route("/api/auth/admin/overview", methods=["GET"])
def legacy_admin_auth_overview():
    user = _auth_user()
    if not user or user.get("role") != "admin":
        return jsonify({"error": "Admin authentication required."}), 403

    with _get_db() as conn:
        rows = conn.execute(
            """SELECT id, name, email, role, phone, village, department,
                      verification_status, login_count, last_login_at, created_at
               FROM users
               ORDER BY COALESCE(last_login_at, created_at) DESC"""
        ).fetchall()

    records = []
    for r in rows:
        digits = normalize_indian_phone(r["phone"])
        records.append({
            "id": r["id"],
            "role": "admin" if r["role"] == "admin" else "user",
            "dbRole": r["role"],
            "name": r["name"],
            "email": r["email"],
            "maskedPhone": mask_phone(digits) if digits else (r["phone"] or "—"),
            "village": r["village"] or r["department"] or "—",
            "verificationStatus": r["verification_status"],
            "loginCount": r["login_count"] or 1,
            "lastLoginAt": r["last_login_at"] or r["created_at"],
        })

    return jsonify({
        "totalAccounts": len(records),
        "totalUsers": sum(1 for r in records if r["role"] == "user"),
        "totalAdmins": sum(1 for r in records if r["role"] == "admin"),
        "records": records,
    })


# ─── Live Dashboard & User Dashboard APIs ────────────────────
@upgrade_bp.route("/api/dashboard/stats", methods=["GET"])
def dashboard_stats():
    with _get_db() as conn:
        farmers = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'farmer'").fetchone()[0]
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        listings_count = conn.execute("SELECT COUNT(*) FROM listings WHERE status = 'active'").fetchone()[0]
        crop_stocks_count = conn.execute("SELECT COUNT(*) FROM crop_stocks WHERE status = 'ACTIVE'").fetchone()[0]
        waste_orders_count = conn.execute("SELECT COUNT(*) FROM waste_orders").fetchone()[0]
        community_count = conn.execute("SELECT COUNT(*) FROM community_posts WHERE status = 'ACTIVE'").fetchone()[0]
        ai_queries_count = conn.execute("SELECT COUNT(*) FROM activity_logs WHERE action = 'AI_QUERY'").fetchone()[0]
        recent_activities = [
            dict(r) for r in conn.execute(
                "SELECT id, actor_name, actor_role, action, details, created_at FROM activity_logs ORDER BY id DESC LIMIT 10"
            ).fetchall()
        ]
        # Category distribution for chart
        cat_rows = conn.execute(
            "SELECT category, COUNT(*) as cnt FROM listings WHERE status = 'active' GROUP BY category"
        ).fetchall()

    return jsonify({
        "registeredFarmers": farmers,
        "totalUsers": total_users,
        "activeListings": listings_count + crop_stocks_count,
        "wasteListings": listings_count,
        "wasteOrders": waste_orders_count,
        "communityPosts": community_count,
        "aiQueries": ai_queries_count,
        "recentActivities": recent_activities,
        "listingCategories": [{"category": r["category"], "count": r["cnt"]} for r in cat_rows],
    })


@upgrade_bp.route("/api/user/dashboard", methods=["GET"])
def user_dashboard_overview():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Authentication required"}), 401

    uid = user["id"]
    with _get_db() as conn:
        profile = dict(conn.execute(
            """SELECT id, name, email, phone, village, district, state, farm_size, role,
                      crops_grown, verification_status, department, created_at
               FROM users WHERE id = ?""",
            (uid,),
        ).fetchone())

        orders = [dict(r) for r in conn.execute(
            """SELECT wo.*, l.location as seller_location
               FROM waste_orders wo
               LEFT JOIN listings l ON wo.listing_id = l.id
               WHERE wo.buyer_id = ? OR wo.seller_id = ?
               ORDER BY wo.id DESC LIMIT 20""",
            (uid, uid),
        ).fetchall()]

        fin_rows = conn.execute(
            "SELECT record_type, SUM(amount) as total FROM farm_finance_records WHERE user_id = ? GROUP BY record_type",
            (uid,),
        ).fetchall()
        fin_map = {r["record_type"]: round(r["total"] or 0, 2) for r in fin_rows}

        saved_recs = [dict(r) for r in conn.execute(
            "SELECT * FROM saved_recommendations WHERE user_id = ? ORDER BY id DESC LIMIT 20",
            (uid,),
        ).fetchall()]

        my_posts = [dict(r) for r in conn.execute(
            "SELECT * FROM community_posts WHERE user_id = ? AND status != 'DELETED' ORDER BY id DESC LIMIT 15",
            (uid,),
        ).fetchall()]

    income = fin_map.get("income", 0.0)
    expense = fin_map.get("expense", 0.0)
    return jsonify({
        "profile": profile,
        "orders": orders,
        "financeSummary": {
            "totalIncome": income,
            "totalExpense": expense,
            "netProfit": round(income - expense, 2),
        },
        "savedRecommendations": saved_recs,
        "communityPosts": my_posts,
    })


@upgrade_bp.route("/api/saved-recommendations", methods=["GET", "POST"])
def handle_saved_recommendations():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Sign in to view or save recommendations"}), 401

    if request.method == "GET":
        with _get_db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM saved_recommendations WHERE user_id = ? ORDER BY id DESC",
                (user["id"],),
            ).fetchall()]
        return jsonify({"recommendations": rows})

    data = request.get_json() or {}
    crop_name = (data.get("crop_name") or "").strip()
    if not crop_name:
        return jsonify({"error": "crop_name is required"}), 400

    with _get_db() as conn:
        cur = conn.execute(
            """INSERT INTO saved_recommendations (user_id, crop_name, soil_type, season, state, district, summary)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                user["id"], crop_name,
                (data.get("soil_type") or "").strip(),
                (data.get("season") or "").strip(),
                (data.get("state") or "").strip(),
                (data.get("district") or "").strip(),
                (data.get("summary") or "").strip(),
            ),
        )
        log_activity(conn, user["id"], user["name"], user["role"], "SAVE_ADVISORY", f"Saved crop advisory: {crop_name}")
    return jsonify({"id": cur.lastrowid, "message": f"Saved {crop_name} recommendation to your profile."}), 201


@upgrade_bp.route("/api/saved-recommendations/<int:rec_id>", methods=["DELETE"])
def delete_saved_recommendation(rec_id):
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    with _get_db() as conn:
        conn.execute("DELETE FROM saved_recommendations WHERE id = ? AND user_id = ?", (rec_id, user["id"]))
    return jsonify({"message": "Removed saved recommendation"})


# ─── Feature 1: Weather Forecast & Agricultural Alerts ───────
def _weather_code_label(code):
    mapping = {
        0: ("Clear Sky", "☀️"),
        1: ("Mainly Clear", "🌤️"),
        2: ("Partly Cloudy", "⛅"),
        3: ("Overcast", "☁️"),
        45: ("Foggy", "🌫️"),
        48: ("Dense Fog", "🌫️"),
        51: ("Light Drizzle", "🌦️"),
        53: ("Moderate Drizzle", "🌦️"),
        61: ("Light Rain", "🌧️"),
        63: ("Moderate Rain", "🌧️"),
        65: ("Heavy Rain", "⛈️"),
        80: ("Rain Showers", "🌦️"),
        81: ("Heavy Showers", "⛈️"),
        82: ("Violent Showers", "⛈️"),
        95: ("Thunderstorm", "🌩️"),
        96: ("Thunderstorm & Hail", "🌩️"),
    }
    return mapping.get(int(code or 0), ("Variable Weather", "🌤️"))


def _build_weather_agro_guidance(current, daily_list):
    alerts = []
    recommendations = []
    temp = current.get("temperature", 28)
    humidity = current.get("humidity", 60)
    wind = current.get("windSpeed", 10)
    rain_prob = current.get("rainProb", 0)
    max_rain_7d = max([d.get("rainMm", 0) for d in daily_list] + [0])

    if max_rain_7d >= 35 or rain_prob >= 75:
        alerts.append({
            "severity": "high",
            "title": "Heavy Rainfall & Waterlogging Alert",
            "message": f"Significant rain forecast (up to {round(max_rain_7d, 1)} mm/day). Clear field drainage channels and suspend foliar pesticide/urea spraying."
        })
    elif rain_prob >= 45:
        recommendations.append("Moderate rain probability — postpone scheduled irrigation to save pumping energy and water.")

    if temp >= 38:
        alerts.append({
            "severity": "high",
            "title": "Heat Stress Advisory (>38°C)",
            "message": "Irrigate standing vegetables & crops early morning or after sunset; apply straw mulching to conserve soil moisture."
        })
    elif temp <= 8:
        alerts.append({
            "severity": "medium",
            "title": "Cold Wave / Frost Caution",
            "message": "Provide light evening irrigation to protect sensitive Rabi vegetables and nurseries from frost."
        })

    if wind >= 25:
        alerts.append({
            "severity": "medium",
            "title": "High Wind Speed Warning",
            "message": f"Winds around {round(wind)} km/h — avoid aerial/foliar spraying to prevent chemical drift; support banana/maize crops."
        })

    if humidity >= 78:
        recommendations.append("High humidity (>78%) increases fungal blight/rust risk — inspect undersides of leaves early morning.")

    if not recommendations:
        recommendations.append("Weather conditions look stable for routine field scouting, weeding, and precision irrigation.")

    return alerts, recommendations


@upgrade_bp.route("/api/weather/forecast", methods=["GET"])
def weather_forecast():
    city = (request.args.get("city") or "Karnal").strip()
    openweather_key = clean_env_key("OPENWEATHER_API_KEY")

    # 1. Try OpenWeatherMap if API key is configured
    if openweather_key:
        try:
            geo_url = f"https://api.openweathermap.org/geo/1.0/direct?q={urllib.parse.quote(city)},IN&limit=1&appid={openweather_key}"
            with urllib.request.urlopen(urllib.request.Request(geo_url, headers={"User-Agent": "FarmEase/1.0"}), timeout=8) as r:
                geo = json.loads(r.read().decode())
            if geo:
                lat, lon = geo[0]["lat"], geo[0]["lon"]
                loc_name = f"{geo[0].get('name', city)}, {geo[0].get('state', '')}".strip(", ")
                ow_url = f"https://api.openweathermap.org/data/2.5/forecast?lat={lat}&lon={lon}&units=metric&appid={openweather_key}"
                with urllib.request.urlopen(urllib.request.Request(ow_url, headers={"User-Agent": "FarmEase/1.0"}), timeout=8) as r2:
                    ow = json.loads(r2.read().decode())
                items = ow.get("list", [])
                if items:
                    cur = items[0]
                    current = {
                        "temperature": round(cur["main"]["temp"], 1),
                        "humidity": cur["main"]["humidity"],
                        "windSpeed": round((cur["wind"].get("speed", 0)) * 3.6, 1),
                        "rainProb": round((cur.get("pop", 0)) * 100),
                        "condition": cur["weather"][0]["description"].title(),
                        "icon": "🌤️",
                    }
                    by_day = {}
                    for entry in items:
                        d_str = entry["dt_txt"][:10]
                        b = by_day.setdefault(d_str, {"temps": [], "hums": [], "winds": [], "pops": [], "rain": 0.0, "cond": entry["weather"][0]["main"]})
                        b["temps"].append(entry["main"]["temp"])
                        b["hums"].append(entry["main"]["humidity"])
                        b["winds"].append(entry["wind"].get("speed", 0) * 3.6)
                        b["pops"].append(entry.get("pop", 0) * 100)
                        b["rain"] += entry.get("rain", {}).get("3h", 0.0)
                    daily = []
                    for d_str, b in sorted(by_day.items())[:7]:
                        daily.append({
                            "date": d_str,
                            "tempMax": round(max(b["temps"]), 1),
                            "tempMin": round(min(b["temps"]), 1),
                            "humidity": round(sum(b["hums"]) / len(b["hums"])),
                            "windSpeed": round(max(b["winds"]), 1),
                            "rainProb": round(max(b["pops"])),
                            "rainMm": round(b["rain"], 1),
                            "condition": b["cond"],
                            "icon": "🌧️" if b["rain"] > 2 else "🌤️",
                        })
                    alerts, recs = _build_weather_agro_guidance(current, daily)
                    return jsonify({
                        "available": True,
                        "source": "OpenWeatherMap Live API",
                        "location": loc_name,
                        "current": current,
                        "daily": daily,
                        "alerts": alerts,
                        "recommendations": recs,
                        "updatedAt": datetime.now().strftime("%d %b %Y, %I:%M %p"),
                    })
        except Exception as e:
            print(f"[Weather] OpenWeatherMap fallback check: {e}")

    # 2. Try Open-Meteo (Free, real live meteorological API — no API key required)
    try:
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(city)}&count=5&language=en&format=json"
        with urllib.request.urlopen(urllib.request.Request(geo_url, headers={"User-Agent": "FarmEase/1.0"}), timeout=8) as r:
            geo_data = json.loads(r.read().decode())
        results = geo_data.get("results") or []
        # Prefer Indian location if multiple matches exist
        chosen = next((x for x in results if x.get("country_code") == "IN"), results[0] if results else None)
        if not chosen:
            return jsonify({
                "available": False,
                "error": f"Location '{city}' could not be found. Try a nearby city or district name (e.g., Karnal, Guntur, Indore, Pune).",
                "location": city,
            }), 404

        lat, lon = chosen["latitude"], chosen["longitude"]
        loc_name = f"{chosen.get('name', city)}, {chosen.get('admin1', chosen.get('country', ''))}".strip(", ")

        forecast_url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,relative_humidity_2m_mean"
            "&timezone=auto&forecast_days=7"
        )
        with urllib.request.urlopen(urllib.request.Request(forecast_url, headers={"User-Agent": "FarmEase/1.0"}), timeout=8) as r2:
            fc = json.loads(r2.read().decode())

        cur = fc.get("current", {})
        daily_raw = fc.get("daily", {})
        dates = daily_raw.get("time", [])

        daily = []
        for i, d_str in enumerate(dates):
            cond, icon = _weather_code_label((daily_raw.get("weather_code") or [0])[i])
            daily.append({
                "date": d_str,
                "tempMax": round((daily_raw.get("temperature_2m_max") or [0])[i], 1),
                "tempMin": round((daily_raw.get("temperature_2m_min") or [0])[i], 1),
                "humidity": round((daily_raw.get("relative_humidity_2m_mean") or [cur.get("relative_humidity_2m", 60)])[i]),
                "windSpeed": round((daily_raw.get("wind_speed_10m_max") or [0])[i], 1),
                "rainProb": round((daily_raw.get("precipitation_probability_max") or [0])[i] or 0),
                "rainMm": round((daily_raw.get("precipitation_sum") or [0])[i] or 0, 1),
                "condition": cond,
                "icon": icon,
            })

        cur_cond, cur_icon = _weather_code_label(cur.get("weather_code", 0))
        current = {
            "temperature": round(cur.get("temperature_2m", 0), 1),
            "humidity": round(cur.get("relative_humidity_2m", 0)),
            "windSpeed": round(cur.get("wind_speed_10m", 0), 1),
            "rainProb": daily[0]["rainProb"] if daily else 0,
            "rainMm": round(cur.get("precipitation", 0), 1),
            "condition": cur_cond,
            "icon": cur_icon,
        }
        alerts, recs = _build_weather_agro_guidance(current, daily)
        return jsonify({
            "available": True,
            "source": "Open-Meteo Meteorological API (Live)",
            "location": loc_name,
            "coordinates": {"lat": lat, "lon": lon},
            "current": current,
            "daily": daily,
            "alerts": alerts,
            "recommendations": recs,
            "updatedAt": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        })
    except Exception as e:
        return jsonify({
            "available": False,
            "source": "Unavailable",
            "location": city,
            "error": "Live weather service is currently unreachable from this network or OPENWEATHER_API_KEY is not configured. No fabricated weather values are shown.",
            "detail": str(e),
        }), 503


# ─── Feature 2: Farmer Income & Expense Tracker (Per-User) ───
FINANCE_CATEGORIES = {
    "seed": "Seeds & Planting Material",
    "fertilizer_pesticide": "Fertilizers & Pesticides",
    "labour": "Farm Labour & Harvesting",
    "irrigation_transport": "Irrigation & Transportation",
    "crop_sale": "Crop Sale Income",
    "residue_sale": "Waste / Residue Income",
    "other": "Other Farm Income / Expense",
}


@upgrade_bp.route("/api/finance/records", methods=["GET", "POST"])
def finance_records():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Authentication required to access personal farm finance records"}), 401

    uid = user["id"]
    if request.method == "GET":
        season = (request.args.get("season") or "").strip()
        rtype = (request.args.get("type") or "").strip().lower()
        query = "SELECT * FROM farm_finance_records WHERE user_id = ?"
        params = [uid]
        if season and season != "All":
            query += " AND season = ?"
            params.append(season)
        if rtype in ("income", "expense"):
            query += " AND record_type = ?"
            params.append(rtype)
        query += " ORDER BY record_date DESC, id DESC"
        with _get_db() as conn:
            rows = [dict(r) for r in conn.execute(query, params).fetchall()]
        return jsonify({"records": rows, "categories": FINANCE_CATEGORIES})

    data = request.get_json() or {}
    rtype = (data.get("record_type") or "").strip().lower()
    category = (data.get("category") or "other").strip().lower()
    crop_name = (data.get("crop_name") or "").strip()
    season = (data.get("season") or "Kharif").strip()
    record_date = (data.get("record_date") or datetime.now().strftime("%Y-%m-%d")).strip()
    notes = (data.get("notes") or "").strip()

    try:
        amount = float(data.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0

    if rtype not in ("income", "expense"):
        return jsonify({"error": "record_type must be 'income' or 'expense'"}), 400
    if category not in FINANCE_CATEGORIES:
        return jsonify({"error": f"Invalid category. Choose one of {list(FINANCE_CATEGORIES.keys())}"}), 400
    if amount <= 0:
        return jsonify({"error": "Amount must be greater than zero"}), 400

    with _get_db() as conn:
        cur = conn.execute(
            """INSERT INTO farm_finance_records
               (user_id, record_type, category, crop_name, season, amount, record_date, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (uid, rtype, category, crop_name, season, round(amount, 2), record_date, notes),
        )
        log_activity(conn, uid, user["name"], user["role"], "FINANCE_RECORD", f"{rtype.title()} ₹{round(amount, 2)} ({category})")
    return jsonify({"id": cur.lastrowid, "message": "Financial record saved securely."}), 201


@upgrade_bp.route("/api/finance/records/<int:record_id>", methods=["DELETE"])
def delete_finance_record(record_id):
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    with _get_db() as conn:
        cur = conn.execute(
            "DELETE FROM farm_finance_records WHERE id = ? AND user_id = ?",
            (record_id, user["id"]),
        )
        if cur.rowcount == 0:
            return jsonify({"error": "Record not found or unauthorized"}), 404
    return jsonify({"message": "Finance record deleted."})


@upgrade_bp.route("/api/finance/summary", methods=["GET"])
def finance_summary():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    uid = user["id"]
    season = (request.args.get("season") or "").strip()

    where = "WHERE user_id = ?"
    params = [uid]
    if season and season != "All":
        where += " AND season = ?"
        params.append(season)

    with _get_db() as conn:
        rows = [dict(r) for r in conn.execute(
            f"SELECT * FROM farm_finance_records {where} ORDER BY record_date ASC", params
        ).fetchall()]

    total_income = sum(r["amount"] for r in rows if r["record_type"] == "income")
    total_expense = sum(r["amount"] for r in rows if r["record_type"] == "expense")
    net_profit = total_income - total_expense

    by_category = {}
    by_month = {}
    by_season = {}
    for r in rows:
        cat = r["category"]
        by_category.setdefault(cat, {"label": FINANCE_CATEGORIES.get(cat, cat), "income": 0.0, "expense": 0.0})
        by_category[cat][r["record_type"]] += r["amount"]

        month_key = (r["record_date"] or "")[:7] or "Unknown"
        by_month.setdefault(month_key, {"month": month_key, "income": 0.0, "expense": 0.0})
        by_month[month_key][r["record_type"]] += r["amount"]

        s_key = r["season"] or "Other"
        by_season.setdefault(s_key, {"season": s_key, "income": 0.0, "expense": 0.0})
        by_season[s_key][r["record_type"]] += r["amount"]

    return jsonify({
        "totalInvestment": round(total_expense, 2),
        "totalRevenue": round(total_income, 2),
        "netProfitLoss": round(net_profit, 2),
        "recordCount": len(rows),
        "byCategory": list(by_category.values()),
        "monthly": sorted(by_month.values(), key=lambda x: x["month"]),
        "seasonal": list(by_season.values()),
    })


@upgrade_bp.route("/api/finance/export", methods=["GET"])
def export_finance_csv():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    with _get_db() as conn:
        rows = conn.execute(
            "SELECT record_date, record_type, category, crop_name, season, amount, notes FROM farm_finance_records WHERE user_id = ? ORDER BY record_date DESC",
            (user["id"],),
        ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Type", "Category", "Crop", "Season", "Amount (INR)", "Notes"])
    total_inc = 0.0
    total_exp = 0.0
    for r in rows:
        amt = float(r["amount"])
        if r["record_type"] == "income":
            total_inc += amt
        else:
            total_exp += amt
        writer.writerow([
            r["record_date"], r["record_type"], FINANCE_CATEGORIES.get(r["category"], r["category"]),
            r["crop_name"], r["season"], amt, r["notes"],
        ])
    writer.writerow([])
    writer.writerow(["Total Revenue (INR)", "", "", "", "", round(total_inc, 2), ""])
    writer.writerow(["Total Investment (INR)", "", "", "", "", round(total_exp, 2), ""])
    writer.writerow(["Net Profit / Loss (INR)", "", "", "", "", round(total_inc - total_exp, 2), ""])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=FarmEase_Finance_Report.csv"},
    )


# ─── Feature 3: Smart Irrigation Advisory ────────────────────
IRRIGATION_PROFILES = {
    "paddy": {
        "liters_per_acre": 4800000,
        "interval_days": "3–5 days (Alternate Wetting & Drying)",
        "stages": "Transplanting, Active Tillering, Panicle Initiation, Flowering & Milk Stage",
        "tips": "Adopt Alternate Wetting & Drying (AWD) instead of continuous deep flooding to save 25–30% water and cut methane emissions."
    },
    "wheat": {
        "liters_per_acre": 1800000,
        "interval_days": "18–22 days (5–6 critical irrigations)",
        "stages": "CRI (21 DAS — most critical), Tillering, Jointing, Flowering, Dough Stage",
        "tips": "Use Sprinkler irrigation on undulating sandy/loamy soils to improve uniformity and save up to 35% water."
    },
    "cotton": {
        "liters_per_acre": 2800000,
        "interval_days": "10–14 days (furrow) / 2–3 days (drip)",
        "stages": "Square Formation (45 DAS), Peak Flowering, Boll Development",
        "tips": "Inline Drip irrigation saves ~45% water and reduces boll shedding caused by moisture fluctuation."
    },
    "sugarcane": {
        "liters_per_acre": 7200000,
        "interval_days": "7–10 days in summer / 2–3 days via drip",
        "stages": "Germination (0–35 DAP), Tillering (35–100 DAP), Grand Growth",
        "tips": "Paired-row Subsurface Drip + cane trash mulching reduces irrigation water demand by up to 50%."
    },
    "maize": {
        "liters_per_acre": 2000000,
        "interval_days": "10–12 days during dry spells",
        "stages": "Knee-High (30 DAS), Tasseling & Silking (critical!), Grain Filling",
        "tips": "Sow on ridges & furrows so excess rain drains rapidly; avoid waterlogging."
    },
    "soybean": {
        "liters_per_acre": 1600000,
        "interval_days": "Protective irrigation if dry > 12 days",
        "stages": "Flowering (40–45 DAS) and Pod Filling (60–75 DAS)",
        "tips": "Broad Bed & Furrow (BBF) conserves monsoon moisture and drains excess rainwater safely."
    },
    "mustard": {
        "liters_per_acre": 1100000,
        "interval_days": "25–30 days (2–3 light irrigations)",
        "stages": "Pre-Flowering Branching (30–35 DAS), Pod Filling (60–70 DAS)",
        "tips": "Avoid heavy flooding; excess standing moisture promotes Stem Rot & White Rust."
    },
    "tomato": {
        "liters_per_acre": 2400000,
        "interval_days": "1–2 days via Drip",
        "stages": "Transplant Establishment, Flowering, Fruit Sizing",
        "tips": "Combine Drip with plastic/straw mulching; consistent root moisture prevents Blossom End Rot."
    },
}

SOIL_WATER_FACTORS = {
    "alluvial": {"factor": 1.0, "note": "Balanced drainage & retention; follow standard schedule."},
    "black": {"factor": 0.9, "note": "High water-holding capacity; increase interval slightly and avoid waterlogging."},
    "red": {"factor": 1.1, "note": "Moderate retention; prefer shorter, lighter irrigations with organic mulch."},
    "sandy": {"factor": 1.2, "note": "Fast drainage; use Drip/Sprinkler with frequent light doses to prevent leaching."},
    "clay": {"factor": 0.85, "note": "Slow infiltration; apply measured water and maintain surface drainage."},
}


@upgrade_bp.route("/api/irrigation/advisory", methods=["POST"])
def smart_irrigation_advisory():
    data = request.get_json() or {}
    crop = (data.get("crop") or "paddy").strip().lower()
    soil = (data.get("soil_type") or "alluvial").strip().lower()
    method = (data.get("method") or "drip").strip().lower()
    try:
        acres = max(0.25, float(data.get("acres") or 1.0))
    except (TypeError, ValueError):
        acres = 1.0
    rain_prob = float(data.get("rain_prob") or 0)
    temp_c = float(data.get("temp") or 30)

    prof = IRRIGATION_PROFILES.get(crop, IRRIGATION_PROFILES["paddy"])
    soil_info = SOIL_WATER_FACTORS.get(soil, SOIL_WATER_FACTORS["alluvial"])

    base_total = prof["liters_per_acre"] * acres * soil_info["factor"]
    if method == "drip":
        adjusted = base_total * 0.45
        saved = base_total - adjusted
    elif method == "sprinkler":
        adjusted = base_total * 0.65
        saved = base_total - adjusted
    elif method == "awd":
        adjusted = base_total * 0.72
        saved = base_total - adjusted
    else:
        adjusted = base_total
        saved = 0.0

    weather_advice = "Standard schedule applicable."
    if rain_prob >= 60:
        weather_advice = f"Rain probability is {round(rain_prob)}% — SKIP irrigation for the next 24–48 hours and verify drainage."
    elif temp_c >= 37:
        weather_advice = f"High temperature ({round(temp_c, 1)}°C) — irrigate strictly before 9 AM or after 5 PM to minimize evaporation."

    return jsonify({
        "crop": crop.capitalize(),
        "soilType": soil.capitalize(),
        "acres": acres,
        "method": method.upper() if method == "awd" else method.capitalize(),
        "seasonWaterLiters": round(adjusted),
        "waterSavedLiters": round(saved),
        "intervalRecommendation": prof["interval_days"],
        "criticalStages": prof["stages"],
        "soilGuidance": soil_info["note"],
        "weatherGuidance": weather_advice,
        "waterSavingTip": prof["tips"],
        "sensor_hardware_connected": False,
        "sensor_notice": "Calculated from agronomic crop-soil-weather models. No physical IoT soil moisture sensor hardware is connected.",
    })


@upgrade_bp.route("/api/irrigation/logs", methods=["GET", "POST"])
def irrigation_logs():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Sign in to view or log irrigation schedules"}), 401

    if request.method == "GET":
        with _get_db() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM irrigation_logs WHERE user_id = ? ORDER BY id DESC LIMIT 30",
                (user["id"],),
            ).fetchall()]
        return jsonify({"logs": rows})

    data = request.get_json() or {}
    crop = (data.get("crop_name") or "").strip()
    soil = (data.get("soil_type") or "").strip()
    method = (data.get("method") or "Drip").strip()
    try:
        acres = float(data.get("farm_acres") or 1)
        rec_liters = float(data.get("recommended_liters") or 0)
        saved_liters = float(data.get("water_saved_liters") or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid numeric values"}), 400

    if not crop or not soil:
        return jsonify({"error": "crop_name and soil_type are required"}), 400

    with _get_db() as conn:
        cur = conn.execute(
            """INSERT INTO irrigation_logs
               (user_id, crop_name, soil_type, farm_acres, method, recommended_liters, water_saved_liters, weather_note, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user["id"], crop, soil, acres, method, rec_liters, saved_liters,
                (data.get("weather_note") or "").strip(),
                (data.get("notes") or "").strip(),
            ),
        )
        log_activity(conn, user["id"], user["name"], user["role"], "IRRIGATION_LOG", f"Logged {crop} ({acres} ac, {method})")
    return jsonify({"id": cur.lastrowid, "message": "Irrigation schedule logged."}), 201


# ─── Feature 4: Farmer Community ─────────────────────────────
@upgrade_bp.route("/api/community/posts", methods=["GET", "POST"])
def community_posts():
    user = _auth_user()

    if request.method == "GET":
        search = (request.args.get("search") or "").strip().lower()
        category = (request.args.get("category") or "").strip()
        uid = user["id"] if user else -1

        query = """
            SELECT p.*, u.name as author_name, u.role as author_role, u.village as author_village,
                   u.district as author_district, u.state as author_state, u.verification_status as author_verified,
                   u.crops_grown as author_crops,
                   EXISTS(SELECT 1 FROM community_likes cl WHERE cl.post_id = p.id AND cl.user_id = ?) as liked_by_me
            FROM community_posts p
            JOIN users u ON p.user_id = u.id
            WHERE p.status = 'ACTIVE'
        """
        params = [uid]
        if category and category != "All":
            query += " AND p.category = ?"
            params.append(category)
        if search:
            query += " AND (LOWER(p.title) LIKE ? OR LOWER(p.content) LIKE ? OR LOWER(p.crop_tag) LIKE ? OR LOWER(u.name) LIKE ?)"
            term = f"%{search}%"
            params.extend([term, term, term, term])
        query += " ORDER BY p.id DESC"
        page = max(1, int(request.args.get("page") or 1))
        limit = min(50, max(1, int(request.args.get("limit") or 10)))
        offset = (page - 1) * limit

        with _get_db() as conn:
            all_posts = [dict(r) for r in conn.execute(query, params).fetchall()]
        total = len(all_posts)
        paged = all_posts[offset:offset + limit]
        return jsonify({
            "posts": paged,
            "total": total,
            "page": page,
            "limit": limit,
            "totalPages": max(1, (total + limit - 1) // limit),
        })

    if not user:
        return jsonify({"error": "Please sign in to post in the Farmer Community"}), 401

    data = request.get_json() or {}
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    category = (data.get("category") or "Question").strip()
    crop_tag = (data.get("crop_tag") or "General").strip()

    if len(title) < 4 or len(content) < 8:
        return jsonify({"error": "Post title (min 4 chars) and content (min 8 chars) are required"}), 400

    with _get_db() as conn:
        cur = conn.execute(
            """INSERT INTO community_posts (user_id, title, category, crop_tag, content)
               VALUES (?, ?, ?, ?, ?)""",
            (user["id"], title, category, crop_tag, content),
        )
        log_activity(conn, user["id"], user["name"], user["role"], "COMMUNITY_POST", title)
    return jsonify({"id": cur.lastrowid, "message": "Community post published!"}), 201


@upgrade_bp.route("/api/community/posts/<int:post_id>/comments", methods=["GET", "POST"])
def community_comments(post_id):
    if request.method == "GET":
        with _get_db() as conn:
            rows = [dict(r) for r in conn.execute(
                """SELECT c.*, u.name as author_name, u.role as author_role, u.village as author_village
                   FROM community_comments c
                   JOIN users u ON c.user_id = u.id
                   WHERE c.post_id = ?
                   ORDER BY c.id ASC""",
                (post_id,),
            ).fetchall()]
        return jsonify({"comments": rows})

    user = _auth_user()
    if not user:
        return jsonify({"error": "Please sign in to comment"}), 401

    data = request.get_json() or {}
    content = (data.get("content") or "").strip()
    if len(content) < 2:
        return jsonify({"error": "Comment cannot be empty"}), 400

    with _get_db() as conn:
        post = conn.execute("SELECT id, user_id, title FROM community_posts WHERE id = ? AND status = 'ACTIVE'", (post_id,)).fetchone()
        if not post:
            return jsonify({"error": "Post not found"}), 404
        conn.execute(
            "INSERT INTO community_comments (post_id, user_id, content) VALUES (?, ?, ?)",
            (post_id, user["id"], content),
        )
        conn.execute("UPDATE community_posts SET comments_count = comments_count + 1 WHERE id = ?", (post_id,))
        if post["user_id"] != user["id"]:
            push_notification(
                conn, post["user_id"], "community",
                "New Reply on Your Community Post",
                f"{user['name']} commented on \"{post['title']}\"."
            )
    return jsonify({"message": "Comment posted!"}), 201


@upgrade_bp.route("/api/community/posts/<int:post_id>/like", methods=["POST"])
def toggle_community_like(post_id):
    user = _auth_user()
    if not user:
        return jsonify({"error": "Please sign in to like posts"}), 401

    with _get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM community_likes WHERE post_id = ? AND user_id = ?",
            (post_id, user["id"]),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM community_likes WHERE id = ?", (existing["id"],))
            conn.execute("UPDATE community_posts SET likes_count = MAX(0, likes_count - 1) WHERE id = ?", (post_id,))
            liked = False
        else:
            conn.execute("INSERT INTO community_likes (post_id, user_id) VALUES (?, ?)", (post_id, user["id"]))
            conn.execute("UPDATE community_posts SET likes_count = likes_count + 1 WHERE id = ?", (post_id,))
            liked = True
        likes = conn.execute("SELECT likes_count FROM community_posts WHERE id = ?", (post_id,)).fetchone()
    return jsonify({"liked": liked, "likes_count": likes["likes_count"] if likes else 0})


@upgrade_bp.route("/api/community/posts/<int:post_id>/report", methods=["POST"])
def report_community_post(post_id):
    user = _auth_user()
    if not user:
        return jsonify({"error": "Please sign in to report a post"}), 401
    data = request.get_json() or {}
    reason = (data.get("reason") or "Inappropriate or misleading agricultural information").strip()

    with _get_db() as conn:
        post = conn.execute("SELECT id, title FROM community_posts WHERE id = ?", (post_id,)).fetchone()
        if not post:
            return jsonify({"error": "Post not found"}), 404
        conn.execute(
            "INSERT INTO community_reports (post_id, reporter_id, reason) VALUES (?, ?, ?)",
            (post_id, user["id"], reason),
        )
        conn.execute("UPDATE community_posts SET reports_count = reports_count + 1 WHERE id = ?", (post_id,))
        log_activity(conn, user["id"], user["name"], user["role"], "REPORT_POST", f"Reported post #{post_id}: {reason}")
    return jsonify({"message": "Post reported to Admin moderation queue."}), 201


# ─── Feature 5: Notification Center ──────────────────────────
@upgrade_bp.route("/api/notifications/center", methods=["GET"])
def notification_center():
    user = _auth_user()
    uid = user["id"] if user else None

    with _get_db() as conn:
        if uid is not None:
            rows = [dict(r) for r in conn.execute(
                """SELECT n.*,
                          CASE WHEN n.user_id IS NOT NULL THEN n.is_read
                               ELSE EXISTS(SELECT 1 FROM notification_reads nr WHERE nr.notification_id = n.id AND nr.user_id = ?)
                          END as read_flag
                   FROM user_notifications n
                   WHERE n.user_id IS NULL OR n.user_id = ?
                   ORDER BY n.id DESC LIMIT 40""",
                (uid, uid),
            ).fetchall()]
        else:
            rows = [dict(r) for r in conn.execute(
                "SELECT *, is_read as read_flag FROM user_notifications WHERE user_id IS NULL ORDER BY id DESC LIMIT 20"
            ).fetchall()]

    unread_count = sum(1 for r in rows if not r["read_flag"])
    return jsonify({"notifications": rows, "unreadCount": unread_count})


@upgrade_bp.route("/api/notifications/<int:notif_id>/read", methods=["POST"])
def mark_notification_read(notif_id):
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    with _get_db() as conn:
        n = conn.execute("SELECT id, user_id FROM user_notifications WHERE id = ?", (notif_id,)).fetchone()
        if not n:
            return jsonify({"error": "Notification not found"}), 404
        if n["user_id"] == user["id"]:
            conn.execute("UPDATE user_notifications SET is_read = 1 WHERE id = ?", (notif_id,))
        elif n["user_id"] is None:
            conn.execute(
                "INSERT OR IGNORE INTO notification_reads (notification_id, user_id) VALUES (?, ?)",
                (notif_id, user["id"]),
            )
    return jsonify({"message": "Marked as read"})


@upgrade_bp.route("/api/notifications/read-all", methods=["POST"])
def mark_all_notifications_read():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    with _get_db() as conn:
        conn.execute("UPDATE user_notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
        broadcasts = conn.execute("SELECT id FROM user_notifications WHERE user_id IS NULL").fetchall()
        for b in broadcasts:
            conn.execute(
                "INSERT OR IGNORE INTO notification_reads (notification_id, user_id) VALUES (?, ?)",
                (b["id"], user["id"]),
            )
    return jsonify({"message": "All notifications marked as read"})


# ─── Government Schemes & Eligibility Checker ────────────────
@upgrade_bp.route("/api/schemes", methods=["GET"])
def get_schemes():
    category = (request.args.get("category") or "").strip()
    search = (request.args.get("search") or "").strip().lower()

    query = "SELECT * FROM schemes WHERE is_active = 1"
    params = []
    if category and category != "All":
        query += " AND category = ?"
        params.append(category)
    if search:
        query += " AND (LOWER(name) LIKE ? OR LOWER(short_desc) LIKE ? OR LOWER(benefits) LIKE ?)"
        term = f"%{search}%"
        params.extend([term, term, term])
    query += " ORDER BY id ASC"

    with _get_db() as conn:
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
    return jsonify({"schemes": rows})


@upgrade_bp.route("/api/schemes/eligibility", methods=["POST"])
def check_scheme_eligibility():
    data = request.get_json() or {}
    try:
        land_acres = float(data.get("land_acres") or 0)
    except (TypeError, ValueError):
        land_acres = 0.0
    is_taxpayer = bool(data.get("is_income_tax_payer", False))
    needs_irrigation = bool(data.get("needs_irrigation", False))
    needs_loan = bool(data.get("needs_loan", False))
    grows_notified_crop = bool(data.get("grows_notified_crop", True))

    with _get_db() as conn:
        schemes = [dict(r) for r in conn.execute("SELECT * FROM schemes WHERE is_active = 1").fetchall()]

    results = []
    for s in schemes:
        name_l = s["name"].lower()
        eligible = True
        reason = "Appears eligible based on your inputs — verify exact state notifications and documents on the official portal."

        if land_acres < s["min_land_acres"] or land_acres > s["max_land_acres"]:
            eligible = False
            reason = f"Landholding ({land_acres} ac) falls outside typical guideline range ({s['min_land_acres']}–{s['max_land_acres']} ac)."
        elif "pm-kisan" in name_l and (is_taxpayer or land_acres <= 0):
            eligible = False
            reason = "PM-KISAN requires cultivable landholding and excludes income-tax payers under official guidelines."
        elif "kusum" in name_l and not needs_irrigation:
            eligible = False
            reason = "Applicable primarily when installing or solarizing an irrigation pump."
        elif "pmksy" in name_l and not needs_irrigation:
            eligible = False
            reason = "Targeted at farms installing Drip or Sprinkler irrigation."
        elif "kisan credit" in name_l and not needs_loan:
            eligible = False
            reason = "Relevant if you require short-term agricultural credit."
        elif "pmfby" in name_l and not grows_notified_crop:
            eligible = False
            reason = "Requires growing a crop notified by your State Government for the active season."

        results.append({
            **s,
            "eligible": eligible,
            "assessment_note": reason,
        })

    return jsonify({
        "results": results,
        "disclaimer": "Preliminary check based on published central scheme guidelines. Final eligibility is verified by your state agriculture department / CSC portal."
    })


# ─── Waste Marketplace Listings & Order Lifecycle ────────────
@upgrade_bp.route("/api/waste/listings", methods=["GET", "POST"])
def waste_listings_api():
    if request.method == "GET":
        search = (request.args.get("search") or "").strip().lower()
        category = (request.args.get("category") or "").strip()
        location = (request.args.get("location") or "").strip().lower()

        query = """
            SELECT l.*, u.name as owner_name, u.verification_status as seller_verified
            FROM listings l
            LEFT JOIN users u ON l.user_id = u.id
            WHERE l.status = 'active' AND l.category != 'Crop'
        """
        params = []
        if category and category != "All":
            query += " AND l.category = ?"
            params.append(category)
        if location:
            query += " AND LOWER(l.location) LIKE ?"
            params.append(f"%{location}%")
        if search:
            query += " AND (LOWER(l.crop) LIKE ? OR LOWER(l.item_type) LIKE ? OR LOWER(l.location) LIKE ? OR LOWER(l.notes) LIKE ?)"
            t = f"%{search}%"
            params.extend([t, t, t, t])
        query += " ORDER BY l.id DESC"

        with _get_db() as conn:
            rows = [dict(r) for r in conn.execute(query, params).fetchall()]
        return jsonify({"listings": rows})

    user = _auth_user()
    if not user:
        return jsonify({"error": "Please sign in via User Login before posting waste listings"}), 401

    data = request.get_json() or {}
    items = data.get("items") if isinstance(data.get("items"), list) else [data]
    created_ids = []

    with _get_db() as conn:
        for item in items:
            title = str(item.get("title") or item.get("crop") or "").strip()
            category = str(item.get("category") or "Crop Straw").strip()
            item_type = str(item.get("itemType") or item.get("item_type") or title).strip()
            qty = str(item.get("quantity") or "").strip()
            unit = str(item.get("unit") or "Tons").strip()
            price = str(item.get("price") or "").strip()
            grade = str(item.get("grade") or "").strip()
            farmer_name = str(item.get("farmer") or item.get("farmer_name") or user["name"]).strip()
            farmer_phone = str(item.get("phone") or item.get("farmer_phone") or user.get("phone") or "").strip()
            location = str(item.get("location") or user.get("village") or "").strip()
            notes = str(item.get("description") or item.get("notes") or "").strip()
            emoji = str(item.get("emoji") or "🌾").strip()
            bg_class = str(item.get("bgClass") or item.get("bg_class") or "bg-amber-50").strip()

            try:
                if not title or float(qty) <= 0 or float(price) <= 0 or not location:
                    return jsonify({"error": "Valid title, positive quantity, positive price, and location are required"}), 400
            except (TypeError, ValueError):
                return jsonify({"error": "Quantity and price must be numeric"}), 400

            cur = conn.execute(
                """INSERT INTO listings (user_id, crop, quantity, price, category, location, notes,
                   item_type, unit, grade, farmer_name, farmer_phone, emoji, bg_class)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (user["id"], title, qty, price, category, location, notes, item_type, unit, grade, farmer_name, farmer_phone, emoji, bg_class),
            )
            created_ids.append(cur.lastrowid)
        log_activity(conn, user["id"], user["name"], user["role"], "WASTE_LISTING", f"Posted {len(created_ids)} waste listing(s)")

    return jsonify({"created_ids": created_ids, "message": f"Published {len(created_ids)} waste listing(s)."}), 201


@upgrade_bp.route("/api/waste/listings/<int:listing_id>", methods=["DELETE"])
def delete_waste_listing(listing_id):
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    with _get_db() as conn:
        row = conn.execute("SELECT user_id FROM listings WHERE id = ?", (listing_id,)).fetchone()
        if not row:
            return jsonify({"error": "Listing not found"}), 404
        if row["user_id"] != user["id"] and user.get("role") != "admin":
            return jsonify({"error": "Only the seller or an Admin can remove this listing"}), 403
        conn.execute("UPDATE listings SET status = 'deleted' WHERE id = ?", (listing_id,))
    return jsonify({"message": "Waste listing removed."})


@upgrade_bp.route("/api/waste/orders", methods=["GET", "POST"])
def waste_orders_api():
    user = _auth_user()
    if not user:
        return jsonify({"error": "Sign in to view or place marketplace orders"}), 401

    if request.method == "GET":
        with _get_db() as conn:
            if user.get("role") == "admin":
                rows = conn.execute("SELECT * FROM waste_orders ORDER BY id DESC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM waste_orders WHERE buyer_id = ? OR seller_id = ? ORDER BY id DESC",
                    (user["id"], user["id"]),
                ).fetchall()
        return jsonify({"orders": [dict(r) for r in rows]})

    data = request.get_json() or {}
    listing_id = data.get("listing_id")
    buyer_name = (data.get("buyer_name") or user["name"]).strip()
    buyer_phone = (data.get("buyer_phone") or user.get("phone") or "").strip()
    notes = (data.get("notes") or "").strip()
    try:
        req_qty = float(data.get("requested_qty") or 0)
    except (TypeError, ValueError):
        req_qty = 0

    if not listing_id or req_qty <= 0 or not buyer_phone:
        return jsonify({"error": "Valid listing, positive quantity, and buyer phone are required"}), 400

    with _get_db() as conn:
        listing = conn.execute("SELECT * FROM listings WHERE id = ? AND status = 'active'", (listing_id,)).fetchone()
        if not listing:
            return jsonify({"error": "Waste listing not found or inactive"}), 404
        try:
            avail = float(re.sub(r"[^\d.]", "", str(listing["quantity"])) or 0)
            unit_price = float(re.sub(r"[^\d.]", "", str(listing["price"])) or 0)
        except ValueError:
            avail, unit_price = 0, 0
        if avail > 0 and req_qty > avail:
            return jsonify({"error": f"Requested quantity ({req_qty}) exceeds available ({avail} {listing['unit']})"}), 400

        order_num = f"WST-{datetime.now().strftime('%y%m')}-{secrets.token_hex(2).upper()}"
        total_amt = round(req_qty * unit_price, 2)
        cur = conn.execute(
            """INSERT INTO waste_orders (order_number, listing_id, seller_id, buyer_id, buyer_name, buyer_phone,
               item_title, requested_qty, unit, unit_price, total_amount, notes, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'REQUESTED')""",
            (
                order_num, listing["id"], listing["user_id"], user["id"], buyer_name, buyer_phone,
                listing["crop"], req_qty, listing["unit"] or "Tons", unit_price, total_amt, notes,
            ),
        )
        push_notification(
            conn, listing["user_id"], "marketplace",
            f"New Waste Order Request ({order_num})",
            f"{buyer_name} requested {req_qty} {listing['unit'] or 'Tons'} of {listing['crop']} (₹{total_amt:,.0f})."
        )
        log_activity(conn, user["id"], user["name"], user["role"], "WASTE_ORDER", f"Placed order {order_num} for {listing['crop']}")

    return jsonify({"id": cur.lastrowid, "order_number": order_num, "status": "REQUESTED", "message": f"Order {order_num} submitted!"}), 201


@upgrade_bp.route("/api/waste/orders/<int:order_id>/status", methods=["PATCH"])
def update_waste_order_status(order_id):
    user = _auth_user()
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json() or {}
    new_status = (data.get("status") or "").strip().upper()
    valid = ("REQUESTED", "CONFIRMED", "IN_TRANSIT", "COMPLETED", "CANCELLED")
    if new_status not in valid:
        return jsonify({"error": f"Status must be one of {valid}"}), 400

    with _get_db() as conn:
        order = conn.execute("SELECT * FROM waste_orders WHERE id = ?", (order_id,)).fetchone()
        if not order:
            return jsonify({"error": "Order not found"}), 404
        is_seller_or_admin = user["id"] == order["seller_id"] or user.get("role") == "admin"
        is_buyer = user["id"] == order["buyer_id"]
        if not (is_seller_or_admin or is_buyer):
            return jsonify({"error": "Forbidden"}), 403
        # Only seller or admin may advance order lifecycle; buyer may only cancel a REQUESTED order
        if is_buyer and not is_seller_or_admin:
            if new_status != "CANCELLED" or order["status"] != "REQUESTED":
                return jsonify({"error": "Buyers can only cancel pending REQUESTED orders; only sellers/admins can confirm or complete orders."}), 403
        conn.execute(
            "UPDATE waste_orders SET status = ?, updated_at = datetime('now') WHERE id = ?",
            (new_status, order_id),
        )
        push_notification(
            conn, order["buyer_id"], "marketplace",
            f"Order {order['order_number']} Updated",
            f"Your waste order for {order['item_title']} is now {new_status}."
        )
    return jsonify({"message": f"Order status updated to {new_status}", "status": new_status})


# ─── Admin Dashboard Management APIs (Strict RBAC) ───────────
@upgrade_bp.route("/api/admin/overview", methods=["GET"])
def admin_full_overview():
    user = _auth_user()
    if not user or user.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403

    with _get_db() as conn:
        users = [dict(r) for r in conn.execute(
            """SELECT id, name, email, phone, village, district, state, farm_size, role,
                      verification_status, department, login_count, last_login_at, created_at
               FROM users ORDER BY id DESC"""
        ).fetchall()]
        listings = [dict(r) for r in conn.execute(
            "SELECT * FROM listings WHERE status = 'active' ORDER BY id DESC LIMIT 100"
        ).fetchall()]
        reports = [dict(r) for r in conn.execute(
            """SELECT cr.*, cp.title as post_title, cp.content as post_content, cp.status as post_status,
                      u.name as reporter_name
               FROM community_reports cr
               JOIN community_posts cp ON cr.post_id = cp.id
               JOIN users u ON cr.reporter_id = u.id
               ORDER BY CASE WHEN cr.status = 'OPEN' THEN 0 ELSE 1 END, cr.id DESC LIMIT 50"""
        ).fetchall()]
        schemes = [dict(r) for r in conn.execute("SELECT * FROM schemes WHERE is_active = 1 ORDER BY id ASC").fetchall()]
        activities = [dict(r) for r in conn.execute("SELECT * FROM activity_logs ORDER BY id DESC LIMIT 40").fetchall()]
        orders_cnt = conn.execute("SELECT COUNT(*) FROM waste_orders").fetchone()[0]
        finance_cnt = conn.execute("SELECT COUNT(*) FROM farm_finance_records").fetchone()[0]

    return jsonify({
        "stats": {
            "totalUsers": len(users),
            "totalFarmers": sum(1 for u in users if u["role"] == "farmer"),
            "totalAdmins": sum(1 for u in users if u["role"] == "admin"),
            "activeListings": len(listings),
            "openReports": sum(1 for rp in reports if rp["status"] == "OPEN"),
            "totalSchemes": len(schemes),
            "wasteOrders": orders_cnt,
            "financeRecords": finance_cnt,
        },
        "users": users,
        "listings": listings,
        "reports": reports,
        "schemes": schemes,
        "activities": activities,
    })


@upgrade_bp.route("/api/admin/users/<int:user_id>/verify", methods=["PATCH"])
def admin_toggle_user_verify(user_id):
    admin = _auth_user()
    if not admin or admin.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403
    if admin["id"] == user_id:
        return jsonify({"error": "Cannot modify your own verification status"}), 400
    data = request.get_json() or {}
    status = (data.get("verification_status") or "VERIFIED").strip().upper()
    if status not in ("VERIFIED", "PENDING", "REJECTED"):
        return jsonify({"error": "Invalid verification status"}), 400
    with _get_db() as conn:
        cur = conn.execute(
            "UPDATE users SET verification_status = ?, verified_by = ?, verification_date = datetime('now') WHERE id = ?",
            (status, admin["id"], user_id),
        )
        if cur.rowcount == 0:
            return jsonify({"error": "User not found"}), 404
        log_activity(conn, admin["id"], admin["name"], "admin", "USER_STATUS", f"User #{user_id} -> {status}")
    return jsonify({"message": f"User status updated to {status}"})


@upgrade_bp.route("/api/admin/community/reports/<int:report_id>/action", methods=["POST"])
def admin_moderate_report(report_id):
    user = _auth_user()
    if not user or user.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403
    data = request.get_json() or {}
    action = (data.get("action") or "").strip().upper()
    if action not in ("DISMISS", "HIDE_POST", "RESTORE_POST"):
        return jsonify({"error": "Invalid action"}), 400

    with _get_db() as conn:
        rep = conn.execute("SELECT * FROM community_reports WHERE id = ?", (report_id,)).fetchone()
        if not rep:
            return jsonify({"error": "Report not found"}), 404
        if action == "HIDE_POST":
            conn.execute("UPDATE community_posts SET status = 'HIDDEN' WHERE id = ?", (rep["post_id"],))
            conn.execute("UPDATE community_reports SET status = 'REVIEWED' WHERE id = ?", (report_id,))
        elif action == "RESTORE_POST":
            conn.execute("UPDATE community_posts SET status = 'ACTIVE' WHERE id = ?", (rep["post_id"],))
            conn.execute("UPDATE community_reports SET status = 'REVIEWED' WHERE id = ?", (report_id,))
        else:
            conn.execute("UPDATE community_reports SET status = 'DISMISSED' WHERE id = ?", (report_id,))
        log_activity(conn, user["id"], user["name"], "admin", "MODERATE_REPORT", f"Report #{report_id} -> {action}")
    return jsonify({"message": f"Moderation action {action} applied."})


@upgrade_bp.route("/api/admin/schemes", methods=["POST"])
def admin_add_scheme():
    user = _auth_user()
    if not user or user.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    category = (data.get("category") or "Other").strip()
    short_desc = (data.get("short_desc") or "").strip()
    benefits = (data.get("benefits") or "").strip()
    eligibility = (data.get("eligibility_rules") or "").strip()
    documents = (data.get("documents") or "Aadhaar Card, Bank Account, Land Record").strip()
    apply_steps = (data.get("apply_steps") or "Apply via official portal or nearest CSC.").strip()
    official_url = (data.get("official_url") or "https://agricoop.gov.in/").strip()
    verified_source = (data.get("verified_source") or "Admin Added – Verify Portal").strip()

    if not name or not short_desc or not benefits:
        return jsonify({"error": "Scheme name, summary, and benefits are required"}), 400

    with _get_db() as conn:
        cur = conn.execute(
            """INSERT INTO schemes (name, category, short_desc, benefits, eligibility_rules, documents, apply_steps, official_url, verified_source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, category, short_desc, benefits, eligibility, documents, apply_steps, official_url, verified_source),
        )
        push_notification(conn, None, "scheme", f"New Scheme Added: {name}", short_desc)
        log_activity(conn, user["id"], user["name"], "admin", "ADD_SCHEME", name)
    return jsonify({"id": cur.lastrowid, "message": "Scheme added and announced."}), 201


@upgrade_bp.route("/api/admin/schemes/<int:scheme_id>", methods=["DELETE"])
def admin_delete_scheme(scheme_id):
    user = _auth_user()
    if not user or user.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403
    with _get_db() as conn:
        conn.execute("UPDATE schemes SET is_active = 0 WHERE id = ?", (scheme_id,))
    return jsonify({"message": "Scheme deactivated."})


@upgrade_bp.route("/api/admin/notifications", methods=["POST"])
def admin_broadcast_notification():
    user = _auth_user()
    if not user or user.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403
    data = request.get_json() or {}
    category = (data.get("category") or "system").strip()
    title = (data.get("title") or "").strip()
    message = (data.get("message") or "").strip()
    if not title or not message:
        return jsonify({"error": "Title and message are required"}), 400

    with _get_db() as conn:
        push_notification(conn, None, category, title, message)
        log_activity(conn, user["id"], user["name"], "admin", "BROADCAST_NOTIFICATION", title)
    return jsonify({"message": "Notification broadcast sent to all users."}), 201
