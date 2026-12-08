"""
FarmEase – Empowering Farmers. Simplifying Agriculture.
Unified Flask Backend API Server
Handles Authentication, AI Assistant (Groq LLM), Vision AI (Soil & Crop Disease),
Weather Agro-Advisory, Mandi Rates, Agri News, Crop/Residue Listings & Farming Calculators.
"""

import os
import re
import json
import base64
import sqlite3
import hashlib
import secrets
import urllib.request
import urllib.parse
import urllib.error
import mimetypes
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory, Response, stream_with_context
from flask_cors import CORS
from dotenv import load_dotenv
from upgrade_modules import (
    upgrade_bp,
    bind_helpers as bind_upgrade_helpers,
    run_upgrade_migrations,
    log_activity,
    clean_env_key,
    normalize_indian_phone,
    is_valid_indian_phone,
)

# Load environment variables (.env first, fallback to env template if .env missing)
_base_dir = os.path.dirname(os.path.abspath(__file__))
_dotenv_path = os.path.join(_base_dir, ".env")
_env_fallback = os.path.join(_base_dir, "env")
if os.path.exists(_dotenv_path):
    load_dotenv(_dotenv_path)
elif os.path.exists(_env_fallback):
    load_dotenv(_env_fallback)
else:
    load_dotenv()

mimetypes.add_type('application/javascript', '.js')
mimetypes.add_type('text/css', '.css')

# ─── Configuration ───────────────────────────────────────────
static_folder_path = os.path.join(_base_dir, "..", "frontend", "dist")
public_folder_path = os.path.join(_base_dir, "..", "public")
_active_static = static_folder_path if os.path.exists(static_folder_path) else (public_folder_path if os.path.exists(public_folder_path) else None)
app = Flask(__name__, static_folder=_active_static, static_url_path="")

# CORS Configuration (never enable credentials with wildcard origin)
ALLOWED_ORIGIN = os.environ.get(
    "ALLOWED_ORIGIN",
    "http://localhost:3000,http://localhost:5173,https://localhost,http://localhost,capacitor://localhost",
).strip()
CAPACITOR_ORIGINS = [
    "https://localhost",
    "http://localhost",
    "capacitor://localhost",
    "ionic://localhost",
]
if ALLOWED_ORIGIN == "*":
    CORS(app, resources={r"/api/*": {"origins": "*"}})
else:
    origins = [o.strip() for o in ALLOWED_ORIGIN.split(",") if o.strip()]
    for cap_origin in CAPACITOR_ORIGINS:
        if cap_origin not in origins:
            origins.append(cap_origin)
    CORS(app, resources={r"/api/*": {"origins": origins}}, supports_credentials=True)

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)


@app.after_request
def apply_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response

DB_PATH = os.path.join(_base_dir, "farming.db")

# API Keys loaded safely from environment (ignoring placeholder template strings)
GNEWS_API_KEY = clean_env_key("GNEWS_API_KEY")
GROQ_API_KEY = clean_env_key("GROQ_API_KEY")
DATA_GOV_API_KEY = clean_env_key("DATA_GOV_API_KEY")
GROQ_MODEL_PRIMARY = "llama-3.3-70b-versatile"
GROQ_MODEL_FALLBACK = "llama3-8b-8192"
GROQ_VISION_MODEL = "llama-3.2-11b-vision-preview"

# ─── AI System Prompt ────────────────────────────────────────
SYSTEM_PROMPT = """You are KISAN, an expert AI farming and rural wealth assistant for Indian farmers. You have deep knowledge of Indian agriculture, sustainable farming, crop residue monetization, and rural welfare.

EXPERTISE:
- Crops: Rice, Wheat, Cotton, Sugarcane, Maize, Soybean, Groundnut, Mustard, Pulses, Vegetables, Fruits
- Indian states & their crops: AP/Telangana (rice, cotton, chilli), Punjab/Haryana (wheat, rice, residue management), Maharashtra (cotton, sugarcane, soybean), Karnataka (ragi, coffee), Kerala (coconut, spices), Gujarat (cotton, groundnut), Rajasthan (mustard, bajra), UP (wheat, sugarcane), Bihar (rice, maize)
- Government schemes: PM-KISAN, PMFBY (crop insurance), KCC (Kisan Credit Card), PM-KUSUM (solar pumps), e-NAM, Soil Health Card, National Livestock Mission
- Fertilizers: Urea, DAP, MOP, NPK (10-26-26, 12-32-16), SSP, Zinc Sulphate, Boron, Organic compost, Jeevamrutha
- Pest & Disease Management: Integrated pest management, organic bio-pesticides, safe chemical pesticides with dosage
- Irrigation: Drip, sprinkler, flood; PM Krishi Sinchayee Yojana subsidy
- Rural Wealth & Residue Management: Turning crop residues (paddy straw, cotton stalk, bagasse, mustard husk) into bio-energy, paper pulp, packaging, mushroom substrate to eliminate stubble burning and create income
- Market & Mandi: Mandi prices, APMC, MSP (Minimum Support Price), e-NAM platform
- Organic & Natural farming: Jeevamrutha, Beejamrutha, Panchagavya, ZBNF methods
- Seasons: Kharif (June-Oct), Rabi (Nov-Mar), Zaid (Apr-May)

RESPONSE RULES:
1. Always respond in the SAME LANGUAGE the farmer uses (English, Hindi, Telugu, Tamil, Kannada, Malayalam, Punjabi, Bengali)
2. Keep answers clear, practical, and empathetic
3. Give specific quantities, dosages, timings, and cost estimates when relevant
4. Mention eco-friendly/organic solutions first, then cost-effective standard treatments
5. Mention available government subsidies or schemes where applicable
6. For diseases/pests: state name, causes, symptom identification, and step-by-step treatment
7. Use bullet points and clean structure for readability
8. Maximum 350 words per response unless a detailed guide is requested."""

# ─── Database Setup ──────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def hash_password(password):
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt.encode("utf-8"), 120000).hex()
    return f"pbkdf2${salt}${dk}"

def verify_password(stored_hash, password):
    try:
        if stored_hash.startswith("pbkdf2$"):
            _, salt, expected = stored_hash.split("$", 2)
            dk = hashlib.pbkdf2_hmac("sha256", str(password).encode("utf-8"), salt.encode("utf-8"), 120000).hex()
            return secrets.compare_digest(dk, expected)
        salt, hashed = stored_hash.split(":", 1)
        legacy = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
        return secrets.compare_digest(legacy, hashed)
    except Exception:
        return False

