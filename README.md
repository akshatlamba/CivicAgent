# 🏙️ CivicAgent

### Report → Understand → Route → Verify → Follow Up

CivicAgent is a civic-incident reporting prototype designed to make local issue reporting more transparent, traceable, and accountable.

Citizens can describe an issue naturally, attach a photo and location, receive an incident ID, track the case, and view its verification and follow-up history.

> **Hackathon prototype:** CivicAgent demonstrates the workflow of a civic reporting system. It does not directly dispatch government personnel, provide emergency services, place real phone calls, or perform official government identity verification.

---

## ✨ Features

### 📝 Natural-language incident reporting

Citizens can describe an issue in their own words.

Examples:

* "There is a burst water pipe and the road is completely flooded."
* "There is a huge pothole near the market."
* "The streetlight outside the school is broken."
* "Garbage has been overflowing for three days."

The system is designed to handle:

* Natural language
* Typos
* Informal descriptions
* Slang
* Emojis
* Multilingual reports

Photos can also be attached as incident evidence.

---

## 🧠 AI-assisted understanding

CivicAgent uses Gemini to interpret citizen reports and determine the appropriate civic workflow.

The system considers the reported problem and available location information before creating an incident record.

---

## 🏛️ Sensible department routing

CivicAgent uses routing rules to help ensure incidents reach an appropriate civic department.

Examples:

| Reported issue               | Example department                  |
| ---------------------------- | ----------------------------------- |
| Road flooding / waterlogging | Nagar Nigam / Municipal Corporation |
| Overflowing garbage          | Municipal Sanitation                |
| Potholes / damaged roads     | Roads Department                    |
| Broken streetlights          | Electrical Department               |
| Water-supply pipe leak       | Water Supply Department             |
| Public infrastructure damage | Public Works & Maintenance          |
| Major immediate hazards      | Disaster Management                 |

The routing layer is intended as a prototype and does not represent an official government routing system.

---

## 📍 Location & Map

Citizens can optionally grant browser location permission.

CivicAgent can display:

* Current latitude
* Current longitude
* Browser-reported accuracy
* Location status
* A map centered around the current location

Location can be attached to an incident to help with routing and verification.

### Privacy note

CivicAgent uses a browser-provided location snapshot. It is not intended to secretly or continuously track a citizen.

Location permission is controlled by the user's browser.

---

## 🔐 CivicPass

CivicAgent includes a lightweight account layer designed to reduce anonymous spam and make incident reporting more accountable.

The prototype provides:

* Citizen account creation
* Mobile-number-based account
* CivicPass PIN
* Citizen ID
* Verified-account indicator
* Basic report-rate limiting
* Sign-out functionality

### Important

CivicPass is **not DigiLocker, Aadhaar verification, or official government identity verification**.

It is a prototype trust layer that can later be replaced or connected to an authorized identity provider.

---

## 🔎 Incident Tracking

Every successfully submitted report receives an incident ID.

Example:

```text
CIV-20260926-ABC123
```

Citizens can use this ID to view:

* Current status
* Category
* Assigned department
* Location
* Verification team
* Follow-up date
* Report description
* Accountability timeline
* Follow-up history

---

## 🛡️ Authorized Verification

An authorized verifier can load an incident and submit verification evidence.

The verification workflow supports:

* Verifier name
* Department
* Verification photo
* Verifier location
* Verification outcome
* Verification notes

Possible outcomes include:

* Issue fixed
* Issue still broken / damaged again
* Further departmental action required

The prototype can also compare the verifier's location with the reported location when both locations are available.

---

## 📞 Follow-up & Accountability

CivicAgent records follow-up outcomes so an incident does not simply disappear after being reported.

A follow-up can record:

* Issue fixed
* Issue still broken / damaged again
* Citizen could not confirm
* Notes
* Scheduled time
* Recorded time

If an issue remains unresolved, the incident can be reopened or marked for further action.

---

## 📊 Incident Status

The interface displays clear workflow states such as:

* 🚨 Emergency Response
* 🔧 Field Action
* 🟡 Human Review
* ✅ Resolved
* 🔁 Reopened
* ⚠️ Action Required

The status is intended to make the incident's progress understandable to the citizen.

---

# 🏗️ Project Structure

```text
CivicAgent/
│
├── app.py
├── agent_core.py
├── requirements.txt
├── .gitignore
├── README.md
│
├── evidence/          # Local incident evidence, ignored by Git
├── civicagent.db      # Local database, ignored by Git
└── __pycache__/       # Python cache, ignored by Git
```

---

# ⚙️ Requirements

* Python 3.10+
* Gemini API key
* Modern web browser
* Internet connection

Python dependencies:

```text
google-genai
streamlit
Pillow
streamlit-js-eval
```

---

# 🚀 Installation

## 1. Clone the repository

```bash
git clone <your-repository-url>
cd CivicAgent
```

## 2. Create a virtual environment

### Windows

```powershell
python -m venv .venv
.venv\Scripts\activate
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

---

## 3. Install dependencies

```bash
pip install -r requirements.txt
```

---

## 4. Configure the Gemini API key

Do **not** put your API key directly into GitHub.

For Streamlit, use:

```text
.streamlit/secrets.toml
```

Example:

```toml
GEMINI_API_KEY = "YOUR_API_KEY_HERE"
```

Make sure this file is ignored by Git.

---

## 5. Run CivicAgent

```bash
streamlit run app.py
```

The application will open in your browser.

---

# 🔒 Security & Privacy

This project is a hackathon prototype.

Do not commit:

```text
.env
.streamlit/secrets.toml
civicagent.db
evidence/
__pycache__/
```

The `.gitignore` should contain:

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class

# Virtual environments
.venv/
venv/
env/
ENV/

# Streamlit secrets
.streamlit/secrets.toml

# Local database
civicagent.db

# Incident evidence
evidence/

# Environment variables
.env
.env.*

# Editors / OS
.vscode/
.DS_Store
Thumbs.db
```

---

# 🧪 Prototype Limitations

CivicAgent currently does **not** provide:

* Official government dispatch
* Real emergency-service dispatch
* Real government department integration
* Real phone calls
* Official Aadhaar verification
* Official DigiLocker authentication
* Production-grade identity verification
* Guaranteed department assignment
* Guaranteed incident resolution

The system demonstrates how these capabilities could fit together in a civic-accountability workflow.

---

# 🔮 Future Improvements

Possible production features include:

* Official government department APIs
* DigiLocker/OIDC-based authentication
* Government-issued citizen identity verification
* SMS/WhatsApp notifications
* Real call-center integration
* Municipal work-order APIs
* Real-time department dashboards
* Push notifications
* Image-based incident verification
* Duplicate-incident detection
* Geospatial incident clustering
* SLA monitoring
* Public transparency dashboards
* Multilingual voice reporting

---

# 🎯 Project Goal

The goal of CivicAgent is simple:

> **Make it easier for citizens to report civic problems and easier to understand what happens after a report is submitted.**

Instead of:

```text
Citizen → Complaint → Unknown
```

CivicAgent demonstrates:

```text
Citizen
   ↓
Report
   ↓
Understand
   ↓
Route
   ↓
Incident ID
   ↓
Verification
   ↓
Follow-up
   ↓
Resolution / Reopening
```

---

## 🏙️ CivicAgent

**Report. Track. Verify. Follow up.**

Built as a civic-tech hackathon prototype.
