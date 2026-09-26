import os
import sqlite3
import mimetypes
import uuid
import math
import hashlib
import re
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from io import BytesIO

from PIL import Image
from google import genai
from google.genai import types


# ============================================================
# CIVICAGENT CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "civicagent.db"
EVIDENCE_DIR = BASE_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

APP_TZ = ZoneInfo(os.getenv("CIVIC_TZ", "Asia/Kolkata"))

SUPPORTED_LANGUAGES = [
    "English",
    "Assamese (অসমীয়া)",
    "Bengali (বাংলা)",
    "Bodo (बड़ो)",
    "Dogri (डोगरी)",
    "Gujarati (ગુજરાતી)",
    "Hindi (हिन्दी)",
    "Kannada (ಕನ್ನಡ)",
    "Kashmiri (کٲشُر)",
    "Konkani (कोंकणी)",
    "Maithili (मैथिली)",
    "Malayalam (മലയാളം)",
    "Manipuri (মেইতেই)",
    "Marathi (मराठी)",
    "Nepali (नेपाली)",
    "Odia (ଓଡ଼ିଆ)",
    "Punjabi (ਪੰਜਾਬੀ)",
    "Sanskrit (संस्कृतम्)",
    "Santali (ᱥᱟᱱᱛᱟᱲᱤ)",
    "Sindhi (सिन्धी)",
    "Tamil (தமிழ்)",
    "Telugu (తెలుగు)",
    "Urdu (اردو)",
]

AUTHORIZED_DEPARTMENTS = [
    "Nagar Nigam / Municipal Corporation",
    "Public Works & Maintenance",
    "Water Supply Department",
    "Roads Department",
    "Electrical Department",
    "Municipal Sanitation",
    "Disaster Management",
    "Other Authorized Department",
]

MAINTENANCE_DEPARTMENTS = {
    "Public Works & Maintenance",
    "Water Supply Department",
    "Roads Department",
    "Electrical Department",
    "Municipal Sanitation",
    "Other Authorized Department",
}

VERIFICATION_RADIUS_METERS = 500.0
FOLLOW_UP_DAYS = 10


# ============================================================
# DATABASE
# ============================================================

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _table_columns(conn, table_name):
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row[1] for row in rows}