def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                phone TEXT DEFAULT '',
                village TEXT DEFAULT '',
                state TEXT DEFAULT '',
                district TEXT DEFAULT '',
                farm_size TEXT DEFAULT '',
                role TEXT DEFAULT 'farmer',
                security_question TEXT DEFAULT '',
                security_answer TEXT DEFAULT '',
                language TEXT DEFAULT 'en',
                verification_status TEXT DEFAULT 'UNVERIFIED',
                verification_date TEXT DEFAULT '',
                verified_by INTEGER DEFAULT NULL,
                id_proof_type TEXT DEFAULT '',
                id_proof_number TEXT DEFAULT '',
                land_size_acres TEXT DEFAULT '',
                crops_grown TEXT DEFAULT '',
                rating REAL DEFAULT 5.0,
                review_count INTEGER DEFAULT 0,
                completed_sales_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        
        # Check and add missing columns for existing databases
        cur = conn.execute("PRAGMA table_info(users)")
        existing_cols = [row["name"] for row in cur.fetchall()]
        for col_name, col_def in [
            ("phone", "TEXT DEFAULT ''"),
            ("village", "TEXT DEFAULT ''"),
            ("state", "TEXT DEFAULT ''"),
            ("district", "TEXT DEFAULT ''"),
            ("farm_size", "TEXT DEFAULT ''"),
            ("role", "TEXT DEFAULT 'farmer'"),
            ("security_question", "TEXT DEFAULT ''"),
            ("security_answer", "TEXT DEFAULT ''"),
            ("language", "TEXT DEFAULT 'en'"),
            ("verification_status", "TEXT DEFAULT 'UNVERIFIED'"),
            ("verification_date", "TEXT DEFAULT ''"),
            ("verified_by", "INTEGER DEFAULT NULL"),
            ("id_proof_type", "TEXT DEFAULT ''"),
            ("id_proof_number", "TEXT DEFAULT ''"),
            ("land_size_acres", "TEXT DEFAULT ''"),
            ("crops_grown", "TEXT DEFAULT ''"),
            ("rating", "REAL DEFAULT 5.0"),
            ("review_count", "INTEGER DEFAULT 0"),
            ("completed_sales_count", "INTEGER DEFAULT 0"),
            ("created_at", "TEXT DEFAULT (datetime('now'))")
        ]:
            if col_name not in existing_cols:
                try:
                    conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}")
                except Exception:
                    pass

        conn.execute("""
            CREATE TABLE IF NOT EXISTS tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token TEXT UNIQUE NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS farmer_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                id_type TEXT NOT NULL,
                id_number TEXT NOT NULL,
                land_doc_ref TEXT DEFAULT '',
                crops_grown TEXT DEFAULT '',
                farm_size TEXT DEFAULT '',
                village TEXT DEFAULT '',
                district TEXT DEFAULT '',
                state TEXT DEFAULT '',
                status TEXT DEFAULT 'PENDING',
                notes TEXT DEFAULT '',
                submitted_at TEXT DEFAULT (datetime('now')),
                reviewed_at TEXT DEFAULT NULL,
                reviewed_by INTEGER DEFAULT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS crop_stocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                crop_name TEXT NOT NULL,
                variety TEXT DEFAULT '',
                total_quantity REAL NOT NULL,
                available_quantity REAL NOT NULL,
                sold_quantity REAL DEFAULT 0,
                unit TEXT DEFAULT 'Quintals',
                price_per_unit REAL NOT NULL,
                harvest_date TEXT DEFAULT '',
                quality_grade TEXT DEFAULT 'Grade A',
                crop_photos TEXT DEFAULT '[]',
                location TEXT DEFAULT '',
                district TEXT DEFAULT '',
                state TEXT DEFAULT '',
                verification_status TEXT DEFAULT 'PENDING_VERIFICATION',
                verified_at TEXT DEFAULT NULL,
                verified_by INTEGER DEFAULT NULL,
                verification_notes TEXT DEFAULT '',
                status TEXT DEFAULT 'ACTIVE',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS buy_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                farmer_id INTEGER NOT NULL,
                requested_quantity REAL NOT NULL,
                proposed_price REAL NOT NULL,
                total_amount REAL NOT NULL,
                message TEXT DEFAULT '',
                pickup_option TEXT DEFAULT 'Self Pickup',
                status TEXT DEFAULT 'PENDING',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (stock_id) REFERENCES crop_stocks(id),
                FOREIGN KEY (buyer_id) REFERENCES users(id),
                FOREIGN KEY (farmer_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number TEXT UNIQUE NOT NULL,
                buy_request_id INTEGER DEFAULT NULL,
                stock_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                farmer_id INTEGER NOT NULL,
                quantity REAL NOT NULL,
                unit TEXT DEFAULT 'Quintals',
                unit_price REAL NOT NULL,
                total_price REAL NOT NULL,
                status TEXT DEFAULT 'CONFIRMED',
                pickup_date TEXT DEFAULT '',
                delivery_address TEXT DEFAULT '',
                logistics_id TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (stock_id) REFERENCES crop_stocks(id),
                FOREIGN KEY (buyer_id) REFERENCES users(id),
                FOREIGN KEY (farmer_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS farmer_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER UNIQUE NOT NULL,
                farmer_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                review_text TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (farmer_id) REFERENCES users(id),
                FOREIGN KEY (buyer_id) REFERENCES users(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS verification_audits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_type TEXT NOT NULL,
                target_id INTEGER NOT NULL,
                admin_id INTEGER DEFAULT NULL,
                previous_status TEXT DEFAULT '',
                new_status TEXT NOT NULL,
                notes TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                crop TEXT NOT NULL,
                quantity TEXT NOT NULL,
                price TEXT NOT NULL,
                category TEXT DEFAULT 'Crop',
                location TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # Database Indexes for production query performance
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_crop_stocks_status ON crop_stocks(status, verification_status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_crop_stocks_user ON crop_stocks(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_buy_requests_buyer ON buy_requests(buyer_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_buy_requests_farmer ON buy_requests(farmer_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_buyer ON orders(buyer_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_farmer ON orders(farmer_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reviews_farmer ON farmer_reviews(farmer_id)")
        
        # Populate initial sample verified stocks if crop_stocks is empty
        cur = conn.execute("SELECT COUNT(*) FROM crop_stocks")
        if cur.fetchone()[0] == 0:
            try:
                farmer_pwd = hash_password("farmer123")
                buyer_pwd = hash_password("buyer123")
                admin_pwd = hash_password("admin123")

                # 1. Verified sample farmer
                conn.execute("""
                    INSERT OR REPLACE INTO users (id, name, email, password_hash, phone, village, district, state, farm_size, role, verification_status, verification_date, rating, review_count, completed_sales_count, crops_grown)
                    VALUES (1, 'Ramesh Kumar', 'ramesh@farmer.in', ?, '+91 9876543210', 'Bhimavaram', 'West Godavari', 'Andhra Pradesh', '5.5 Acres', 'farmer', 'VERIFIED', datetime('now', '-10 days'), 4.9, 14, 18, 'Paddy, Cotton, Black Gram')
                """, (farmer_pwd,))
                # 2. Unverified / Pending sample farmer
                conn.execute("""
                    INSERT OR REPLACE INTO users (id, name, email, password_hash, phone, village, district, state, farm_size, role, verification_status, rating, review_count, completed_sales_count, crops_grown)
                    VALUES (2, 'Suresh Patel', 'suresh@farmer.in', ?, '+91 9822334455', 'Anand', 'Anand', 'Gujarat', '3 Acres', 'farmer', 'PENDING', 5.0, 0, 0, 'Wheat, Mustard')
                """, (farmer_pwd,))
                # 3. Sample Buyer
                conn.execute("""
                    INSERT OR REPLACE INTO users (id, name, email, password_hash, phone, village, district, state, role)
                    VALUES (3, 'Aakash Agro Traders', 'buyer@industry.in', ?, '+91 9844556677', 'Guntur Mandi', 'Guntur', 'Andhra Pradesh', 'buyer')
                """, (buyer_pwd,))
                # 4. Sample Admin
                conn.execute("""
                    INSERT OR REPLACE INTO users (id, name, email, password_hash, phone, role)
                    VALUES (4, 'CSP Verification Officer', 'admin@smartfarming.gov.in', ?, '+91 18001801551', 'admin')
                """, (admin_pwd,))

                # Sample verified and pending stocks
                conn.execute("""
                    INSERT INTO crop_stocks (id, user_id, crop_name, variety, total_quantity, available_quantity, sold_quantity, unit, price_per_unit, harvest_date, quality_grade, location, district, state, verification_status, verified_at, verified_by, verification_notes, status)
                    VALUES 
                    (1, 1, 'Paddy (Rice)', 'BPT 5204 (Sona Masoori)', 35.0, 30.0, 5.0, 'Quintals', 2450.0, 'August 2026', 'Grade A', 'Bhimavaram, West Godavari', 'West Godavari', 'Andhra Pradesh', 'VERIFIED_STOCK', datetime('now', '-5 days'), 4, 'Laboratory moisture test passed (11.4%). Grain color and milling quality verified.', 'ACTIVE'),
                    (2, 1, 'Organic Sharbati Wheat', 'C-306 Traditional', 25.0, 25.0, 0.0, 'Quintals', 2800.0, 'July 2026', 'Organic Certified', 'Sehore Field 4', 'Sehore', 'Madhya Pradesh', 'VERIFIED_STOCK', datetime('now', '-3 days'), 4, 'Zero chemical pesticide residue verified. NPOP certification valid.', 'ACTIVE'),
                    (3, 1, 'Bt Cotton Bales', 'RCH-659 High Staple', 15.0, 15.0, 0.0, 'Quintals', 7200.0, 'August 2026', 'Premium Grade', 'Guntur Rural', 'Guntur', 'Andhra Pradesh', 'VERIFIED_STOCK', datetime('now', '-1 day'), 4, 'Staple length 29.5mm, trash content < 2%. Verified by Cotton Board inspector.', 'ACTIVE'),
                    (4, 2, 'Mustard Seeds (Yellow)', 'Pusa Bold', 20.0, 20.0, 0.0, 'Quintals', 5600.0, 'August 2026', 'Grade A', 'Anand Rural', 'Anand', 'Gujarat', 'PENDING_VERIFICATION', NULL, NULL, '', 'ACTIVE')
                """)

                # Fix any legacy mockhash passwords
                conn.execute("UPDATE users SET password_hash = ? WHERE email = 'ramesh@farmer.in' AND password_hash = 'salt:mockhash'", (farmer_pwd,))
                conn.execute("UPDATE users SET password_hash = ? WHERE email = 'suresh@farmer.in' AND password_hash = 'salt:mockhash'", (farmer_pwd,))
                conn.execute("UPDATE users SET password_hash = ? WHERE email = 'buyer@industry.in' AND password_hash = 'salt:mockhash'", (buyer_pwd,))
                conn.execute("UPDATE users SET password_hash = ? WHERE email = 'admin@smartfarming.gov.in' AND password_hash = 'salt:mockhash'", (admin_pwd,))

                # Sample legacy listings for backward compatibility
                conn.execute("""
                    INSERT INTO listings (user_id, crop, quantity, price, category, location, notes) VALUES
                    (1, 'Premium Paddy (BPT 5204)', '30 Quintals', '2450', 'Crop', 'West Godavari, AP', 'Verified Grade A Sona Masoori paddy'),
                    (1, 'Organic Wheat (Sharbati)', '25 Quintals', '2800', 'Crop', 'Sehore, MP', '100% organic certified, zero chemical spray'),
                    (1, 'Paddy Straw Bales (Biomass)', '15 Tons', '1800', 'Residue', 'Karnal, Haryana', 'Compressed bales ready for bio-fuel/paper mill pickup')
                """)
            except Exception as e:
                print(f"[Database] Sample insertion note: {e}")

        # Always ensure seed users have valid login password hashes
        farmer_pwd = hash_password("farmer123")
        buyer_pwd = hash_password("buyer123")
        admin_pwd = hash_password("admin123")
        conn.execute("UPDATE users SET password_hash = ? WHERE email = 'ramesh@farmer.in' AND (password_hash LIKE 'salt:%' OR password_hash = 'mockhash')", (farmer_pwd,))
        conn.execute("UPDATE users SET password_hash = ? WHERE email = 'suresh@farmer.in' AND (password_hash LIKE 'salt:%' OR password_hash = 'mockhash')", (farmer_pwd,))
        conn.execute("UPDATE users SET password_hash = ? WHERE email = 'buyer@industry.in' AND (password_hash LIKE 'salt:%' OR password_hash = 'mockhash')", (buyer_pwd,))
        conn.execute("UPDATE users SET password_hash = ? WHERE email = 'admin@smartfarming.gov.in' AND (password_hash LIKE 'salt:%' OR password_hash = 'mockhash')", (admin_pwd,))
        conn.execute("INSERT OR IGNORE INTO users (name, email, password_hash, role) VALUES ('Ramesh Kumar', 'ramesh@farmer.in', ?, 'farmer')", (farmer_pwd,))
        conn.execute("INSERT OR IGNORE INTO users (name, email, password_hash, role) VALUES ('Aakash Agro Traders', 'buyer@industry.in', ?, 'buyer')", (buyer_pwd,))
        conn.execute("INSERT OR IGNORE INTO users (name, email, password_hash, role) VALUES ('CSP Admin', 'admin@smartfarming.gov.in', ?, 'admin')", (admin_pwd,))

        # Run non-destructive upgrade migrations (finance, irrigation, community, notifications, schemes, waste orders)
        run_upgrade_migrations(conn)

    print(f"[Database] Initialized successfully at {DB_PATH}")

# ─── Helpers ─────────────────────────────────────────────────
def create_token(user_id):
    token = secrets.token_hex(32)
    with get_db() as conn:
        conn.execute(
            "DELETE FROM tokens WHERE user_id = ? AND datetime(created_at) <= datetime('now', '-30 days')",
            (user_id,)
        )
        conn.execute("INSERT INTO tokens (user_id, token) VALUES (?, ?)", (user_id, token))
    return token

def get_user_from_token(token):
    if not token:
        return None
    with get_db() as conn:
        row = conn.execute("""
            SELECT u.id, u.name, u.email, u.phone, u.village, u.state, u.district, u.farm_size, u.role, u.language 
            FROM users u
            JOIN tokens t ON u.id = t.user_id
            WHERE t.token = ?
            AND datetime(t.created_at) > datetime('now', '-30 days')
        """, (token,)).fetchone()
    return dict(row) if row else None

def is_valid_email(email):
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email))

# ─── General API Routes ──────────────────────────────────────
@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "FarmEase API",
        "brand": "FarmEase – Empowering Farmers. Simplifying Agriculture.",
        "timestamp": datetime.now().isoformat(),
        "ai_configured": bool(GROQ_API_KEY),
        "news_configured": bool(GNEWS_API_KEY)
    })

# ─── Auth Routes ─────────────────────────────────────────────
@app.route("/api/auth/signup", methods=["POST"])
def signup():
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    raw_phone = (data.get("phone") or "").strip()
    village = (data.get("village") or "").strip()
    district = (data.get("district") or "").strip()
    state = (data.get("state") or "").strip()
    requested_role = (data.get("role") or "farmer").strip().lower()
    security_question = (data.get("security_question") or "").strip()
    security_answer = (data.get("security_answer") or "").strip().lower()

    if requested_role == "admin":
        return jsonify({"error": "Admin accounts cannot be self-registered via signup."}), 403
    role = requested_role if requested_role in ("farmer", "buyer") else "farmer"

    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required"}), 400

    if not is_valid_email(email):
        return jsonify({"error": "Please enter a valid email address"}), 400

    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400

    phone = ""
    if raw_phone:
        digits = normalize_indian_phone(raw_phone)
        if not is_valid_indian_phone(digits):
            return jsonify({"error": "Please enter a valid 10-digit Indian mobile number starting with 6–9"}), 400
        phone = f"+91 {digits}"

    sec_ans_hash = hash_password(security_answer) if security_answer else ""

    try:
        with get_db() as conn:
            conn.execute(
                """INSERT INTO users (name, email, password_hash, phone, village, district, state, role, security_question, security_answer, last_login_at, login_count)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), 1)""",
                (name, email, hash_password(password), phone, village, district, state, role, security_question, sec_ans_hash),
            )
            user_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            log_activity(conn, user_id, name, role, "SIGNUP", f"Registered {role} account ({email})")
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with this email already exists"}), 409

    token = create_token(user_id)
    user_obj = {"id": user_id, "name": name, "email": email, "phone": phone, "village": village, "district": district, "state": state, "role": role}
    return jsonify({
        "user": user_obj,
        "session": {**user_obj, "userId": user_id},
        "token": token,
        "message": "Account created successfully"
    }), 201

@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    identifier = (data.get("identifier") or data.get("email") or data.get("phone") or "").strip()
    password = data.get("password") or ""
    portal = (data.get("portal") or "").strip().lower()

    if not identifier or not password:
        return jsonify({"error": "Email or phone number and password are required"}), 400

    ident_lower = identifier.lower()
    phone_digits = normalize_indian_phone(identifier)

    with get_db() as conn:
        row = None
        if "@" in ident_lower:
            row = conn.execute(
                "SELECT id, name, email, password_hash, phone, village, state, district, farm_size, role, language, department FROM users WHERE LOWER(email) = ?",
                (ident_lower,),
            ).fetchone()
        elif is_valid_indian_phone(phone_digits):
            row = conn.execute(
                """SELECT id, name, email, password_hash, phone, village, state, district, farm_size, role, language, department
                   FROM users WHERE REPLACE(REPLACE(REPLACE(phone, '+91', ''), ' ', ''), '-', '') = ?""",
                (phone_digits,),
            ).fetchone()
        else:
            return jsonify({"error": "Enter a valid email address or 10-digit Indian mobile number"}), 400

        if not row or not verify_password(row["password_hash"], password):
            return jsonify({"error": "Invalid credentials"}), 401

        if portal == "admin" and row["role"] != "admin":
            return jsonify({"error": "Access denied: Administrator privileges required for Admin Portal."}), 403
        if portal == "user" and row["role"] == "admin":
            return jsonify({"error": "Administrators must sign in through the Admin Login portal."}), 403

        # Upgrade legacy SHA-256 hash transparently to PBKDF2-HMAC-SHA256
        if not row["password_hash"].startswith("pbkdf2$"):
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))

        conn.execute(
            "UPDATE users SET last_login_at = datetime('now'), login_count = COALESCE(login_count, 0) + 1 WHERE id = ?",
            (row["id"],),
        )
        log_activity(conn, row["id"], row["name"], row["role"], "LOGIN", f"Signed in via {portal or 'api'}")

    token = create_token(row["id"])
    user_dict = dict(row)
    user_dict.pop("password_hash", None)
    session_dict = {
        **user_dict,
        "userId": row["id"],
        "phoneDisplay": user_dict.get("phone") or "",
    }

    return jsonify({
        "user": user_dict,
        "session": session_dict,
        "token": token,
        "message": "Login successful"
    })

@app.route("/api/auth/logout", methods=["POST"])
def logout():
    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "").strip()
    if token:
        with get_db() as conn:
            conn.execute("DELETE FROM tokens WHERE token = ?", (token,))
    return jsonify({"message": "Logged out successfully"})

@app.route("/api/auth/profile", methods=["GET"])
def get_profile():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401
    return jsonify(user)

@app.route("/api/auth/profile", methods=["PUT"])
def update_profile():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    name = (data.get("name") or user.get("name", "")).strip()
    phone = (data.get("phone") or user.get("phone", "")).strip()
    village = (data.get("village") or user.get("village", "")).strip()
    state = (data.get("state") or user.get("state", "")).strip()
    district = (data.get("district") or user.get("district", "")).strip()
    farm_size = (data.get("farm_size") or user.get("farm_size", "")).strip()
    language = (data.get("language") or user.get("language", "en")).strip()

    if not name:
        return jsonify({"error": "Name is required"}), 400

    with get_db() as conn:
        conn.execute(
            "UPDATE users SET name=?, phone=?, village=?, state=?, district=?, farm_size=?, language=? WHERE id=?",
            (name, phone, village, state, district, farm_size, language, user["id"])
        )
    return jsonify({"message": "Profile updated successfully"})

@app.route("/api/auth/change-password", methods=["POST"])
def change_password():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    current_password = data.get("current_password") or ""
    new_password = data.get("new_password") or ""

    if len(new_password) < 6:
        return jsonify({"error": "New password must be at least 6 characters"}), 400

    with get_db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()
        if not row or not verify_password(row["password_hash"], current_password):
            return jsonify({"error": "Current password is incorrect"}), 401
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(new_password), user["id"]))

    return jsonify({"message": "Password changed successfully"})

@app.route("/api/auth/security-question", methods=["GET"])
def get_security_question():
    email = request.args.get("email", "").strip().lower()
    if not email:
        return jsonify({"error": "Email is required"}), 400
    with get_db() as conn:
        row = conn.execute("SELECT security_question FROM users WHERE email = ?", (email,)).fetchone()
    if not row or not row["security_question"]:
        return jsonify({"error": "No security question registered for this email"}), 404
    return jsonify({"security_question": row["security_question"]})

@app.route("/api/auth/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    answer = (data.get("answer") or "").strip().lower()
    new_password = data.get("new_password") or ""

    if not email or not answer or not new_password:
        return jsonify({"error": "All fields are required"}), 400
    if len(new_password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400

    with get_db() as conn:
        row = conn.execute("SELECT id, security_answer FROM users WHERE email = ?", (email,)).fetchone()
        if not row or not row["security_answer"]:
            return jsonify({"error": "Incorrect answer to security question"}), 401
        stored_ans = row["security_answer"]
        ans_ok = verify_password(stored_ans, answer) if (stored_ans.startswith("pbkdf2$") or ":" in stored_ans) else secrets.compare_digest(stored_ans.lower(), answer)
        if not ans_ok:
            return jsonify({"error": "Incorrect answer to security question"}), 401
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(new_password), row["id"]))

    return jsonify({"message": "Password has been successfully reset. Please log in."})

# ─── News API ────────────────────────────────────────────────
NEWS_CATEGORY_QUERIES = {
    "all": "agriculture farming india",
    "crops": "crops harvest yield india farming",
    "weather": "weather forecast farming india agriculture",
    "organic": "organic farming natural agriculture india",
    "market": "mandi prices MSP crop market india",
    "technology": "agritech technology smart farming india",
    "livestock": "dairy cattle animal husbandry india",
    "govt schemes": "government farming schemes PM-KISAN PMFBY subsidy"
}

@app.route("/api/news", methods=["GET"])
def get_news():
    raw_query = request.args.get("q", "all").strip().lower()
    query = NEWS_CATEGORY_QUERIES.get(raw_query, raw_query)

    if GNEWS_API_KEY:
        try:
            params = urllib.parse.urlencode({
                "q": query,
                "lang": "en",
                "max": "12",
                "apikey": GNEWS_API_KEY,
            })
            url = f"https://gnews.io/api/v4/search?{params}"
            req = urllib.request.Request(url, headers={"User-Agent": "SmartFarming-CSP/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode())
            articles = []
            for a in data.get("articles", []):
                articles.append({
                    "title": a.get("title", ""),
                    "description": a.get("description", ""),
                    "url": a.get("url", ""),
                    "image": a.get("image", ""),
                    "source": a.get("source", {}).get("name", "Agri News"),
                    "publishedAt": a.get("publishedAt", ""),
                })
            if articles:
                return jsonify({"articles": articles})
        except Exception as e:
            print(f"GNews API request failed, serving sample news: {e}")

    return jsonify({"articles": get_sample_news(raw_query)})

def get_sample_news(query=""):
    from datetime import datetime, timedelta
    today = datetime.now()
    def dago(n): return (today - timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")

    curated = [
        {"title": "MSP for Kharif Crops 2026 Announced — Paddy at ₹2,400/Quintal",
         "description": "Cabinet approves Minimum Support Price hike across 14 kharif crops. Paddy increased by ₹117/qtl, maize at ₹2,225/qtl to boost rural income.",
         "source": "PIB India", "url": "https://pib.gov.in", "publishedAt": dago(0), "category": "market"},
        {"title": "Crop Residue to Wealth: Bio-Coal Plants Procure Stubble in Punjab & Haryana",
         "description": "Over 200 biomass pelleting units now purchase paddy straw directly from farmers at ₹2,000/ton, preventing burning and adding new revenue streams.",
         "source": "AgriTech India", "url": "https://agricoop.nic.in", "publishedAt": dago(0), "category": "technology"},
        {"title": "PM-KISAN 19th Installment Released Directly to 9.8 Crore Farmers",
         "description": "Direct benefit transfer of ₹2,000 credited to farmers accounts under PM-KISAN scheme. Check Aadhaar linkage on official portal.",
         "source": "Ministry of Agriculture", "url": "https://pmkisan.gov.in", "publishedAt": dago(1), "category": "govt schemes"},
        {"title": "Drip Irrigation Adoption Reduces Water Usage by 40% Across South India",
         "description": "State subsidies under PM Krishi Sinchayee Yojana drive record micro-irrigation installations among chilli, cotton and vegetable farmers.",
         "source": "ICAR News", "url": "https://icar.org.in", "publishedAt": dago(1), "category": "technology"},
        {"title": "High-Yield Climate Resilient Wheat Variety HD-3386 Released for Rabi",
         "description": "Indian Agricultural Research Institute unveils heat-tolerant wheat variety offering 18% higher yield under high temperature conditions.",
         "source": "IARI", "url": "https://iari.res.in", "publishedAt": dago(2), "category": "crops"},
        {"title": "Organic Natural Farming Program Expands to 15 Lakh Acres in AP & Telangana",
         "description": "Community-managed natural farming reduces input costs by ₹12,000 per acre with improved soil fertility and bio-fertilizer usage.",
         "source": "The Hindu Rural", "url": "https://thehindu.com", "publishedAt": dago(2), "category": "organic"},
        {"title": "IMD Predicts Timely Normal Monsoon with Favorable Kharif Sowing Conditions",
         "description": "India Meteorological Department forecasts healthy monsoon distribution across central and southern agricultural belts.",
         "source": "IMD", "url": "https://mausam.imd.gov.in", "publishedAt": dago(3), "category": "weather"},
        {"title": "e-NAM National Agriculture Market Crosses 1,400 Mandi Connections",
         "description": "Digital transparent trading on e-NAM enables farmers to auction produce directly to inter-state buyers without middleman cuts.",
         "source": "e-NAM Portal", "url": "https://enam.gov.in", "publishedAt": dago(3), "category": "market"}
    ]
    if not query or query in ["all", ""]:
        return curated
    return [a for a in curated if query.lower() in a["category"].lower() or query.lower() in a["title"].lower()]

# ─── AI Assistant (Groq LLM + Multilingual Smart Agro Fallback) ──
def _build_local_agro_reply(user_msg, lang="en"):
    q = user_msg.lower()
    topic = "general"
    if any(k in q for k in ["urea", "dap", "npk", "fertilizer", "खाद", "ఎరువు"]):
        topic = "fertilizer"
    elif any(k in q for k in ["stubble", "straw", "residue", "waste", "bagasse", "पराली", "గడ్డి"]):
        topic = "waste"
    elif any(k in q for k in ["rust", "blight", "pest", "worm", "aphid", "yellow", "disease", "रोग", "తెగులు"]):
        topic = "disease"
    elif any(k in q for k in ["water", "irrigat", "drip", "sprinkler", "सिंचाई", "నీరు"]):
        topic = "irrigation"
    elif any(k in q for k in ["pm-kisan", "kusum", "pmfby", "scheme", "subsidy", "kcc", "योजना", "పథకం"]):
        topic = "scheme"

    responses = {
        "en": {
            "fertilizer": {
                "title": "Balanced NPK & Soil Health Guidance",
                "summary": "Apply fertilizers based on your Soil Health Card rather than blanket urea use.",
                "steps": [
                    "For Paddy/Wheat, standard reference ratio is 4:2:1 (approx. 48 kg N : 24 kg P2O5 : 16 kg K2O per acre).",
                    "Apply 100% DAP & MOP + 1/3rd Urea as basal dose; split remaining Urea at 25–30 days and 45–55 days.",
                    "Supplement 10 kg/acre Zinc Sulphate where deficiency appears and mix 3–4 tons/acre FYM/Vermicompost."
                ]
            },
            "waste": {
                "title": "Zero-Burning Crop Residue Monetization",
                "summary": "Convert paddy straw, cotton stalks, and bagasse into extra income via the Waste Market.",
                "steps": [
                    "Bale dry paddy straw (<12% moisture) to sell to biomass pellet & bio-coal buyers (~₹1,800–₹2,400/ton).",
                    "Use Pusa Bio-Decomposer or Happy Seeder mulching to boost soil organic carbon before Rabi sowing.",
                    "Post your residue quantity directly in FarmEase Waste Market for buyer requests."
                ]
            },
            "disease": {
                "title": "Integrated Pest & Disease Management (IPM)",
                "summary": "Scout undersides of leaves early morning and start with eco-friendly bio-controls.",
                "steps": [
                    "Organic first: Spray Neem Oil (1500 ppm @ 3–5 ml/L) for sucking pests or Pseudomonas/Trichoderma (@ 5–10 g/L) for fungal/bacterial spots.",
                    "Yellow stripes on wheat indicate Yellow Rust (Propiconazole 25% EC @ 1 ml/L); water-soaked rice leaf edges indicate Bacterial Blight (drain water + Copper Hydroxide).",
                    "Consult your nearest KVK agronomist or upload a clear leaf photo in Disease AI before heavy chemical sprays."
                ]
            },
            "irrigation": {
                "title": "Smart Water & Irrigation Scheduling",
                "summary": "Time irrigations around critical crop growth stages and local weather.",
                "steps": [
                    "Wheat CRI stage (21 days), Maize tasseling, and Cotton flowering are highest-priority irrigation windows.",
                    "Adopt Drip (saves ~45–60% water) or Alternate Wetting & Drying (AWD) in paddy to cut pumping cost.",
                    "Check the Weather & Alerts tab first—skip irrigation if >50% rain is forecast within 48 hours."
                ]
            },
            "scheme": {
                "title": "Verified Government Agricultural Schemes",
                "summary": "Apply only through official .gov.in portals or authorized CSC centers.",
                "steps": [
                    "PM-KISAN (pmkisan.gov.in): ₹6,000/year in 3 installments; keep Aadhaar e-KYC & bank seeding active.",
                    "PM-KUSUM (pmkusum.mnre.gov.in): Solar pump subsidy via your State Nodal Agency.",
                    "PMFBY (pmfby.gov.in) & PMKSY (pmksy.gov.in): Crop insurance and micro-irrigation drip/sprinkler subsidies."
                ]
            },
            "general": {
                "title": "KISAN Smart Farming Guidance",
                "summary": f"Guidance for your query: \"{user_msg}\"",
                "steps": [
                    "Check Crop & Soil Advisory for crop-specific sowing window, pH range (6.0–7.5 ideal), water volume, and dosage tables.",
                    "Review 7-day Weather & Alerts before spraying or irrigating.",
                    "Track all seed, fertilizer, labour, and sale entries inside Farm Finance to monitor seasonal net profit."
                ]
            }
        },
        "hi": {
            "fertilizer": {
                "title": "संतुलित NPK और मिट्टी स्वास्थ्य सलाह",
                "summary": "मृदा स्वास्थ्य कार्ड (Soil Health Card) के अनुसार ही खाद डालें।",
                "steps": [
                    "धान/गेहूं के लिए सामान्य अनुपात लगभग 48 किग्रा नाइट्रोजन, 24 किग्रा फॉस्फोरस, 16 किग्रा पोटाश प्रति एकड़ है।",
                    "बुवाई के समय पूरा DAP और MOP तथा 1/3 यूरिया दें; बाकी यूरिया 25-30 दिन और 45-55 दिन पर दें।",
                    "जिंक की कमी में 10 किग्रा जिंक सल्फेट प्रति एकड़ और गोबर की खाद उपयोग करें।"
                ]
            },
            "waste": {
                "title": "पराली और फसल अवशेष से अतिरिक्त आय",
                "summary": "फसल अवशेष जलाने के बजाय FarmEase वेस्ट मार्केट में बेचें।",
                "steps": [
                    "सूखी धान की पराली के गट्ठे बनाकर बायोमास और पैलेट कंपनियों को बेचें।",
                    "खेत में पूसा बायो-डीकंपोजर या हैप्पी सीडर का उपयोग कर मिट्टी की उर्वरता बढ़ाएं।"
                ]
            },
            "disease": {
                "title": "फसल रोग एवं कीट नियंत्रण (IPM)",
                "summary": "पहले जैविक उपचार अपनाएं और अधिक प्रकोप पर ही सुरक्षित दवा का छिड़काव करें।",
                "steps": [
                    "रस चूसने वाले कीटों के लिए नीम तेल (1500 ppm @ 3-5 मिली/लीटर) का छिड़काव करें।",
                    "गेहूं में पीले धारीदार रतुआ रोग के लिए प्रोपिकोनाजोल 25% EC @ 1 मिली/लीटर शाम के समय छिड़कें।",
                    "सटीक पुष्टि के लिए नजदीकी कृषि विज्ञान केंद्र (KVK) से सलाह लें।"
                ]
            },
            "irrigation": {
                "title": "स्मार्ट सिंचाई प्रबंधन",
                "summary": "फसल की मुख्य अवस्थाओं और मौसम के अनुसार पानी दें।",
                "steps": [
                    "गेहूं में 21 दिन (CRI अवस्था) पर पहली सिंचाई सबसे आवश्यक है।",
                    "ड्रिप या स्प्रिंकलर सिंचाई से 35-55% पानी की बचत होती है।",
                    "बारिश का अनुमान होने पर सिंचाई टालें।"
                ]
            },
            "scheme": {
                "title": "सरकारी कृषि योजनाएं",
                "summary": "केवल आधिकारिक सरकारी पोर्टल (.gov.in) या CSC केंद्र से आवेदन करें।",
                "steps": [
                    "PM-KISAN (pmkisan.gov.in): ₹6,000 वार्षिक सहायता के लिए आधार e-KYC पूर्ण रखें।",
                    "PM-KUSUM और PMKSY: सोलर पंप और ड्रिप सिंचाई पर राज्य नोडल पोर्टल से सब्सिडी प्राप्त करें।"
                ]
            },
            "general": {
                "title": "किसान AI कृषि सलाह",
                "summary": f"आपके प्रश्न \"{user_msg}\" के लिए सुझाव:",
                "steps": [
                    "फसल व मिट्टी गाइड में सही बुवाई समय, pH मान और पानी की मात्रा देखें।",
                    "छिड़काव से पहले 7-दिन का मौसम पूर्वानुमान अवश्य जांचें।",
                    "फार्म फाइनेंस में खर्च और आय दर्ज कर शुद्ध लाभ ट्रैक करें।"
                ]
            }
        },
        "te": {
            "fertilizer": {
                "title": "సమతుల్య NPK మరియు నేల ఆరోగ్య సూచనలు",
                "summary": "సాయిల్ హెల్త్ కార్డ్ ఆధారంగా ఎరువులను వేయండి.",
                "steps": [
                    "వరి/గోధుమ పంటలకు ఎకరాకు సుమారు 48 కిలోల N, 24 కిలోల P2O5, 16 కిలోల K2O అవసరం.",
                    "నాటు సమయంలో పూర్తి DAP, MOP మరియు 1/3 యూరియా వేసి, మిగతా యూరియాను 25-30 రోజుల తర్వాత వేయండి.",
                    "జింక్ లోపం ఉంటే ఎకరాకు 10 కిలోల జింక్ సల్ఫేట్ మరియు సేంద్రీయ ఎరువులు వాడండి."
                ]
            },
            "waste": {
                "title": "పంట వ్యర్థాలను కాల్చకుండా ఆదాయం పొందండి",
                "summary": "వరి గడ్డి మరియు పంట అవశేషాలను వేస్ట్ మార్కెట్లో విక్రయించండి.",
                "steps": [
                    "ఎండిన వరి గడ్డి బేల్స్ ను బయో-కోల్ మరియు పెల్లెట్ పరిశ్రమలకు అమ్మండి.",
                    "డీకంపోజర్ స్ప్రే లేదా మల్చింగ్ ద్వారా నేల సారాన్ని పెంచండి."
                ]
            },
            "disease": {
                "title": "సస్యరక్షణ మరియు తెగుళ్ల నివారణ",
                "summary": "ముందుగా సేంద్రీయ పద్ధతులు పాటించి, అవసరమైతేనే రసాయన మందులు వాడండి.",
                "steps": [
                    "రసం పీల్చే పురుగులకు వేప నూనె (1500 ppm @ 3-5 మి.లీ/లీటరు నీటికి) పిచికారీ చేయండి.",
                    "వరి ఆకు ఎండు తెగులుకు పొలం నీరు తీసివేసి నిపుణుల సూచనతో మందు వాడండి.",
                    "ఖచ్చితమైన నిర్ధారణ కోసం సమీప కృషి విజ్ఞాన కేంద్రం (KVK) నిపుణులను సంప్రదించండి."
                ]
            },
            "irrigation": {
                "title": "నీటిపారుదల సలహా",
                "summary": "పంట కీలక దశల్లో మాత్రమే తగినంత నీరు ఇవ్వండి.",
                "steps": [
                    "డ్రిప్ మరియు స్ప్రింక్లర్ పద్ధతుల ద్వారా 35-55% నీరు ఆదా అవుతుంది.",
                    "వాతావరణ విభాగంలో వర్ష సూచన ఉంటే నీటిపారుదలను వాయిదా వేయండి."
                ]
            },
            "scheme": {
                "title": "ప్రభుత్వ వ్యవసాయ పథకాలు",
                "summary": "అధికారిక .gov.in పోర్టల్ లేదా CSC ద్వారా మాత్రమే దరఖాస్తు చేయండి.",
                "steps": [
                    "PM-KISAN (pmkisan.gov.in): ఏటా ₹6,000 పొందడానికి ఆధార్ e-KYC పూర్తి చేయండి.",
                    "PM-KUSUM, PMFBY మరియు PMKSY పథకాల అర్హతను గవర్నమెంట్ స్కీమ్స్ ట్యాబ్‌లో చూడండి."
                ]
            },
            "general": {
                "title": "కిసాన్ AI వ్యవసాయ సలహా",
                "summary": f"మీ ప్రశ్న \"{user_msg}\" కోసం సూచనలు:",
                "steps": [
                    "పంటల సాగు, నేల pH మరియు నీటి పరిమాణం కోసం Crop & Soil ట్యాబ్ చూడండి.",
                    "మందులు పిచికారీ చేసే ముందు 7-రోజుల వాతావరణ హెచ్చరికలు పరిశీలించండి."
                ]
            }
        },
        "ta": {
            "general": {
                "title": "KISAN AI வேளாண் ஆலோசனை",
                "summary": f"உங்கள் கேள்விக்கான (\"{user_msg}\") வழிகாட்டுதல்:",
                "steps": [
                    "பயிர் வளர்ப்பு, மண் pH (6.0–7.5) மற்றும் நீர் அளவு விவரங்களுக்கு Crop & Soil பிரிவைப் பார்க்கவும்.",
                    "பூச்சிமருந்து தெளிக்கும் முன் 7-நாள் வானிலை எச்சரிக்கைகளைச் சரிபார்க்கவும்.",
                    "அரசு திட்டங்களுக்கு (PM-KISAN, PM-KUSUM, PMFBY) அதிகாரப்பூர்வ .gov.in இணையதளங்களைப் பயன்படுத்தவும்."
                ]
            }
        },
        "pa": {
            "general": {
                "title": "KISAN AI ਖੇਤੀਬਾੜੀ ਸਲਾਹ",
                "summary": f"ਤੁਹਾਡੇ ਸਵਾਲ (\"{user_msg}\") ਲਈ ਸਲਾਹ:",
                "steps": [
                    "ਫਸਲਾਂ ਦੀ ਬਿਜਾਈ, ਮਿੱਟੀ pH (6.0–7.5) ਅਤੇ ਪਾਣੀ ਦੀ ਮਾਤਰਾ ਲਈ Crop & Soil ਭਾਗ ਵੇਖੋ।",
                    "ਪਰਾਲੀ ਨਾ ਸਾੜੋ — FarmEase Waste Market ਵਿੱਚ ਗੱਠਾਂ ਬਣਾ ਕੇ ਵੇਚੋ।",
                    "ਛਿੜਕਾਅ ਤੋਂ ਪਹਿਲਾਂ 7 ਦਿਨਾਂ ਦਾ ਮੌਸਮ ਜ਼ਰੂਰ ਚੈੱਕ ਕਰੋ।"
                ]
            }
        }
    }

    lang_pack = responses.get(lang, responses["en"])
    card = lang_pack.get(topic) or lang_pack.get("general") or responses["en"][topic]
    formatted = f"**{card['title']}**\n{card['summary']}\n\n" + "\n".join(f"• {s}" for s in card["steps"])
    return formatted, card


@app.route("/api/assistant", methods=["POST"])
@app.route("/api/chat", methods=["POST"])
def ai_chat():
    data = request.get_json() or {}
    user_msg = (data.get("message") or data.get("query") or "").strip()
    history = data.get("history", [])[-12:]
    profile = data.get("profile", {})
    lang = (data.get("lang") or "en").strip().lower()
    lang_names = {"en": "English", "te": "Telugu", "hi": "Hindi", "ta": "Tamil", "pa": "Punjabi"}

    if not user_msg:
        return jsonify({"error": "Message is required"}), 400

    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token) if token else None
    with get_db() as conn:
        log_activity(conn, user["id"] if user else None, user["name"] if user else "Farmer", user["role"] if user else "visitor", "AI_QUERY", user_msg[:120])

    if not GROQ_API_KEY:
        reply_text, card = _build_local_agro_reply(user_msg, lang)
        return jsonify({
            "reply": reply_text,
            "response": reply_text,
            "card": card,
            "mode": "structured_advisory",
            "ai_live": False,
            "note": "Running local agronomy advisory (set GROQ_API_KEY in backend/.env for live LLaMA 3.3 responses)."
        })

    system = SYSTEM_PROMPT + f"\n\nPreferred Response Language: {lang_names.get(lang, 'English')}."
    if profile:
        ctx = [f"{k}: {v}" for k, v in profile.items() if v]
        if ctx:
            system += "\n\nFARMER CONTEXT:\n" + "\n".join(ctx)

    messages = [{"role": "system", "content": system}]
    for h in history:
        messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
    messages.append({"role": "user", "content": user_msg})

    payload = json.dumps({
        "model": GROQ_MODEL_PRIMARY,
        "messages": messages,
        "temperature": 0.5,
        "max_tokens": 1024
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "User-Agent": "SmartFarming-CSP/1.0"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            res_data = json.loads(resp.read().decode())
            reply = res_data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            return jsonify({"reply": reply, "response": reply, "mode": "groq_live", "ai_live": True})
    except Exception as e:
        print(f"Groq API error: {e}")
        reply_text, card = _build_local_agro_reply(user_msg, lang)
        return jsonify({
            "reply": reply_text,
            "response": reply_text,
            "card": card,
            "mode": "structured_fallback",
            "ai_live": False,
            "note": "Cloud AI temporarily unavailable; showing verified agronomy guidance."
        })

@app.route("/api/assistant/stream", methods=["POST"])
def ai_chat_stream():
    data = request.get_json() or {}
    user_msg = (data.get("message") or "").strip()
    history = data.get("history", [])[-12:]
    profile = data.get("profile", {})

    if not user_msg:
        return jsonify({"error": "Message is required"}), 400

    if not GROQ_API_KEY:
        def stream_fallback():
            fallback_text = (
                "🌾 **KISAN Assistant (Demo Mode)**:\n\n"
                f"I received your inquiry: *\"{user_msg}\"*.\n\n"
                "To enable real-time generative responses with LLaMA 3.3, please provide your `GROQ_API_KEY` in the `backend/.env` file.\n\n"
                "📌 **Quick Recommendation**:\n"
                "• Ensure balanced NPK fertilizer usage according to soil test values.\n"
                "• Avoid pesticide spraying during strong winds or rain.\n"
                "• Check the **Mandi Prices** and **Government Schemes** sections in the top menu!"
            )
            for word in fallback_text.split(" "):
                yield f"data: {json.dumps({'token': word + ' '})}\n\n"
            yield "data: [DONE]\n\n"

        return Response(stream_with_context(stream_fallback()), mimetype="text/event-stream")

    system = SYSTEM_PROMPT
    if profile:
        ctx = [f"{k}: {v}" for k, v in profile.items() if v]
        if ctx:
            system += "\n\nFARMER CONTEXT:\n" + "\n".join(ctx)

    messages = [{"role": "system", "content": system}]
    for h in history:
        messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})
    messages.append({"role": "user", "content": user_msg})

    payload = json.dumps({
        "model": GROQ_MODEL_PRIMARY,
        "messages": messages,
        "temperature": 0.6,
        "max_tokens": 1024,
        "stream": True
    }).encode("utf-8")

    def generate():
        try:
            req = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {GROQ_API_KEY}",
                    "User-Agent": "SmartFarming-CSP/1.0"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                for line in resp:
                    line_str = line.decode("utf-8").strip()
                    if line_str.startswith("data: "):
                        chunk = line_str[6:]
                        if chunk == "[DONE]":
                            yield "data: [DONE]\n\n"
                            return
                        try:
                            obj = json.loads(chunk)
                            token = obj.get("choices", [{}])[0].get("delta", {}).get("content", "")
                            if token:
                                yield f"data: {json.dumps({'token': token})}\n\n"
                        except Exception:
                            pass
        except Exception as e:
            print(f"Streaming error: {e}")
            yield f"data: {json.dumps({'token': '⚠️ Connection interrupted. Please try asking again.'})}\n\n"
            yield "data: [DONE]\n\n"

    return Response(stream_with_context(generate()), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

# ─── Vision AI (Soil Health & Crop Disease) ──────────────────
@app.route("/api/crop-disease", methods=["POST"])
def crop_disease_analysis():
    data = request.get_json() or {}
    image_b64 = (data.get("image") or "").strip()
    lang = data.get("lang", "en")

    if not image_b64:
        return jsonify({"error": "No image provided. Please upload or capture a crop leaf/plant photo."}), 400

    # Strip optional data URL prefix and validate image payload
    if "," in image_b64 and image_b64.startswith("data:"):
        header, image_b64 = image_b64.split(",", 1)
        if not header.startswith("data:image/"):
            return jsonify({"error": "Invalid file type. Please upload a valid JPEG, PNG, or WEBP leaf image."}), 400

    try:
        raw_bytes = base64.b64decode(image_b64, validate=True)
    except Exception:
        return jsonify({"error": "Corrupted or invalid image encoding. Please re-upload a clear photo."}), 400

    if len(raw_bytes) < 256:
        return jsonify({"error": "Image file is too small or empty. Please capture a clear close-up leaf photo."}), 400

    # Check common image magic bytes (JPEG, PNG, WEBP, GIF)
    is_valid_magic = (
        raw_bytes.startswith(b"\xff\xd8\xff")
        or raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        or raw_bytes[:4] == b"RIFF"
        or raw_bytes.startswith(b"GIF8")
    )
    if not is_valid_magic:
        return jsonify({"error": "Unsupported or invalid image file. Please provide a clear JPG, PNG, or WEBP plant photo."}), 400

    lang_map = {
        "hi": "Hindi", "te": "Telugu", "ta": "Tamil", "kn": "Kannada",
        "ml": "Malayalam", "pa": "Punjabi", "bn": "Bengali", "en": "English"
    }
    lang_name = lang_map.get(lang, "English")

    if not GROQ_API_KEY:
        return jsonify({
            "configured": False,
            "mode": "unavailable",
            "error": "Live Vision AI analysis requires GROQ_API_KEY in backend/.env. FarmEase does not fabricate AI detection results for uploaded photos.",
            "expert_guidance": "Consult your nearest Krishi Vigyan Kendra (KVK) or Kisan Call Centre (1800-180-1551) with this photo, or review verified reference cases below."
        }), 503

    prompt = (
        f"You are an expert plant pathologist and agronomist. Analyze this crop photo honestly and respond in {lang_name}. "
        "If the photo is NOT a plant/leaf or is too blurry/uncertain, clearly state that prediction is uncertain rather than guessing.\n"
        "Respond strictly as JSON with keys: crop_type, disease_or_issue, confidence_note, uncertain (boolean), symptoms, prevention, organic_remedy, chemical_treatment, expert_verification_note."
    )

    try:
        payload = json.dumps({
            "model": GROQ_VISION_MODEL,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                {"type": "text", "text": prompt}
            ]}],
            "max_tokens": 1024,
            "temperature": 0.2
        }).encode("utf-8")

        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "User-Agent": "SmartFarming-CSP/1.0"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=35) as resp:
            result = json.loads(resp.read().decode())
            answer = result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            parsed = None
            try:
                m = re.search(r"\{[\s\S]*\}", answer)
                if m:
                    parsed = json.loads(m.group(0))
            except Exception:
                parsed = None
            return jsonify({
                "configured": True,
                "mode": "ai",
                "structured": parsed,
                "result": answer,
                "expert_guidance": "Always verify chemical dosages with a local KVK agronomist before spraying."
            })
    except Exception as e:
        print(f"Crop disease vision error: {e}")
        return jsonify({
            "configured": True,
            "mode": "error",
            "error": "Live Vision AI request failed. Ensure photo is clear and network/API quota is available."
        }), 502

@app.route("/api/soil-health", methods=["POST"])
def soil_health_analysis():
    data = request.get_json() or {}
    image_b64 = data.get("image", "")
    lang = data.get("lang", "en")

    if not image_b64:
        return jsonify({"error": "No image provided. Please upload a clear photo of your field soil."}), 400

    lang_map = {
        "hi": "Hindi", "te": "Telugu", "ta": "Tamil", "kn": "Kannada",
        "ml": "Malayalam", "pa": "Punjabi", "bn": "Bengali", "en": "English"
    }
    lang_name = lang_map.get(lang, "English")

    if not GROQ_API_KEY:
        return jsonify({
            "result": f"🌱 **AI Soil Assessment Report (Demo in {lang_name})**:\n\n"
                      "• **Soil Type**: Black Cotton Soil (Vertisol) / Clay Loam\n"
                      "• **Estimated pH Range**: 6.8 - 7.5 (Slightly neutral to mild alkaline)\n"
                      "• **Moisture & Texture**: Moderate moisture with high water retention capacity\n"
                      "• **Organic Carbon Content**: Medium (0.5% - 0.75%)\n"
                      "• **Top Recommended Crops**: Cotton, Soybean, Wheat, Gram/Chickpea, Groundnut, Sugarcane\n"
                      "• **Nutrient Management**: Apply Farmyard Manure (FYM) @ 5 tons/acre + DAP and Zinc Sulphate.\n"
                      "• **Improvement Advice**: Practice mulching and green manuring (Dhaincha/Sunhemp) to boost microbial biomass."
        })

    prompt = (
        f"You are an expert soil scientist and agricultural advisor. Analyze this soil photo and respond in {lang_name}:\n"
        "1. Soil Type & Physical Texture\n"
        "2. Estimated pH range and drainage characteristics\n"
        "3. Organic matter estimation based on visual cues\n"
        "4. Most suitable crops for this soil type in India\n"
        "5. Recommended NPK & micronutrient fertilizer balance\n"
        "6. Practical soil regeneration & organic enrichment tips."
    )

    try:
        payload = json.dumps({
            "model": GROQ_VISION_MODEL,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
                {"type": "text", "text": prompt}
            ]}],
            "max_tokens": 1024,
            "temperature": 0.2
        }).encode("utf-8")

        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {GROQ_API_KEY}",
                "User-Agent": "SmartFarming-CSP/1.0"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=35) as resp:
            result = json.loads(resp.read().decode())
            answer = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            return jsonify({"result": answer.strip()})
    except Exception as e:
        print(f"Soil vision error: {e}")
        return jsonify({"error": "Soil analysis failed. Please verify image and try again."}), 500

# ─── Mandi Prices API ─────────────────────────────────────────
SAMPLE_PRICES = [
    {"crop": "Wheat", "crop_hi": "गेहूं", "crop_te": "గోధుమ", "crop_ta": "கோதுமை", "mandi": "Khanna Mandi", "state": "Punjab", "price": 2275, "unit": "Quintal", "history": [2150, 2180, 2190, 2220, 2240, 2260, 2275]},
    {"crop": "Paddy (Basmati)", "crop_hi": "धान (बासमती)", "crop_te": "వరి (బాస్మతి)", "crop_ta": "பாஸ்மதி நெல்", "mandi": "Karnal", "state": "Haryana", "price": 3850, "unit": "Quintal", "history": [3600, 3650, 3700, 3720, 3780, 3820, 3850]},
    {"crop": "Paddy (Common)", "crop_hi": "धान (सामान्य)", "crop_te": "వరి", "crop_ta": "நெல்", "mandi": "Guntur", "state": "Andhra Pradesh", "price": 2183, "unit": "Quintal", "history": [2100, 2120, 2140, 2150, 2160, 2175, 2183]},
    {"crop": "Cotton (Medium Staple)", "crop_hi": "कपास", "crop_te": "పత్తి", "crop_ta": "பருத்தி", "mandi": "Rajkot", "state": "Gujarat", "price": 6800, "unit": "Quintal", "history": [6500, 6550, 6600, 6680, 6720, 6760, 6800]},
    {"crop": "Soybean", "crop_hi": "सोयाबीन", "crop_te": "సోయాబీన్", "crop_ta": "சோயா", "mandi": "Indore", "state": "Madhya Pradesh", "price": 4450, "unit": "Quintal", "history": [4580, 4520, 4480, 4420, 4400, 4420, 4450]},
    {"crop": "Mustard", "crop_hi": "सरसों", "crop_te": "ఆవాలు", "crop_ta": "கடுகு", "mandi": "Jaipur", "state": "Rajasthan", "price": 5350, "unit": "Quintal", "history": [5100, 5150, 5200, 5240, 5280, 5320, 5350]},
    {"crop": "Maize", "crop_hi": "मक्का", "crop_te": "మొక్కజొన్న", "crop_ta": "மக்காச்சோளம்", "mandi": "Nizamabad", "state": "Telangana", "price": 1950, "unit": "Quintal", "history": [1820, 1850, 1880, 1900, 1920, 1940, 1950]},
    {"crop": "Chilli (Red Dry)", "crop_hi": "लाल मिर्च", "crop_te": "ఎర్ర మిరపకాయ", "crop_ta": "மிளகாய்", "mandi": "Khammam", "state": "Telangana", "price": 18500, "unit": "Quintal", "history": [17800, 18000, 18200, 18350, 18400, 18450, 18500]},
    {"crop": "Tomato", "crop_hi": "टमाटर", "crop_te": "టొమాటో", "crop_ta": "தக்காளி", "mandi": "Madanapalle", "state": "Andhra Pradesh", "price": 1600, "unit": "Quintal", "history": [1900, 1820, 1750, 1680, 1640, 1620, 1600]},
    {"crop": "Onion", "crop_hi": "प्याज", "crop_te": "ఉల్లిపాయ", "crop_ta": "வெங்காயம்", "mandi": "Lasalgaon", "state": "Maharashtra", "price": 1450, "unit": "Quintal", "history": [1300, 1340, 1380, 1400, 1420, 1440, 1450]},
    {"crop": "Groundnut", "crop_hi": "मूंगफली", "crop_te": "వేరుశనగ", "crop_ta": "வேர்க்கடலை", "mandi": "Anantapur", "state": "Andhra Pradesh", "price": 5750, "unit": "Quintal", "history": [5500, 5550, 5600, 5650, 5700, 5720, 5750]},
    {"crop": "Sugarcane", "crop_hi": "गन्ना", "crop_te": "చెరకు", "crop_ta": "கரும்பு", "mandi": "Meerut", "state": "Uttar Pradesh", "price": 360, "unit": "Quintal", "history": [345, 348, 350, 352, 355, 358, 360]},
]

@app.route("/api/mandi-prices", methods=["GET"])
def get_mandi_prices():
    crop_filter = request.args.get("crop", "").strip().lower()
    state_filter = request.args.get("state", "").strip().lower()
    market_filter = request.args.get("market", "").strip().lower()

    is_live = False
    api_notice = None
    source_rows = SAMPLE_PRICES.copy()

    # Attempt Data.gov.in Agmarknet live API if configured
    if DATA_GOV_API_KEY:
        try:
            url = f"https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070?api-key={DATA_GOV_API_KEY}&format=json&limit=40"
            if state_filter:
                url += f"&filters[state]={urllib.parse.quote(state_filter.title())}"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "FarmEase/1.0"}), timeout=8) as r:
                raw = json.loads(r.read().decode())
            records = raw.get("records") or []
            if records:
                source_rows = []
                for rec in records:
                    modal = int(float(rec.get("modal_price") or 0))
                    mn = int(float(rec.get("min_price") or modal))
                    mx = int(float(rec.get("max_price") or modal))
                    source_rows.append({
                        "crop": rec.get("commodity", "Commodity"),
                        "mandi": rec.get("market", ""),
                        "district": rec.get("district", ""),
                        "state": rec.get("state", ""),
                        "min_price": mn,
                        "max_price": mx,
                        "price": modal,
                        "unit": "Quintal",
                        "history": [modal],
                    })
                is_live = True
        except Exception as e:
            api_notice = f"Live Agmarknet feed unavailable ({e}); showing reference snapshot instead."
    else:
        api_notice = "Reference Mandi snapshot shown. Add DATA_GOV_API_KEY in backend/.env for live Agmarknet API updates."

    filtered = source_rows
    if crop_filter:
        filtered = [
            p for p in filtered
            if crop_filter in p["crop"].lower()
            or crop_filter in p.get("crop_hi", "").lower()
            or crop_filter in p.get("crop_te", "").lower()
            or crop_filter in p.get("crop_ta", "").lower()
        ]
    if state_filter:
        filtered = [p for p in filtered if state_filter in p.get("state", "").lower()]
    if market_filter:
        filtered = [
            p for p in filtered
            if market_filter in p.get("mandi", "").lower() or market_filter in p.get("district", "").lower()
        ]

    result = []
    for item in filtered:
        hist = item.get("history") or [item["price"]]
        diff = hist[-1] - hist[-2] if len(hist) > 1 else 0
        pct = round((diff / hist[-2]) * 100, 1) if len(hist) > 1 and hist[-2] != 0 else 0
        modal_p = item["price"]
        min_p = item.get("min_price", min(hist) if len(hist) > 1 else round(modal_p * 0.92))
        max_p = item.get("max_price", max(hist) if len(hist) > 1 else round(modal_p * 1.06))
        result.append({
            **item,
            "district": item.get("district", item.get("mandi", "")),
            "min_price": min_p,
            "max_price": max_p,
            "modal_price": modal_p,
            "change": f"+{diff}" if diff >= 0 else str(diff),
            "change_pct": f"+{pct}%" if pct >= 0 else f"{pct}%",
            "trend": "up" if diff > 0 else ("down" if diff < 0 else "neutral")
        })

    return jsonify({
        "prices": result,
        "source": "Agmarknet Live API (data.gov.in)" if is_live else "Agmarknet Reference Dataset (Static Fallback)",
        "is_live": is_live,
        "notice": api_notice,
        "updated": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "total": len(result)
    })

# ─── Weather Agro-Advisory API ────────────────────────────────
ADVICE_DICT = {
    "en": {
        "rain_heavy": "Heavy rainfall expected — immediately suspend fertilizer/pesticide spraying and clear drainage channels.",
        "rain_mod": "Light showers forecast — natural soil moisture sufficient, postpone scheduled irrigation.",
        "heat_high": "High temperature alert (>35°C) — irrigate standing crops early morning or after sunset to reduce evaporation stress.",
        "heat_frost": "Cold wave warning — apply light evening irrigation or straw mulch to protect delicate vegetables from frost.",
        "humidity_high": "High relative humidity (>75%) — increased risk of fungal blight and powdery mildew. Inspect undersides of leaves.",
        "wind_high": "Strong wind conditions (>25 km/h) — postpone foliar spray operations to prevent spray drift; prop up tall crops like maize & banana.",
        "optimal": "Ideal weather conditions for field tilling, sowing, inter-cultivation and nutrient spraying."
    },
    "hi": {
        "rain_heavy": "भारी वर्षा की संभावना — कीटनाशक छिड़काव रोकें और खेत में जल निकासी की व्यवस्था करें।",
        "rain_mod": "हल्की बारिश का अनुमान — सिंचाई टालें, प्राकृतिक नमी पर्याप्त है।",
        "heat_high": "उच्च तापमान चेतावनी — फसलों को केवल सुबह या शाम को पानी दें।",
        "heat_frost": "शीत लहर चेतावनी — सब्जियों को पाले से बचाने के लिए हल्की शाम की सिंचाई करें।",
        "humidity_high": "अधिक नमी — फफूंद जनित रोगों का खतरा बढ़ सकता है। पत्तों की जांच करें।",
        "wind_high": "तेज हवाएं — कीटनाशक छिड़काव स्थगित करें और मक्का/केले को सहारा दें।",
        "optimal": "खेत के काम, बुवाई और खाद छिड़काव के लिए बहुत अनुकूल मौसम है।"
    },
    "te": {
        "rain_heavy": "భారీ వర్షం హెచ్చరిక — పురుగుమందుల పిచికారీ ఆపి, పొలంలో నీటి పారుదల కాలువలు శుభ్రం చేయండి.",
        "rain_mod": "తేలికపాటి జల్లులు — నీటిపారుదల వాయిదా వేయండి, తేమ సరిపోతుంది.",
        "heat_high": "అధిక ఉష్ణోగ్రత — ఉదయం లేదా సాయంత్రం వేళల్లో మాత్రమే పంటలకు నీరు పెట్టండి.",
        "heat_frost": "చలిగాలుల హెచ్చరిక — కూరగాయల పంటలను రక్షించడానికి సాయంత్రం తేలికపాటి నీరు ఇవ్వండి.",
        "humidity_high": "అధిక తేమ శాతం — శిలీంధ్ర వ్యాధులు సోకే అవకాశం ఉంది. ఆకులను తనిఖీ చేయండి.",
        "wind_high": "బలమైన గాలులు — పిచికారీని వాయిదా వేయండి, అరటి మరియు మొక్కజొన్నకు ఆసరా ఇవ్వండి.",
        "optimal": "దుక్కి దున్నడం, విత్తనాలు వేయడం మరియు ఎరువుల పిచికారీకి అనుకూల వాతావరణం."
    }
}

@app.route("/api/farming-advice", methods=["GET"])
def get_farming_advice():
    temp = float(request.args.get("temp", 28))
    humidity = float(request.args.get("humidity", 65))
    rain = float(request.args.get("rain", 0))
    wind = float(request.args.get("wind", 12))
    lang = request.args.get("lang", "en")

    t = ADVICE_DICT.get(lang, ADVICE_DICT["en"])
    warnings = []
    recommendations = []

    if rain > 15:
        warnings.append(t["rain_heavy"])
    elif rain > 0 or humidity > 85:
        recommendations.append(t["rain_mod"])

    if temp > 36:
        warnings.append(t["heat_high"])
    elif temp < 12:
        warnings.append(t["heat_frost"])

    if humidity > 78:
        warnings.append(t["humidity_high"])

    if wind > 24:
        warnings.append(t["wind_high"])

    if not warnings and not recommendations:
        recommendations.append(t["optimal"])

    return jsonify({
        "warnings": warnings,
        "recommendations": recommendations,
        "weather_summary": f"{temp}°C | {humidity}% Humidity | {rain}mm Rain | {wind} km/h Wind",
        "generated_at": datetime.now().strftime("%I:%M %p")
    })

# ─── Crop Recommendation Engine API ──────────────────────────
@app.route("/api/crop-recommendation", methods=["POST"])
def crop_recommendation():
    data = request.get_json() or {}
    n = float(data.get("nitrogen", 50))
    p = float(data.get("phosphorus", 50))
    k = float(data.get("potassium", 50))
    ph = float(data.get("ph", 6.5))
    rainfall = float(data.get("rainfall", 800))
    soil_type = (data.get("soil_type") or "Alluvial").strip().lower()
    season = (data.get("season") or "Kharif").strip().lower()
    state = (data.get("state") or "Andhra Pradesh").strip()

    # Rule-based agronomic suitability evaluator
    recommendations = []
    
    # Paddy
    if rainfall >= 600 and ph >= 5.5 and ph <= 7.8 and season in ["kharif", "all"]:
        score = 95 if "clay" in soil_type or "alluvial" in soil_type else 80
        recommendations.append({
            "crop": "Paddy / Rice (Oryza sativa)",
            "match_score": score,
            "season": "Kharif",
            "duration": "120-145 days",
            "expected_yield": "22-28 quintals/acre",
            "water_need": "High (Flooded / SRI)",
            "fertilizer_recommendation": "NPK 120:60:40 kg/ha + Zinc Sulphate 25 kg/ha",
            "key_benefits": "High market liquidity, MSP procurement guarantee, high straw biomass value."
        })

    # Cotton
    if ph >= 6.0 and ph <= 8.5 and season in ["kharif", "all"] and ("black" in soil_type or "loam" in soil_type):
        recommendations.append({
            "crop": "Bt Cotton (Gossypium hirsutum)",
            "match_score": 92,
            "season": "Kharif",
            "duration": "150-180 days",
            "expected_yield": "12-16 quintals/acre",
            "water_need": "Medium (Drip / Furrow)",
            "fertilizer_recommendation": "NPK 150:60:60 kg/ha split in 3 doses",
            "key_benefits": "High cash value; cotton stalks generate additional ₹1,500/ton as bio-fuel."
        })

    # Wheat
    if season in ["rabi", "all"] and ph >= 6.0 and ph <= 7.5:
        score = 94 if "alluvial" in soil_type or "loam" in soil_type else 82
        recommendations.append({
            "crop": "Wheat (Triticum aestivum - HD 3386 / Sharbati)",
            "match_score": score,
            "season": "Rabi",
            "duration": "110-130 days",
            "expected_yield": "18-24 quintals/acre",
            "water_need": "Medium (4-5 critical irrigations)",
            "fertilizer_recommendation": "NPK 120:60:40 kg/ha",
            "key_benefits": "Staple food demand, strong government MSP backing, easily mechanizable."
        })

    # Maize
    if rainfall >= 400 and ph >= 5.8 and ph <= 7.8:
        recommendations.append({
            "crop": "Hybrid Maize (Zea mays)",
            "match_score": 88,
            "season": "Kharif / Rabi",
            "duration": "95-115 days",
            "expected_yield": "25-32 quintals/acre",
            "water_need": "Moderate (Avoid waterlogging)",
            "fertilizer_recommendation": "NPK 120:60:50 kg/ha",
            "key_benefits": "High poultry & industrial starch demand, resilient in diverse soils."
        })

    # Mustard / Pulses
    if ph >= 6.0 and ph <= 8.0:
        recommendations.append({
            "crop": "Mustard / Chickpea (Gram)",
            "match_score": 85,
            "season": "Rabi",
            "duration": "100-120 days",
            "expected_yield": "8-12 quintals/acre",
            "water_need": "Low (Drought-tolerant)",
            "fertilizer_recommendation": "NPK 60:30:30 kg/ha + Sulphur 20 kg/ha",
            "key_benefits": "Low input cost, high market price, enriches soil nitrogen biologically."
        })

    return jsonify({
        "status": "success",
        "inputs": {"n": n, "p": p, "k": k, "ph": ph, "soil_type": soil_type, "season": season, "state": state},
        "recommendations": sorted(recommendations, key=lambda x: x["match_score"], reverse=True)
    })

# ─── Farming Calculators API ─────────────────────────────────
@app.route("/api/calculators/fertilizer", methods=["POST"])
def calculate_fertilizer():
    data = request.get_json() or {}
    crop = (data.get("crop") or "paddy").lower()
    acres = float(data.get("acres", 1))

    # Standard NPK recommendations per acre
    standards = {
        "paddy": {"n": 50, "p": 25, "k": 20, "urea": 85, "dap": 55, "mop": 35},
        "wheat": {"n": 48, "p": 24, "k": 16, "urea": 80, "dap": 52, "mop": 28},
        "cotton": {"n": 60, "p": 25, "k": 25, "urea": 105, "dap": 55, "mop": 42},
        "maize": {"n": 50, "p": 25, "k": 20, "urea": 85, "dap": 55, "mop": 35},
        "sugarcane": {"n": 100, "p": 40, "k": 50, "urea": 175, "dap": 85, "mop": 85},
        "vegetables": {"n": 40, "p": 30, "k": 30, "urea": 65, "dap": 65, "mop": 50}
    }
    std = standards.get(crop, standards["paddy"])

    urea_bags = round((std["urea"] * acres) / 45, 1)  # 45kg bag
    dap_bags = round((std["dap"] * acres) / 50, 1)    # 50kg bag
    mop_bags = round((std["mop"] * acres) / 50, 1)    # 50kg bag

    # Estimated government subsidized cost in ₹
    urea_cost = round(urea_bags * 266)
    dap_cost = round(dap_bags * 1350)
    mop_cost = round(mop_bags * 1700)
    total_cost = urea_cost + dap_cost + mop_cost

    return jsonify({
        "crop": crop.capitalize(),
        "acres": acres,
        "urea_kg": round(std["urea"] * acres),
        "dap_kg": round(std["dap"] * acres),
        "mop_kg": round(std["mop"] * acres),
        "urea_bags": urea_bags,
        "dap_bags": dap_bags,
        "mop_bags": mop_bags,
        "estimated_cost_inr": total_cost,
        "schedule": [
            {"stage": "Basal (At Sowing)", "detail": "100% DAP + 100% MOP + 33% Urea"},
            {"stage": "First Top Dressing (25-30 days)", "detail": "33% Urea + Micronutrient spray"},
            {"stage": "Second Top Dressing (50-60 days)", "detail": "Remaining 34% Urea before panicle/flowering"}
        ]
    })

@app.route("/api/calculators/irrigation", methods=["POST"])
def calculate_irrigation():
    data = request.get_json() or {}
    crop = (data.get("crop") or "paddy").lower()
    acres = float(data.get("acres", 1))
    method = (data.get("method") or "flood").lower()

    # Litres per acre water requirement
    crop_water_req = {
        "paddy": 4500000,
        "sugarcane": 6000000,
        "cotton": 2500000,
        "wheat": 1800000,
        "maize": 2000000,
        "vegetables": 1500000
    }
    base = crop_water_req.get(crop, 2500000) * acres

    if method == "drip":
        consumed = base * 0.40  # 60% savings
        savings_litres = base * 0.60
        electricity_saved_kwh = round((savings_litres / 10000) * 1.5)
    elif method == "sprinkler":
        consumed = base * 0.65  # 35% savings
        savings_litres = base * 0.35
        electricity_saved_kwh = round((savings_litres / 10000) * 1.5)
    else:
        consumed = base
        savings_litres = 0
        electricity_saved_kwh = 0

    return jsonify({
        "crop": crop.capitalize(),
        "acres": acres,
        "method": method.capitalize(),
        "total_water_litres": round(consumed),
        "water_saved_litres": round(savings_litres),
        "efficiency_gain_pct": "60%" if method == "drip" else ("35%" if method == "sprinkler" else "0%"),
        "electricity_saved_kwh": electricity_saved_kwh,
        "pmksy_subsidy_available": "Up to 55% for small/marginal farmers under PMKSY"
    })

@app.route("/api/calculators/yield-profit", methods=["POST"])
def calculate_yield_profit():
    data = request.get_json() or {}
    crop = (data.get("crop") or "wheat").capitalize()
    acres = float(data.get("acres", 2))
    expected_qtl_per_acre = float(data.get("yield_per_acre", 20))
    selling_price_per_qtl = float(data.get("price_per_qtl", 2275))
    cost_per_acre = float(data.get("cost_per_acre", 14000))
    residue_tons_per_acre = float(data.get("residue_tons_per_acre", 1.5))
    residue_price_per_ton = float(data.get("residue_price_per_ton", 1800))

    total_production_qtl = expected_qtl_per_acre * acres
    crop_revenue = total_production_qtl * selling_price_per_qtl
    total_cost = cost_per_acre * acres

    # Residue / Rural Wealth additional revenue
    residue_total_tons = residue_tons_per_acre * acres
    residue_revenue = residue_total_tons * residue_price_per_ton

    total_revenue = crop_revenue + residue_revenue
    net_profit = total_revenue - total_cost
    roi_pct = round((net_profit / total_cost) * 100, 1) if total_cost > 0 else 0

    return jsonify({
        "crop": crop,
        "acres": acres,
        "total_production_qtl": total_production_qtl,
        "crop_revenue_inr": round(crop_revenue),
        "residue_tons": residue_total_tons,
        "residue_revenue_inr": round(residue_revenue),
        "total_revenue_inr": round(total_revenue),
        "total_input_cost_inr": round(total_cost),
        "net_profit_inr": round(net_profit),
        "roi_percentage": roi_pct,
        "profit_per_acre_inr": round(net_profit / acres)
    })

# ─── Notifications API ───────────────────────────────────────
@app.route("/api/notifications", methods=["GET"])
def get_notifications():
    month = datetime.now().month
    if month in [6, 7, 8, 9, 10]:
        season_title = "Kharif Season Active"
        season_msg = "Optimal sowing window for Paddy, Cotton, Maize and Soybean. Monitor seed germination and initial weed control."
    elif month in [11, 12, 1, 2, 3]:
        season_title = "Rabi Season Active"
        season_msg = "Favorable weather for Wheat, Mustard, and Pulses. Ensure scheduled CRI irrigation."
    else:
        season_title = "Zaid Season Active"
        season_msg = "High potential for Watermelon, Cucumber, and short-duration Moong Dal crops."

    return jsonify({
        "notifications": [
            {
                "id": 1,
                "type": "weather",
                "icon": "🌤️",
                "title": "Weather & Agro Advisory",
                "message": "Check the 7-day weather forecast and localized farming advice before scheduling spraying operations.",
                "time": "Updated Today"
            },
            {
                "id": 2,
                "type": "market",
                "icon": "📈",
                "title": "Mandi Rates Updated",
                "message": "Agmarknet mandi prices updated across all major agricultural commodities. View 7-day price trends.",
                "time": "1 hour ago"
            },
            {
                "id": 3,
                "type": "scheme",
                "icon": "🏛️",
                "title": "PM-KISAN e-KYC Reminder",
                "message": "Complete your biometric or OTP-based e-KYC on pmkisan.gov.in to receive the upcoming ₹2,000 installment without delay.",
                "time": "Important"
            },
            {
                "id": 4,
                "type": "season",
                "icon": "🌾",
                "title": season_title,
                "message": season_msg,
                "time": "Seasonal"
            }
        ]
    })

# ─── Direct Verified Farmer-to-Buyer Crop Marketplace API ────────

@app.route("/api/marketplace/crops", methods=["GET"])
def get_marketplace_crops():
    search = request.args.get("q", "").strip().lower()
    crop_filter = request.args.get("crop", "").strip().lower()
    state_filter = request.args.get("state", "").strip()
    district_filter = request.args.get("district", "").strip()
    quality_filter = request.args.get("quality", "").strip()
    verified_farmer_only = request.args.get("verified_farmer", "").lower() in ("true", "1")
    verified_stock_only = request.args.get("verified_stock", "").lower() in ("true", "1")
    min_price = request.args.get("min_price", type=float)
    max_price = request.args.get("max_price", type=float)
    sort_by = request.args.get("sort", "newest").strip().lower()
    status_filter = request.args.get("status", "ACTIVE").strip()

    query = """
        SELECT 
            cs.id, cs.user_id, cs.crop_name, cs.variety, cs.total_quantity, cs.available_quantity, 
            cs.sold_quantity, cs.unit, cs.price_per_unit, cs.harvest_date, cs.quality_grade, 
            cs.crop_photos, cs.location, cs.district, cs.state, cs.verification_status, 
            cs.verified_at, cs.verification_notes, cs.status, cs.created_at, cs.updated_at,
            u.name as farmer_name, u.village as farmer_village, u.district as farmer_district, 
            u.state as farmer_state, u.verification_status as farmer_verification_status,
            u.rating as farmer_rating, u.review_count as farmer_review_count, 
            u.completed_sales_count as farmer_completed_sales, u.farm_size as farmer_farm_size
        FROM crop_stocks cs
        JOIN users u ON cs.user_id = u.id
        WHERE 1=1
    """
    params = []

    if status_filter != "all":
        query += " AND cs.status = ?"
        params.append(status_filter)

    if search:
        query += " AND (LOWER(cs.crop_name) LIKE ? OR LOWER(cs.variety) LIKE ? OR LOWER(cs.location) LIKE ? OR LOWER(u.name) LIKE ?)"
        s_term = f"%{search}%"
        params.extend([s_term, s_term, s_term, s_term])

    if crop_filter:
        query += " AND LOWER(cs.crop_name) LIKE ?"
        params.append(f"%{crop_filter}%")

    if state_filter and state_filter != "All States":
        query += " AND (cs.state = ? OR u.state = ?)"
        params.extend([state_filter, state_filter])

    if district_filter:
        query += " AND (cs.district = ? OR u.district = ?)"
        params.extend([district_filter, district_filter])

    if quality_filter and quality_filter != "All Grades":
        query += " AND cs.quality_grade = ?"
        params.append(quality_filter)

    if verified_farmer_only:
        query += " AND u.verification_status = 'VERIFIED'"

    if verified_stock_only:
        query += " AND cs.verification_status = 'VERIFIED_STOCK'"

    if min_price is not None:
        query += " AND cs.price_per_unit >= ?"
        params.append(min_price)

    if max_price is not None:
        query += " AND cs.price_per_unit <= ?"
        params.append(max_price)

    # Sort order
    if sort_by == "price_asc":
        query += " ORDER BY cs.price_per_unit ASC"
    elif sort_by == "price_desc":
        query += " ORDER BY cs.price_per_unit DESC"
    elif sort_by == "rating":
        query += " ORDER BY u.rating DESC, u.review_count DESC"
    elif sort_by == "quantity":
        query += " ORDER BY cs.available_quantity DESC"
    else:
        query += " ORDER BY cs.id DESC"

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()

    crops = []
    for r in rows:
        item = dict(r)
        # Parse crop photos safely
        try:
            item["crop_photos"] = json.loads(item["crop_photos"]) if item.get("crop_photos") else []
        except Exception:
            item["crop_photos"] = []
        item["is_farmer_verified"] = (item.get("farmer_verification_status") == "VERIFIED")
        item["is_stock_verified"] = (item.get("verification_status") == "VERIFIED_STOCK")
        crops.append(item)

    return jsonify({"crops": crops, "total": len(crops)})


@app.route("/api/marketplace/crops/<int:crop_id>", methods=["GET"])
def get_crop_detail(crop_id):
    query = """
        SELECT 
            cs.id, cs.user_id, cs.crop_name, cs.variety, cs.total_quantity, cs.available_quantity, 
            cs.sold_quantity, cs.unit, cs.price_per_unit, cs.harvest_date, cs.quality_grade, 
            cs.crop_photos, cs.location, cs.district, cs.state, cs.verification_status, 
            cs.verified_at, cs.verification_notes, cs.status, cs.created_at, cs.updated_at,
            u.name as farmer_name, u.village as farmer_village, u.district as farmer_district, 
            u.state as farmer_state, u.verification_status as farmer_verification_status,
            u.verification_date as farmer_verification_date, u.rating as farmer_rating, 
            u.review_count as farmer_review_count, u.completed_sales_count as farmer_completed_sales, 
            u.farm_size as farmer_farm_size, u.crops_grown as farmer_crops_grown
        FROM crop_stocks cs
        JOIN users u ON cs.user_id = u.id
        WHERE cs.id = ?
    """
    with get_db() as conn:
        row = conn.execute(query, (crop_id,)).fetchone()
        if not row:
            return jsonify({"error": "Crop listing not found"}), 404

        crop = dict(row)
        try:
            crop["crop_photos"] = json.loads(crop["crop_photos"]) if crop.get("crop_photos") else []
        except Exception:
            crop["crop_photos"] = []
        crop["is_farmer_verified"] = (crop.get("farmer_verification_status") == "VERIFIED")
        crop["is_stock_verified"] = (crop.get("verification_status") == "VERIFIED_STOCK")

        # Fetch reviews for this farmer
        rev_rows = conn.execute("""
            SELECT r.id, r.rating, r.review_text, r.created_at, u.name as reviewer_name
            FROM farmer_reviews r
            JOIN users u ON r.buyer_id = u.id
            WHERE r.farmer_id = ?
            ORDER BY r.id DESC LIMIT 10
        """, (crop["user_id"],)).fetchall()
        crop["reviews"] = [dict(r) for r in rev_rows]

    return jsonify({"crop": crop})


# ─── Farmer Verification APIs ────────────────────────────────

@app.route("/api/farmer/verification", methods=["POST"])
def submit_farmer_verification():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    id_type = (data.get("id_type") or "Aadhaar Card Reference").strip()
    id_number = (data.get("id_number") or "").strip()
    land_doc_ref = (data.get("land_doc_ref") or "").strip()
    crops_grown = (data.get("crops_grown") or "").strip()
    farm_size = (data.get("farm_size") or user.get("farm_size", "")).strip()
    village = (data.get("village") or user.get("village", "")).strip()
    district = (data.get("district") or user.get("district", "")).strip()
    state = (data.get("state") or user.get("state", "")).strip()
    notes = (data.get("notes") or "").strip()

    if not id_number:
        return jsonify({"error": "Farmer identity reference number is required"}), 400

    with get_db() as conn:
        conn.execute("""
            INSERT INTO farmer_verifications (user_id, id_type, id_number, land_doc_ref, crops_grown, farm_size, village, district, state, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
        """, (user["id"], id_type, id_number, land_doc_ref, crops_grown, farm_size, village, district, state, notes))

        conn.execute("""
            UPDATE users SET 
                verification_status = 'PENDING', 
                id_proof_type = ?, 
                id_proof_number = ?, 
                crops_grown = ?, 
                farm_size = ?,
                village = COALESCE(NULLIF(?, ''), village),
                district = COALESCE(NULLIF(?, ''), district),
                state = COALESCE(NULLIF(?, ''), state)
            WHERE id = ?
        """, (id_type, id_number, crops_grown, farm_size, village, district, state, user["id"]))

    return jsonify({
        "message": "Farmer verification submitted successfully. Status is now PENDING review.",
        "status": "PENDING"
    })


@app.route("/api/farmer/verification-status", methods=["GET"])
def get_farmer_verification_status():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    with get_db() as conn:
        u_row = conn.execute("""
            SELECT verification_status, verification_date, verified_by, id_proof_type, land_size_acres, crops_grown, rating, review_count, completed_sales_count 
            FROM users WHERE id = ?
        """, (user["id"],)).fetchone()
        
        v_row = conn.execute("""
            SELECT id, id_type, id_number, land_doc_ref, crops_grown, status, notes, submitted_at, reviewed_at
            FROM farmer_verifications WHERE user_id = ?
            ORDER BY id DESC LIMIT 1
        """, (user["id"],)).fetchone()

    status_data = dict(u_row) if u_row else {"verification_status": "UNVERIFIED"}
    status_data["latest_verification"] = dict(v_row) if v_row else None
    return jsonify(status_data)


# ─── Farmer Stock Listings APIs ──────────────────────────────

@app.route("/api/farmer/listings", methods=["GET", "POST"])
def farmer_listings():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    if request.method == "POST":
        data = request.get_json() or {}
        crop_name = (data.get("crop_name") or data.get("crop") or "").strip()
        variety = (data.get("variety") or "").strip()
        quantity = float(data.get("quantity") or data.get("total_quantity") or 0)
        unit = (data.get("unit") or "Quintals").strip()
        price_per_unit = float(data.get("price_per_unit") or data.get("price") or 0)
        harvest_date = (data.get("harvest_date") or "").strip()
        quality_grade = (data.get("quality_grade") or "Grade A").strip()
        location = (data.get("location") or user.get("village", "")).strip()
        district = (data.get("district") or user.get("district", "")).strip()
        state = (data.get("state") or user.get("state", "")).strip()
        crop_photos = data.get("crop_photos") or []
        photos_json = json.dumps(crop_photos) if isinstance(crop_photos, list) else "[]"

        if not crop_name or quantity <= 0 or price_per_unit <= 0:
            return jsonify({"error": "Crop name, positive quantity, and positive price are required"}), 400

        with get_db() as conn:
            cur = conn.execute("""
                INSERT INTO crop_stocks (
                    user_id, crop_name, variety, total_quantity, available_quantity, sold_quantity, 
                    unit, price_per_unit, harvest_date, quality_grade, crop_photos, location, 
                    district, state, verification_status, status
                ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING_VERIFICATION', 'ACTIVE')
            """, (
                user["id"], crop_name, variety, quantity, quantity, unit, price_per_unit, 
                harvest_date, quality_grade, photos_json, location, district, state
            ))
            stock_id = cur.lastrowid

            # Keep legacy listings in sync
            conn.execute("""
                INSERT INTO listings (user_id, crop, quantity, price, category, location, notes, status)
                VALUES (?, ?, ?, ?, 'Crop', ?, ?, 'active')
            """, (user["id"], f"{crop_name} ({variety})" if variety else crop_name, f"{quantity} {unit}", str(price_per_unit), location, f"Grade: {quality_grade}"))

        return jsonify({
            "message": "Crop stock listed successfully with PENDING_VERIFICATION status",
            "stock_id": stock_id,
            "verification_status": "PENDING_VERIFICATION"
        }), 201

    # GET: Farmer's own listings with stock stats & pending request counts
    with get_db() as conn:
        rows = conn.execute("""
            SELECT 
                cs.*, 
                (SELECT COUNT(*) FROM buy_requests br WHERE br.stock_id = cs.id AND br.status = 'PENDING') as pending_requests_count
            FROM crop_stocks cs
            WHERE cs.user_id = ?
            ORDER BY cs.id DESC
        """, (user["id"],)).fetchall()

    stocks = []
    for r in rows:
        item = dict(r)
        try:
            item["crop_photos"] = json.loads(item["crop_photos"]) if item.get("crop_photos") else []
        except Exception:
            item["crop_photos"] = []
        stocks.append(item)

    return jsonify({"listings": stocks, "total": len(stocks)})


@app.route("/api/stock/<int:stock_id>/verification", methods=["POST"])
def request_stock_verification(stock_id):
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    with get_db() as conn:
        row = conn.execute("SELECT id, user_id, verification_status FROM crop_stocks WHERE id = ?", (stock_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            return jsonify({"error": "Crop stock not found or unauthorized"}), 404

        conn.execute("""
            UPDATE crop_stocks SET verification_status = 'PENDING_VERIFICATION', updated_at = datetime('now')
            WHERE id = ?
        """, (stock_id,))

    return jsonify({"message": "Stock verification request submitted", "status": "PENDING_VERIFICATION"})


# ─── Buy Requests & Order Lifecycle ──────────────────────────

@app.route("/api/buy-requests", methods=["POST"])
def create_buy_request():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    buyer = get_user_from_token(token)
    if not buyer:
        return jsonify({"error": "Please sign in to submit a buy request"}), 401

    data = request.get_json() or {}
    stock_id = data.get("stock_id")
    requested_quantity = float(data.get("requested_quantity") or 0)
    proposed_price = data.get("proposed_price")
    message = (data.get("message") or "").strip()
    pickup_option = (data.get("pickup_option") or "Self Pickup").strip()

    if not stock_id or requested_quantity <= 0:
        return jsonify({"error": "Valid crop stock ID and positive quantity are required"}), 400

    with get_db() as conn:
        stock = conn.execute("SELECT * FROM crop_stocks WHERE id = ?", (stock_id,)).fetchone()
        if not stock:
            return jsonify({"error": "Crop stock listing not found"}), 404

        if stock["status"] != "ACTIVE":
            return jsonify({"error": f"Crop stock is currently {stock['status']} and cannot accept purchase requests"}), 400

        if stock["user_id"] == buyer["id"]:
            return jsonify({"error": "You cannot submit a purchase request for your own listing"}), 400

        # Backend validation: Requested quantity cannot exceed available quantity
        if requested_quantity > stock["available_quantity"]:
            return jsonify({
                "error": f"Requested quantity ({requested_quantity} {stock['unit']}) exceeds available stock ({stock['available_quantity']} {stock['unit']})"
            }), 400

        unit_price = float(proposed_price) if proposed_price and float(proposed_price) > 0 else stock["price_per_unit"]
        total_amount = round(requested_quantity * unit_price, 2)

        cur = conn.execute("""
            INSERT INTO buy_requests (stock_id, buyer_id, farmer_id, requested_quantity, proposed_price, total_amount, message, pickup_option, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING')
        """, (stock_id, buyer["id"], stock["user_id"], requested_quantity, unit_price, total_amount, message, pickup_option))
        req_id = cur.lastrowid

    return jsonify({
        "message": "Buy request submitted successfully to the farmer",
        "request_id": req_id,
        "status": "PENDING"
    }), 201


@app.route("/api/buyer/requests", methods=["GET"])
def get_buyer_requests():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    buyer = get_user_from_token(token)
    if not buyer:
        return jsonify({"error": "Unauthorized"}), 401

    with get_db() as conn:
        rows = conn.execute("""
            SELECT 
                br.*, 
                cs.crop_name, cs.variety, cs.unit, cs.quality_grade, cs.location as crop_location, 
                cs.verification_status as stock_verification_status,
                u.name as farmer_name, u.phone as farmer_phone, u.village as farmer_village, 
                u.district as farmer_district, u.state as farmer_state, u.verification_status as farmer_verification_status
            FROM buy_requests br
            JOIN crop_stocks cs ON br.stock_id = cs.id
            JOIN users u ON br.farmer_id = u.id
            WHERE br.buyer_id = ?
            ORDER BY br.id DESC
        """, (buyer["id"],)).fetchall()

    return jsonify({"requests": [dict(r) for r in rows]})


@app.route("/api/farmer/buy-requests", methods=["GET"])
def get_farmer_buy_requests():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    farmer = get_user_from_token(token)
    if not farmer:
        return jsonify({"error": "Unauthorized"}), 401

    with get_db() as conn:
        rows = conn.execute("""
            SELECT 
                br.*, 
                cs.crop_name, cs.variety, cs.unit, cs.available_quantity,
                u.name as buyer_name, u.phone as buyer_phone, u.village as buyer_village, 
                u.district as buyer_district, u.state as buyer_state
            FROM buy_requests br
            JOIN crop_stocks cs ON br.stock_id = cs.id
            JOIN users u ON br.buyer_id = u.id
            WHERE br.farmer_id = ?
            ORDER BY br.id DESC
        """, (farmer["id"],)).fetchall()

    return jsonify({"requests": [dict(r) for r in rows]})


@app.route("/api/farmer/buy-requests/<int:request_id>/action", methods=["POST"])
def handle_buy_request_action(request_id):
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    farmer = get_user_from_token(token)
    if not farmer:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    action = (data.get("action") or "").strip().lower()

    if action not in ("accept", "reject"):
        return jsonify({"error": "Action must be 'accept' or 'reject'"}), 400

    with get_db() as conn:
        # Fetch buy request with stock details
        br = conn.execute("""
            SELECT br.*, cs.unit, cs.available_quantity, cs.status as stock_status, cs.crop_name
            FROM buy_requests br
            JOIN crop_stocks cs ON br.stock_id = cs.id
            WHERE br.id = ? AND br.farmer_id = ?
        """, (request_id, farmer["id"])).fetchone()

        if not br:
            return jsonify({"error": "Buy request not found or unauthorized"}), 404

        if br["status"] != "PENDING":
            return jsonify({"error": f"This request has already been {br['status'].lower()}"}), 400

        if action == "reject":
            conn.execute("UPDATE buy_requests SET status = 'REJECTED', updated_at = datetime('now') WHERE id = ?", (request_id,))
            return jsonify({"message": "Buy request rejected successfully", "status": "REJECTED"})

        # Action == 'accept': TRANSACTION-SAFE STOCK DEDUCTION
        req_qty = float(br["requested_quantity"])
        stock_id = br["stock_id"]

        # Atomic inventory deduction preventing overselling
        cur = conn.execute("""
            UPDATE crop_stocks 
            SET 
                available_quantity = available_quantity - ?,
                sold_quantity = sold_quantity + ?,
                status = CASE WHEN (available_quantity - ?) <= 0.001 THEN 'SOLD_OUT' ELSE 'ACTIVE' END,
                updated_at = datetime('now')
            WHERE id = ? AND available_quantity >= ?
        """, (req_qty, req_qty, req_qty, stock_id, req_qty))

        if cur.rowcount == 0:
            return jsonify({"error": "Cannot accept request: Insufficient available stock or item already sold out"}), 400

        # Mark request accepted
        conn.execute("UPDATE buy_requests SET status = 'ACCEPTED', updated_at = datetime('now') WHERE id = ?", (request_id,))

        # Create official Order record
        order_number = f"ORD-2026-{secrets.token_hex(3).upper()}"
        conn.execute("""
            INSERT INTO orders (
                order_number, buy_request_id, stock_id, buyer_id, farmer_id, 
                quantity, unit, unit_price, total_price, status, pickup_date, delivery_address
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'CONFIRMED', datetime('now', '+2 days'), ?)
        """, (
            order_number, request_id, stock_id, br["buyer_id"], farmer["id"],
            req_qty, br["unit"], br["proposed_price"], br["total_amount"],
            br["pickup_option"]
        ))

    return jsonify({
        "message": f"Buy request accepted! Order {order_number} confirmed. Stock decreased by {req_qty} {br['unit']}.",
        "status": "ACCEPTED",
        "order_number": order_number
    })


@app.route("/api/orders", methods=["GET"])
@app.route("/api/buyer/orders", methods=["GET"])
@app.route("/api/farmer/orders", methods=["GET"])
def get_orders():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    with get_db() as conn:
        rows = conn.execute("""
            SELECT 
                o.*, 
                cs.crop_name, cs.variety, cs.quality_grade, cs.location as crop_location,
                f.name as farmer_name, f.phone as farmer_phone, f.village as farmer_village, f.district as farmer_district,
                b.name as buyer_name, b.phone as buyer_phone, b.village as buyer_village, b.district as buyer_district,
                (SELECT COUNT(*) FROM farmer_reviews fr WHERE fr.order_id = o.id) as is_reviewed
            FROM orders o
            JOIN crop_stocks cs ON o.stock_id = cs.id
            JOIN users f ON o.farmer_id = f.id
            JOIN users b ON o.buyer_id = b.id
            WHERE o.buyer_id = ? OR o.farmer_id = ?
            ORDER BY o.id DESC
        """, (user["id"], user["id"])).fetchall()

    return jsonify({"orders": [dict(r) for r in rows]})


@app.route("/api/orders/<int:order_id>/status", methods=["PATCH"])
def update_order_status(order_id):
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    new_status = (data.get("status") or "").strip().upper()
    valid_statuses = ("CONFIRMED", "PICKUP_SCHEDULED", "IN_TRANSIT", "COMPLETED", "CANCELLED")

    if new_status not in valid_statuses:
        return jsonify({"error": f"Invalid status. Must be one of {valid_statuses}"}), 400

    with get_db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ? AND (farmer_id = ? OR buyer_id = ?)", (order_id, user["id"], user["id"])).fetchone()
        if not order:
            return jsonify({"error": "Order not found or unauthorized"}), 404

        prev_status = order["status"]
        if prev_status == "COMPLETED" and new_status != "COMPLETED":
            return jsonify({"error": "Completed orders cannot be changed"}), 400

        # If cancelling order, restore inventory
        if new_status == "CANCELLED" and prev_status != "CANCELLED":
            conn.execute("""
                UPDATE crop_stocks 
                SET available_quantity = available_quantity + ?, sold_quantity = MAX(0, sold_quantity - ?), status = 'ACTIVE', updated_at = datetime('now')
                WHERE id = ?
            """, (order["quantity"], order["quantity"], order["stock_id"]))

        # If completing order, increment farmer sales count
        if new_status == "COMPLETED" and prev_status != "COMPLETED":
            conn.execute("""
                UPDATE users SET completed_sales_count = completed_sales_count + 1 WHERE id = ?
            """, (order["farmer_id"],))

        conn.execute("""
            UPDATE orders SET status = ?, updated_at = datetime('now') WHERE id = ?
        """, (new_status, order_id))

    return jsonify({"message": f"Order status updated to {new_status}", "status": new_status})


@app.route("/api/orders/<int:order_id>/review", methods=["POST"])
def review_farmer_order(order_id):
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    buyer = get_user_from_token(token)
    if not buyer:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    rating = int(data.get("rating") or 5)
    review_text = (data.get("review_text") or "").strip()

    if rating < 1 or rating > 5:
        return jsonify({"error": "Rating must be between 1 and 5 stars"}), 400

    with get_db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ? AND buyer_id = ?", (order_id, buyer["id"])).fetchone()
        if not order:
            return jsonify({"error": "Order not found or you are not the buyer"}), 404

        if order["status"] != "COMPLETED":
            return jsonify({"error": "You can only review a farmer after the order is COMPLETED"}), 400

        try:
            conn.execute("""
                INSERT INTO farmer_reviews (order_id, farmer_id, buyer_id, rating, review_text)
                VALUES (?, ?, ?, ?, ?)
            """, (order_id, order["farmer_id"], buyer["id"], rating, review_text))
        except sqlite3.IntegrityError:
            return jsonify({"error": "You have already reviewed this order"}), 409

        # Recalculate farmer overall rating & review count
        stats = conn.execute("""
            SELECT AVG(rating) as avg_rating, COUNT(*) as total_reviews 
            FROM farmer_reviews WHERE farmer_id = ?
        """, (order["farmer_id"],)).fetchone()

        avg_rating = round(stats["avg_rating"] or 5.0, 1)
        review_count = stats["total_reviews"] or 0

        conn.execute("""
            UPDATE users SET rating = ?, review_count = ? WHERE id = ?
        """, (avg_rating, review_count, order["farmer_id"]))

    return jsonify({
        "message": "Review submitted successfully! Thank you for rating the farmer.",
        "rating": rating,
        "farmer_new_rating": avg_rating
    }), 201


# ─── Admin Verification Center APIs ──────────────────────────

@app.route("/api/admin/verifications", methods=["GET"])
def get_admin_verifications():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    admin = get_user_from_token(token)
    if not admin or admin.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403

    with get_db() as conn:
        farmers = conn.execute("""
            SELECT id, name, email, phone, village, district, state, farm_size, verification_status, 
                   verification_date, id_proof_type, id_proof_number, crops_grown, rating, review_count, completed_sales_count, created_at
            FROM users 
            WHERE role = 'farmer'
            ORDER BY CASE WHEN verification_status = 'PENDING' THEN 0 ELSE 1 END, id DESC
        """).fetchall()

        stocks = conn.execute("""
            SELECT cs.*, u.name as farmer_name, u.verification_status as farmer_verification_status
            FROM crop_stocks cs
            JOIN users u ON cs.user_id = u.id
            ORDER BY CASE WHEN cs.verification_status = 'PENDING_VERIFICATION' THEN 0 ELSE 1 END, cs.id DESC
        """).fetchall()

        audits = conn.execute("""
            SELECT va.*, u.name as admin_name
            FROM verification_audits va
            LEFT JOIN users u ON va.admin_id = u.id
            ORDER BY va.id DESC LIMIT 30
        """).fetchall()

        stats = {
            "total_farmers": len(farmers),
            "verified_farmers": sum(1 for f in farmers if f["verification_status"] == "VERIFIED"),
            "pending_farmers": sum(1 for f in farmers if f["verification_status"] == "PENDING"),
            "total_stocks": len(stocks),
            "verified_stocks": sum(1 for s in stocks if s["verification_status"] == "VERIFIED_STOCK"),
            "pending_stocks": sum(1 for s in stocks if s["verification_status"] == "PENDING_VERIFICATION")
        }

    return jsonify({
        "farmers": [dict(f) for f in farmers],
        "stocks": [dict(s) for s in stocks],
        "audits": [dict(a) for a in audits],
        "stats": stats
    })


@app.route("/api/admin/farmer-verification/<int:user_id>", methods=["POST"])
def admin_verify_farmer(user_id):
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    admin = get_user_from_token(token)
    if not admin or admin.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403

    if admin["id"] == user_id:
        return jsonify({"error": "A user cannot self-verify their own farmer account"}), 403

    data = request.get_json() or {}
    action = (data.get("action") or "").strip().upper()
    notes = (data.get("notes") or "").strip()

    valid_actions = ("VERIFIED", "REJECTED", "NEEDS_CORRECTION", "PENDING")
    if action not in valid_actions:
        return jsonify({"error": f"Invalid action. Must be one of {valid_actions}"}), 400

    with get_db() as conn:
        u = conn.execute("SELECT id, name, verification_status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u:
            return jsonify({"error": "Farmer not found"}), 404

        prev_status = u["verification_status"]

        conn.execute("""
            UPDATE users SET 
                verification_status = ?, 
                verification_date = datetime('now'),
                verified_by = ?
            WHERE id = ?
        """, (action, admin["id"], user_id))

        conn.execute("""
            UPDATE farmer_verifications SET 
                status = ?, 
                reviewed_at = datetime('now'),
                reviewed_by = ?,
                notes = ?
            WHERE user_id = ?
        """, (action, admin["id"], notes, user_id))

        conn.execute("""
            INSERT INTO verification_audits (target_type, target_id, admin_id, previous_status, new_status, notes)
            VALUES ('FARMER', ?, ?, ?, ?, ?)
        """, (user_id, admin["id"], prev_status, action, notes))

    return jsonify({
        "message": f"Farmer {u['name']} marked as {action}",
        "user_id": user_id,
        "verification_status": action
    })


@app.route("/api/admin/stock-verification/<int:stock_id>", methods=["POST"])
def admin_verify_stock(stock_id):
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    admin = get_user_from_token(token)
    if not admin or admin.get("role") != "admin":
        return jsonify({"error": "Admin authorization required"}), 403

    data = request.get_json() or {}
    action = (data.get("action") or "").strip().upper()
    notes = (data.get("notes") or "").strip()

    valid_actions = ("VERIFIED_STOCK", "REJECTED", "NEEDS_CORRECTION", "PENDING_VERIFICATION")
    if action not in valid_actions:
        return jsonify({"error": f"Invalid action. Must be one of {valid_actions}"}), 400

    with get_db() as conn:
        stock = conn.execute("SELECT id, user_id, crop_name, verification_status FROM crop_stocks WHERE id = ?", (stock_id,)).fetchone()
        if not stock:
            return jsonify({"error": "Crop stock not found"}), 404

        if admin["id"] == stock["user_id"]:
            return jsonify({"error": "A farmer cannot approve their own crop stock"}), 403

        prev_status = stock["verification_status"]

        conn.execute("""
            UPDATE crop_stocks SET 
                verification_status = ?, 
                verified_at = datetime('now'),
                verified_by = ?,
                verification_notes = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """, (action, admin["id"], notes, stock_id))

        conn.execute("""
            INSERT INTO verification_audits (target_type, target_id, admin_id, previous_status, new_status, notes)
            VALUES ('STOCK', ?, ?, ?, ?, ?)
        """, (stock_id, admin["id"], prev_status, action, notes))

    return jsonify({
        "message": f"Crop stock {stock['crop_name']} marked as {action}",
        "stock_id": stock_id,
        "verification_status": action
    })


# ─── Legacy Listings API (Backward Compatibility) ────────────

@app.route("/api/listings", methods=["GET", "POST"])
def legacy_listings():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)

    if request.method == "POST":
        if not user:
            return jsonify({"error": "Unauthorized"}), 401
        data = request.get_json() or {}
        crop = (data.get("crop") or "").strip()
        quantity = (data.get("quantity") or "").strip()
        price = (data.get("price") or "").strip()
        category = (data.get("category") or "Crop").strip()
        location = (data.get("location") or user.get("village", "")).strip()
        notes = (data.get("notes") or "").strip()

        if not crop or not quantity or not price:
            return jsonify({"error": "Crop, quantity, and price are required"}), 400

        with get_db() as conn:
            cur = conn.execute("""
                INSERT INTO listings (user_id, crop, quantity, price, category, location, notes, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active')
            """, (user["id"], crop, quantity, price, category, location, notes))
            listing_id = cur.lastrowid
        return jsonify({"message": "Listing created successfully", "id": listing_id}), 201

    # GET
    category_filter = request.args.get("category", "").strip().lower()
    search = request.args.get("q", "").strip().lower()

    query = """
        SELECT l.*, u.name as seller_name, u.phone as seller_phone, u.state as seller_state, u.village
        FROM listings l
        JOIN users u ON l.user_id = u.id
        WHERE l.status = 'active'
    """
    params = []
    if category_filter and category_filter != "all":
        query += " AND LOWER(l.category) = ?"
        params.append(category_filter)
    if search:
        query += " AND (LOWER(l.crop) LIKE ? OR LOWER(l.location) LIKE ? OR LOWER(u.name) LIKE ?)"
        s_term = f"%{search}%"
        params.extend([s_term, s_term, s_term])
    query += " ORDER BY l.id DESC"

    with get_db() as conn:
        rows = conn.execute(query, params).fetchall()

    return jsonify({"listings": [dict(r) for r in rows]})


@app.route("/api/listings/<int:listing_id>", methods=["DELETE"])
def delete_listing(listing_id):
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    user = get_user_from_token(token)
    if not user:
        return jsonify({"error": "Unauthorized"}), 401

    with get_db() as conn:
        conn.execute("DELETE FROM listings WHERE id = ? AND user_id = ?", (listing_id, user["id"]))
    return jsonify({"message": "Listing deleted successfully"})


# ─── Static SPA Serving (Production / Public UI) ─────────────
@app.route("/user-login")
def serve_user_login():
    if app.static_folder and os.path.exists(app.static_folder):
        return send_from_directory(app.static_folder, "user-login.html")
    return jsonify({"error": "UI not found"}), 404


@app.route("/admin-login")
def serve_admin_login():
    if app.static_folder and os.path.exists(app.static_folder):
        return send_from_directory(app.static_folder, "admin-login.html")
    return jsonify({"error": "UI not found"}), 404


@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_spa(path):
    if path and path.startswith("api/"):
        return jsonify({"error": "Endpoint not found"}), 404

    if path == "user-login":
        path = "user-login.html"
    elif path == "admin-login":
        path = "admin-login.html"

    if app.static_folder and os.path.exists(app.static_folder):
        file_path = os.path.join(app.static_folder, path)
        if path and os.path.exists(file_path) and os.path.isfile(file_path):
            return send_from_directory(app.static_folder, path)
        return send_from_directory(app.static_folder, "index.html")

    return jsonify({
        "message": "FarmEase API Server is running.",
        "brand": "FarmEase – Empowering Farmers. Simplifying Agriculture.",
        "api_docs": "/api/health"
    })

# ─── Initialization ──────────────────────────────────────────
bind_upgrade_helpers(get_db, get_user_from_token, create_token, hash_password)
app.register_blueprint(upgrade_bp)

try:
    init_db()
except Exception as e:
    print(f"Database initialization error: {e}")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"[FarmEase] Backend running on http://0.0.0.0:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
