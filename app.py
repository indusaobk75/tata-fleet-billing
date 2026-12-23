import io
import json
import time
import pandas as pd
import streamlit as st
import gspread
from google.oauth2.service_account import Credentials

try:
    from PIL import Image, ImageDraw
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from worker_attendance import (
    WORKER_MASTER_COLS, MUSTER_ROLL_COLS, ADVANCE_LOG_COLS,
    TATA_FORM_XVI_COLS, TATA_COMPLIANCE_COLS, WAGE_MASTER_COLS,
    PPE_POLICY_COLS, PPE_ISSUE_COLS, STATUTORY_CONFIG_COLS,
    BASE_DIVISIONS, render_attendance_module
)
from tata_billing import render_billing_module
from fuel_and_audit import (
    ATTENDANCE_AUDIT_COLS, FUEL_FLEET_COLS, FUEL_ISSUE_COLS,
    FUEL_STOCK_COLS, FUEL_RECOVERY_COLS, render_fuel_module
)
from pf_compliance import PF_ACTIVE_MEMBERS_COLS, render_pf_module

st.set_page_config(
    page_title="M/s INDU SAO | Enterprise Site ERP",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ----------------- 0. MASTER CONFIGURATION -----------------
DEFAULT_ADMIN_USER = "admin"
DEFAULT_ADMIN_PASS = "Admin@2026"
DEFAULT_ADMIN_NAME = "Indu Sao (Proprietor)"

COMPANY_HEADER = {
    "NAME": "M/s INDU SAO",
    "GST": "GST No. 20AUOPK2982K1ZC",
    "VENDOR": "Vendor Code - 47",
    "ISO": "ISO Certified Company 45001:2018"
}

SHEET_NAME = st.secrets.get("spreadsheet_name", st.secrets.get("test_spreadsheet_name", "Tata_Steel_Fleet_DB"))

USER_COLUMNS = [
    "Username", "Password", "Full_Name", "Role", "Allowed_Tabs", "Allowed_Division",
    "Status", "Contact_No", "Emergency_Contact", "Photo_Base64"
]

MEDIA_STORE_COLS = ["Ref_ID", "Photo_Base64"]


# ----------------- 1. GOOGLE SHEETS ENGINE (FAST CACHE + MEDIA STORE) -----------------
@st.cache_resource
def get_gspread_client():
    scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    if "gcp_json_raw" in st.secrets:
        creds_info = json.loads(st.secrets["gcp_json_raw"])
    elif "gcp_service_account" in st.secrets:
        creds_info = dict(st.secrets["gcp_service_account"])
    else:
        raise KeyError("Service account configuration missing from secrets.")
    credentials = Credentials.from_service_account_info(creds_info, scopes=scopes)
    return gspread.authorize(credentials)


@st.cache_data(ttl=180, show_spinner=False)
def load_sheet_df(worksheet_name):
    schema_map = {
        "worker_master": WORKER_MASTER_COLS,
        "muster_roll": MUSTER_ROLL_COLS,
        "worker_advances": ADVANCE_LOG_COLS,
        "tata_form_xvi": TATA_FORM_XVI_COLS,
        "tata_form_xvii": TATA_COMPLIANCE_COLS,
        "app_users": USER_COLUMNS,
        "wage_rate_master": WAGE_MASTER_COLS,
        "statutory_config": STATUTORY_CONFIG_COLS,
        "ppe_policy_master": PPE_POLICY_COLS,
        "ppe_issue_log": PPE_ISSUE_COLS,
        "fuel_fleet_master": FUEL_FLEET_COLS,
        "fuel_issue_log": FUEL_ISSUE_COLS,
        "fuel_stock_log": FUEL_STOCK_COLS,
        "fuel_recovery_log": FUEL_RECOVERY_COLS,
        "attendance_audit_log": ATTENDANCE_AUDIT_COLS,
        "media_store": MEDIA_STORE_COLS,
        "pf_active_members": PF_ACTIVE_MEMBERS_COLS
    }
    expected_cols = schema_map.get(worksheet_name, [])

    for attempt in range(3):
        try:
            gc = get_gspread_client()
            sh = gc.open(SHEET_NAME)
            ws = sh.worksheet(worksheet_name)
            data = ws.get_all_values()
            if not data:
                return pd.DataFrame()
            df = pd.DataFrame(data[1:], columns=data[0])
            for col in expected_cols:
                if col not in df.columns:
                    df[col] = ""
            return df
        except Exception as e:
            if "429" in str(e):
                time.sleep(1.5 * (attempt + 1))
                continue
            return pd.DataFrame(columns=expected_cols)
    return pd.DataFrame(columns=expected_cols)


def save_sheet_df(worksheet_name, df):
    if df is None:
        return False
    df_to_save = df.copy()
    temp_drop = [c for c in df_to_save.columns if "parsed_dt" in str(c).lower() or str(c).startswith("_")]
    if temp_drop:
        df_to_save = df_to_save.drop(columns=temp_drop)

    for col in ["Bank_Account_No", "Contact_No", "Govt_ID_Ref", "UAN_No", "UAN"]:
        if col in df_to_save.columns:
            df_to_save[col] = df_to_save[col].astype(str).apply(
                lambda x: f"'{x}" if x.startswith("0") and x.isdigit() else x
            )

    prepared_values = [[str(c) for c in df_to_save.columns.tolist()]]
    for row in df_to_save.values.tolist():
        prepared_values.append([str(c).strip() if pd.notna(c) and c is not None else "" for c in row])

    for attempt in range(3):
        try:
            gc = get_gspread_client()
            sh = gc.open(SHEET_NAME)
            try:
                ws = sh.worksheet(worksheet_name)
            except gspread.exceptions.WorksheetNotFound:
                ws = sh.add_worksheet(title=worksheet_name, rows="100", cols="25")
            ws.resize(rows=max(2, len(prepared_values)), cols=max(2, len(prepared_values[0])))
            ws.update(prepared_values, value_input_option="RAW")
            load_sheet_df.clear()
            return True
        except Exception as e:
            if "429" in str(e):
                time.sleep(1.5 * (attempt + 1))
                continue
            st.error(f"Error persisting to {worksheet_name}: {e}")
            return False
    return False


@st.cache_data(ttl=600, show_spinner=False)
def load_media_photo(ref_id):
    """Fetches a single photo on-demand from media_store without bloating main operational tables."""
    ref_clean = str(ref_id).strip()
    if not ref_clean:
        return ""
    media_df = load_sheet_df("media_store")
    if media_df.empty or "Ref_ID" not in media_df.columns:
        return ""
    hit = media_df[media_df["Ref_ID"].astype(str).str.strip() == ref_clean]
    if not hit.empty:
        return str(hit.iloc[-1].get("Photo_Base64", "")).strip()
    return ""


def save_media_photo(ref_id, b64_str):
    """Stores or updates a photo in the dedicated media_store worksheet."""
    ref_clean = str(ref_id).strip()
    if not ref_clean or not b64_str:
        return False
    media_df = load_sheet_df("media_store")
    if not media_df.empty and "Ref_ID" in media_df.columns:
        media_df = media_df[media_df["Ref_ID"].astype(str).str.strip() != ref_clean]
    new_m = pd.DataFrame([{"Ref_ID": ref_clean, "Photo_Base64": str(b64_str).strip()}])
    upd_m = pd.concat([media_df, new_m], ignore_index=True)
    ok = save_sheet_df("media_store", upd_m[MEDIA_STORE_COLS])
    if ok:
        load_media_photo.clear()
    return ok


def get_effective_admin_password(users_df):
    if not users_df.empty and "Username" in users_df.columns:
        adm_match = users_df[users_df["Username"].astype(str).str.strip().str.lower() == DEFAULT_ADMIN_USER.lower()]
        if not adm_match.empty:
            saved_p = str(adm_match.iloc[0].get("Password", "")).strip()
            if saved_p:
                return saved_p
    return str(st.secrets.get("app_password", DEFAULT_ADMIN_PASS)).strip()


def get_all_known_divisions():
    """Combines base departments with any custom departments created in worker_master."""
    divs = list(BASE_DIVISIONS)
    try:
        wm = load_sheet_df("worker_master")
        if wm is not None and not wm.empty and "Division" in wm.columns:
            for d in wm["Division"].astype(str).unique().tolist():
                dc = d.strip()
                if dc and dc.lower() != "nan" and dc not in divs:
                    divs.append(dc)
    except Exception:
        pass
    return divs


# ----------------- 2. SHARED BRANDING & LETTERHEAD HELPERS -----------------
def build_exact_indu_sao_oval_logo_stream():
    if not PIL_AVAILABLE:
        return None
    W, H = 660, 450
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.ellipse([12, 10, W - 12, H - 10], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=14)
    navy, black, white = (12, 24, 108, 255), (10, 10, 10, 255), (255, 255, 255, 255)

    draw.polygon([(175, 285), (175, 185), (235, 148), (235, 285)], fill=navy)
    draw.polygon([(248, 285), (248, 140), (315, 98), (315, 285)], fill=navy)
    draw.polygon([(275, 285), (275, 182), (315, 158), (315, 285)], fill=white)
    draw.polygon([(328, 285), (328, 90), (398, 46), (398, 285)], fill=navy)

    draw.rectangle([414, 56, 423, 285], fill=black)
    draw.rectangle([438, 76, 447, 285], fill=black)
    draw.rectangle([462, 96, 471, 285], fill=black)
    draw.polygon([(308, 255), (378, 290), (308, 290)], fill=navy)

    draw.pieslice([145, 282, 515, 392], start=95, end=255, fill=navy)
    draw.pieslice([198, 294, 485, 366], start=90, end=265, fill=white)
    draw.rectangle([312, 326, 362, 388], fill=navy)
    draw.ellipse([312, 302, 362, 320], fill=navy)

    draw.pieslice([185, 305, 535, 422], start=335, end=105, fill=black)
    draw.pieslice([175, 312, 475, 398], start=330, end=110, fill=white)
    draw.rectangle([312, 326, 362, 388], fill=navy)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def draw_indu_sao_letterhead(pdf):
    pdf.set_fill_color(46, 125, 50)
    pdf.polygon([(0, 47), (210, 36), (210, 39.5), (0, 50.5)], style="F")
    pdf.set_fill_color(244, 180, 0)
    pdf.polygon([(0, 43.5), (210, 32.5), (210, 36), (0, 47)], style="F")
    pdf.set_fill_color(56, 163, 241)
    pdf.polygon([(0, 0), (210, 0), (210, 32.5), (0, 43.5)], style="F")

    logo_stream = build_exact_indu_sao_oval_logo_stream()
    if logo_stream:
        pdf.image(logo_stream, x=7.5, y=3.0, w=48.0, h=32.5)

    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_xy(7, 36.5)
    pdf.cell(54, 4, "ISO Certified Company 45001:2018", align="L")

    pdf.set_xy(64, 4.5)
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(138, 8, "M/s INDU SAO", ln=True)

    pdf.set_font("Helvetica", "B", 8.5)
    for line in [
        "Office Address: Sondiha, Chainpur, Dist Ramgarh, (Jharkhand)",
        "Pin No. 829134   Call 9234779896, 9661152652",
        "Email: indusao_bk@yahoo.com",
        "GST No. 20AUOPK2982K1ZC",
        "Vendor Code - 47"
    ]:
        pdf.set_x(64)
        pdf.cell(138, 4.2, line, ln=True)


# ----------------- 3. WORKSPACES & RBAC -----------------
TAB_REGISTRY = {
    "➕ Employee Enrolment": "Attendance",
    "📋 Employee Master Register": "Attendance",
    "⚖️ Statutory Wage Rates": "Attendance",
    "Daily Muster Roll (Field Attendance)": "Attendance",
    "Monthly Attendance Matrix": "Attendance",
    "🦺 PPE & Safety Gear Issue": "Attendance",
    "Advance & Expense Register": "Attendance",
    "Monthly Wages & Payout Summary": "Attendance",

    "🏛️ PF & EPF Compliance": "PF",

    "Daily Logsheet Entry": "Billing",
    "Monthly Statement & Abstract": "Billing",
    "Locked RA Bills Repository": "Billing",
    "Delivery Order (DO) Contract Management": "Billing",
    "Vehicle Fleet Master Mapping": "Billing",
    "Commercial Rate Master": "Billing",

    "Daily Diesel Issue Slip": "Fuel",
    "Fleet Fuel Benchmark Master": "Fuel",
    "Theft & Pilferage Audit": "Fuel"
}

TAB_DISPLAY_LABELS = {
    "➕ Employee Enrolment": "Worker Attendance → Employee Enrolment",
    "📋 Employee Master Register": "Worker Attendance → Master Register & ID Cards",
    "⚖️ Statutory Wage Rates": "Worker Attendance → Statutory Wage Rates",
    "Daily Muster Roll (Field Attendance)": "Worker Attendance → Daily Field Muster Roll",
    "Monthly Attendance Matrix": "Worker Attendance → Monthly Attendance Matrix",
    "🦺 PPE & Safety Gear Issue": "Worker Attendance → PPE & Safety Gear Issue",
    "Advance & Expense Register": "Worker Attendance → Advance & Expenses",
    "Monthly Wages & Payout Summary": "Worker Attendance → Wages, Slips & Bank Letters",

    "🏛️ PF & EPF Compliance": "PF & EPF Compliance → UAN Auto-Map & ECR Generator",

    "Daily Logsheet Entry": "Tata Steel Billing → Daily Logsheet Entry",
    "Monthly Statement & Abstract": "Tata Steel Billing → Monthly Abstract",
    "Locked RA Bills Repository": "Tata Steel Billing → Locked RA Bills",
    "Delivery Order (DO) Contract Management": "Tata Steel Billing → DO Contracts",
    "Vehicle Fleet Master Mapping": "Tata Steel Billing → Fleet Vehicle Mapping",
    "Commercial Rate Master": "Tata Steel Billing → Commercial Rate Master",

    "Daily Diesel Issue Slip": "Site Fuel Record → Daily Fuel & Bowser Slip",
    "Fleet Fuel Benchmark Master": "Site Fuel Record → Vehicle Fuel Benchmark",
    "Theft & Pilferage Audit": "Site Fuel Record → Variance Audit & Recovery"
}

WORKSPACES_TREE = [
    {
        "id": "Attendance", "icon": "👷", "title": "Worker Attendance",
        "submenus": [
            ("Employee Enrolment", "➕ Employee Enrolment"),
            ("Master Register & ID Cards", "📋 Employee Master Register"),
            ("Statutory Wage Rates", "⚖️ Statutory Wage Rates"),
            ("Daily Field Muster Roll", "Daily Muster Roll (Field Attendance)"),
            ("Monthly Attendance Matrix", "Monthly Attendance Matrix"),
            ("PPE & Safety Gear Issue", "🦺 PPE & Safety Gear Issue"),
            ("Advance & Expenses", "Advance & Expense Register"),
            ("Wages, Slips & Bank Letters", "Monthly Wages & Payout Summary")
        ]
    },
    {
        "id": "PF", "icon": "🏛️", "title": "PF & EPF Compliance",
        "submenus": [
            ("UAN Auto-Map & ECR", "🏛️ PF & EPF Compliance")
        ]
    },
    {
        "id": "Billing", "icon": "📑", "title": "Tata Steel Billing",
        "submenus": [
            ("Daily Logsheet Entry", "Daily Logsheet Entry"),
            ("Monthly Abstract", "Monthly Statement & Abstract"),
            ("Locked RA Bills", "Locked RA Bills Repository"),
            ("DO Contracts", "Delivery Order (DO) Contract Management"),
            ("Fleet Vehicle Mapping", "Vehicle Fleet Master Mapping"),
            ("Commercial Rate Master", "Commercial Rate Master")
        ]
    },
    {
        "id": "Fuel", "icon": "⛽", "title": "Site Fuel Record",
        "submenus": [
            ("Daily Fuel & Bowser Slip", "Daily Diesel Issue Slip"),
            ("Vehicle Fuel Benchmark", "Fleet Fuel Benchmark Master"),
            ("Variance Audit & Recovery", "Theft & Pilferage Audit")
        ]
    }
]

INDU_SAO_SVG_LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 120" style="width: 36px; height: 26px;"><ellipse cx="80" cy="60" rx="76" ry="56" fill="#ffffff" stroke="#1e293b" stroke-width="5"/><polygon points="54,90 54,42 70,30 70,90" fill="#1e293b"/><polygon points="76,90 76,22 92,12 92,90" fill="#3730a3"/><rect x="98" y="24" width="4" height="66" fill="#64748b"/><rect x="105" y="32" width="4" height="58" fill="#64748b"/><path d="M 32,76 C 50,98 112,98 128,78 C 114,90 58,90 32,76 Z" fill="#1e293b"/><circle cx="80" cy="74" r="5" fill="#3730a3"/></svg>"""

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important; }
    .stApp { background-color: #ffffff; }
    .block-container { padding-top: 3.2rem !important; padding-bottom: 2.5rem !important; padding-left: 2.0rem !important; padding-right: 2.0rem !important; max-width: 100% !important; }
    section[data-testid="stSidebar"][aria-expanded="true"] { background-color: #f8fafc !important; border-right: 1px solid #e2e8f0 !important; width: 275px !important; min-width: 275px !important; }
    section[data-testid="stSidebar"][aria-expanded="false"] { width: 0px !important; min-width: 0px !important; margin-left: -275px !important; }
    section[data-testid="stSidebar"] div.stButton > button[kind="secondary"] { width: 100% !important; min-height: 38px !important; text-align: left !important; justify-content: flex-start !important; background-color: transparent !important; border: none !important; box-shadow: none !important; font-size: 0.88rem !important; font-weight: 700 !important; color: #0f172a !important; }
    section[data-testid="stSidebar"] div.stButton > button[kind="tertiary"] { min-height: 33px !important; text-align: left !important; justify-content: flex-start !important; background-color: transparent !important; border: none !important; border-left: 2px solid #cbd5e1 !important; margin-left: 14px !important; width: calc(100% - 14px) !important; font-size: 0.82rem !important; color: #475569 !important; }
    section[data-testid="stSidebar"] div.stButton > button[kind="primary"] { width: calc(100% - 14px) !important; min-height: 34px !important; text-align: left !important; justify-content: flex-start !important; background-color: #e0e7ff !important; color: #1e3a8a !important; border: none !important; border-left: 3px solid #4f46e5 !important; border-radius: 0px 16px 16px 0px !important; margin-left: 14px !important; font-size: 0.83rem !important; font-weight: 600 !important; }
    div.stMain div.stButton > button[kind="primary"], div.stFormSubmitButton > button[kind="primary"], div.stDownloadButton > button[kind="primary"] { background-color: #1e293b !important; color: #ffffff !important; border: 1px solid #1e293b !important; border-radius: 8px !important; }
    .top-user-avatar { width: 32px; height: 32px; border-radius: 50%; background: #3730a3; display: flex; align-items: center; justify-content: center; font-weight: 600; font-size: 0.78rem; color: white; }
    .status-badge { display: inline-block; padding: 1px 6px; border-radius: 9999px; font-size: 0.60rem; font-weight: 600; text-transform: uppercase; }
    .status-admin { background-color: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }
    .status-user { background-color: #eef2ff; color: #3730a3; border: 1px solid #c7d2fe; }
</style>
""", unsafe_allow_html=True)


# ----------------- 4. AUTHENTICATION & SESSION -----------------
def init_session():
    defaults = {
        "user_authenticated": False, "current_user": None, "current_name": None,
        "current_role": None, "allowed_tabs": [], "allowed_division": "All Divisions",
        "active_workspace": "Attendance", "active_subtab": "Daily Muster Roll (Field Attendance)",
        "selected_worker_card_id": None
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


init_session()


def parse_user_allowed_tabs(raw_tabs_str, user_role):
    if str(user_role).strip().upper() == "ADMIN":
        return list(TAB_REGISTRY.keys())
    raw = str(raw_tabs_str or "").strip()
    if raw.upper() == "ALL":
        return list(TAB_REGISTRY.keys())
    return [t.strip() for t in raw.split(",") if t.strip() in TAB_REGISTRY]


def login_screen():
    _, c2, _ = st.columns([1, 1.2, 1])
    with c2:
        st.markdown("<div style='height: 40px;'></div>", unsafe_allow_html=True)
        st.markdown(f"<div style='text-align: center; margin-bottom: 24px;'>{INDU_SAO_SVG_LOGO}<h2 style='margin: 8px 0 0 0; color: #0f172a;'>{COMPANY_HEADER['NAME']}</h2><div style='font-size: 0.82rem; color: #64748b;'>{COMPANY_HEADER['GST']} | {COMPANY_HEADER['VENDOR']}</div></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("##### Sign in to Workspace")
            username = st.text_input("Username").strip()
            password = st.text_input("Password", type="password").strip()
            if st.button("Continue →", use_container_width=True, type="primary"):
                u_lower = username.lower()
                users_df = load_sheet_df("app_users")
                master_pass = get_effective_admin_password(users_df)

                if u_lower == DEFAULT_ADMIN_USER.lower() and password == master_pass:
                    all_tabs = list(TAB_REGISTRY.keys())
                    st.session_state.update({
                        "user_authenticated": True, "current_user": DEFAULT_ADMIN_USER,
                        "current_name": DEFAULT_ADMIN_NAME, "current_role": "ADMIN",
                        "allowed_tabs": all_tabs, "allowed_division": "All Divisions",
                        "active_workspace": "Attendance", "active_subtab": "Daily Muster Roll (Field Attendance)"
                    })
                    st.rerun()

                if not users_df.empty and "Username" in users_df.columns:
                    users_df["_u_clean"] = users_df["Username"].astype(str).str.strip().str.lower()
                    u_match = users_df[users_df["_u_clean"] == u_lower]
                    if not u_match.empty:
                        u_row = u_match.iloc[0]
                        if str(u_row.get("Status", "ACTIVE")).strip().upper() == "ACTIVE" and password == str(u_row.get("Password", "")).strip():
                            u_role = str(u_row.get("Role", "USER")).strip().upper()
                            permitted = parse_user_allowed_tabs(u_row.get("Allowed_Tabs", ""), u_role)
                            raw_div_perm = str(u_row.get("Allowed_Division", "All Divisions")).strip()
                            if u_role == "ADMIN" or not raw_div_perm or "all divisions" in raw_div_perm.lower():
                                div_perm = "All Divisions"
                            else:
                                div_perm = raw_div_perm

                            first_tab = permitted[0] if permitted else ""
                            first_ws = TAB_REGISTRY.get(first_tab, "") if first_tab else ""

                            st.session_state.update({
                                "user_authenticated": True, "current_user": str(u_row["Username"]),
                                "current_name": str(u_row.get("Full_Name", username)).strip() or username,
                                "current_role": u_role, "allowed_tabs": permitted, "allowed_division": div_perm,
                                "active_subtab": first_tab, "active_workspace": first_ws
                            })
                            st.rerun()
                st.error("Invalid credentials or inactive account.")


if not st.session_state.user_authenticated:
    login_screen()
    st.stop()


# ----------------- 5. SIDEBAR & TOP HEADER -----------------
is_admin_session = (str(st.session_state.current_role).upper() == "ADMIN")
effective_allowed_tabs = list(TAB_REGISTRY.keys()) if is_admin_session else [t for t in st.session_state.allowed_tabs if t in TAB_REGISTRY]

with st.sidebar:
    st.markdown(f"<div style='display: flex; align-items: center; gap: 10px; padding: 2px 4px 12px 4px; margin-bottom: 6px; border-bottom: 1px solid #e2e8f0;'>{INDU_SAO_SVG_LOGO}<div><div style='font-size: 0.94rem; font-weight: 700; color: #0f172a;'>{COMPANY_HEADER['NAME']}</div><div style='font-size: 0.68rem; color: #64748b;'>West Bokaro • ID47</div></div></div>", unsafe_allow_html=True)

    for ws in WORKSPACES_TREE:
        ws_id = ws["id"]
        permitted_submenus = [(d, k) for d, k in ws["submenus"] if is_admin_session or k in effective_allowed_tabs]
        if not permitted_submenus:
            continue

        is_open = (st.session_state.active_workspace == ws_id)
        chevron = "▾" if is_open else "▸"
        if st.button(f"{chevron}  {ws['icon']}  {ws['title']}", key=f"nav_ws_{ws_id}", use_container_width=True, type="secondary"):
            st.session_state.active_workspace = ws_id
            st.session_state.selected_worker_card_id = None
            if permitted_submenus and st.session_state.active_subtab not in [s[1] for s in permitted_submenus]:
                st.session_state.active_subtab = permitted_submenus[0][1]
            st.rerun()

        if is_open:
            for disp_name, reg_key in permitted_submenus:
                is_sub_active = (st.session_state.active_subtab == reg_key)
                if st.button(disp_name, key=f"nav_sub_{reg_key}", use_container_width=True, type="primary" if is_sub_active else "tertiary"):
                    st.session_state.active_subtab = reg_key
                    st.session_state.selected_worker_card_id = None
                    st.rerun()

    if is_admin_session:
        st.markdown("<hr style='margin: 8px 0; border-top: 1px solid #e2e8f0;' />", unsafe_allow_html=True)
        is_adm = (st.session_state.active_workspace == "Admin")
        if st.button(f"{'▾' if is_adm else '▸'}  ⚙️  Access & Settings", key="nav_ws_admin", use_container_width=True, type="secondary"):
            st.session_state.active_workspace = "Admin"
            st.session_state.active_subtab = "User Accounts & RBAC"
            st.rerun()
        if is_adm:
            if st.button("User Permissions & Password", key="nav_sub_rbac", use_container_width=True, type="primary"):
                st.session_state.active_subtab = "User Accounts & RBAC"
                st.rerun()

user_display_name = st.session_state.get("current_name") or st.session_state.get("current_user") or "User"
initials = "".join([p[0] for p in str(user_display_name).split()[:2] if p]).upper() or "US"
badge_class = "status-admin" if is_admin_session else "status-user"
raw_div_disp = str(st.session_state.allowed_division or "All Divisions")
div_badge = f" • {raw_div_disp}" if raw_div_disp != "All Divisions" else ""

h1, h2, h3 = st.columns([2.8, 1.5, 0.8], gap="small")
with h1:
    ws_map = {
        "Attendance": "Worker Attendance",
        "PF": "PF & EPF Compliance",
        "Billing": "Tata Steel Billing",
        "Fuel": "Site Fuel Record",
        "Admin": "Administration"
    }
    crumb_ws = ws_map.get(st.session_state.active_workspace, "Workspace")
    crumb_sub = st.session_state.active_subtab or "Access Pending"
    st.markdown(f"<div style='display: flex; align-items: center; gap: 8px; height: 34px;'><span style='font-size: 0.84rem; color: #64748b;'>{crumb_ws}</span><span style='color: #cbd5e1;'>/</span><span style='font-size: 0.86rem; color: #0f172a; font-weight: 600;'>{crumb_sub}</span></div>", unsafe_allow_html=True)
with h2:
    st.markdown(f"<div style='display: flex; align-items: center; justify-content: flex-end; gap: 8px; height: 34px;'><div class='top-user-avatar'>{initials}</div><div style='line-height: 1.15;'><div style='font-weight: 600; font-size: 0.8rem; color: #0f172a;'>{user_display_name}</div><span class='status-badge {badge_class}'>{st.session_state.current_role}{div_badge}</span></div></div>", unsafe_allow_html=True)
with h3:
    if st.button("Sign Out", use_container_width=True, key="hdr_out", type="secondary"):
        st.session_state.user_authenticated = False
        st.rerun()

st.markdown("<hr style='margin-top: 10px; margin-bottom: 18px; border-top: 1px solid #f1f5f9;' />", unsafe_allow_html=True)


# ----------------- 6. MODULE DISPATCHER (WITH STRICT RBAC GUARDRAIL) -----------------
current_view = st.session_state.active_subtab

if not is_admin_session:
    if not effective_allowed_tabs:
        st.warning("⚠️ **No Workspace Tabs Assigned:** Your user account currently has zero permitted menus. Please ask the Administrator to assign your workspace tabs under **Access & Settings → User Permissions & Password**.")
        st.stop()
    if current_view not in effective_allowed_tabs:
        current_view = effective_allowed_tabs[0]
        st.session_state.active_subtab = current_view
        st.session_state.active_workspace = TAB_REGISTRY.get(current_view, "Attendance")

mod_type = TAB_REGISTRY.get(current_view)

if mod_type == "Attendance":
    render_attendance_module(
        current_view, load_sheet_df, save_sheet_df,
        st.session_state.current_user, user_display_name, st.session_state.current_role,
        draw_indu_sao_letterhead, build_exact_indu_sao_oval_logo_stream,
        allowed_division=st.session_state.allowed_division,
        load_media_fn=load_media_photo, save_media_fn=save_media_photo
    )
elif mod_type == "PF":
    render_pf_module(
        load_sheet_df, save_sheet_df,
        st.session_state.current_user, user_display_name, st.session_state.current_role,
        allowed_division=st.session_state.allowed_division
    )
elif mod_type == "Billing":
    render_billing_module(current_view, load_sheet_df, save_sheet_df)
elif mod_type == "Fuel":
    render_fuel_module(
        current_view, load_sheet_df, save_sheet_df,
        st.session_state.current_user, st.session_state.current_role, draw_indu_sao_letterhead,
        load_media_fn=load_media_photo, save_media_fn=save_media_photo
    )
elif current_view == "User Accounts & RBAC" and is_admin_session:
    st.markdown("#### User Accounts, Multi-Division Permissions & Admin Security")
    col_u1, col_u2 = st.columns([1.15, 1.85], gap="large")

    with col_u1:
        with st.container(border=True):
            st.markdown("###### 🔑 Change Master Admin Password")
            with st.form("change_admin_pass_form", clear_on_submit=True):
                cur_adm_p = st.text_input("Current Admin Password", type="password").strip()
                new_adm_p1 = st.text_input("New Admin Password", type="password").strip()
                new_adm_p2 = st.text_input("Confirm New Password", type="password").strip()
                if st.form_submit_button("Update Admin Password", type="primary", use_container_width=True):
                    users_df = load_sheet_df("app_users")
                    actual_cur_p = get_effective_admin_password(users_df)
                    if cur_adm_p != actual_cur_p:
                        st.error("Current Admin Password is incorrect.")
                    elif len(new_adm_p1) < 6:
                        st.error("New password must be at least 6 characters long.")
                    elif new_adm_p1 != new_adm_p2:
                        st.error("New password and confirmation do not match.")
                    else:
                        if not users_df.empty and "Username" in users_df.columns:
                            users_df = users_df[users_df["Username"].astype(str).str.strip().str.lower() != DEFAULT_ADMIN_USER.lower()]
                        adm_row = pd.DataFrame([{
                            "Username": DEFAULT_ADMIN_USER, "Password": new_adm_p1, "Full_Name": DEFAULT_ADMIN_NAME,
                            "Role": "ADMIN", "Allowed_Tabs": "ALL", "Allowed_Division": "All Divisions",
                            "Status": "ACTIVE", "Contact_No": "", "Emergency_Contact": "", "Photo_Base64": ""
                        }])
                        if save_sheet_df("app_users", pd.concat([adm_row, users_df], ignore_index=True)[USER_COLUMNS]):
                            st.success("Master Admin Password updated! Use the new password on your next login.")

        st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("###### Provision / Update User")
            users_df_cur = load_sheet_df("app_users")
            all_divs_avail = get_all_known_divisions()

            existing_non_adm = {}
            if not users_df_cur.empty and "Username" in users_df_cur.columns:
                for _, ur in users_df_cur.iterrows():
                    un_str = str(ur.get("Username", "")).strip()
                    if un_str and un_str.lower() != DEFAULT_ADMIN_USER.lower():
                        existing_non_adm[f"{un_str} ({ur.get('Full_Name', '')})"] = ur

            load_choice = st.selectbox(
                "Load Existing User to Edit (or leave as Create New)",
                options=["➕ Create New User"] + list(existing_non_adm.keys()),
                key="rbac_load_existing_sel"
            )

            prefill = existing_non_adm.get(load_choice) if load_choice != "➕ Create New User" else None
            def_uname = str(prefill.get("Username", "")).strip() if prefill is not None else ""
            def_pass = str(prefill.get("Password", "")).strip() if prefill is not None else ""
            def_fname = str(prefill.get("Full_Name", "")).strip() if prefill is not None else ""
            def_contact = str(prefill.get("Contact_No", "")).strip() if prefill is not None else ""
            def_role = str(prefill.get("Role", "USER")).strip().upper() if prefill is not None else "USER"
            if def_role not in ["USER", "ADMIN"]:
                def_role = "USER"
            def_status = str(prefill.get("Status", "ACTIVE")).strip().upper() if prefill is not None else "ACTIVE"
            if def_status not in ["ACTIVE", "INACTIVE"]:
                def_status = "ACTIVE"

            def_divs = []
            if prefill is not None:
                raw_d = str(prefill.get("Allowed_Division", "")).strip()
                if raw_d and "all divisions" not in raw_d.lower():
                    def_divs = [d.strip() for d in raw_d.split(",") if d.strip() in all_divs_avail]

            def_tabs = parse_user_allowed_tabs(prefill.get("Allowed_Tabs", ""), "USER") if prefill is not None else []

            new_username = st.text_input("Username", value=def_uname, key=f"rbac_un_{load_choice}").strip()
            new_password = st.text_input("Password", value=def_pass, type="password", key=f"rbac_pw_{load_choice}").strip()
            new_name = st.text_input("Full Name", value=def_fname, key=f"rbac_fn_{load_choice}").strip()
            new_contact = st.text_input("Contact Number", value=def_contact, key=f"rbac_cn_{load_choice}").strip()

            fc1, fc2 = st.columns(2)
            new_role = fc1.selectbox("Role", ["USER", "ADMIN"], index=0 if def_role == "USER" else 1, key=f"rbac_rl_{load_choice}")
            new_status = fc2.selectbox("Status", ["ACTIVE", "INACTIVE"], index=0 if def_status == "ACTIVE" else 1, key=f"rbac_st_{load_choice}")

            selected_divs = st.multiselect(
                "Allowed Workforce Divisions / Departments (Leave empty for ALL)",
                options=all_divs_avail,
                default=def_divs,
                disabled=(new_role == "ADMIN"),
                placeholder="All Divisions (or select specific departments)...",
                key=f"rbac_dv_{load_choice}"
            )

            all_tab_keys = list(TAB_REGISTRY.keys())
            if new_role == "ADMIN":
                st.info("🔓 **ADMIN Role** automatically gets full access to all workspaces, menus, and departments.")
                selected_permissions = all_tab_keys
            else:
                selected_permissions = st.multiselect(
                    "Allowed Workspace Menus / Tabs (Required — Select 1 or more)",
                    options=all_tab_keys,
                    default=def_tabs,
                    format_func=lambda k: TAB_DISPLAY_LABELS.get(k, k),
                    placeholder="Choose exact tabs this user can access...",
                    key=f"rbac_tb_{load_choice}"
                )

            if st.button("💾 Save User Account", use_container_width=True, type="primary", key="rbac_save_user_btn"):
                if not new_username or not new_password:
                    st.error("Username and password are required.")
                elif new_username.lower() == DEFAULT_ADMIN_USER.lower():
                    st.warning("Use the 'Change Master Admin Password' section above to update the main admin account.")
                elif new_role == "USER" and len(selected_permissions) == 0:
                    st.error("❌ Please select at least one Allowed Workspace Menu / Tab for this USER account before saving.")
                else:
                    users_df = load_sheet_df("app_users")
                    users_df["_u_chk"] = users_df["Username"].astype(str).str.strip().str.lower()
                    has_admin = not users_df[users_df["_u_chk"] == DEFAULT_ADMIN_USER.lower()].empty
                    users_df = users_df[users_df["_u_chk"] != new_username.lower()].drop(columns=["_u_chk"])

                    div_str_to_save = "All Divisions" if (new_role == "ADMIN" or not selected_divs) else ",".join(selected_divs)
                    tabs_str_to_save = "ALL" if new_role == "ADMIN" else ",".join(selected_permissions)

                    rows_to_add = []
                    if not has_admin:
                        rows_to_add.append({
                            "Username": DEFAULT_ADMIN_USER, "Password": get_effective_admin_password(users_df),
                            "Full_Name": DEFAULT_ADMIN_NAME, "Role": "ADMIN", "Allowed_Tabs": "ALL",
                            "Allowed_Division": "All Divisions", "Status": "ACTIVE",
                            "Contact_No": "", "Emergency_Contact": "", "Photo_Base64": ""
                        })
                    rows_to_add.append({
                        "Username": new_username, "Password": new_password, "Full_Name": new_name, "Role": new_role,
                        "Allowed_Tabs": tabs_str_to_save,
                        "Allowed_Division": div_str_to_save,
                        "Status": new_status, "Contact_No": new_contact, "Emergency_Contact": "", "Photo_Base64": ""
                    })
                    if save_sheet_df("app_users", pd.concat([users_df, pd.DataFrame(rows_to_add)], ignore_index=True)[USER_COLUMNS]):
                        st.success(f"User '{new_username}' saved with {len(selected_permissions)} tab(s) (Divisions: {div_str_to_save}).")
                        st.rerun()

    with col_u2:
        with st.container(border=True):
            st.markdown("###### Active System Users")
            users_table = load_sheet_df("app_users")
            if not users_table.empty and "Username" in users_table.columns:
                disp_u = users_table[users_table["Username"].astype(str).str.strip().str.lower() != DEFAULT_ADMIN_USER.lower()].copy()
                if disp_u.empty:
                    st.info("No additional supervisor/user accounts created yet.")
                else:
                    disp_u["Allowed_Division"] = disp_u["Allowed_Division"].replace("", "All Divisions")
                    st.dataframe(disp_u[[c for c in ["Username", "Password", "Full_Name", "Role", "Allowed_Division", "Status", "Allowed_Tabs"] if c in disp_u.columns]], use_container_width=True, hide_index=True)

                    st.markdown("---")
                    st.markdown("###### 🗑️ Revoke / Permanently Remove User")
                    non_admin_users = disp_u["Username"].astype(str).tolist()
                    rc1, rc2 = st.columns([2.0, 1.0])
                    with rc1:
                        u_to_revoke = st.selectbox("Select User to Remove", non_admin_users, label_visibility="collapsed")
                    with rc2:
                        if st.button("🗑️ Delete User", type="secondary", use_container_width=True):
                            clean_u = users_table[users_table["Username"].astype(str) != u_to_revoke]
                            if save_sheet_df("app_users", clean_u[USER_COLUMNS]):
                                st.success(f"User '{u_to_revoke}' permanently removed.")
                                st.rerun()