def _add_column_if_missing(conn, table_name, column_name, column_sql):
    if column_name not in _table_columns(conn, table_name):
        conn.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_sql}"
        )


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                language TEXT NOT NULL,
                report_text TEXT,
                category TEXT,
                tool_called TEXT,
                location TEXT,
                latitude REAL,
                longitude REAL,
                gps_accuracy_m REAL,
                issue TEXT,
                hazard TEXT,
                urgency TEXT,
                severity TEXT,
                department TEXT,
                status TEXT NOT NULL,
                accountability_status TEXT NOT NULL,
                verification_team TEXT,
                verification_requested_at TEXT,
                follow_up_due TEXT,
                next_follow_up_due TEXT,
                final_response TEXT,
                report_photo_path TEXT,
                model_used TEXT,
                citizen_id TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS verifications (
                verification_id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id TEXT NOT NULL,
                verified_at TEXT NOT NULL,
                verifier_name TEXT NOT NULL,
                verifier_department TEXT NOT NULL,
                verifier_latitude REAL,
                verifier_longitude REAL,
                gps_distance_m REAL,
                gps_check TEXT NOT NULL,
                photo_path TEXT,
                outcome TEXT NOT NULL,
                notes TEXT,
                FOREIGN KEY (incident_id) REFERENCES incidents (incident_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS follow_up_calls (
                call_id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id TEXT NOT NULL,
                scheduled_for TEXT NOT NULL,
                called_at TEXT,
                outcome TEXT,
                notes TEXT,
                FOREIGN KEY (incident_id) REFERENCES incidents (incident_id)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS citizen_accounts (
                citizen_id TEXT PRIMARY KEY,
                contact_hash TEXT UNIQUE NOT NULL,
                contact_hint TEXT NOT NULL,
                pin_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_report_at TEXT,
                report_count INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1
            )
            """
        )

        # Migration for databases created by the earlier CivicAgent version.
        _add_column_if_missing(conn, "incidents", "report_photo_path", "TEXT")
        _add_column_if_missing(conn, "incidents", "model_used", "TEXT")
        _add_column_if_missing(conn, "incidents", "citizen_id", "TEXT")

        conn.commit()


init_db()


# ============================================================
# HELPERS
# ============================================================

def _sha256(value):
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


def _normalize_contact(contact):
    return re.sub(r"\D", "", str(contact or ""))


def create_or_login_citizen(contact, pin):
    """Create/login a fast CivicPass account. This verifies an app account, not government identity."""
    contact_digits = _normalize_contact(contact)
    pin = str(pin or "").strip()

    if len(contact_digits) != 10:
        return {"success": False, "error": "Enter a valid 10-digit mobile number."}
    if not re.fullmatch(r"\d{4,6}", pin):
        return {"success": False, "error": "PIN must contain 4 to 6 digits."}

    contact_hash = _sha256(contact_digits)
    pin_hash = _sha256(pin)
    contact_hint = "••••••" + contact_digits[-4:]

    with get_db() as conn:
        row = conn.execute(
            "SELECT citizen_id, pin_hash, active FROM citizen_accounts WHERE contact_hash = ?",
            (contact_hash,),
        ).fetchone()

        if row:
            if not row["active"]:
                return {"success": False, "error": "This CivicPass account is inactive."}
            if row["pin_hash"] != pin_hash:
                return {"success": False, "error": "Incorrect CivicPass PIN."}
            return {
                "success": True,
                "citizen_id": row["citizen_id"],
                "contact_hint": contact_hint,
                "new_account": False,
            }

        citizen_id = f"CP-{uuid.uuid4().hex[:8].upper()}"
        conn.execute(
            """
            INSERT INTO citizen_accounts (
                citizen_id, contact_hash, contact_hint, pin_hash, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (citizen_id, contact_hash, contact_hint, pin_hash, iso_now()),
        )
        conn.commit()

    return {
        "success": True,
        "citizen_id": citizen_id,
        "contact_hint": contact_hint,
        "new_account": True,
    }


def citizen_report_allowed(citizen_id, cooldown_seconds=30, max_reports=5, window_minutes=10):
    """Small anti-spam guardrail for the prototype."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT last_report_at, report_count FROM citizen_accounts WHERE citizen_id = ? AND active = 1",
            (citizen_id,),
        ).fetchone()

    if not row:
        return False, "Please sign in with CivicPass before submitting a report."

    now = now_local()
    last = None
    if row["last_report_at"]:
        try:
            last = datetime.fromisoformat(row["last_report_at"])
        except Exception:
            last = None

    if last is not None:
        elapsed = (now - last).total_seconds()
        if elapsed < cooldown_seconds:
            wait = max(1, int(cooldown_seconds - elapsed))
            return False, f"Please wait {wait} seconds before submitting another report."

    # Count reports in the recent window rather than relying only on a counter.
    with get_db() as conn:
        recent = conn.execute(
            """
            SELECT COUNT(*) AS n FROM incidents
            WHERE citizen_id = ? AND created_at >= ?
            """,
            (citizen_id, (now - timedelta(minutes=window_minutes)).isoformat(timespec="seconds")),
        ).fetchone()["n"]

    if recent >= max_reports:
        return False, f"Anti-spam limit reached: maximum {max_reports} reports in {window_minutes} minutes."

    return True, "OK"


def mark_citizen_report(citizen_id):
    with get_db() as conn:
        conn.execute(
            """
            UPDATE citizen_accounts
            SET last_report_at = ?, report_count = report_count + 1
            WHERE citizen_id = ?
            """,
            (iso_now(), citizen_id),
        )
        conn.commit()


def now_local():
    return datetime.now(APP_TZ)


def iso_now():
    return now_local().isoformat(timespec="seconds")


def make_incident_id():
    return f"CIV-{now_local():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


def normalize_language(language):
    language = language or "English"
    return language if language in SUPPORTED_LANGUAGES else "English"


def language_base_name(language):
    return language.split(" (")[0]


def haversine_meters(lat1, lon1, lat2, lon2):
    if None in (lat1, lon1, lat2, lon2):
        return None

    radius = 6371000.0
    p1 = math.radians(float(lat1))
    p2 = math.radians(float(lat2))
    dp = math.radians(float(lat2) - float(lat1))
    dl = math.radians(float(lon2) - float(lon1))

    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    a = min(1.0, max(0.0, a))
    return 2 * radius * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def safe_filename(name):
    cleaned = "".join(
        c for c in (name or "evidence.jpg")
        if c.isalnum() or c in "._-"
    )
    return cleaned or "evidence.jpg"


def _normalize_text(value):
    return " ".join(str(value or "").lower().strip().split())


def _maintenance_department_for_issue(issue):
    """Deterministic civic routing guardrail for common municipal situations."""
    text = _normalize_text(issue)

    # Waterlogging/flooded public roads are primarily a municipal/public-space
    # response even when a pipe may be the cause. This matches the citizen-facing
    # responsibility better for complaints such as "road flooded near mall".
    municipal_terms = (
        "waterlogged", "water logging", "waterlogged road", "flooded road",
        "road flooded", "street flooded", "flooding on road", "standing water",
        "stagnant water", "water around", "water all over", "road filled with water",
        "street filled with water", "public road flooding", "drain overflow",
        "drain overflowing", "blocked drain", "open drain", "sewer overflow",
        "public nuisance", "encroachment", "broken public infrastructure"
    )
    water_supply_terms = (
        "water supply", "no water", "no water supply", "water connection",
        "water line", "pipeline", "water pipe", "pipe burst", "burst pipe",
        "water leakage", "water leak", "leaking pipe", "tap", "valve"
    )
    road_terms = (
        "pothole", "road damage", "road surface", "damaged road", "footpath",
        "sidewalk", "pavement", "divider", "traffic island", "broken road"
    )
    electrical_terms = (
        "streetlight", "street light", "electric", "electrical", "lamp",
        "light pole", "power pole", "wire", "wiring"
    )
    sanitation_terms = (
        "garbage", "trash", "waste", "litter", "dump", "sanitation",
        "dirty", "overflowing bin", "dustbin", "garbage collection"
    )

    if any(term in text for term in municipal_terms):
        return "Nagar Nigam / Municipal Corporation"
    if any(term in text for term in water_supply_terms):
        return "Water Supply Department"
    if any(term in text for term in road_terms):
        return "Roads Department"
    if any(term in text for term in electrical_terms):
        return "Electrical Department"
    if any(term in text for term in sanitation_terms):
        return "Municipal Sanitation"

    return "Public Works & Maintenance"


def _save_bytes_to_evidence(data, filename, prefix):
    if not data:
        return None

    suffix = Path(safe_filename(filename)).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"

    path = EVIDENCE_DIR / f"{prefix}_{uuid.uuid4().hex[:8]}{suffix}"
    path.write_bytes(data)
    return str(path)


def _image_to_bytes(image):
    if image is None:
        return None
    if isinstance(image, Image.Image):
        buffer = BytesIO()
        image.convert("RGB").save(buffer, format="JPEG", quality=90)
        return buffer.getvalue()
    return None


# ============================================================
# LOCALIZED CITIZEN RESPONSES
# ============================================================

# The routing model understands all listed languages. These templates make the
# citizen-facing confirmation readable in the selected language without making
# the UI itself multilingual.

LOCALIZED_TEMPLATES = {
    "English": {
        "maintenance": "Your report has been received. {department} has been assigned to {location} to address {issue}.",
        "emergency": "Your emergency report has been received. An emergency response alert has been generated for {location} regarding {hazard}.",
        "review": "Your report has been queued for human review by the City Administrative Review team.",
    },
    "Assamese": {
        "maintenance": "আপোনাৰ প্ৰতিবেদন গ্ৰহণ কৰা হৈছে। {department}-ক {location}-ত {issue} সমাধানৰ বাবে দায়িত্ব দিয়া হৈছে।",
        "emergency": "আপোনাৰ জৰুৰী প্ৰতিবেদন গ্ৰহণ কৰা হৈছে। {location}-ত {hazard} সন্দৰ্ভত জৰুৰী সঁহাৰি সতর্কতা সৃষ্টি কৰা হৈছে।",
        "review": "আপোনাৰ প্ৰতিবেদনটো চিটি প্ৰশাসনিক পৰ্যালোচনা দলৰ মানৱ পৰ্যালোচনাৰ বাবে পঠোৱা হৈছে।",
    },
    "Bengali": {
        "maintenance": "আপনার রিপোর্ট গ্রহণ করা হয়েছে। {department}-কে {location}-এ {issue} সমাধানের জন্য দায়িত্ব দেওয়া হয়েছে।",
        "emergency": "আপনার জরুরি রিপোর্ট গ্রহণ করা হয়েছে। {location}-এ {hazard} নিয়ে জরুরি প্রতিক্রিয়া সতর্কতা তৈরি হয়েছে।",
        "review": "আপনার রিপোর্টটি সিটি অ্যাডমিনিস্ট্রেটিভ রিভিউ দলের মানব পর্যালোচনার জন্য পাঠানো হয়েছে।",
    },
    "Bodo": {
        "maintenance": "नों रिपोर्ट मोनसे होयो। {location}-आव {issue} सोलायनो थाखाय {department}-खौ दायित्व होनाय जाबाय।",
        "emergency": "नों हेंग्रा रिपोर्ट मोनसे होयो। {location}-आव {hazard} सोमोन्दो हेंग्रा सोंलुंगारि अलार्म फजायनाय जाबाय।",
        "review": "नों रिपोर्टखौ सहर प्रशासनिक नाजोरनि मानोब नाजोरनो थाखाय दंहोयो।",
    },
    "Dogri": {
        "maintenance": "तुआड़ी रिपोर्ट मिल गई ऐ। {location} च {issue} ठीक करने आस्तै {department} गी जिम्मेदारी दित्ती गेई ऐ।",
        "emergency": "तुआड़ी आपातकालीन रिपोर्ट मिल गई ऐ। {location} च {hazard} बारे आपातकालीन प्रतिक्रिया अलर्ट बनाया गेआ ऐ।",
        "review": "तुआड़ी रिपोर्ट शहर प्रशासनिक समीक्षा टीम दे मानवीय जायज़े आस्तै भेजी गेई ऐ।",
    },
    "Gujarati": {
        "maintenance": "તમારો અહેવાલ પ્રાપ્ત થયો છે. {department}ને {location} ખાતે {issue} ઉકેલવા માટે સોંપવામાં આવ્યું છે.",
        "emergency": "તમારો તાત્કાલિક અહેવાલ પ્રાપ્ત થયો છે. {location} ખાતે {hazard} અંગે ઇમરજન્સી પ્રતિસાદ ચેતવણી બનાવવામાં આવી છે.",
        "review": "તમારો અહેવાલ સિટી એડમિનિસ્ટ્રેટિવ રિવ્યૂ ટીમની માનવ સમીક્ષા માટે મોકલવામાં આવ્યો છે.",
    },
    "Hindi": {
        "maintenance": "आपकी रिपोर्ट प्राप्त हो गई है। {department} को {location} में {issue} की समस्या के लिए नियुक्त किया गया है।",
        "emergency": "आपकी आपातकालीन रिपोर्ट प्राप्त हो गई है। {location} में {hazard} के संबंध में आपातकालीन प्रतिक्रिया अलर्ट बनाया गया है।",
        "review": "आपकी रिपोर्ट को सिटी एडमिनिस्ट्रेटिव रिव्यू टीम के मानव निरीक्षण के लिए भेज दिया गया है।",
    },
    "Kannada": {
        "maintenance": "ನಿಮ್ಮ ವರದಿಯನ್ನು ಸ್ವೀಕರಿಸಲಾಗಿದೆ. {location}ನಲ್ಲಿ {issue} ಸಮಸ್ಯೆಯನ್ನು ಪರಿಹರಿಸಲು {department} ಅನ್ನು ನಿಯೋಜಿಸಲಾಗಿದೆ.",
        "emergency": "ನಿಮ್ಮ ತುರ್ತು ವರದಿಯನ್ನು ಸ್ವೀಕರಿಸಲಾಗಿದೆ. {location}ನಲ್ಲಿ {hazard} ಕುರಿತು ತುರ್ತು ಪ್ರತಿಕ್ರಿಯೆ ಎಚ್ಚರಿಕೆಯನ್ನು ರಚಿಸಲಾಗಿದೆ.",
        "review": "ನಿಮ್ಮ ವರದಿಯನ್ನು ನಗರ ಆಡಳಿತ ಪರಿಶೀಲನಾ ತಂಡದ ಮಾನವ ಪರಿಶೀಲನೆಗೆ ಕಳುಹಿಸಲಾಗಿದೆ.",
    },
    "Kashmiri": {
        "maintenance": "تُہۍ رِپورٹ موصول گژھ۔ {department} کو {location} منٛز {issue} حل کرنس منز ذِمہ داری دِنہٕ آیہِ۔",
        "emergency": "تُہۍ ہنگامی رِپورٹ موصول گژھ۔ {location} منٛز {hazard} متعلق ہنگامی ردِعمل الرٹ بناونہٕ آیہِ۔",
        "review": "تُہۍ رِپورٹ شہر انتظامی جائزہ ٹیم کس انسانی جائزہ خاطر بھیژنہٕ آیہِ۔",
    },
    "Konkani": {
        "maintenance": "तुमची रिपोर्ट मेळ्ळी. {location} हांगा {issue} सोडोवपा खातीर {department} क जबाबदारी दिल्या.",
        "emergency": "तुमची आपत्कालीन रिपोर्ट मेळ्ळी. {location} हांगा {hazard} विशीं आपत्कालीन प्रतिसाद इशारो तयार केला.",
        "review": "तुमची रिपोर्ट शार प्रशासनिक तपासणी खातीर मानवी पुनरावलोकनाक धाडल्या.",
    },
    "Maithili": {
        "maintenance": "अहाँक रिपोर्ट प्राप्त भेल। {location} मे {issue} के समाधान लेल {department} केँ जिम्मेदारी देल गेल अछि।",
        "emergency": "अहाँक आपातकालीन रिपोर्ट प्राप्त भेल। {location} मे {hazard} संबंधी आपातकालीन प्रतिक्रिया चेतावनी बनाओल गेल अछि।",
        "review": "अहाँक रिपोर्ट शहर प्रशासनिक समीक्षा दलक मानवीय समीक्षा लेल पठाओल गेल अछि।",
    },
    "Malayalam": {
        "maintenance": "നിങ്ങളുടെ റിപ്പോർട്ട് ലഭിച്ചു. {location}-ൽ {issue} പരിഹരിക്കാൻ {department}-നെ നിയോഗിച്ചു.",
        "emergency": "നിങ്ങളുടെ അടിയന്തര റിപ്പോർട്ട് ലഭിച്ചു. {location}-ൽ {hazard} സംബന്ധിച്ച് അടിയന്തര പ്രതികരണ അലർട്ട് സൃഷ്ടിച്ചു.",
        "review": "നിങ്ങളുടെ റിപ്പോർട്ട് നഗര ഭരണപരമായ മനുഷ്യ പരിശോധനയ്ക്കായി അയച്ചു.",
    },
    "Manipuri": {
        "maintenance": "ꯅꯍꯥꯛꯀꯤ ꯔꯤꯄꯣꯔꯠ ꯂꯧꯈꯔꯦ। {location}-ꯗ {issue} ꯇꯧꯕꯗꯤ {department} ꯇꯨꯉꯤ ꯑꯄꯦꯜ ꯇꯧꯔꯦ।",
        "emergency": "ꯅꯍꯥꯛꯀꯤ ꯑꯦꯃꯔꯖꯦꯟꯁꯤ ꯔꯤꯄꯣꯔꯠ ꯂꯧꯈꯔꯦ। {location}-ꯗ {hazard} ꯒꯤ ꯌꯥꯎꯅ ꯑꯦꯃꯔꯖꯦꯟꯁꯤ ꯔꯦꯁꯄꯣꯟꯁ ꯑꯂꯥꯔꯠ ꯁꯤꯁꯤ ꯁꯤꯔꯦ।",
        "review": "ꯅꯍꯥꯛꯀꯤ ꯔꯤꯄꯣꯔꯠ ꯁꯤꯇꯤ ꯑꯦꯗꯃꯤꯅꯤꯁꯇ꯭ꯔꯦꯇꯤꯚ ꯔꯤꯚꯤꯌꯨ ꯇꯤꯃꯀꯤ ꯃꯅꯨꯡ ꯑꯄꯦꯜ ꯇꯧꯅꯕꯒꯤꯗꯃꯛ ꯐꯥꯔꯕ ꯁꯤꯔꯦ।",
    },
    "Marathi": {
        "maintenance": "तुमचा अहवाल प्राप्त झाला आहे. {department} ला {location} येथे {issue} सोडवण्यासाठी नियुक्त केले आहे.",
        "emergency": "तुमचा आपत्कालीन अहवाल प्राप्त झाला आहे. {location} येथील {hazard} बाबत आपत्कालीन प्रतिसाद सूचना तयार करण्यात आली आहे.",
        "review": "तुमचा अहवाल शहर प्रशासनाच्या मानव पुनरावलोकनासाठी पाठवण्यात आला आहे.",
    },
    "Nepali": {
        "maintenance": "तपाईंको रिपोर्ट प्राप्त भएको छ। {location} मा {issue} समाधान गर्न {department} लाई जिम्मेवारी दिइएको छ।",
        "emergency": "तपाईंको आपतकालीन रिपोर्ट प्राप्त भएको छ। {location} मा {hazard} सम्बन्धमा आपतकालीन प्रतिक्रिया चेतावनी तयार गरिएको छ।",
        "review": "तपाईंको रिपोर्टलाई सहर प्रशासनिक समीक्षा टोलीको मानव परीक्षणका लागि पठाइएको छ।",
    },
    "Odia": {
        "maintenance": "ଆପଣଙ୍କ ରିପୋର୍ଟ ଗ୍ରହଣ କରାଯାଇଛି। {location} ଠାରେ {issue} ସମାଧାନ ପାଇଁ {department}ଙ୍କୁ ଦାୟିତ୍ୱ ଦିଆଯାଇଛି।",
        "emergency": "ଆପଣଙ୍କ ଜରୁରୀ ରିପୋର୍ଟ ଗ୍ରହଣ କରାଯାଇଛି। {location} ଠାରେ {hazard} ବିଷୟରେ ଜରୁରୀ ପ୍ରତିକ୍ରିୟା ସତର୍କତା ସୃଷ୍ଟି ହୋଇଛି।",
        "review": "ଆପଣଙ୍କ ରିପୋର୍ଟକୁ ସହର ପ୍ରଶାସନିକ ସମୀକ୍ଷା ଦଳର ମାନବ ପରୀକ୍ଷଣ ପାଇଁ ପଠାଯାଇଛି।",
    },
    "Punjabi": {
        "maintenance": "ਤੁਹਾਡੀ ਰਿਪੋਰਟ ਮਿਲ ਗਈ ਹੈ। {department} ਨੂੰ {location} ਵਿੱਚ {issue} ਨੂੰ ਠੀਕ ਕਰਨ ਲਈ ਸੌਂਪਿਆ ਗਿਆ ਹੈ।",
        "emergency": "ਤੁਹਾਡੀ ਐਮਰਜੈਂਸੀ ਰਿਪੋਰਟ ਮਿਲ ਗਈ ਹੈ। {location} ਵਿੱਚ {hazard} ਬਾਰੇ ਐਮਰਜੈਂਸੀ ਜਵਾਬੀ ਚੇਤਾਵਨੀ ਬਣਾਈ ਗਈ ਹੈ।",
        "review": "ਤੁਹਾਡੀ ਰਿਪੋਰਟ ਨੂੰ ਸਿਟੀ ਪ੍ਰਸ਼ਾਸਨਿਕ ਸਮੀਖਿਆ ਟੀਮ ਦੀ ਮਨੁੱਖੀ ਜਾਂਚ ਲਈ ਭੇਜਿਆ ਗਿਆ ਹੈ।",
    },
    "Sanskrit": {
        "maintenance": "भवतः प्रतिवेदनं प्राप्तम्। {location} स्थले {issue} समाधानाय {department} नियुक्तः।",
        "emergency": "भवतः आपत्कालीनं प्रतिवेदनं प्राप्तम्। {location} स्थले {hazard} विषये आपत्कालीन-प्रतिक्रियासूचना निर्मिता।",
        "review": "भवतः प्रतिवेदनं नगर-प्रशासनस्य मानव-समीक्षार्थं प्रेषितम्।",
    },
    "Santali": {
        "maintenance": "आमाक रिपोर्ट दो मेनाक् ताहेना। {location} रे {issue} दुरुस्त एतेद् लागित् {department} दायित्व मेनाक्।",
        "emergency": "आमाक आपात रिपोर्ट दो मेनाक् ताहेना। {location} रे {hazard} बाबोत् आपात प्रतिक्रिया सूचना मेनाक्।",
        "review": "आमाक रिपोर्ट दो सहर प्रशासनिक मानव जाँच लागित् कुल मेनाक्।",
    },
    "Sindhi": {
        "maintenance": "توهان جي رپورٽ وصول ٿي وئي آهي. {location} ۾ {issue} حل ڪرڻ لاءِ {department} کي ذميواري ڏني وئي آهي.",
        "emergency": "توهان جي هنگامي رپورٽ وصول ٿي وئي آهي. {location} ۾ {hazard} بابت هنگامي ردعمل جو الرٽ ٺاهيو ويو آهي.",
        "review": "توهان جي رپورٽ شهر انتظامي جائزي واري ٽيم جي انساني جائزي لاءِ موڪلي وئي آهي.",
    },
    "Tamil": {
        "maintenance": "உங்கள் புகார் பெறப்பட்டுள்ளது. {location} பகுதியில் {issue} பிரச்சினையைத் தீர்க்க {department} நியமிக்கப்பட்டுள்ளது.",
        "emergency": "உங்கள் அவசர புகார் பெறப்பட்டுள்ளது. {location} பகுதியில் {hazard} குறித்து அவசர நடவடிக்கை எச்சரிக்கை உருவாக்கப்பட்டுள்ளது.",
        "review": "உங்கள் புகார் நகர நிர்வாக மனித ஆய்வுக்காக அனுப்பப்பட்டுள்ளது.",
    },
    "Telugu": {
        "maintenance": "మీ నివేదిక స్వీకరించబడింది. {location}లో {issue}ను పరిష్కరించడానికి {department}ను కేటాయించారు.",
        "emergency": "మీ అత్యవసర నివేదిక స్వీకరించబడింది. {location}లో {hazard}పై అత్యవసర స్పందన హెచ్చరిక రూపొందించబడింది.",
        "review": "మీ నివేదికను నగర పరిపాలనా సమీక్ష బృందం మానవ పరిశీలనకు పంపింది.",
    },
    "Urdu": {
        "maintenance": "آپ کی رپورٹ موصول ہو گئی ہے۔ {department} کو {location} میں {issue} حل کرنے کے لیے ذمہ داری سونپی گئی ہے۔",
        "emergency": "آپ کی ہنگامی رپورٹ موصول ہو گئی ہے۔ {location} میں {hazard} کے بارے میں ہنگامی ردعمل کا الرٹ بنایا گیا ہے۔",
        "review": "آپ کی رپورٹ کو سٹی انتظامی جائزہ ٹیم کی انسانی جانچ کے لیے بھیج دیا گیا ہے۔",
    },
}


def localized_response(language, tool_name, execution_result):
    language = normalize_language(language)
    base = language_base_name(language)
    templates = LOCALIZED_TEMPLATES.get(base, LOCALIZED_TEMPLATES["English"])

    if tool_name == "dispatch_field_crew":
        return templates["maintenance"].format(
            department=execution_result.get("department", "Public Works & Maintenance"),
            location=execution_result.get("location", "the reported location"),
            issue=execution_result.get("issue", "the civic issue"),
        )

    if tool_name == "trigger_emergency_protocol":
        return templates["emergency"].format(
            location=execution_result.get("location", "the reported location"),
            hazard=execution_result.get("hazard", "the reported hazard"),
        )

    return templates["review"]


# ============================================================
# CIVIC ROUTING TOOLS
# ============================================================

def dispatch_field_crew(
    location: str,
    issue: str,
    urgency: str = "Medium",
    department: str = "Public Works & Maintenance",
) -> dict:
    department = department or "Public Works & Maintenance"
    if department not in MAINTENANCE_DEPARTMENTS:
        department = _maintenance_department_for_issue(issue)

    return {
        "status": "DISPATCHED",
        "category": "Maintenance",
        "department": department,
        "location": location,
        "issue": issue,
        "urgency": urgency if urgency in {"Low", "Medium", "High"} else "Medium",
        "message": f"Maintenance assignment created for: {issue}",
    }


def trigger_emergency_protocol(
    location: str,
    hazard: str,
    severity: str = "High",
) -> dict:
    return {
        "status": "EMERGENCY_ALERT",
        "category": "Emergency",
        "department": "Disaster Management",
        "location": location,
        "hazard": hazard,
        "severity": severity if severity in {"High", "Critical"} else "High",
        "message": f"Emergency response alert created for: {hazard}",
    }


def flag_for_human_review(complaint_text: str, reason: str) -> dict:
    return {
        "status": "FLAGGED",
        "category": "Human Review",
        "department": "Nagar Nigam / Municipal Corporation",
        "reason": reason,
        "raw_report": complaint_text,
        "message": "Report queued for human review.",
    }


TOOLS_MAP = {
    "dispatch_field_crew": dispatch_field_crew,
    "trigger_emergency_protocol": trigger_emergency_protocol,
    "flag_for_human_review": flag_for_human_review,
}


# ============================================================
# GEMINI FUNCTION DECLARATIONS
# ============================================================

dispatch_field_crew_declaration = {
    "name": "dispatch_field_crew",
    "description": (
        "Route a normal, non-emergency public infrastructure issue to the "
        "appropriate municipal maintenance department. Use for potholes, broken "
        "streetlights, garbage overflow, water supply issues, fallen branches, "
        "damaged park infrastructure, and similar non-emergency civic issues."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": "Location explicitly stated by the citizen. Never invent it.",
            },
            "issue": {
                "type": "string",
                "description": "Short normalized description of the issue.",
            },
            "urgency": {
                "type": "string",
                "enum": ["Low", "Medium", "High"],
                "description": "Urgency level.",
            },
            "department": {
                "type": "string",
                "enum": [
                    "Public Works & Maintenance",
                    "Water Supply Department",
                    "Roads Department",
                    "Electrical Department",
                    "Municipal Sanitation",
                    "Other Authorized Department",
                ],
                "description": (
                    "Best-fit authorized maintenance department. Potholes/road surface "
                    "go to Roads Department; streetlights/electrical issues go to Electrical "
                    "Department; water/pipeline issues go to Water Supply Department; "
                    "garbage/waste goes to Municipal Sanitation; general civic infrastructure "
                    "goes to Public Works & Maintenance."
                ),
            },
        },
        "required": ["location", "issue", "urgency", "department"],
    },
}

trigger_emergency_protocol_declaration = {
    "name": "trigger_emergency_protocol",
    "description": (
        "Route active dangerous hazards to the emergency response workflow. Use for "
        "active flooding, burst water pipes causing flooding, fires, gas leaks, live "
        "electrical wires, structure collapse, and major dangerous road blockages."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": "Location explicitly stated by the citizen. Never invent it.",
            },
            "hazard": {
                "type": "string",
                "description": "Short normalized description of the emergency hazard.",
            },
            "severity": {
                "type": "string",
                "enum": ["High", "Critical"],
                "description": "Severity level.",
            },
        },
        "required": ["location", "hazard", "severity"],
    },
}

flag_for_human_review_declaration = {
    "name": "flag_for_human_review",
    "description": (
        "Route unclear, incomplete, personal lost-and-found, spam, or unrelated "
        "reports to city administrative human review."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "complaint_text": {
                "type": "string",
                "description": "The original citizen report.",
            },
            "reason": {
                "type": "string",
                "description": "Why human review is needed.",
            },
        },
        "required": ["complaint_text", "reason"],
    },
}

CIVIC_TOOL = types.Tool(
    function_declarations=[
        dispatch_field_crew_declaration,
        trigger_emergency_protocol_declaration,
        flag_for_human_review_declaration,
    ]
)


# ============================================================
# CIVIC AGENT
# ============================================================

class CivicAgent:
    def __init__(self, api_key=None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError(
                "GEMINI_API_KEY is missing. Set it in your environment."
            )

        self.client = genai.Client(api_key=self.api_key)

        # Override with GEMINI_MODEL if you want a different supported model.
        # Gemini 3.8 Flash is the default for this version of CivicAgent.
        configured_model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
        fallback_models = [
            configured_model,
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash",
        ]
        self.models = list(dict.fromkeys(fallback_models))

        self.system_instruction = """
You are CivicAgent, a civic incident routing system.

Analyze citizen reports written in any supported Indian language or English.
Reports may contain typos, slang, abbreviations, emojis, emotional language,
and attached images.

IMPORTANT ROUTING RULES:
1. ALWAYS choose exactly ONE tool.
2. Never invent a location. A location may come from the citizen text or an
   explicitly supplied GPS location. If neither gives enough location context,
   use human review.
3. If an image is attached, inspect it for visible civic hazards and use it as
   supporting evidence. Do not invent details that are not visible.
4. Use dispatch_field_crew for ordinary, non-emergency civic maintenance.
5. Use trigger_emergency_protocol for active dangerous hazards such as active
   flooding, burst pipes causing flooding, fire, gas leaks, live electrical
   wires, structure collapse, or major dangerous road blockages.
6. Use flag_for_human_review for unclear/incomplete reports, personal lost-and-
   found reports, spam, unrelated requests, or cases where the evidence is
   insufficient to safely route the complaint.

MAINTENANCE DEPARTMENT GUIDANCE:
- Pothole, road damage, road surface, footpath, sidewalk -> Roads Department.
- Broken streetlight, lamp, electrical infrastructure -> Electrical Department.
- Water supply connection, pipeline, pipe leak/burst without broader public flooding -> Water Supply Department.
- Road flooding, waterlogging, standing water, blocked/open drains, sewer overflow or public-space flooding -> Nagar Nigam / Municipal Corporation.
- Pothole, road damage, road surface, footpath, sidewalk -> Roads Department.
- Broken streetlight, lamp, electrical infrastructure -> Electrical Department.
- Garbage, waste, overflowing bins, sanitation -> Municipal Sanitation.
- General public infrastructure -> Public Works & Maintenance.

EMERGENCY GUIDANCE:
- Active dangerous hazards -> Disaster Management.
- Do not downgrade an active dangerous flooding or live electrical hazard to
  ordinary maintenance.

Normalize messy language and emojis while preserving the citizen's meaning.
Do not expose internal reasoning to the citizen.
"""

    # --------------------------------------------------------
    # GEMINI CALL
    # --------------------------------------------------------

    def _generate_with_fallback(self, contents):
        errors = []

        # Gemini 3.8 Flash migration guidance does not use temperature/top_p/top_k.
        config = types.GenerateContentConfig(
            system_instruction=self.system_instruction,
            tools=[CIVIC_TOOL],
        )

        for model_name in self.models:
            try:
                response = self.client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                return response, model_name, errors
            except Exception as exc:
                error_text = str(exc)
                errors.append({"model": model_name, "error": error_text})

                upper = error_text.upper()
                temporary = any(
                    token in upper
                    for token in (
                        "429",
                        "500",
                        "502",
                        "503",
                        "504",
                        "UNAVAILABLE",
                        "RESOURCE_EXHAUSTED",
                        "HIGH DEMAND",
                        "INTERNAL",
                    )
                )

                # Model-not-found/deprecation should try the next current model.
                model_problem = any(
                    token in upper
                    for token in (
                        "404",
                        "NOT_FOUND",
                        "MODEL_NOT_FOUND",
                        "NO LONGER AVAILABLE",
                        "DEPRECATED",
                    )
                )

                if not temporary and not model_problem:
                    raise

        return None, None, errors

    # --------------------------------------------------------
    # IMAGE LOADING
    # --------------------------------------------------------

    def _load_image(self, image_path_or_pil):
        if image_path_or_pil is None:
            return None

        if isinstance(image_path_or_pil, (str, Path)):
            path = Path(image_path_or_pil)
            if not path.exists():
                raise FileNotFoundError(f"Image not found: {path}")

            mime_type, _ = mimetypes.guess_type(str(path))
            mime_type = mime_type or "image/jpeg"

            return types.Part.from_bytes(
                data=path.read_bytes(),
                mime_type=mime_type,
            )

        if isinstance(image_path_or_pil, Image.Image):
            buffer = BytesIO()
            image_path_or_pil.convert("RGB").save(buffer, format="JPEG", quality=90)
            return types.Part.from_bytes(
                data=buffer.getvalue(),
                mime_type="image/jpeg",
            )

        # Streamlit UploadedFile-like objects.
        if hasattr(image_path_or_pil, "getvalue"):
            data = image_path_or_pil.getvalue()
            mime_type = getattr(image_path_or_pil, "type", None) or "image/jpeg"
            return types.Part.from_bytes(data=data, mime_type=mime_type)

        raise TypeError("image_path_or_pil must be a file path, PIL Image, or uploaded file.")

    # --------------------------------------------------------
    # TOOL CALL EXTRACTION
    # --------------------------------------------------------

    @staticmethod
    def _extract_function_call(response):
        function_calls = getattr(response, "function_calls", None)
        if function_calls:
            return function_calls[0]

        # Compatibility with SDK response object shapes.
        candidates = []
        try:
            for candidate in getattr(response, "candidates", []) or []:
                content = getattr(candidate, "content", None)
                for part in getattr(content, "parts", []) or []:
                    function_call = getattr(part, "function_call", None)
                    if function_call:
                        candidates.append(function_call)
        except Exception:
            pass

        return candidates[0] if candidates else None

    @staticmethod
    def _function_call_name(function_call):
        return getattr(function_call, "name", None) or ""

    @staticmethod
    def _function_call_args(function_call):
        args = getattr(function_call, "args", None)
        if args is None:
            args = getattr(function_call, "arguments", None)
        if args is None:
            return {}
        if isinstance(args, dict):
            return dict(args)
        try:
            return dict(args)
        except Exception:
            return {}

    # --------------------------------------------------------
    # TOOL EXECUTION
    # --------------------------------------------------------

    def _execute_tool(self, tool_name, tool_args, report_text):
        if tool_name not in TOOLS_MAP:
            raise ValueError(f"Unknown CivicAgent tool: {tool_name}")

        tool_args = dict(tool_args or {})

        if tool_name == "dispatch_field_crew":
            location = str(tool_args.get("location", "")).strip()
            issue = str(tool_args.get("issue", "")).strip()
            urgency = str(tool_args.get("urgency", "Medium")).strip()
            department = str(tool_args.get("department", "")).strip()

            if not location:
                return flag_for_human_review(
                    report_text,
                    "A reliable incident location was not provided.",
                )

            if not issue:
                return flag_for_human_review(
                    report_text,
                    "The civic issue could not be identified clearly.",
                )

            # Deterministic department guardrail for obvious maintenance issues.
            department = _maintenance_department_for_issue(issue)

            return dispatch_field_crew(
                location=location,
                issue=issue,
                urgency=urgency,
                department=department,
            )

        if tool_name == "trigger_emergency_protocol":
            location = str(tool_args.get("location", "")).strip()
            hazard = str(tool_args.get("hazard", "")).strip()
            severity = str(tool_args.get("severity", "High")).strip()

            if not location:
                return flag_for_human_review(
                    report_text,
                    "An emergency was detected but no reliable location was provided.",
                )

            if not hazard:
                return flag_for_human_review(
                    report_text,
                    "The emergency hazard could not be identified clearly.",
                )

            return trigger_emergency_protocol(
                location=location,
                hazard=hazard,
                severity=severity,
            )

        complaint_text = str(tool_args.get("complaint_text") or report_text or "").strip()
        reason = str(tool_args.get("reason") or "Insufficient information for automatic routing.").strip()
        return flag_for_human_review(complaint_text, reason)

    # --------------------------------------------------------
    # SAVE INCIDENT
    # --------------------------------------------------------

    def _save_incident(
        self,
        incident_id,
        created_at,
        language,
        report_text,
        tool_name,
        execution_result,
        follow_up_due,
        verification_requested_at,
        latitude,
        longitude,
        gps_accuracy_m,
        final_response,
        report_photo_path=None,
        model_used=None,
        citizen_id=None,
    ):
        status = execution_result.get("status", "FLAGGED")
        category = execution_result.get("category", "Human Review")
        department = execution_result.get("department", "Nagar Nigam / Municipal Corporation")

        if status == "EMERGENCY_ALERT":
            accountability_status = "PENDING"
            verification_team = "Disaster Management"
        elif status == "DISPATCHED":
            accountability_status = "PENDING"
            verification_team = department
        else:
            accountability_status = "HUMAN_REVIEW"
            verification_team = "Nagar Nigam / Municipal Corporation"

        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO incidents (
                    incident_id, created_at, language, report_text,
                    category, tool_called, location, latitude, longitude,
                    gps_accuracy_m, issue, hazard, urgency, severity,
                    department, status, accountability_status,
                    verification_team, verification_requested_at,
                    follow_up_due, next_follow_up_due, final_response,
                    report_photo_path, model_used, citizen_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    incident_id,
                    created_at,
                    language,
                    report_text,
                    category,
                    tool_name,
                    execution_result.get("location"),
                    latitude,
                    longitude,
                    gps_accuracy_m,
                    execution_result.get("issue"),
                    execution_result.get("hazard"),
                    execution_result.get("urgency"),
                    execution_result.get("severity"),
                    department,
                    status,
                    accountability_status,
                    verification_team,
                    verification_requested_at,
                    follow_up_due,
                    follow_up_due,
                    final_response,
                    report_photo_path,
                    model_used,
                    citizen_id,
                ),
            )

            conn.execute(
                """
                INSERT INTO follow_up_calls (
                    incident_id, scheduled_for
                ) VALUES (?, ?)
                """,
                (incident_id, follow_up_due),
            )
            conn.commit()

    # --------------------------------------------------------
    # PROCESS INCIDENT
    # --------------------------------------------------------

    def process_incident(
        self,
        text_prompt=None,
        image_path_or_pil=None,
        language="English",
        latitude=None,
        longitude=None,
        gps_accuracy_m=None,
        citizen_id=None,
    ):
        language = normalize_language(language)
        report_text = (text_prompt or "").strip()

        if not report_text and image_path_or_pil is None:
            return {
                "success": False,
                "error": "Please provide a report or an image.",
            }

        if citizen_id:
            allowed, reason = citizen_report_allowed(citizen_id)
            if not allowed:
                return {"success": False, "error": reason}

        try:
            contents = []
            if report_text:
                contents.append(
                    f"Citizen report language: {language}\n\nCitizen report:\n{report_text}"
                )
            else:
                contents.append(
                    f"Citizen report language: {language}\n\nThe citizen provided an image without text."
                )

            image_part = self._load_image(image_path_or_pil)
            if image_part is not None:
                contents.append(image_part)

            response, model_used, fallback_errors = self._generate_with_fallback(contents)

            if response is None:
                return {
                    "success": False,
                    "error": "All configured Gemini models were unavailable.",
                    "model_errors": fallback_errors,
                }

            function_call = self._extract_function_call(response)
            if function_call is None:
                return {
                    "success": False,
                    "error": "CivicAgent did not return a routing tool call.",
                    "model_used": model_used,
                    "raw_model_text": getattr(response, "text", None),
                }

            tool_name = self._function_call_name(function_call)
            tool_args = self._function_call_args(function_call)

            # Safety: the model must choose one of our three local workflows.
            if tool_name not in TOOLS_MAP:
                return {
                    "success": False,
                    "error": f"Unsupported routing tool returned by model: {tool_name}",
                    "model_used": model_used,
                }

            execution_result = self._execute_tool(
                tool_name,
                tool_args,
                report_text,
            )

            # If location was missing, _execute_tool intentionally downgraded to
            # human review. Preserve the actual tool that executed locally.
            if execution_result.get("status") == "FLAGGED" and tool_name != "flag_for_human_review":
                tool_name = "flag_for_human_review"

            # Store citizen evidence locally. The path is also linked to the incident DB.
            report_photo_path = None
            if image_path_or_pil is not None:
                if isinstance(image_path_or_pil, (str, Path)):
                    path = Path(image_path_or_pil)
                    if path.exists():
                        report_photo_path = str(path)
                elif isinstance(image_path_or_pil, Image.Image):
                    report_photo_path = _save_bytes_to_evidence(
                        _image_to_bytes(image_path_or_pil),
                        "citizen_report.jpg",
                        "report",
                    )
                elif hasattr(image_path_or_pil, "getvalue"):
                    report_photo_path = _save_bytes_to_evidence(
                        image_path_or_pil.getvalue(),
                        getattr(image_path_or_pil, "name", "citizen_report.jpg"),
                        "report",
                    )

            created_at = iso_now()
            follow_up_due_dt = now_local() + timedelta(days=FOLLOW_UP_DAYS)
            follow_up_due = follow_up_due_dt.isoformat(timespec="seconds")
            verification_requested_at = created_at
            incident_id = make_incident_id()

            final_response = localized_response(
                language,
                tool_name,
                execution_result,
            )

            self._save_incident(
                incident_id=incident_id,
                created_at=created_at,
                language=language,
                report_text=report_text,
                tool_name=tool_name,
                execution_result=execution_result,
                follow_up_due=follow_up_due,
                verification_requested_at=verification_requested_at,
                latitude=latitude,
                longitude=longitude,
                gps_accuracy_m=gps_accuracy_m,
                final_response=final_response,
                report_photo_path=report_photo_path,
                model_used=model_used,
                citizen_id=citizen_id,
            )

            if citizen_id:
                mark_citizen_report(citizen_id)

            return {
                "success": True,
                "incident_id": incident_id,
                "created_at": created_at,
                "language": language,
                "tool_called": tool_name,
                "tool_args": tool_args,
                "execution_output": execution_result,
                "final_response": final_response,
                "model_used": model_used,
                "accountability": {
                    "verification_team": execution_result.get(
                        "department", "Nagar Nigam / Municipal Corporation"
                    ),
                    "verification_requested_at": verification_requested_at,
                    "follow_up_due": follow_up_due,
                    "accountability_status": "PENDING",
                    "report_photo_path": report_photo_path,
                },
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }

    # --------------------------------------------------------
    # INCIDENT LOOKUP
    # --------------------------------------------------------

    def get_incident(self, incident_id):
        incident_id = (incident_id or "").strip()
        if not incident_id:
            return None

        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM incidents WHERE incident_id = ?",
                (incident_id,),
            ).fetchone()

            if row is None:
                return None

            incident = dict(row)

            verifications = conn.execute(
                """
                SELECT * FROM verifications
                WHERE incident_id = ?
                ORDER BY verified_at DESC
                """,
                (incident_id,),
            ).fetchall()

            followups = conn.execute(
                """
                SELECT * FROM follow_up_calls
                WHERE incident_id = ?
                ORDER BY scheduled_for DESC, call_id DESC
                """,
                (incident_id,),
            ).fetchall()

            incident["verifications"] = [dict(v) for v in verifications]
            incident["follow_up_calls"] = [dict(f) for f in followups]
            return incident

    # --------------------------------------------------------
    # VERIFICATION EVIDENCE
    # --------------------------------------------------------

    def record_verification(
        self,
        incident_id,
        verifier_name,
        verifier_department,
        verifier_latitude=None,
        verifier_longitude=None,
        photo=None,
        outcome="Issue fixed",
        notes="",
        uploaded_file_bytes=None,
        uploaded_filename=None,
    ):
        incident_id = (incident_id or "").strip()
        verifier_name = (verifier_name or "").strip()
        verifier_department = (verifier_department or "").strip()

        if not incident_id:
            return False, "Incident ID is required.", {}
        if not verifier_name:
            return False, "Verifier name is required.", {}
        if verifier_department not in AUTHORIZED_DEPARTMENTS:
            return False, "Select an authorized department.", {}

        incident = self.get_incident(incident_id)
        if incident is None:
            return False, "Incident not found.", {}

        if photo is None and uploaded_file_bytes:
            photo = uploaded_file_bytes

        gps_distance = haversine_meters(
            incident.get("latitude"),
            incident.get("longitude"),
            verifier_latitude,
            verifier_longitude,
        )

        if gps_distance is None:
            gps_check = "GPS_NOT_AVAILABLE"
        elif gps_distance <= VERIFICATION_RADIUS_METERS:
            gps_check = "GPS_MATCHED"
        else:
            gps_check = "GPS_TOO_FAR"

        photo_path = None
        if photo is not None:
            if isinstance(photo, (bytes, bytearray)):
                photo_path = _save_bytes_to_evidence(
                    bytes(photo),
                    uploaded_filename or "verification.jpg",
                    "verification",
                )
            elif isinstance(photo, Image.Image):
                photo_path = _save_bytes_to_evidence(
                    _image_to_bytes(photo),
                    "verification.jpg",
                    "verification",
                )
            elif hasattr(photo, "getvalue"):
                photo_path = _save_bytes_to_evidence(
                    photo.getvalue(),
                    getattr(photo, "name", "verification.jpg"),
                    "verification",
                )
            elif isinstance(photo, (str, Path)):
                path = Path(photo)
                if path.exists():
                    photo_path = str(path)

        verified_at = iso_now()
        outcome = outcome or "Issue fixed"

        if outcome == "Issue fixed":
            new_status = "RESOLVED"
            accountability_status = "RESOLVED"
            next_follow_up_due = None
        elif outcome == "Issue still broken / damaged again":
            new_status = "REOPENED"
            accountability_status = "REOPENED"
            next_follow_up_due = (
                now_local() + timedelta(days=FOLLOW_UP_DAYS)
            ).isoformat(timespec="seconds")
        else:
            new_status = "ACTION_REQUIRED"
            accountability_status = "ACTION_REQUIRED"
            next_follow_up_due = (
                now_local() + timedelta(days=FOLLOW_UP_DAYS)
            ).isoformat(timespec="seconds")

        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO verifications (
                    incident_id, verified_at, verifier_name,
                    verifier_department, verifier_latitude,
                    verifier_longitude, gps_distance_m, gps_check,
                    photo_path, outcome, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    incident_id,
                    verified_at,
                    verifier_name,
                    verifier_department,
                    verifier_latitude,
                    verifier_longitude,
                    gps_distance,
                    gps_check,
                    photo_path,
                    outcome,
                    notes or "",
                ),
            )

            conn.execute(
                """
                UPDATE incidents
                SET status = ?,
                    accountability_status = ?,
                    next_follow_up_due = ?
                WHERE incident_id = ?
                """,
                (
                    new_status,
                    accountability_status,
                    next_follow_up_due,
                    incident_id,
                ),
            )

            if next_follow_up_due:
                conn.execute(
                    """
                    INSERT INTO follow_up_calls (
                        incident_id, scheduled_for
                    ) VALUES (?, ?)
                    """,
                    (incident_id, next_follow_up_due),
                )

            conn.commit()

        details = {
            "incident_id": incident_id,
            "verified_at": verified_at,
            "verifier_name": verifier_name,
            "verifier_department": verifier_department,
            "gps_distance_m": round(gps_distance, 2) if gps_distance is not None else None,
            "gps_check": gps_check,
            "photo_path": photo_path,
            "outcome": outcome,
            "notes": notes or "",
            "new_status": new_status,
            "accountability_status": accountability_status,
            "next_follow_up_due": next_follow_up_due,
        }

        if new_status == "RESOLVED":
            message = "Verification recorded. Incident marked resolved."
        elif new_status == "REOPENED":
            message = "Verification recorded. Incident reopened for further action."
        else:
            message = "Verification recorded. Further departmental action is required."

        return True, message, details

    # --------------------------------------------------------
    # FOLLOW-UP CALL RECORDING
    # --------------------------------------------------------

    def record_follow_up_call(self, incident_id, outcome, notes=""):
        incident_id = (incident_id or "").strip()
        if not incident_id:
            return False, "Incident ID is required."

        incident = self.get_incident(incident_id)
        if incident is None:
            return False, "Incident not found."

        outcome = (outcome or "").strip()
        allowed = {
            "Issue fixed",
            "Issue still broken / damaged again",
            "Needs further departmental action",
        }
        if outcome not in allowed:
            return False, "Invalid follow-up outcome."

        called_at = iso_now()

        if outcome == "Issue fixed":
            new_status = "RESOLVED"
            accountability_status = "RESOLVED"
            next_due = None
            message = "Follow-up recorded. Incident marked resolved."
        elif outcome == "Issue still broken / damaged again":
            new_status = "REOPENED"
            accountability_status = "REOPENED"
            next_due = (
                now_local() + timedelta(days=FOLLOW_UP_DAYS)
            ).isoformat(timespec="seconds")
            message = "Follow-up recorded. Incident reopened and another follow-up was scheduled."
        else:
            new_status = "ACTION_REQUIRED"
            accountability_status = "ACTION_REQUIRED"
            next_due = (
                now_local() + timedelta(days=FOLLOW_UP_DAYS)
            ).isoformat(timespec="seconds")
            message = "Follow-up recorded. Further departmental action is required."

        with get_db() as conn:
            # Record against the most recently scheduled follow-up that has not
            # already been completed. If none exists, create a call record now.
            pending = conn.execute(
                """
                SELECT call_id FROM follow_up_calls
                WHERE incident_id = ? AND called_at IS NULL
                ORDER BY scheduled_for ASC, call_id ASC
                LIMIT 1
                """,
                (incident_id,),
            ).fetchone()

            if pending:
                conn.execute(
                    """
                    UPDATE follow_up_calls
                    SET called_at = ?, outcome = ?, notes = ?
                    WHERE call_id = ?
                    """,
                    (called_at, outcome, notes or "", pending["call_id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO follow_up_calls (
                        incident_id, scheduled_for, called_at, outcome, notes
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (incident_id, called_at, called_at, outcome, notes or ""),
                )

            conn.execute(
                """
                UPDATE incidents
                SET status = ?,
                    accountability_status = ?,
                    next_follow_up_due = ?
                WHERE incident_id = ?
                """,
                (
                    new_status,
                    accountability_status,
                    next_due,
                    incident_id,
                ),
            )

            if next_due:
                conn.execute(
                    """
                    INSERT INTO follow_up_calls (
                        incident_id, scheduled_for
                    ) VALUES (?, ?)
                    """,
                    (incident_id, next_due),
                )

            conn.commit()

        return True, message


# ============================================================
# SIMPLE LOCAL TEST
# ============================================================

if __name__ == "__main__":
    print("CivicAgent backend loaded successfully.")
    print(f"Database: {DB_PATH}")
    print(f"Evidence: {EVIDENCE_DIR}")
    print(f"Supported languages: {len(SUPPORTED_LANGUAGES)}")
    print(f"Default model: {os.getenv('GEMINI_MODEL', 'gemini-3.8-flash')}")
