import streamlit as st
from datetime import datetime
from html import escape

from agent_core import (
    CivicAgent,
    SUPPORTED_LANGUAGES,
    AUTHORIZED_DEPARTMENTS,
    VERIFICATION_RADIUS_METERS,
    create_or_login_citizen,
)

try:
    from streamlit_js_eval import get_geolocation
except Exception:
    get_geolocation = None


# ============================================================
# PAGE / THEME
# ============================================================

st.set_page_config(
    page_title="CivicAgent | Report to Resolution",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
:root {
    --ink:#172033;
    --muted:#667085;
    --line:#E4E7EC;
    --paper:#F7F8FA;
    --card:#FFFFFF;
    --teal:#087F73;
    --teal-soft:#E7F6F3;
    --red:#C93535;
    --red-soft:#FDECEC;
    --amber:#A56A00;
    --amber-soft:#FFF4D6;
    --blue:#2F5BEA;
    --blue-soft:#EEF3FF;
    --green:#19733A;
    --green-soft:#EAF7EE;
    --orange:#9A4D00;
    --orange-soft:#FFF0E4;
}
.stApp { background:var(--paper); color:var(--ink); }
.block-container { max-width:1320px; padding-top:1.2rem; padding-bottom:4rem; }
[data-testid="stSidebar"] { background:#F0F3F7; border-right:1px solid var(--line); }
h1,h2,h3 { color:var(--ink); letter-spacing:-0.02em; }
p, label, .stMarkdown { color:var(--ink); }

.hero {
    background:linear-gradient(135deg,#172033 0%,#233149 100%);
    border-radius:24px;
    padding:30px 34px;
    color:white;
    margin-bottom:22px;
    box-shadow:0 14px 35px rgba(23,32,51,.12);
}
.hero h1 { color:white; font-size:42px; margin:0 0 7px 0; }
.hero p { color:#D9E1EC; margin:0; font-size:17px; }
.kicker {
    text-transform:uppercase;
    letter-spacing:.13em;
    font-size:12px;
    font-weight:800;
    color:#8EE3D8;
}

.card {
    background:var(--card);
    border:1px solid var(--line);
    border-radius:18px;
    padding:20px;
    margin:8px 0 16px 0;
}
.metric-card {
    background:white;
    border:1px solid var(--line);
    border-radius:16px;
    padding:16px;
    min-height:100px;
}
.metric-label {
    color:var(--muted);
    font-size:13px;
    font-weight:700;
    margin-bottom:5px;
}
.metric-value {
    color:var(--ink);
    font-size:20px;
    font-weight:800;
    line-height:1.2;
    overflow-wrap:anywhere;
}

.status {
    display:inline-flex;
    padding:7px 12px;
    border-radius:999px;
    font-size:12px;
    font-weight:800;
    letter-spacing:.04em;
}
.status-emergency { background:var(--red-soft); color:var(--red); }
.status-maintenance { background:var(--teal-soft); color:var(--teal); }
.status-review { background:var(--amber-soft); color:var(--amber); }
.status-resolved { background:var(--green-soft); color:var(--green); }
.status-reopened { background:var(--orange-soft); color:var(--orange); }

.live-status-card {
    display:flex; align-items:center; gap:14px; background:#FFFFFF;
    border:1px solid var(--line); border-radius:18px; padding:16px 18px;
    margin:14px 0 20px 0; box-shadow:0 6px 18px rgba(23,32,51,.06);
}
.live-dot { width:14px; height:14px; min-width:14px; border-radius:50%; background:#2F5BEA;
    box-shadow:0 0 0 0 rgba(47,91,234,.45); animation:statusPulse 1.5s infinite; }
.live-dot.emergency { background:#C93535; animation-name:statusPulseEmergency; }
.live-dot.active { background:#087F73; animation-name:statusPulseActive; }
.live-dot.review { background:#A56A00; animation-name:statusPulseReview; }
.live-dot.resolved { background:#19733A; animation-name:statusPulseResolved; }
.live-dot.reopened { background:#9A4D00; animation-name:statusPulseReopened; }
@keyframes statusPulse { 0%{box-shadow:0 0 0 0 rgba(47,91,234,.45);opacity:1;} 70%{box-shadow:0 0 0 9px rgba(47,91,234,0);opacity:.72;} 100%{box-shadow:0 0 0 0 rgba(47,91,234,0);opacity:1;} }
@keyframes statusPulseEmergency { 0%{box-shadow:0 0 0 0 rgba(201,53,53,.45);opacity:1;} 70%{box-shadow:0 0 0 9px rgba(201,53,53,0);opacity:.72;} 100%{box-shadow:0 0 0 0 rgba(201,53,53,0);opacity:1;} }
@keyframes statusPulseActive { 0%{box-shadow:0 0 0 0 rgba(8,127,115,.45);opacity:1;} 70%{box-shadow:0 0 0 9px rgba(8,127,115,0);opacity:.72;} 100%{box-shadow:0 0 0 0 rgba(8,127,115,0);opacity:1;} }
@keyframes statusPulseReview { 0%{box-shadow:0 0 0 0 rgba(165,106,0,.45);opacity:1;} 70%{box-shadow:0 0 0 9px rgba(165,106,0,0);opacity:.72;} 100%{box-shadow:0 0 0 0 rgba(165,106,0,0);opacity:1;} }
@keyframes statusPulseResolved { 0%{box-shadow:0 0 0 0 rgba(25,115,58,.45);opacity:1;} 70%{box-shadow:0 0 0 9px rgba(25,115,58,0);opacity:.72;} 100%{box-shadow:0 0 0 0 rgba(25,115,58,0);opacity:1;} }
@keyframes statusPulseReopened { 0%{box-shadow:0 0 0 0 rgba(154,77,0,.45);opacity:1;} 70%{box-shadow:0 0 0 9px rgba(154,77,0,0);opacity:.72;} 100%{box-shadow:0 0 0 0 rgba(154,77,0,0);opacity:1;} }
.live-copy { flex:1; }
.live-label { font-size:11px; font-weight:800; letter-spacing:.09em; color:var(--muted); text-transform:uppercase; }
.live-stage { font-size:18px; font-weight:850; color:var(--ink); margin-top:2px; }
.live-detail { font-size:13px; color:var(--muted); margin-top:2px; }

.info-box {
    background:var(--blue-soft);
    border:1px solid #D8E2FF;
    border-radius:14px;
    padding:14px 16px;
}
.location-box {
    background:#F5FBFA;
    border:1px solid #CDE9E5;
    border-radius:16px;
    padding:16px;
}
.timeline { position:relative; margin:14px 0 4px 8px; }
.t-event {
    border-left:3px solid #D7DDE6;
    padding:0 0 20px 22px;
    position:relative;
}
.t-event:last-child { padding-bottom:4px; }
.t-dot {
    width:13px;
    height:13px;
    border-radius:50%;
    position:absolute;
    left:-8px;
    top:3px;
    border:3px solid white;
    box-shadow:0 0 0 1px #CCD3DD;
}
.t-title { font-weight:800; color:var(--ink); }
.t-time { color:var(--muted); font-size:14px; margin-top:3px; }
.t-note { color:#475467; font-size:14px; margin-top:5px; }
.small-muted { color:var(--muted); font-size:13px; }

.verification-card {
    background:#fff;
    border:1px solid var(--line);
    border-radius:16px;
    padding:16px;
    margin:10px 0;
}
.badge {
    display:inline-block;
    border-radius:999px;
    padding:5px 9px;
    font-size:11px;
    font-weight:800;
    background:#F2F4F7;
    color:#344054;
}
.badge-good { background:var(--green-soft); color:var(--green); }
.badge-warn { background:var(--amber-soft); color:var(--amber); }
.badge-bad { background:var(--red-soft); color:var(--red); }

.account-card {
    background:#FFFFFF;
    border:1px solid var(--line);
    border-radius:16px;
    padding:15px;
    margin:8px 0 14px 0;
}
.trust-badge {
    display:inline-flex;
    align-items:center;
    gap:7px;
    padding:6px 10px;
    border-radius:999px;
    background:#EAF7EE;
    color:#19733A;
    font-size:11px;
    font-weight:800;
    letter-spacing:.04em;
}
.live-location {
    display:inline-flex;
    align-items:center;
    gap:8px;
    color:#087F73;
    font-weight:800;
    font-size:13px;
}
.live-location-dot {
    width:9px;
    height:9px;
    border-radius:50%;
    background:#19733A;
    box-shadow:0 0 0 0 rgba(25,115,58,.45);
    animation:locationPulse 1.5s infinite;
}
@keyframes locationPulse {
    0% { box-shadow:0 0 0 0 rgba(25,115,58,.45); }
    70% { box-shadow:0 0 0 9px rgba(25,115,58,0); }
    100% { box-shadow:0 0 0 0 rgba(25,115,58,0); }
}

div.stButton > button {
    border-radius:12px;
    min-height:44px;
    font-weight:700;
    border:1px solid #D0D5DD;
}
div[data-testid="stFileUploader"] {
    background:white;
    border:1px dashed #BFC7D4;
    border-radius:14px;
    padding:8px;
}
</style>
""",
    unsafe_allow_html=True,
)


# ============================================================
# STATE
# ============================================================

defaults = {
    "last_result": None,
    "last_incident_id": "",
    "report_text": "",
    "location": None,
    "request_location": False,
    "followup_notice": None,
    "verification_notice": None,
    "tracked_incident": None,
    "citizen_id": None,
    "citizen_hint": None,
    "auth_notice": None,
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


@st.cache_resource
def get_agent():
    return CivicAgent()


try:
    agent = get_agent()
except Exception as exc:
    st.error("CivicAgent could not start.")
    st.code(str(exc))
    st.stop()


# ============================================================
# LOCATION
# ============================================================

if st.session_state.request_location:
    if get_geolocation is None:
        st.session_state.request_location = False
        st.error(
            "Browser location is unavailable because streamlit-js-eval is not installed."
        )
    else:
        location_result = get_geolocation()

        if location_result:
            if "error" in location_result:
                st.session_state.location = None
                st.session_state.request_location = False
                st.warning(
                    "Location could not be shared: "
                    f"{location_result['error'].get('message', 'browser permission error')}."
                )
            elif "coords" in location_result:
                coords = location_result["coords"]
                st.session_state.location = {
                    "latitude": coords.get("latitude"),
                    "longitude": coords.get("longitude"),
                    "accuracy": coords.get("accuracy"),
                    "timestamp": location_result.get("timestamp"),
                }
                st.session_state.request_location = False
                st.rerun()


def ask_for_location():
    st.session_state.request_location = True
    st.rerun()


def clear_location():
    st.session_state.location = None


def render_location_map(latitude, longitude, label="Current location"):
    """Render a simple live-location map without adding another dependency."""
    if latitude is None or longitude is None:
        return

    st.markdown(
        f'<div class="live-location"><span class="live-location-dot"></span>{label}</div>',
        unsafe_allow_html=True,
    )
    try:
        st.map(
            {"lat": [float(latitude)], "lon": [float(longitude)]},
            zoom=15,
            size=220,
            use_container_width=True,
        )
    except TypeError:
        # Compatibility fallback for older Streamlit versions.
        st.map({"lat": [float(latitude)], "lon": [float(longitude)]}, zoom=15)
    except Exception:
        st.info("Map preview is unavailable in this browser, but the GPS coordinates are attached.")


# ============================================================
# HELPERS
# ============================================================

def fmt_time(value):
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(str(value))
        return dt.strftime("%d %b %Y • %I:%M %p")
    except Exception:
        return str(value)


def status_class(status):
    return {
        "EMERGENCY_ALERT": "status-emergency",
        "DISPATCHED": "status-maintenance",
        "FLAGGED": "status-review",
        "RESOLVED": "status-resolved",
        "REOPENED": "status-reopened",
        "ACTION_REQUIRED": "status-review",
    }.get(status, "status-review")


def status_label(status):
    return {
        "EMERGENCY_ALERT": "EMERGENCY RESPONSE",
        "DISPATCHED": "FIELD ACTION",
        "FLAGGED": "HUMAN REVIEW",
        "RESOLVED": "RESOLVED",
        "REOPENED": "REOPENED",
        "ACTION_REQUIRED": "ACTION REQUIRED",
    }.get(status, status or "UNKNOWN")


def render_status(status):
    st.markdown(
        f'<span class="status {status_class(status)}">{status_label(status)}</span>',
        unsafe_allow_html=True,
    )


def gps_badge(gps_check):
    if gps_check == "GPS_MATCHED":
        return '<span class="badge badge-good">GPS MATCHED</span>'
    if gps_check == "GPS_TOO_FAR":
        return '<span class="badge badge-bad">GPS OUTSIDE RADIUS</span>'
    return '<span class="badge badge-warn">GPS NOT AVAILABLE</span>'


def current_accountability_stage(incident):
    status = incident.get("status") if incident else None
    verifications = incident.get("verifications", []) if incident else []
    if status == "RESOLVED":
        return "Resolved", "The issue has been marked resolved after verification or follow-up.", "resolved"
    if status == "REOPENED":
        return "Reopened — action needed", "The issue was reported unresolved and the accountability loop is active again.", "reopened"
    if status == "ACTION_REQUIRED":
        return "Further action required", "The case needs additional departmental action before resolution.", "review"
    if verifications:
        latest = verifications[-1]
        outcome = latest.get("outcome") or "Verification recorded"
        return "Field verification", f"Latest verification: {outcome}.", "active"
    if status == "EMERGENCY_ALERT":
        return "Emergency response", "The incident has reached the emergency-response workflow.", "emergency"
    if status == "DISPATCHED":
        return "Department response", "The incident has reached the assigned field-action workflow.", "active"
    if status == "FLAGGED":
        return "Human review", "The incident has reached the authorized review workflow.", "review"
    return "Report received", "The incident is in the accountability workflow.", "active"


def render_live_status(incident):
    stage, detail, tone = current_accountability_stage(incident)
    st.markdown(
        f"""
        <div class="live-status-card">
            <span class="live-dot {tone}"></span>
            <div class="live-copy">
                <div class="live-label">LIVE ACCOUNTABILITY STATUS</div>
                <div class="live-stage">{escape(stage)}</div>
                <div class="live-detail">{escape(detail)}</div>
            </div>
            <span class="badge">LIVE</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_incident_summary(incident):
    if not incident:
        return

    status = incident.get("status", "FLAGGED")
    render_status(status)
    render_live_status(incident)

    st.markdown(f"### {incident.get('incident_id', 'Incident')}")

    cols = st.columns(4)
    cards = [
        ("Category", incident.get("category") or "—"),
        ("Department", incident.get("department") or "—"),
        ("Location", incident.get("location") or "GPS coordinates attached"),
        (
            "Next follow-up",
            fmt_time(
                incident.get("next_follow_up_due")
                or incident.get("follow_up_due")
            ),
        ),
    ]

    for col, (label, value) in zip(cols, cards):
        with col:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">{label}</div>'
                f'<div class="metric-value">{value}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )


def render_timeline(incident):
    events = [
        (
            "Report received",
            incident.get("created_at"),
            "Citizen report entered into the incident record.",
            "#2F5BEA",
        ),
        (
            "Response workflow created",
            incident.get("created_at"),
            f"Routing status: {status_label(incident.get('status'))}.",
            (
                "#087F73"
                if incident.get("status") == "DISPATCHED"
                else "#C93535"
                if incident.get("status") == "EMERGENCY_ALERT"
                else "#A56A00"
            ),
        ),
        (
            "Verification requested",
            incident.get("verification_requested_at"),
            f"Assigned verifier: {incident.get('verification_team') or incident.get('department') or 'Authorized department'}.",
            "#2F5BEA",
        ),
        (
            "Follow-up scheduled",
            incident.get("follow_up_due"),
            "The accountability workflow has a scheduled follow-up.",
            "#A56A00",
        ),
    ]

    verifications = incident.get("verifications", [])
    for verification in reversed(verifications):
        outcome = verification.get("outcome") or "Verification recorded"
        events.append(
            (
                "Field verification",
                verification.get("verified_at"),
                outcome,
                "#19733A" if outcome == "Issue fixed" else "#9A4D00",
            )
        )

    if incident.get("status") in {"RESOLVED", "REOPENED", "ACTION_REQUIRED"}:
        note_map = {
            "RESOLVED": "Issue marked resolved after verification/follow-up.",
            "REOPENED": "Issue was reported unresolved and the case was reopened.",
            "ACTION_REQUIRED": "Further departmental action is required.",
        }
        events.append(
            (
                status_label(incident["status"]).title(),
                incident.get("next_follow_up_due") or incident.get("created_at"),
                note_map[incident["status"]],
                "#19733A" if incident["status"] == "RESOLVED" else "#9A4D00",
            )
        )

    st.markdown('<div class="timeline">', unsafe_allow_html=True)

    for title, timestamp, note, dot_color in events:
        st.markdown(
            f"""
            <div class="t-event">
                <span class="t-dot" style="background:{dot_color};"></span>
                <div class="t-title">{title}</div>
                <div class="t-time">{fmt_time(timestamp)}</div>
                <div class="t-note">{note}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("</div>", unsafe_allow_html=True)


def render_followups(incident):
    calls = incident.get("follow_up_calls", []) if incident else []

    if not calls:
        st.info("No follow-up record yet.")
        return

    for call in calls:
        outcome = call.get("outcome") or "Scheduled"

        if outcome == "Issue fixed":
            icon = "✅"
        elif outcome == "Issue still broken / damaged again":
            icon = "🔁"
        elif outcome:
            icon = "🛠️"
        else:
            icon = "📞"

        st.markdown(
            f"""
            <div class="card">
                <div style="font-weight:800;font-size:16px;">{icon} {outcome}</div>
                <div class="small-muted">Scheduled: {fmt_time(call.get('scheduled_for'))}</div>
                <div class="small-muted">Recorded: {fmt_time(call.get('called_at'))}</div>
                <div style="margin-top:8px;">{call.get('notes') or 'No additional notes.'}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_verifications(incident):
    verifications = incident.get("verifications", []) if incident else []
    if not verifications:
        st.info("No field verification has been recorded yet.")
        return

    for item in verifications:
        outcome = item.get("outcome") or "Verification recorded"
        verifier = item.get("verifier_name") or "—"
        department = item.get("verifier_department") or "—"
        gps_html = gps_badge(item.get("gps_check"))
        distance = item.get("gps_distance_m")
        distance_text = (
            f"Reported-site distance: {float(distance):.1f} m "
            f"(verification threshold: {VERIFICATION_RADIUS_METERS:.0f} m)"
            if distance is not None else ""
        )
        notes = item.get("notes") or ""
        safe_notes = escape(str(notes)).replace("\n", "<br>")
        distance_html = (
            f'<div class="small-muted" style="margin-top:4px;">{escape(distance_text)}</div>'
            if distance_text else ""
        )
        notes_html = (
            f'<div style="margin-top:10px;color:var(--ink);">{safe_notes}</div>'
            if notes else ""
        )
        card_html = f"""
        <div class="verification-card">
            <div style="display:flex;justify-content:space-between;gap:18px;align-items:flex-start;">
                <div>
                    <div style="font-weight:800;font-size:16px;color:var(--ink);">{escape(str(outcome))}</div>
                    <div class="small-muted" style="margin-top:6px;">Verifier: {escape(str(verifier))} • {escape(str(department))}</div>
                </div>
                <div>{gps_html}</div>
            </div>
            <div class="small-muted" style="margin-top:10px;">Recorded: {escape(fmt_time(item.get("verified_at")))}</div>
            {distance_html}
            {notes_html}
        </div>
        """
        st.markdown(card_html, unsafe_allow_html=True)
        photo_path = item.get("photo_path")
        if photo_path:
            try:
                st.image(photo_path, caption="Verification evidence", use_container_width=True)
            except Exception:
                st.caption("Verification photo is stored but could not be previewed.")


# ============================================================
# SIDEBAR
# ============================================================

with st.sidebar:
    st.markdown("## 🏙️ CivicAgent")
    st.caption("Report → Route → Verify → Follow up")

    st.divider()

    st.markdown("### 🔐 CivicPass")

    if st.session_state.citizen_id:
        st.markdown(
            '<span class="trust-badge">✓ ACCOUNT VERIFIED</span>',
            unsafe_allow_html=True,
        )
        st.caption(f"Citizen ID: {st.session_state.citizen_id}")
        st.caption(f"Mobile: {st.session_state.citizen_hint}")
        st.caption("Account verification helps reduce anonymous spam reports.")
        if st.button("Sign out", use_container_width=True, key="civicpass_signout"):
            st.session_state.citizen_id = None
            st.session_state.citizen_hint = None
            st.rerun()
    else:
        st.caption("Fast account access for trusted reporting. No government ID is collected by this prototype.")
        mobile = st.text_input(
            "Mobile number",
            placeholder="10-digit mobile number",
            max_chars=10,
            key="civicpass_mobile",
        )
        pin = st.text_input(
            "CivicPass PIN",
            type="password",
            placeholder="4–6 digit PIN",
            max_chars=6,
            key="civicpass_pin",
        )
        if st.button("Create / Sign in", type="primary", use_container_width=True, key="civicpass_login"):
            auth = create_or_login_citizen(mobile, pin)
            if auth.get("success"):
                st.session_state.citizen_id = auth["citizen_id"]
                st.session_state.citizen_hint = auth["contact_hint"]
                st.session_state.auth_notice = (
                    "CivicPass created. Your account is ready."
                    if auth.get("new_account")
                    else "Welcome back. CivicPass account verified."
                )
                st.rerun()
            else:
                st.error(auth.get("error", "Could not verify CivicPass."))

    auth_notice = st.session_state.get("auth_notice")
    if auth_notice and st.session_state.citizen_id:
        st.success(auth_notice)
        st.session_state.auth_notice = None

    st.divider()

    st.markdown("### Response language")
    selected_language = st.selectbox(
        "Citizen / response language",
        SUPPORTED_LANGUAGES,
        index=SUPPORTED_LANGUAGES.index("English"),
        label_visibility="collapsed",
    )

    st.divider()

    st.markdown("### Location")

    if st.session_state.location:
        loc = st.session_state.location
        st.success("Current location ready")

        if loc.get("accuracy") is not None:
            st.caption(f"Browser accuracy: approximately {loc['accuracy']:.0f} m")
        else:
            st.caption("Browser accuracy unavailable")

        if st.button("Refresh location", use_container_width=True):
            ask_for_location()

        render_location_map(loc.get("latitude"), loc.get("longitude"), "LIVE • browser location snapshot")

        if st.button("Remove location", use_container_width=True):
            clear_location()
            st.rerun()
    else:
        st.warning("No location attached")

        if st.button("📍 Share current location", use_container_width=True):
            ask_for_location()

    st.divider()

    st.caption("Prototype boundary")
    st.caption(
        "GPS is a browser location snapshot. It is evidence for routing and "
        "verification, not proof of identity."
    )


# ============================================================
# HERO
# ============================================================

st.markdown(
    """
<div class="hero">
    <div class="kicker">CIVIC RESPONSE SYSTEM</div>
    <h1>Make a report. Keep it accountable.</h1>
    <p>
        One civic report can create a traceable path from understanding
        to response, verification and follow-up.
    </p>
</div>
""",
    unsafe_allow_html=True,
)


tab_report, tab_track, tab_verify, tab_about = st.tabs(
    [
        "📝 Report",
        "🔎 Track & Accountability",
        "🛡️ Authorized Verification",
        "ℹ️ How it works",
    ]
)


# ============================================================
# REPORT TAB
# ============================================================

with tab_report:
    st.markdown("## Report a civic incident")
    st.caption(
        "Write naturally. English and the supported Indian languages are accepted. "
        "Typos, slang and emojis are okay."
    )

    left, right = st.columns([1.6, 1], gap="large")

    with left:
        st.markdown("### What happened?")

        report_text = st.text_area(
            "Describe the issue",
            value=st.session_state.report_text,
            height=180,
            placeholder=(
                "Example: There is a burst water pipe on MG Road and the road is flooding..."
            ),
            label_visibility="collapsed",
        )
        st.session_state.report_text = report_text

        st.markdown("#### Quick reports")

        q1, q2, q3, q4 = st.columns(4)

        quick_reports = {
            "🚨 Flooding": (
                "There is active flooding on MG Road caused by a burst water pipe. "
                "It is dangerous for people and vehicles."
            ),
            "🕳️ Pothole": (
                "There is a large pothole near the Central Park entrance "
                "and vehicles are having difficulty passing."
            ),
            "💡 Streetlight": (
                "The streetlight near the Central Park entrance is broken "
                "and the area is poorly lit."
            ),
            "👤 Lost item": (
                "I lost my yellow jacket somewhere near the market. "
                "Please help me find it."
            ),
        }

        for col, label in zip([q1, q2, q3, q4], quick_reports):
            with col:
                if st.button(label, use_container_width=True):
                    st.session_state.report_text = quick_reports[label]
                    st.rerun()

    with right:
        st.markdown("### Evidence")

        uploaded_file = st.file_uploader(
            "Optional incident photo",
            type=["jpg", "jpeg", "png"],
            label_visibility="collapsed",
        )

        if uploaded_file:
            st.image(uploaded_file, use_container_width=True)
            st.caption(
                "The image is sent to CivicAgent as supporting incident evidence."
            )

        st.markdown("### Location")

        if st.session_state.location:
            loc = st.session_state.location
            accuracy_html = (
                f'<div class="small-muted" style="margin-top:8px;">Browser accuracy: approximately {float(loc.get("accuracy")):.0f} m</div>'
                if loc.get("accuracy") is not None else ""
            )
            st.markdown(
                f"""<div class="location-box">
                    <div style="font-weight:800;color:var(--ink);">📍 Current location will be attached</div>
                    <div style="margin-top:8px;">Latitude: <code>{float(loc.get('latitude')):.6f}</code><br>Longitude: <code>{float(loc.get('longitude')):.6f}</code></div>
                    {accuracy_html}
                </div>""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                """<div class="location-box">
                    <div style="font-weight:800;color:var(--ink);">No GPS attached</div>
                    <div class="small-muted" style="margin-top:8px;">If you do not know the address, share your current browser location and CivicAgent can attach the coordinates as evidence.</div>
                </div>""",
                unsafe_allow_html=True,
            )
            if st.button("📍 Share my current location", use_container_width=True, key="report_location_button"):
                ask_for_location()

    st.divider()

    if st.button(
        "Submit & Route Incident",
        type="primary",
        use_container_width=True,
    ):
        if not st.session_state.citizen_id:
            st.warning("Please create or sign in to CivicPass before submitting a report.")
        elif not st.session_state.report_text.strip() and uploaded_file is None:
            st.error("Please describe the incident or attach an image.")
        else:
            with st.status(
                "Analyzing and routing the incident…",
                expanded=False,
            ) as progress:
                try:
                    location = st.session_state.location or {}

                    result = agent.process_incident(
                        text_prompt=st.session_state.report_text,
                        image_path_or_pil=uploaded_file,
                        language=selected_language,
                        latitude=location.get("latitude"),
                        longitude=location.get("longitude"),
                        gps_accuracy_m=location.get("accuracy"),
                        citizen_id=st.session_state.citizen_id,
                    )

                    progress.update(
                        label="Incident processed",
                        state="complete",
                    )
                except Exception as exc:
                    result = {
                        "success": False,
                        "error": str(exc),
                    }
                    progress.update(
                        label="Processing failed",
                        state="error",
                    )

            if result.get("success"):
                st.session_state.last_result = result
                st.session_state.last_incident_id = result["incident_id"]
                st.session_state.tracked_incident = agent.get_incident(
                    result["incident_id"]
                )
                st.success("Report received and incident record created.")

                # Clear the text so the next report starts clean.
                st.session_state.report_text = ""
            else:
                st.error("The incident could not be processed.")
                st.code(result.get("error", "Unknown error"))

    result = st.session_state.last_result

    if result and result.get("success"):
        st.divider()
        st.markdown("## Incident created")

        render_status(
            result.get("execution_output", {}).get("status")
        )

        st.markdown(f"### {result['incident_id']}")
        st.caption("Keep this incident ID for tracking.")

        out = result.get("execution_output", {})

        c1, c2, c3, c4 = st.columns(4)

        with c1:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">Route</div>'
                f'<div class="metric-value">{out.get("category", "—")}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        with c2:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">Department</div>'
                f'<div class="metric-value">{out.get("department", "—")}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        with c3:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">Location</div>'
                f'<div class="metric-value">{out.get("location") or "GPS attached"}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        with c4:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">Model</div>'
                f'<div class="metric-value">{result.get("model_used") or "—"}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        st.markdown("### Citizen response")
        st.info(result.get("final_response", ""))

        st.markdown("### Accountability")

        a1, a2, a3 = st.columns(3)

        accountability = result.get("accountability", {})

        with a1:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">Verification team</div>'
                f'<div class="metric-value">'
                f'{accountability.get("verification_team", "Authorized department")}'
                f'</div></div>',
                unsafe_allow_html=True,
            )

        with a2:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">Follow-up due</div>'
                f'<div class="metric-value">'
                f'{fmt_time(accountability.get("follow_up_due"))}'
                f'</div></div>',
                unsafe_allow_html=True,
            )

        with a3:
            st.markdown(
                f'<div class="metric-card">'
                f'<div class="metric-label">Incident status</div>'
                f'<div class="metric-value">'
                f'{status_label(out.get("status"))}'
                f'</div></div>',
                unsafe_allow_html=True,
            )

        st.info(
            "This prototype records the accountability workflow. "
            "It does not directly dispatch government personnel or place a real phone call."
        )


# ============================================================
# TRACK TAB
# ============================================================

with tab_track:
    st.markdown("## Track your incident")
    st.caption(
        "Enter the incident ID to see the current record, verification evidence "
        "and accountability history."
    )

    track_id = st.text_input(
        "Incident ID",
        value=st.session_state.last_incident_id,
        placeholder="Example: CIV-20260926-ABC123",
    ).strip().upper()

    b1, b2 = st.columns([1, 1])

    with b1:
        load_clicked = st.button(
            "Load incident",
            type="primary",
            use_container_width=True,
        )

    with b2:
        refresh_clicked = st.button(
            "Refresh current incident",
            use_container_width=True,
        )

    if load_clicked or refresh_clicked:
        if not track_id:
            st.warning("Enter an incident ID.")
        else:
            incident = agent.get_incident(track_id)

            if incident:
                st.session_state.last_incident_id = track_id
                st.session_state.tracked_incident = incident
                st.session_state.followup_notice = None
            else:
                st.session_state.tracked_incident = None
                st.error("Incident not found.")

    incident = st.session_state.get("tracked_incident")

    if incident:
        st.divider()

        render_incident_summary(incident)

        st.markdown("### What was reported?")

        # Use Streamlit's normal rendering for user text instead of injecting
        # report content into raw HTML.
        report_value = incident.get("report_text") or "Image-based report"
        safe_report = escape(str(report_value)).replace("\n", "<br>")
        st.markdown(
            f'<div class="card">{safe_report}</div>',
            unsafe_allow_html=True,
        )

        if incident.get("report_photo_path"):
            try:
                st.image(
                    incident["report_photo_path"],
                    caption="Citizen evidence",
                    use_container_width=True,
                )
            except Exception:
                st.caption("Citizen evidence is stored but could not be previewed.")

        if incident.get("latitude") is not None and incident.get("longitude") is not None:
            st.markdown("### Report location")
            accuracy_html = (
                f'<div class="small-muted" style="margin-top:8px;">Original browser accuracy: approximately {float(incident["gps_accuracy_m"]):.0f} m</div>'
                if incident.get("gps_accuracy_m") is not None else ""
            )
            st.markdown(
                f"""<div class="location-box">
                    <div style="font-weight:800;color:var(--ink);">Reported coordinates</div>
                    <div style="margin-top:8px;">Latitude: <code>{float(incident['latitude']):.6f}</code><br>Longitude: <code>{float(incident['longitude']):.6f}</code></div>
                    {accuracy_html}
                </div>""",
                unsafe_allow_html=True,
            )

        st.markdown("### Accountability timeline")
        render_timeline(incident)

        st.markdown("### Field verification")
        render_verifications(incident)

        st.markdown("### Follow-up record")
        render_followups(incident)

        st.markdown("### Record a follow-up")
        st.caption(
            "Demo workflow: this records an outcome in the database; "
            "it does not place a real phone call."
        )

        outcome = st.selectbox(
            "Outcome",
            [
                "Issue fixed",
                "Issue still broken / damaged again",
                "Citizen could not confirm",
            ],
            key=f"follow_outcome_{incident['incident_id']}",
        )

        notes = st.text_area(
            "Follow-up notes",
            placeholder="Example: Citizen confirmed the pothole was repaired.",
            key=f"follow_notes_{incident['incident_id']}",
        )

        if st.button(
            "Record follow-up",
            type="primary",
            key=f"record_followup_{incident['incident_id']}",
        ):
            ok, message = agent.record_follow_up_call(
                incident["incident_id"],
                outcome,
                notes,
            )

            if ok:
                refreshed = agent.get_incident(incident["incident_id"])
                st.session_state.tracked_incident = refreshed
                st.session_state.followup_notice = {
                    "incident_id": incident["incident_id"],
                    "message": message,
                    "outcome": outcome,
                    "recorded_at": datetime.now().astimezone().strftime(
                        "%d %b %Y • %I:%M %p"
                    ),
                }
                st.rerun()
            else:
                st.error(message)

        notice = st.session_state.get("followup_notice")

        if notice and notice["incident_id"] == incident["incident_id"]:
            st.success(f"✓ {notice['message']}")
            st.markdown(
                f"""
                <div class="card">
                    <div style="font-weight:800;">Follow-up saved</div>
                    <div class="small-muted">Outcome: {notice['outcome']}</div>
                    <div class="small-muted">Recorded: {notice['recorded_at']}</div>
                    <div style="margin-top:8px;">
                        The incident remains visible above as part of the accountability history.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


# ============================================================
# VERIFICATION TAB
# ============================================================

with tab_verify:
    st.markdown("## Authorized field verification")

    st.caption(
        "For an authorized team member or field verifier who has visited the "
        "reported location. Upload site evidence and record the outcome."
    )

    v_id = st.text_input(
        "Incident ID",
        value=st.session_state.last_incident_id,
        placeholder="CIV-20260926-ABC123",
        key="verify_incident_id",
    ).strip().upper()

    v_incident = agent.get_incident(v_id) if v_id else None

    if v_incident:
        render_incident_summary(v_incident)

        st.divider()

        verifier_name = st.text_input(
            "Verifier name",
            placeholder="Name of authorized field verifier",
        )

        verifier_department = st.selectbox(
            "Authorized department",
            AUTHORIZED_DEPARTMENTS,
        )

        verification_photo = st.file_uploader(
            "Site verification photo",
            type=["jpg", "jpeg", "png"],
            key=f"verification_photo_{v_id}",
            help="Photo taken by the authorized verifier at the reported site.",
        )

        if verification_photo:
            st.image(
                verification_photo,
                caption="Verification evidence",
                use_container_width=True,
            )

        st.markdown("### Verifier location")

        st.caption(
            f"If both report and verifier GPS are available, CivicAgent checks "
            f"a {VERIFICATION_RADIUS_METERS:.0f} m radius."
        )

        if st.session_state.location:
            verifier_location = st.session_state.location
            st.success("Current browser location ready for verification.")
        else:
            verifier_location = None

            if st.button(
                "📍 Share verifier's current location",
                key="verifier_location_button",
            ):
                ask_for_location()

        verification_outcome = st.selectbox(
            "Verification outcome",
            [
                "Issue fixed",
                "Issue still broken / damaged again",
                "Further departmental action required",
            ],
            key=f"verification_outcome_{v_id}",
        )

        verification_notes = st.text_area(
            "Verification notes",
            placeholder="What was observed at the site?",
            key=f"verification_notes_{v_id}",
        )

        if st.button(
            "Store Verification Evidence",
            type="primary",
            use_container_width=True,
            key=f"store_verification_{v_id}",
        ):
            if not verifier_name.strip():
                st.error("Enter the verifier name.")
            elif verification_photo is None:
                st.error("Upload the site verification photo.")
            else:
                ok, message = agent.record_verification(
                    incident_id=v_id,
                    verifier_name=verifier_name,
                    verifier_department=verifier_department,
                    verifier_latitude=(verifier_location or {}).get("latitude"),
                    verifier_longitude=(verifier_location or {}).get("longitude"),
                    photo=verification_photo,
                    outcome=verification_outcome,
                    notes=verification_notes,
                )

                if ok:
                    st.session_state.verification_notice = {
                        "incident_id": v_id,
                        "message": message,
                        "recorded_at": datetime.now().astimezone().strftime(
                            "%d %b %Y • %I:%M %p"
                        ),
                    }

                    st.session_state.last_incident_id = v_id
                    st.success(message)

                    # Reload immediately so the new status/evidence is visible.
                    refreshed = agent.get_incident(v_id)
                    if refreshed:
                        st.session_state.tracked_incident = refreshed

                    st.rerun()
                else:
                    st.error(message)

        notice = st.session_state.get("verification_notice")

        if notice and notice["incident_id"] == v_id:
            st.success(f"✓ {notice['message']}")
            st.caption(f"Recorded: {notice['recorded_at']}")

        st.divider()
        st.markdown("### Existing verification history")
        history_incident = agent.get_incident(v_id) or v_incident
        render_verifications(history_incident)

    elif v_id:
        st.warning("Enter a valid incident ID to load the verification workflow.")


# ============================================================
# ABOUT
# ============================================================

with tab_about:
    st.markdown("## How CivicAgent works")

    steps = [
        (
            "1",
            "Report",
            "Citizen describes the issue in natural language and can attach a photo and browser location.",
        ),
        (
            "2",
            "Understand",
            "Gemini interprets the report and selects one routing action.",
        ),
        (
            "3",
            "Route",
            "The case becomes emergency response, field maintenance or human review.",
        ),
        (
            "4",
            "Record",
            "An incident ID, evidence record and accountability schedule are created.",
        ),
        (
            "5",
            "Verify",
            "An authorized verifier can upload site evidence and record the outcome.",
        ),
        (
            "6",
            "Follow up",
            "A follow-up can resolve the case or reopen it when the issue remains.",
        ),
    ]

    for number, title, description in steps:
        st.markdown(
            f"""
            <div class="card">
                <div style="display:flex;gap:15px;align-items:flex-start;">
                    <div style="font-size:24px;font-weight:900;color:#C93535;">{number}</div>
                    <div>
                        <div style="font-size:18px;font-weight:800;">{title}</div>
                        <div class="small-muted">{description}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("### Languages")
    st.write(
        "CivicAgent accepts English plus the 22 languages listed in the "
        "report-language selector. The routing layer is designed for multilingual "
        "citizen reports."
    )

    st.markdown("### Accountability loop")
    st.info(
        "Citizen report → AI understanding → department routing → incident ID → "
        "field verification → follow-up → resolution or reopening."
    )

    st.markdown("### Prototype boundaries")
    st.info(
        "CivicAgent is a hackathon prototype. It does not claim authenticated "
        "government dispatch, real emergency services, real phone calls, or "
        "production-grade identity verification."
    )

    st.markdown("### Citizen trust layer")
    st.info(
        "CivicPass provides a fast verified app account using a mobile number and PIN, "
        "plus basic report-rate limits to reduce anonymous spam. It is not government identity verification. "
        "A production deployment could replace this layer with an official OIDC/DigiLocker integration after approval and credentials are configured."
    )

    st.markdown("### Technical stack")
    st.write(
        "Streamlit frontend • Gemini API/function calling • SQLite incident database • "
        "browser GPS snapshot • local image evidence storage"
    )


