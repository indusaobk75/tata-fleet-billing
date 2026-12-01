import io
import time
import re
import base64
import datetime
import calendar
import pandas as pd
import streamlit as st

from fuel_and_audit import log_attendance_activity

try:
    import pypdf
    PYPDF_AVAILABLE = True
except ImportError:
    PYPDF_AVAILABLE = False

try:
    from fpdf import FPDF
    FPDF_AVAILABLE = True
except ImportError:
    FPDF_AVAILABLE = False

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# ----------------- SCHEMAS & CONSTANTS -----------------
BASE_DIVISIONS = [
    "Fleet Operations",
    "Civil Construction",
    "Office Staff",
    "Cleaning & Housekeeping",
    "Workshop & Maintenance"
]

SKILL_CATEGORIES = ["Unskilled", "Semi-Skilled", "Skilled", "Highly Skilled"]
WEEK_DAYS_OPTIONS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "No Fixed Week-Off"]

DEFAULT_EPF_WAGE_CEILING = 25000.0
DEFAULT_EPF_RATE_PCT = 12.0
DEFAULT_ESIC_WAGE_CEILING = 21000.0
DEFAULT_ESIC_RATE_PCT = 0.75

STATUTORY_CONFIG_COLS = [
    "Config_Key", "Config_Value", "Effective_From", "Updated_By", "Remarks"
]

DEFAULT_STATUTORY_CONFIG = [
    {"Config_Key": "EPF_WAGE_CEILING", "Config_Value": 25000.0, "Effective_From": "2026-04-01", "Updated_By": "System", "Remarks": "EPF Monthly Wage Ceiling (INR)"},
    {"Config_Key": "EPF_RATE_PCT", "Config_Value": 12.0, "Effective_From": "2026-04-01", "Updated_By": "System", "Remarks": "Employee EPF Share (%)"},
    {"Config_Key": "ESIC_WAGE_CEILING", "Config_Value": 21000.0, "Effective_From": "2026-04-01", "Updated_By": "System", "Remarks": "ESIC Gross Eligibility Ceiling (INR)"},
    {"Config_Key": "ESIC_RATE_PCT", "Config_Value": 0.75, "Effective_From": "2026-04-01", "Updated_By": "System", "Remarks": "Employee ESIC Share (%)"}
]

WAGE_MASTER_COLS = [
    "Skill_Category", "Basic_Pay", "VDA_Allowance", "Total_Daily_Rate", "Effective_From", "Remarks"
]

DEFAULT_WAGE_RATES = [
    {"Skill_Category": "Unskilled", "Basic_Pay": 350.0, "VDA_Allowance": 215.0, "Total_Daily_Rate": 565.0, "Effective_From": "2026-10-01", "Remarks": "Tata Steel West Bokaro / Central Rate"},
    {"Skill_Category": "Semi-Skilled", "Basic_Pay": 400.0, "VDA_Allowance": 250.0, "Total_Daily_Rate": 650.0, "Effective_From": "2026-10-01", "Remarks": "Tata Steel West Bokaro / Central Rate"},
    {"Skill_Category": "Skilled", "Basic_Pay": 494.0, "VDA_Allowance": 300.0, "Total_Daily_Rate": 794.0, "Effective_From": "2026-10-01", "Remarks": "Tata Steel West Bokaro / Central Rate"},
    {"Skill_Category": "Highly Skilled", "Basic_Pay": 565.0, "VDA_Allowance": 350.0, "Total_Daily_Rate": 915.0, "Effective_From": "2026-10-01", "Remarks": "Tata Steel West Bokaro / Central Rate"}
]

PPE_POLICY_COLS = [
    "PPE_Item", "Validity_Days", "Recovery_Cost", "Exchange_Rule", "Remarks"
]

DEFAULT_PPE_POLICIES = [
    {"PPE_Item": "Safety Shoes", "Validity_Days": 180, "Recovery_Cost": 650.0, "Exchange_Rule": "6 Months Free Validity; Old Pair Return Required", "Remarks": "IS 15298 Steel Toe"},
    {"PPE_Item": "Safety Helmet", "Validity_Days": 365, "Recovery_Cost": 300.0, "Exchange_Rule": "12 Months Free Validity; Breakage Return Only", "Remarks": "IS 2925 Industrial"},
    {"PPE_Item": "Safety Goggles", "Validity_Days": 60, "Recovery_Cost": 100.0, "Exchange_Rule": "2 Months Free Validity", "Remarks": "Anti-Scratch Clear/Tinted"},
    {"PPE_Item": "Hand Gloves (Pair)", "Validity_Days": 30, "Recovery_Cost": 80.0, "Exchange_Rule": "1 Month Free Validity; 1-for-1 Exchange", "Remarks": "Cotton / Leather"},
    {"PPE_Item": "Reflective Safety Jacket", "Validity_Days": 180, "Recovery_Cost": 150.0, "Exchange_Rule": "6 Months Free Validity", "Remarks": "High-Visibility"},
    {"PPE_Item": "Dust Mask / Respirator", "Validity_Days": 15, "Recovery_Cost": 50.0, "Exchange_Rule": "15 Days Free Validity", "Remarks": "N95 / FFP2"},
    {"PPE_Item": "Ear Plugs / Ear Muff", "Validity_Days": 90, "Recovery_Cost": 120.0, "Exchange_Rule": "3 Months Free Validity", "Remarks": "High-Noise Zone"},
    {"PPE_Item": "Gumboots (Pair)", "Validity_Days": 180, "Recovery_Cost": 500.0, "Exchange_Rule": "6 Months Free Validity", "Remarks": "Monsoon / Slurry Duty"},
    {"PPE_Item": "Measuring Tape (5m)", "Validity_Days": 180, "Recovery_Cost": 150.0, "Exchange_Rule": "6 Months Validity; Return Old Tape", "Remarks": "Site Civil / Layout Tool"}
]

PPE_ISSUE_COLS = [
    "Issue_ID", "Issue_Date", "Worker_ID", "Worker_Name", "Division", "PPE_Item",
    "Quantity", "Issue_Mode", "Recovery_Amount", "Validity_Days", "Next_Eligible_Date",
    "Old_Item_Returned", "Issued_By", "Remarks"
]

WORKER_MASTER_COLS = [
    "Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "Division", "Designation",
    "Wage_Type", "Skill_Category", "Base_Rate", "Week_Off_Day", "Contact_No",
    "Bank_Account_No", "Bank_IFSC_Code", "Bank_Branch_Details", "Status", "Created_Date", "Photo_Base64"
]

EXPORT_ROSTER_COLS = [
    "Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "Division", "Designation",
    "Wage_Type", "Skill_Category", "Base_Rate", "Week_Off_Day", "Contact_No",
    "Bank_Account_No", "Bank_IFSC_Code", "Bank_Branch_Details", "Status"
]

MUSTER_ROLL_COLS = [
    "Date", "Worker_ID", "Worker_Name", "Division", "Attendance", "OT_Hours",
    "Duty_Location", "Advance_Amount", "Payment_Mode", "Supervisor", "Remarks"
]

ADVANCE_LOG_COLS = [
    "Txn_ID", "Date", "Worker_ID", "Worker_Name", "Division", "Amount",
    "Payment_Mode", "Supervisor", "Remarks"
]

TATA_FORM_XVI_COLS = [
    "Wages_Period", "Worker_ID", "Worker_Name", "Father_Husband_Name",
    "Punch_Days_Count", "Punch_Dates_List", "Uploaded_At"
]

TATA_COMPLIANCE_COLS = [
    "Wages_Period", "Worker_ID", "Worker_Name", "Register_Sl_No",
    "Approved_Days", "Net_Amount_Paid", "Uploaded_At"
]

FLEET_ROLES = [
    "Hyva Tipper Driver", "Excavator Operator (Heavy)", "JCB Backhoe Operator",
    "Wheel Loader Operator", "Dozer Operator", "Hydra Crane Operator",
    "Heavy Equipment Mechanic", "Auto Electrician", "Tyre Fitter / Service Mechanic",
    "Fleet Maintenance Helper", "Fleet Supervisor", "Other (Custom Entry)"
]

CIVIL_ROLES = [
    "Mason (Rajmistri)", "Shuttering / Framework Carpenter", "Gypsum & False Ceiling Installer",
    "Civil Painter (Putty / Coating)", "Steel & Bar Bender", "Welder & Structural Fabricator",
    "Plumber & Pipe Fitter", "Rigger / Scaffolding Specialist", "Tile & Stone Layer",
    "Civil Construction Helper", "Civil Site Supervisor", "Other (Custom Entry)"
]

GENERAL_STAFF_ROLES = [
    "Site Accountant / Clerk", "Data Entry Operator", "Storekeeper / Timekeeper",
    "Site Engineer / Coordinator", "Office Boy / Peon", "Housekeeping / Cleaning Staff",
    "Sweeper / Sanitation Worker", "Security Guard / Watchman", "Other (Custom Entry)"
]

COMPANY_CURRENT_AC = "482025110000105"


# ----------------- SAFE PANDAS UPDATE, COLUMN MAPPER & VALIDATION HELPERS -----------------
def safe_update_df_rows(df, mask, updates_dict):
    df = df.copy()
    for col, val in updates_dict.items():
        if col not in df.columns:
            df[col] = ""
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).astype(float)
            df.loc[mask, col] = float(val)
        else:
            df[col] = df[col].astype(object)
            df.loc[mask, col] = str(val) if val is not None else ""
    return df


def clean_excel_cell(val):
    if isinstance(val, pd.Series):
        val = val.iloc[0] if not val.empty else ""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    s = str(val).strip()
    if s.lower() in ["nan", "none", "null", "nat", "n/a", "-", "--"]:
        return ""
    if re.fullmatch(r"\d+\.0+", s):
        return s.split(".")[0]
    if re.fullmatch(r"\d+(\.\d+)?[eE]\+\d+", s):
        try:
            return str(int(round(float(s))))
        except Exception:
            pass
    return s


def auto_map_excel_columns(df):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()]
    rename_map = {}
    used_targets = set(df.columns.tolist())

    for col in df.columns:
        c_norm = re.sub(r"[\s\-_\/\.]+", "", str(col).strip().lower())
        target = None
        if c_norm in ["workerid", "empid", "employeecode", "empcode", "id"]:
            target = "Worker_ID"
        elif c_norm in ["fullname", "name", "employeename", "workername", "nameofworker"]:
            target = "Full_Name"
        elif c_norm in ["fatherhusbandname", "fathername", "husbandname", "fathersname", "fathershusbandname", "so", "wo"]:
            target = "Father_Husband_Name"
        elif c_norm in ["govtidref", "govtid", "govtidentity", "govtidentitynumber", "idnumber", "idno", "uid"]:
            target = "Govt_ID_Ref"
        elif c_norm in ["division", "department", "dept", "site"]:
            target = "Division"
        elif c_norm in ["designation", "role", "post", "trade"]:
            target = "Designation"
        elif c_norm in ["wagetype", "wagemodel", "paytype"]:
            target = "Wage_Type"
        elif c_norm in ["skillcategory", "skill", "category"]:
            target = "Skill_Category"
        elif c_norm in ["baserate", "rate", "dailyrate", "salary", "wage"]:
            target = "Base_Rate"
        elif c_norm in ["weekoffday", "weekoff", "weeklyoff", "offday"]:
            target = "Week_Off_Day"
        elif c_norm in ["contactno", "mobile", "mobileno", "mobilenumber", "phone", "phoneno", "contact"]:
            target = "Contact_No"
        elif c_norm in ["bankaccountno", "accountno", "accountnumber", "bankaccount", "acno", "bankac"]:
            target = "Bank_Account_No"
        elif c_norm in ["bankifsccode", "ifsc", "ifsccode", "bankifsc"]:
            target = "Bank_IFSC_Code"
        elif c_norm in ["bankbranchdetails", "branch", "bankbranch", "bankname"]:
            target = "Bank_Branch_Details"
        elif c_norm in ["status", "activestatus"]:
            target = "Status"

        if target and target != col and target not in used_targets:
            rename_map[col] = target
            used_targets.add(target)

    df = df.rename(columns=rename_map)
    return df.loc[:, ~df.columns.duplicated()]


def normalize_skill_category(raw_skill, role_str="", rate_val=0.0, wage_type="DAILY_WAGE"):
    if str(wage_type or "").strip().upper() == "MONTHLY_FIXED":
        return "Monthly Fixed"
    s = re.sub(r"[\s\-_]+", "", clean_excel_cell(raw_skill).upper())
    if s in ["UNSKILLED", "US", "HELPER"]:
        return "Unskilled"
    if s in ["SEMISKILLED", "SS"]:
        return "Semi-Skilled"
    if s in ["SKILLED", "SK"]:
        return "Skilled"
    if s in ["HIGHLYSKILLED", "HS", "HIGHSKILLED"]:
        return "Highly Skilled"
    if s in ["MONTHLYFIXED", "FIXED", "MONTHLY"]:
        return "Monthly Fixed"
    return infer_skill_category_from_role_or_rate(role_str, rate_val, wage_type)


def validate_and_clean_employee_fields(contact_raw, govt_id_raw, bank_acc_raw, ifsc_raw):
    errors = []

    mob_raw = clean_excel_cell(contact_raw)
    mob_clean = re.sub(r"[\s\-\(\)\+]", "", mob_raw)
    if mob_clean.startswith("91") and len(mob_clean) == 12:
        mob_clean = mob_clean[2:]
    elif mob_clean.startswith("0") and len(mob_clean) == 11:
        mob_clean = mob_clean[1:]
    if mob_clean and not re.fullmatch(r"\d{10}", mob_clean):
        errors.append(f"Mobile '{mob_raw}' must be 10 digits.")

    gid_raw = clean_excel_cell(govt_id_raw)
    gid_clean = re.sub(r"[\s\-\.\,]", "", gid_raw)
    if gid_clean and not re.fullmatch(r"\d{12}", gid_clean):
        errors.append(f"Govt ID '{gid_raw}' must be 12 digits.")

    acc_raw = clean_excel_cell(bank_acc_raw)
    acc_clean = re.sub(r"[\s\-]", "", acc_raw)
    if acc_clean and not re.fullmatch(r"\d{9,18}", acc_clean):
        errors.append(f"Bank A/C '{acc_raw}' must be 9-18 digits.")

    ifsc_raw_c = clean_excel_cell(ifsc_raw)
    ifsc_clean = re.sub(r"\s+", "", ifsc_raw_c).upper()
    if len(ifsc_clean) == 11 and ifsc_clean[4] == "O":
        ifsc_clean = ifsc_clean[:4] + "0" + ifsc_clean[5:]
    if ifsc_clean and not re.fullmatch(r"^[A-Z]{4}0[A-Z0-9]{6}$", ifsc_clean):
        errors.append(f"IFSC '{ifsc_raw_c}' must be 11 chars (4 letters + 0 + 6 branch chars, e.g. BKID0004820).")

    return {
        "Contact_No": mob_clean,
        "Govt_ID_Ref": gid_clean,
        "Bank_Account_No": acc_clean,
        "Bank_IFSC_Code": ifsc_clean
    }, errors


def check_employee_uniqueness(cleaned_fields, existing_df, exclude_wid=None, batch_seen=None):
    conflicts = []
    mob = cleaned_fields.get("Contact_No", "")
    gid = cleaned_fields.get("Govt_ID_Ref", "")
    acc = cleaned_fields.get("Bank_Account_No", "")
    excl = str(exclude_wid or "").strip().upper()

    if existing_df is not None and not existing_df.empty and "Worker_ID" in existing_df.columns:
        for _, r in existing_df.iterrows():
            r_wid = clean_excel_cell(r.get("Worker_ID", "")).upper()
            if excl and r_wid == excl:
                continue
            r_name = clean_excel_cell(r.get("Full_Name", "Existing Employee"))

            if mob:
                r_mob = re.sub(r"[\s\-\(\)\+]", "", clean_excel_cell(r.get("Contact_No", "")))
                if r_mob == mob:
                    conflicts.append(f"Duplicate Mobile '{mob}' already assigned to {r_name} ({r_wid}).")
            if gid:
                r_gid = re.sub(r"[\s\-]", "", clean_excel_cell(r.get("Govt_ID_Ref", "")))
                if r_gid == gid:
                    conflicts.append(f"Duplicate 12-Digit Govt ID already assigned to {r_name} ({r_wid}).")
            if acc:
                r_acc = re.sub(r"[\s\-]", "", clean_excel_cell(r.get("Bank_Account_No", "")))
                if r_acc == acc:
                    conflicts.append(f"Duplicate Bank A/C '{acc}' already assigned to {r_name} ({r_wid}).")

    if batch_seen is not None:
        if mob and mob in batch_seen.get("mob", {}):
            conflicts.append(f"Duplicate Mobile '{mob}' repeated in same Excel file ({batch_seen['mob'][mob]}).")
        if gid and gid in batch_seen.get("gid", {}):
            conflicts.append(f"Duplicate 12-Digit Govt ID repeated in same Excel file ({batch_seen['gid'][gid]}).")
        if acc and acc in batch_seen.get("acc", {}):
            conflicts.append(f"Duplicate Bank A/C '{acc}' repeated in same Excel file ({batch_seen['acc'][acc]}).")

    return list(dict.fromkeys(conflicts))


def find_duplicate_groups_in_master(w_df):
    if w_df is None or w_df.empty or "Worker_ID" not in w_df.columns:
        return pd.DataFrame()

    w_sorted = w_df.sort_values(by="Worker_ID").reset_index(drop=True)

    nf_counts = {}
    mob_counts = {}
    acc_counts = {}
    gid_counts = {}

    for _, r in w_sorted.iterrows():
        n_k = normalize_name_key(r.get("Full_Name", ""))
        f_k = normalize_name_key(r.get("Father_Husband_Name", ""))
        if n_k:
            nf_counts[(n_k, f_k)] = nf_counts.get((n_k, f_k), 0) + 1
        m_k = re.sub(r"[\s\-\(\)\+]", "", clean_excel_cell(r.get("Contact_No", "")))
        if m_k:
            mob_counts[m_k] = mob_counts.get(m_k, 0) + 1
        a_k = re.sub(r"[\s\-]", "", clean_excel_cell(r.get("Bank_Account_No", "")))
        if a_k:
            acc_counts[a_k] = acc_counts.get(a_k, 0) + 1
        g_k = re.sub(r"[\s\-]", "", clean_excel_cell(r.get("Govt_ID_Ref", "")))
        if g_k:
            gid_counts[g_k] = gid_counts.get(g_k, 0) + 1

    seen_nf = set()
    seen_mob = set()
    seen_acc = set()
    seen_gid = set()
    dup_rows = []

    for _, r in w_sorted.iterrows():
        n_k = normalize_name_key(r.get("Full_Name", ""))
        f_k = normalize_name_key(r.get("Father_Husband_Name", ""))
        m_k = re.sub(r"[\s\-\(\)\+]", "", clean_excel_cell(r.get("Contact_No", "")))
        a_k = re.sub(r"[\s\-]", "", clean_excel_cell(r.get("Bank_Account_No", "")))
        g_k = re.sub(r"[\s\-]", "", clean_excel_cell(r.get("Govt_ID_Ref", "")))

        reasons = []
        already_kept = False

        if n_k and nf_counts.get((n_k, f_k), 0) > 1:
            reasons.append(f"Same Name + Father/Husband ({nf_counts[(n_k, f_k)]}x)")
            if (n_k, f_k) in seen_nf:
                already_kept = True
        if m_k and mob_counts.get(m_k, 0) > 1:
            reasons.append(f"Same Mobile ({mob_counts[m_k]}x)")
            if m_k in seen_mob:
                already_kept = True
        if a_k and acc_counts.get(a_k, 0) > 1:
            reasons.append(f"Same Bank A/C ({acc_counts[a_k]}x)")
            if a_k in seen_acc:
                already_kept = True
        if g_k and gid_counts.get(g_k, 0) > 1:
            reasons.append(f"Same Govt ID ({gid_counts[g_k]}x)")
            if g_k in seen_gid:
                already_kept = True

        if reasons:
            if not already_kept:
                if n_k:
                    seen_nf.add((n_k, f_k))
                if m_k:
                    seen_mob.add(m_k)
                if a_k:
                    seen_acc.add(a_k)
                if g_k:
                    seen_gid.add(g_k)

            dup_rows.append({
                "Action": "Delete" if already_kept else "Keep",
                "Worker_ID": clean_excel_cell(r.get("Worker_ID", "")),
                "Full_Name": clean_excel_cell(r.get("Full_Name", "")),
                "Father_Husband_Name": clean_excel_cell(r.get("Father_Husband_Name", "")),
                "Govt_ID_Ref": g_k,
                "Division": clean_excel_cell(r.get("Division", "")),
                "Designation": clean_excel_cell(r.get("Designation", "")),
                "Base_Rate": float(pd.to_numeric(r.get("Base_Rate", 0), errors="coerce") or 0.0),
                "Contact_No": m_k,
                "Bank_Account_No": a_k,
                "Bank_IFSC_Code": clean_excel_cell(r.get("Bank_IFSC_Code", "")),
                "Status": clean_excel_cell(r.get("Status", "ACTIVE")),
                "Conflict_Reason": " | ".join(reasons)
            })

    if not dup_rows:
        return pd.DataFrame()
    return pd.DataFrame(dup_rows).sort_values(by=["Full_Name", "Worker_ID"]).reset_index(drop=True)


def is_valid_bank_for_transfer(acc_str, ifsc_str):
    acc_c = re.sub(r"[\s\-]", "", clean_excel_cell(acc_str))
    ifsc_c = re.sub(r"\s+", "", clean_excel_cell(ifsc_str)).upper()
    return bool(re.fullmatch(r"\d{9,18}", acc_c) and re.fullmatch(r"^[A-Z]{4}0[A-Z0-9]{6}$", ifsc_c))


def normalize_division_name(raw_div):
    s = re.sub(r"\s+", " ", clean_excel_cell(raw_div))
    if not s:
        return "Civil Construction"
    sl = s.lower()
    if sl in ["fleet", "fleet operations", "transport", "machinery", "equipment"]:
        return "Fleet Operations"
    if sl in ["civil", "civil construction", "civil work", "civil work (4501)", "construction"]:
        return "Civil Construction"
    if sl in ["office", "office staff", "admin", "staff", "accounts"]:
        return "Office Staff"
    if sl in ["cleaning", "cleaning department", "cleaning operation", "cleaning & housekeeping", "housekeeping", "sanitation"]:
        return "Cleaning & Housekeeping"
    if sl in ["workshop", "workshop & maintenance", "maintenance", "garage"]:
        return "Workshop & Maintenance"
    return s


def get_available_divisions(w_df=None):
    divs = list(BASE_DIVISIONS)
    if w_df is not None and not w_df.empty and "Division" in w_df.columns:
        for d in w_df["Division"].astype(str).unique().tolist():
            dc = d.strip()
            if dc and dc.lower() != "nan" and dc not in divs:
                divs.append(dc)
    return divs


def parse_allowed_divisions_list(allowed_division_str):
    raw = str(allowed_division_str or "").strip()
    if not raw or "all divisions" in raw.lower():
        return []
    return [x.strip() for x in raw.split(",") if x.strip()]


def generate_next_worker_id(division, existing_df):
    if existing_df is None or existing_df.empty or "Worker_ID" not in existing_df.columns:
        return "IS-1001"
    existing_ids = existing_df["Worker_ID"].astype(str).tolist()
    matched_nums = []
    for wid in existing_ids:
        w_up = wid.strip().upper()
        if w_up.startswith("IS-"):
            try:
                num = int(w_up.split("-")[1])
                matched_nums.append(num)
            except (IndexError, ValueError):
                continue
    if not matched_nums:
        return "IS-1001"
    return f"IS-{max(matched_nums) + 1}"


def normalize_duty_type(val):
    s = str(val).strip()
    if s in ["Punch", "Tata Site (In-Plant)"]:
        return "Punch"
    return "Non-Punch"


def normalize_week_off(val):
    s = clean_excel_cell(val)
    if s in WEEK_DAYS_OPTIONS:
        return s
    return "Sunday"


def normalize_name_key(val):
    return re.sub(r"\s+", " ", clean_excel_cell(val).upper())


def count_working_days_for_worker(year_val, month_val, week_off_day):
    days_in_m = calendar.monthrange(year_val, month_val)[1]
    wo_norm = normalize_week_off(week_off_day)
    if wo_norm == "No Fixed Week-Off":
        return days_in_m
    wo_count = 0
    for d in range(1, days_in_m + 1):
        dt = datetime.date(year_val, month_val, d)
        if dt.strftime("%A") == wo_norm:
            wo_count += 1
    return max(1, days_in_m - wo_count)


def infer_skill_category_from_role_or_rate(role_str, rate_val, wage_type="DAILY_WAGE"):
    if str(wage_type).upper() == "MONTHLY_FIXED":
        return "Monthly Fixed"
    r = str(role_str).lower()
    if "supervisor" in r or "excavator" in r or "crane" in r or "dozer" in r or "engineer" in r:
        return "Highly Skilled"
    if "driver" in r or "operator" in r or "mason" in r or "welder" in r or "electrician" in r or "mechanic" in r or "carpenter" in r or "plumber" in r or "tile" in r or "fitter" in r or "accountant" in r:
        return "Skilled"
    if "rigger" in r or "painter" in r or "gypsum" in r or "bender" in r or "storekeeper" in r:
        return "Semi-Skilled"
    try:
        rv = float(rate_val or 0)
        if rv >= 850:
            return "Highly Skilled"
        elif rv >= 700:
            return "Skilled"
        elif rv >= 600:
            return "Semi-Skilled"
    except Exception:
        pass
    return "Unskilled"


def compress_photo_to_base64(uploaded_img):
    if not uploaded_img:
        return ""
    try:
        if PIL_AVAILABLE:
            im = Image.open(uploaded_img).convert("RGB")
            im.thumbnail((200, 240))
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=78)
            return base64.b64encode(buf.getvalue()).decode("utf-8")
        else:
            raw = uploaded_img.getvalue()
            if len(raw) < 42000:
                return base64.b64encode(raw).decode("utf-8")
            return ""
    except Exception:
        return ""


def resolve_worker_photo_b64(emp_row, load_media_fn=None):
    wid = str(emp_row.get("Worker_ID", "")).strip()
    raw_val = str(emp_row.get("Photo_Base64", "")).strip()
    if raw_val == "SAVED" and load_media_fn:
        return load_media_fn(f"EMP_{wid}")
    if len(raw_val) > 50:
        return raw_val
    if load_media_fn and wid:
        return load_media_fn(f"EMP_{wid}")
    return ""


def get_active_statutory_config(load_fn):
    cfg = {
        "EPF_WAGE_CEILING": DEFAULT_EPF_WAGE_CEILING,
        "EPF_RATE_PCT": DEFAULT_EPF_RATE_PCT,
        "ESIC_WAGE_CEILING": DEFAULT_ESIC_WAGE_CEILING,
        "ESIC_RATE_PCT": DEFAULT_ESIC_RATE_PCT,
        "Effective_From": "2026-04-01"
    }
    try:
        df = load_fn("statutory_config")
        if df is not None and not df.empty and "Config_Key" in df.columns and "Config_Value" in df.columns:
            for _, r in df.iterrows():
                k = str(r.get("Config_Key", "")).strip()
                if k in cfg and k != "Effective_From":
                    val = pd.to_numeric(r.get("Config_Value"), errors="coerce")
                    if pd.notna(val) and float(val) >= 0:
                        cfg[k] = float(val)
                eff = str(r.get("Effective_From", "")).strip()
                if eff:
                    cfg["Effective_From"] = eff
    except Exception:
        pass
    return cfg


def get_active_wage_rates_df(load_fn):
    df = load_fn("wage_rate_master")
    if df.empty or "Skill_Category" not in df.columns:
        return pd.DataFrame(DEFAULT_WAGE_RATES)
    existing_cats = df["Skill_Category"].astype(str).tolist()
    missing = [d for d in DEFAULT_WAGE_RATES if d["Skill_Category"] not in existing_cats]
    if missing:
        df = pd.concat([df, pd.DataFrame(missing)], ignore_index=True)
    for col in ["Basic_Pay", "VDA_Allowance", "Total_Daily_Rate"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    return df


def get_active_ppe_policies_df(load_fn):
    df = load_fn("ppe_policy_master")
    if df.empty or "PPE_Item" not in df.columns:
        return pd.DataFrame(DEFAULT_PPE_POLICIES)
    existing_items = df["PPE_Item"].astype(str).tolist()
    missing = [d for d in DEFAULT_PPE_POLICIES if d["PPE_Item"] not in existing_items]
    if missing:
        df = pd.concat([df, pd.DataFrame(missing)], ignore_index=True)
    df["Validity_Days"] = pd.to_numeric(df["Validity_Days"], errors="coerce").fillna(180).astype(int)
    df["Recovery_Cost"] = pd.to_numeric(df["Recovery_Cost"], errors="coerce").fillna(0.0)
    return df


def export_df_to_excel_bytes(df_to_export, sheet_name="Master_Roster"):
    buf = io.BytesIO()
    try:
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df_to_export.to_excel(writer, sheet_name=sheet_name, index=False)
        return buf.getvalue(), "xlsx"
    except Exception:
        return df_to_export.to_csv(index=False).encode("utf-8"), "csv"


def build_bulk_employee_template_excel(default_div="Fleet Operations"):
    sample_rows = [
        {
            "Worker_ID": "",
            "Full_Name": "RAMESH KUMAR MAHTO",
            "Father_Husband_Name": "BIRBAL MAHTO",
            "Govt_ID_Ref": "111122223333",
            "Division": "Fleet Operations",
            "Designation": "Excavator Operator (Heavy)",
            "Wage_Type": "DAILY_WAGE",
            "Skill_Category": "Highly Skilled",
            "Base_Rate": 915,
            "Week_Off_Day": "Sunday",
            "Contact_No": "9835100001",
            "Bank_Account_No": "482010110001234",
            "Bank_IFSC_Code": "BKID0004820",
            "Bank_Branch_Details": "BOI CHAINPUR",
            "Status": "ACTIVE"
        },
        {
            "Worker_ID": "",
            "Full_Name": "SONI DEVI",
            "Father_Husband_Name": "UGAN MAHTO",
            "Govt_ID_Ref": "444455556666",
            "Division": "Civil Construction",
            "Designation": "Civil Construction Helper",
            "Wage_Type": "DAILY_WAGE",
            "Skill_Category": "Unskilled",
            "Base_Rate": 565,
            "Week_Off_Day": "Sunday",
            "Contact_No": "9835100002",
            "Bank_Account_No": "334455667788",
            "Bank_IFSC_Code": "SBIN0001234",
            "Bank_Branch_Details": "SBI WEST BOKARO",
            "Status": "ACTIVE"
        }
    ]
    df_tpl = pd.DataFrame(sample_rows)
    allowed_list = parse_allowed_divisions_list(default_div)
    if len(allowed_list) == 1:
        df_tpl["Division"] = allowed_list[0]
    return export_df_to_excel_bytes(df_tpl, sheet_name="Employee_Enrolment")


def build_monthly_muster_template_excel(active_workers_df, year_val, month_val, default_punch_type="Punch"):
    days_cnt = calendar.monthrange(year_val, month_val)[1]
    rows = []
    for _, w in active_workers_df.iterrows():
        w_wo = normalize_week_off(w.get("Week_Off_Day", "Sunday"))
        r_dict = {
            "Worker_ID": clean_excel_cell(w.get("Worker_ID", "")),
            "Full_Name": clean_excel_cell(w.get("Full_Name", "")),
            "Father_Husband_Name": clean_excel_cell(w.get("Father_Husband_Name", "")),
            "Division": clean_excel_cell(w.get("Division", "")),
            "Punch_Type": default_punch_type,
            "Total_OT_Hours": 0.0
        }
        for d_i in range(1, days_cnt + 1):
            dt = datetime.date(year_val, month_val, d_i)
            r_dict[f"{d_i:02d}"] = "WO" if dt.strftime("%A") == w_wo else "P"
        rows.append(r_dict)
    df_out = pd.DataFrame(rows)
    return export_df_to_excel_bytes(df_out, sheet_name=f"Muster_{year_val}_{month_val:02d}")


def parse_and_validate_bulk_roster_df(b_df, existing_w_df, rate_lookup, is_div_restricted, allowed_div_list):
    b_df = auto_map_excel_columns(b_df)

    update_items = []
    new_rows = []
    unchanged_count = 0
    error_rows = []

    batch_seen = {"mob": {}, "gid": {}, "acc": {}}

    existing_by_wid = {}
    existing_by_gid = {}
    existing_by_mob = {}
    existing_by_acc = {}
    existing_by_name_father = {}
    existing_by_name_only = {}

    if existing_w_df is not None and not existing_w_df.empty and "Worker_ID" in existing_w_df.columns:
        for _, er in existing_w_df.iterrows():
            ewid = clean_excel_cell(er.get("Worker_ID", "")).upper()
            if ewid:
                existing_by_wid[ewid] = er
            egid = re.sub(r"[\s\-]", "", clean_excel_cell(er.get("Govt_ID_Ref", "")))
            if egid:
                existing_by_gid[egid] = er
            emob = re.sub(r"[\s\-\(\)\+]", "", clean_excel_cell(er.get("Contact_No", "")))
            if emob:
                existing_by_mob[emob] = er
            eacc = re.sub(r"[\s\-]", "", clean_excel_cell(er.get("Bank_Account_No", "")))
            if eacc:
                existing_by_acc[eacc] = er
            ename = normalize_name_key(er.get("Full_Name", ""))
            efath = normalize_name_key(er.get("Father_Husband_Name", ""))
            if ename:
                existing_by_name_father.setdefault((ename, efath), []).append(er)
                existing_by_name_only.setdefault(ename, []).append(er)

    compare_fields = [
        "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "Division", "Designation",
        "Wage_Type", "Skill_Category", "Base_Rate", "Week_Off_Day", "Contact_No",
        "Bank_Account_No", "Bank_IFSC_Code", "Bank_Branch_Details", "Status"
    ]

    for r_idx, b_row in b_df.iterrows():
        fname_chk = clean_excel_cell(b_row.get("Full_Name", ""))
        if not fname_chk:
            continue

        raw_wid = clean_excel_cell(b_row.get("Worker_ID", "")).upper()
        cleaned_f, row_errs = validate_and_clean_employee_fields(
            b_row.get("Contact_No", ""),
            b_row.get("Govt_ID_Ref", ""),
            b_row.get("Bank_Account_No", ""),
            b_row.get("Bank_IFSC_Code", "")
        )

        matched_existing = None
        if raw_wid and raw_wid in existing_by_wid:
            matched_existing = existing_by_wid[raw_wid]
        elif cleaned_f["Govt_ID_Ref"] and cleaned_f["Govt_ID_Ref"] in existing_by_gid:
            matched_existing = existing_by_gid[cleaned_f["Govt_ID_Ref"]]
        elif cleaned_f["Contact_No"] and cleaned_f["Contact_No"] in existing_by_mob:
            matched_existing = existing_by_mob[cleaned_f["Contact_No"]]
        elif cleaned_f["Bank_Account_No"] and cleaned_f["Bank_Account_No"] in existing_by_acc:
            matched_existing = existing_by_acc[cleaned_f["Bank_Account_No"]]
        else:
            ename_k = normalize_name_key(fname_chk)
            efath_k = normalize_name_key(b_row.get("Father_Husband_Name", ""))
            nf_cands = existing_by_name_father.get((ename_k, efath_k), [])
            if len(nf_cands) == 1:
                matched_existing = nf_cands[0]
            elif not efath_k and len(existing_by_name_only.get(ename_k, [])) == 1:
                matched_existing = existing_by_name_only[ename_k][0]

        target_excl_wid = clean_excel_cell(matched_existing.get("Worker_ID", "")).upper() if matched_existing is not None else None

        uniq_errs = check_employee_uniqueness(cleaned_f, existing_w_df, exclude_wid=target_excl_wid, batch_seen=batch_seen)
        all_row_errs = row_errs + uniq_errs

        if all_row_errs:
            err_dict = {
                "Excel_Row": r_idx + 2,
                "Full_Name": fname_chk,
                "Error_Reason": "; ".join(all_row_errs)
            }
            for col_k in b_df.columns:
                if col_k not in err_dict:
                    err_dict[col_k] = clean_excel_cell(b_row.get(col_k, ""))
            error_rows.append(err_dict)
            continue

        row_label = f"Row {r_idx + 2}: {fname_chk}"
        if cleaned_f["Contact_No"]:
            batch_seen["mob"][cleaned_f["Contact_No"]] = row_label
        if cleaned_f["Govt_ID_Ref"]:
            batch_seen["gid"][cleaned_f["Govt_ID_Ref"]] = row_label
        if cleaned_f["Bank_Account_No"]:
            batch_seen["acc"][cleaned_f["Bank_Account_No"]] = row_label

        raw_div = b_row.get("Division", "")
        div_val = normalize_division_name(raw_div) if clean_excel_cell(raw_div) else (clean_excel_cell(matched_existing.get("Division", "Civil Construction")) if matched_existing is not None else "Civil Construction")
        if is_div_restricted and div_val.lower() not in {x.lower() for x in allowed_div_list}:
            div_val = allowed_div_list[0]

        raw_desig = clean_excel_cell(b_row.get("Designation", ""))
        clean_desig = raw_desig if raw_desig else (clean_excel_cell(matched_existing.get("Designation", "")) if matched_existing is not None else "Unassigned")
        w_type_val = clean_excel_cell(b_row.get("Wage_Type", "")).upper()
        if w_type_val not in ["DAILY_WAGE", "MONTHLY_FIXED"]:
            w_type_val = clean_excel_cell(matched_existing.get("Wage_Type", "DAILY_WAGE")).upper() if matched_existing is not None else "DAILY_WAGE"
            if w_type_val not in ["DAILY_WAGE", "MONTHLY_FIXED"]:
                w_type_val = "DAILY_WAGE"

        raw_rate_num = pd.to_numeric(clean_excel_cell(b_row.get("Base_Rate", "")), errors="coerce")
        b_rate_val = float(raw_rate_num) if (pd.notna(raw_rate_num) and float(raw_rate_num) > 0) else 0.0

        clean_skill = normalize_skill_category(
            b_row.get("Skill_Category", ""),
            clean_desig,
            b_rate_val,
            w_type_val
        )
        if b_rate_val <= 0:
            if matched_existing is not None and float(pd.to_numeric(matched_existing.get("Base_Rate", 0), errors="coerce") or 0) > 0:
                b_rate_val = float(pd.to_numeric(matched_existing.get("Base_Rate", 0), errors="coerce"))
            else:
                b_rate_val = float(rate_lookup.get(clean_skill, 565.0)) if w_type_val == "DAILY_WAGE" else 18000.0

        f_husb = clean_excel_cell(b_row.get("Father_Husband_Name", ""))
        if not f_husb and matched_existing is not None:
            f_husb = clean_excel_cell(matched_existing.get("Father_Husband_Name", ""))

        stat_val = clean_excel_cell(b_row.get("Status", "")).upper()
        if stat_val not in ["ACTIVE", "INACTIVE"]:
            stat_val = clean_excel_cell(matched_existing.get("Status", "ACTIVE")).upper() if matched_existing is not None else "ACTIVE"
            if stat_val not in ["ACTIVE", "INACTIVE"]:
                stat_val = "ACTIVE"

        wo_raw = clean_excel_cell(b_row.get("Week_Off_Day", ""))
        wo_val = normalize_week_off(wo_raw) if wo_raw else (normalize_week_off(matched_existing.get("Week_Off_Day", "Sunday")) if matched_existing is not None else "Sunday")
        br_val = clean_excel_cell(b_row.get("Bank_Branch_Details", "")).upper()
        if not br_val and matched_existing is not None:
            br_val = clean_excel_cell(matched_existing.get("Bank_Branch_Details", "")).upper()

        fin_gid = cleaned_f["Govt_ID_Ref"] or (clean_excel_cell(matched_existing.get("Govt_ID_Ref", "")) if matched_existing is not None else "")
        fin_mob = cleaned_f["Contact_No"] or (clean_excel_cell(matched_existing.get("Contact_No", "")) if matched_existing is not None else "")
        fin_acc = cleaned_f["Bank_Account_No"] or (clean_excel_cell(matched_existing.get("Bank_Account_No", "")) if matched_existing is not None else "")
        fin_ifsc = cleaned_f["Bank_IFSC_Code"] or (clean_excel_cell(matched_existing.get("Bank_IFSC_Code", "")) if matched_existing is not None else "")

        if matched_existing is not None:
            keep_wid = clean_excel_cell(matched_existing.get("Worker_ID", ""))
            updated_dict = {
                "Worker_ID": keep_wid,
                "Full_Name": fname_chk,
                "Father_Husband_Name": f_husb,
                "Govt_ID_Ref": fin_gid,
                "Division": div_val,
                "Designation": clean_desig,
                "Wage_Type": w_type_val,
                "Skill_Category": clean_skill,
                "Base_Rate": float(b_rate_val),
                "Week_Off_Day": wo_val,
                "Contact_No": fin_mob,
                "Bank_Account_No": fin_acc,
                "Bank_IFSC_Code": fin_ifsc,
                "Bank_Branch_Details": br_val,
                "Status": stat_val
            }

            diffs = []
            for cf in compare_fields:
                old_v = matched_existing.get(cf, "")
                new_v = updated_dict.get(cf, "")
                if cf == "Base_Rate":
                    old_num = float(pd.to_numeric(old_v, errors="coerce") or 0.0)
                    new_num = float(new_v or 0.0)
                    if abs(old_num - new_num) > 0.01:
                        diffs.append(f"{cf}: {old_num:g} -> {new_num:g}")
                else:
                    old_s = clean_excel_cell(old_v)
                    new_s = clean_excel_cell(new_v)
                    if old_s != new_s:
                        diffs.append(f"{cf}: '{old_s or 'Blank'}' -> '{new_s or 'Blank'}'")

            if diffs:
                update_items.append({
                    "Apply": True,
                    "Worker_ID": keep_wid,
                    "Full_Name": fname_chk,
                    "Changed_Fields": " | ".join(diffs),
                    "updated_dict": updated_dict
                })
            else:
                unchanged_count += 1
        else:
            cur_merged = pd.concat([existing_w_df, pd.DataFrame(new_rows)], ignore_index=True)
            new_gen_id = generate_next_worker_id("", cur_merged)
            new_rows.append({
                "Add": True,
                "Worker_ID": new_gen_id,
                "Full_Name": fname_chk,
                "Father_Husband_Name": f_husb,
                "Govt_ID_Ref": fin_gid,
                "Division": div_val,
                "Designation": clean_desig,
                "Wage_Type": w_type_val,
                "Skill_Category": clean_skill,
                "Base_Rate": float(b_rate_val),
                "Week_Off_Day": wo_val,
                "Contact_No": fin_mob,
                "Bank_Account_No": fin_acc,
                "Bank_IFSC_Code": fin_ifsc,
                "Bank_Branch_Details": br_val,
                "Status": stat_val,
                "Created_Date": datetime.date.today().strftime("%Y-%m-%d"),
                "Photo_Base64": ""
            })

    return update_items, new_rows, unchanged_count, error_rows


# ----------------- EXACT TATA STEEL FORM XVI & FORM XVII PARSERS -----------------
def parse_tata_form_xvi_file(uploaded_file, target_ym):
    y_i = int(target_ym.split("-")[0])
    m_i = int(target_ym.split("-")[1])
    max_days = calendar.monthrange(y_i, m_i)[1]
    fname = uploaded_file.name.lower()

    parsed_records = []

    if fname.endswith(".csv") or fname.endswith(".xlsx"):
        df = pd.read_csv(uploaded_file, dtype=str) if fname.endswith(".csv") else pd.ExcelFile(uploaded_file).parse(0, dtype=str)
        df.columns = [str(c).strip() for c in df.columns]

        name_col = None
        for cand in ["Worker_Name", "Name of Worker", "Employee Name", "Employee_Name", "Name_of_Workman", "Name", "NAME"]:
            if cand in df.columns:
                name_col = cand
                break
        if not name_col:
            for c in df.columns:
                if "name" in c.lower() and "father" not in c.lower() and "husband" not in c.lower():
                    name_col = c
                    break
        if not name_col:
            return pd.DataFrame()

        father_col = None
        for fc in ["Father_Husband_Name", "Father's/Husband's Name", "Father Name", "Father_Name"]:
            if fc in df.columns:
                father_col = fc
                break
        if not father_col:
            for c in df.columns:
                if "father" in c.lower() or "husband" in c.lower():
                    father_col = c
                    break

        day_col_map = {}
        for c in df.columns:
            c_clean = str(c).strip()
            if c_clean.isdigit() and 1 <= int(c_clean) <= max_days:
                day_col_map[int(c_clean)] = c
            elif re.match(r"^(day|d|0)[_\-\s]*0?(\d{1,2})$", c_clean, re.IGNORECASE):
                d_num = int(re.sub(r"\D", "", c_clean))
                if 1 <= d_num <= max_days:
                    day_col_map[d_num] = c
            elif c_clean.startswith(target_ym + "-") and len(c_clean) >= 10:
                try:
                    d_num = int(c_clean.split("-")[2][:2])
                    if 1 <= d_num <= max_days:
                        day_col_map[d_num] = c
                except Exception:
                    pass

        for _, row in df.iterrows():
            wname = normalize_name_key(row.get(name_col, ""))
            if not wname or "TOTAL" in wname:
                continue
            fname_val = normalize_name_key(row.get(father_col, "")) if father_col else ""

            punch_dates = []
            if day_col_map:
                for d_num in sorted(day_col_map.keys()):
                    val = clean_excel_cell(row.get(day_col_map[d_num], "")).upper()
                    if val in ["P", "PRESENT", "1", "1.0", "HD", "HALF", "P/2", "IN", "NH", "NHP"]:
                        punch_dates.append(f"{target_ym}-{d_num:02d}")
            elif "Punch_Dates_List" in df.columns:
                raw_list = clean_excel_cell(row.get("Punch_Dates_List", ""))
                punch_dates = [x.strip() for x in raw_list.split(",") if x.strip()]

            p_cnt = float(len(punch_dates))
            for tot_c in ["Total Attendance", "Punch_Days_Count", "Total_Days", "Present_Days", "Punch Days", "Days"]:
                if tot_c in df.columns:
                    v_num = pd.to_numeric(clean_excel_cell(row.get(tot_c, 0)), errors="coerce")
                    if pd.notna(v_num) and float(v_num) >= 0:
                        p_cnt = float(v_num)
                        break

            if p_cnt <= 0:
                continue

            parsed_records.append({
                "Worker_Name": wname,
                "Father_Husband_Name": fname_val,
                "Punch_Days_Count": p_cnt,
                "Punch_Dates_List": ",".join(punch_dates)
            })

    elif fname.endswith(".pdf") and PYPDF_AVAILABLE:
        reader = pypdf.PdfReader(uploaded_file)
        full_lines = []
        ignore_kw = [
            "FORM XVI", "MUSTER ROLL", "Name and address", "WAGES PERIOD",
            "West Bokaro", "INDU SAO", "Serial No", "Father", "Husband",
            "Name of", "Worker", "DATES", "Total", "Remark", "Attendan",
            "Nature and location", "Principal Employer", "Establishment", "For the Month"
        ]
        for page in reader.pages:
            txt = page.extract_text() or ""
            for raw_ln in txt.split("\n"):
                ln = raw_ln.strip()
                if not ln:
                    continue
                if any(k.lower() in ln.lower() for k in ignore_kw):
                    continue
                if re.match(r"^(01|1\s+2\s+3\s+4|16\s+15|17\s+18|19\s+20)", ln):
                    continue
                full_lines.append(ln)

        entries = []
        cur_buf = []
        for ln in full_lines:
            if re.match(r"^\d{1,3}\s+[A-Za-z]", ln) and cur_buf:
                entries.append(" ".join(cur_buf))
                cur_buf = [ln]
            else:
                cur_buf.append(ln)
        if cur_buf:
            entries.append(" ".join(cur_buf))

        for ent in entries:
            ent_clean = re.sub(r"\s+", " ", ent).strip()
            g_match = re.search(r"\b(Male|Female)\b", ent_clean, re.IGNORECASE)
            if not g_match:
                continue

            prefix_part = ent_clean[:g_match.start()].strip()
            suffix_part = ent_clean[g_match.end():].strip()

            prefix_no_sl = re.sub(r"^\d{1,3}\s+", "", prefix_part).strip()
            name_words = [w for w in prefix_no_sl.split() if not w.isdigit()]
            if len(name_words) < 2:
                continue

            if len(name_words) == 2:
                w_name = name_words[0].upper()
                f_name = name_words[1].upper()
            elif len(name_words) == 3:
                w_name = " ".join(name_words[:2]).upper()
                f_name = name_words[2].upper()
            else:
                w_name = " ".join(name_words[:-2]).upper()
                f_name = " ".join(name_words[-2:]).upper()

            toks = suffix_part.split()
            day_marks = []
            tot_att_val = None

            for idx_t, tk in enumerate(toks):
                tk_up = tk.upper().rstrip(",.")
                if tk_up in ["P", "NH", "NHP"]:
                    day_marks.append("P")
                elif tk_up in ["HD", "P/2"]:
                    day_marks.append("HD")
                elif tk_up in ["AB", "A", "0", "O", "40", "42", "20", "2", "Ο", "-"]:
                    day_marks.append("A")
                elif tk_up.isdigit() and 0 <= int(tk_up) <= 31 and len(day_marks) >= 15:
                    tot_att_val = float(tk_up)
                    break

            p_rem = re.search(r"P\s*:\s*-?\s*(\d+)", suffix_part, re.IGNORECASE)
            nh_rem = re.search(r"NHP?\s*:\s*-?\s*(\d+)", suffix_part, re.IGNORECASE)
            if p_rem:
                calc_from_rem = float(p_rem.group(1)) + (float(nh_rem.group(1)) if nh_rem else 0.0)
                if tot_att_val is None or tot_att_val == 0:
                    tot_att_val = calc_from_rem

            if tot_att_val is None:
                tot_att_val = float(len([m for m in day_marks if m == "P"]) + 0.5 * len([m for m in day_marks if m == "HD"]))

            if tot_att_val <= 0:
                continue

            punch_dates = []
            for d_idx, mk in enumerate(day_marks[:max_days], start=1):
                if mk in ["P", "HD"]:
                    punch_dates.append(f"{target_ym}-{d_idx:02d}")

            parsed_records.append({
                "Worker_Name": normalize_name_key(w_name),
                "Father_Husband_Name": normalize_name_key(f_name),
                "Punch_Days_Count": float(tot_att_val),
                "Punch_Dates_List": ",".join(punch_dates)
            })

    return pd.DataFrame(parsed_records)


def parse_tata_form_xvii_pdf(uploaded_pdf_file):
    if not PYPDF_AVAILABLE:
        return pd.DataFrame()
    reader = pypdf.PdfReader(uploaded_pdf_file)
    records = []
    header_keywords = [
        "FORM XVII", "REGISTER OF WAGES", "Name and address", "WAGES PERIOD",
        "Certified that the amount", "Signatory of the Certifying", "Total:-",
        "CIVIL WORK", "West Bokaro", "INDU SAO", "Serial No.", "Designation",
        "Basic Wages", "Dearness", "Overtime", "Other Cash", "Net Amount",
        "Signature", "Initial of", "Units of"
    ]
    all_lines = []
    for page in reader.pages:
        txt = page.extract_text()
        if not txt:
            continue
        page_lines = [l.strip() for l in txt.split("\n") if l.strip()]
        for l in page_lines:
            if any(k.lower() in l.lower() for k in header_keywords):
                continue
            if re.search(r"^1\s+2\s+3\s+4\s+5", l):
                continue
            all_lines.append(l)

    buffer = ""
    for line in all_lines:
        buffer = (buffer + " " + line).strip()
        rate_match = re.search(r"\b\d{3}\+\d{3}[\=\-\s]\d{3}\b", buffer)
        if rate_match:
            parts = buffer.split()
            if len(parts) >= 7 and parts[-1].isdigit():
                formula_idx = -1
                for p_i, p in enumerate(parts):
                    if re.search(r"\d{3}\+\d{3}", p):
                        formula_idx = p_i
                        break
                if formula_idx >= 3:
                    days_worked = float(parts[formula_idx - 1])
                    net_amount = float(parts[-1])

                    pre_tokens = parts[:formula_idx - 1]
                    if pre_tokens and pre_tokens[0].isdigit():
                        pre_tokens = pre_tokens[1:]

                    reg_sl_no = ""
                    if pre_tokens and pre_tokens[-1].isdigit():
                        reg_sl_no = pre_tokens[-1]
                        name_tokens = pre_tokens[:-1]
                    else:
                        name_tokens = [t for t in pre_tokens if not t.isdigit()]

                    clean_name = normalize_name_key(" ".join(name_tokens))
                    if clean_name and net_amount > 0:
                        records.append({
                            "Worker_Name": clean_name,
                            "Register_Sl_No": reg_sl_no,
                            "Approved_Days": days_worked,
                            "Net_Amount_Paid": net_amount
                        })
                    buffer = ""
    return pd.DataFrame(records)


# ----------------- PAYROLL & ADVANCE CARRY-FORWARD ENGINE -----------------
def calculate_statutory_pf_esic(punch_wages_only, stat_cfg=None):
    if punch_wages_only <= 0:
        return 0.0, 0.0
    cfg = stat_cfg or {}
    epf_cap = float(cfg.get("EPF_WAGE_CEILING", DEFAULT_EPF_WAGE_CEILING))
    epf_pct = float(cfg.get("EPF_RATE_PCT", DEFAULT_EPF_RATE_PCT)) / 100.0
    esic_cap = float(cfg.get("ESIC_WAGE_CEILING", DEFAULT_ESIC_WAGE_CEILING))
    esic_pct = float(cfg.get("ESIC_RATE_PCT", DEFAULT_ESIC_RATE_PCT)) / 100.0

    pf_eligible_wage = min(float(punch_wages_only), epf_cap) if epf_cap > 0 else float(punch_wages_only)
    pf_amt = round(pf_eligible_wage * epf_pct, 0)
    esic_amt = round(float(punch_wages_only) * esic_pct, 0) if (esic_cap <= 0 or float(punch_wages_only) <= esic_cap) else 0.0
    return pf_amt, esic_amt


def classify_advance_category(payment_mode, remarks):
    pm = str(payment_mode or "").strip().lower()
    rm = str(remarks or "").strip().lower()
    if "theft" in pm or "theft" in rm or "loss" in pm or "loss" in rm or "stolen" in rm or "damage" in rm:
        return "Theft/Loss"
    if "ppe" in pm or "ppe" in rm or "tool" in pm or "tool" in rm or "safety" in rm:
        return "PPE/Tools"
    if "fuel" in pm or "fuel" in rm or "diesel" in pm or "diesel" in rm or "petrol" in rm:
        return "Fuel"
    return "Cash/UPI"


def compute_monthly_payroll_and_advances(w_master, muster_df, adv_df, tata_df, sel_year, month_num, stat_cfg=None):
    target_ym = f"{sel_year}-{month_num:02d}"
    all_periods = set([target_ym])
    if not adv_df.empty and "Date" in adv_df.columns:
        for d in adv_df["Date"].astype(str):
            if len(d) >= 7 and d[:7] <= target_ym:
                all_periods.add(d[:7])
    if not muster_df.empty and "Date" in muster_df.columns:
        for d in muster_df["Date"].astype(str):
            if len(d) >= 7 and d[:7] <= target_ym:
                all_periods.add(d[:7])
    sorted_periods = sorted(list(all_periods))

    carry_fwd_map = {}
    results_for_target = {}

    for ym in sorted_periods:
        y_i = int(ym.split("-")[0])
        m_i = int(ym.split("-")[1])
        p_start = f"{y_i}-{m_i:02d}-01"
        p_end = f"{y_i}-{m_i:02d}-{calendar.monthrange(y_i, m_i)[1]:02d}"
        m_abbr = calendar.month_name[m_i][:3].lower()
        y_short = str(y_i)[-2:]

        def _p_match(v):
            s = str(v).strip().lower()
            return (ym in s) or (f"{m_abbr}-{y_i}" in s) or (f"{m_abbr}-{y_short}" in s)

        tata_p_df = pd.DataFrame(columns=TATA_COMPLIANCE_COLS)
        if not tata_df.empty and "Wages_Period" in tata_df.columns:
            tata_p_df = tata_df[tata_df["Wages_Period"].apply(_p_match)]

        for _, w in w_master.iterrows():
            wid = str(w["Worker_ID"])
            wname = str(w["Full_Name"])
            wfather = str(w.get("Father_Husband_Name", "")).strip()
            wdiv = str(w.get("Division", ""))
            wrole = str(w.get("Designation", ""))
            wskill = str(w.get("Skill_Category", ""))
            wwtype = str(w.get("Wage_Type", "DAILY_WAGE")).upper()
            wrate = float(pd.to_numeric(w.get("Base_Rate", 0.0), errors="coerce") or 0.0)
            w_wo = normalize_week_off(w.get("Week_Off_Day", "Sunday"))
            b_acc = str(w.get("Bank_Account_No", "")).strip()
            b_ifsc = str(w.get("Bank_IFSC_Code", "")).strip().upper()
            b_branch = str(w.get("Bank_Branch_Details", "")).strip().upper()

            opening_adv = carry_fwd_map.get(wid, 0.0)

            new_adv = 0.0
            adv_cat_totals = {"Cash/UPI": 0.0, "PPE/Tools": 0.0, "Fuel": 0.0, "Theft/Loss": 0.0}
            if not adv_df.empty and "Date" in adv_df.columns and "Worker_ID" in adv_df.columns:
                wa = adv_df[(adv_df["Worker_ID"].astype(str) == wid) &
                            (adv_df["Date"].astype(str) >= p_start) &
                            (adv_df["Date"].astype(str) <= p_end)]
                for _, a_rec in wa.iterrows():
                    amt_v = float(pd.to_numeric(a_rec.get("Amount", 0.0), errors="coerce") or 0.0)
                    if amt_v > 0:
                        new_adv += amt_v
                        cat_k = classify_advance_category(a_rec.get("Payment_Mode", ""), a_rec.get("Remarks", ""))
                        adv_cat_totals[cat_k] = adv_cat_totals.get(cat_k, 0.0) + amt_v

            total_adv_due = opening_adv + new_adv

            punch_days = 0.0
            non_punch_days = 0.0
            paid_leave_days = 0.0
            ot_hrs = 0.0
            if not muster_df.empty and "Date" in muster_df.columns and "Worker_ID" in muster_df.columns:
                wm = muster_df[(muster_df["Worker_ID"].astype(str) == wid) &
                               (muster_df["Date"].astype(str) >= p_start) &
                               (muster_df["Date"].astype(str) <= p_end)].copy()
                wm["Duty_Location"] = wm["Duty_Location"].apply(normalize_duty_type)

                wp = wm[wm["Duty_Location"] == "Punch"]
                punch_days = len(wp[wp["Attendance"] == "P"]) + (len(wp[wp["Attendance"] == "HD"]) * 0.5)

                wnp = wm[wm["Duty_Location"] == "Non-Punch"]
                non_punch_days = len(wnp[wnp["Attendance"] == "P"]) + (len(wnp[wnp["Attendance"] == "HD"]) * 0.5)

                paid_leave_days = float(len(wm[wm["Attendance"] == "L"]))
                ot_hrs = float(pd.to_numeric(wm["OT_Hours"], errors="coerce").fillna(0.0).sum())

            f17_days = 0.0
            f17_net = 0.0
            if not tata_p_df.empty:
                tm_by_id = tata_p_df[tata_p_df["Worker_ID"].astype(str).str.strip() == wid]
                if not tm_by_id.empty:
                    tm = tm_by_id
                else:
                    same_name_count = len(w_master[w_master["Full_Name"].apply(normalize_name_key) == normalize_name_key(wname)])
                    if same_name_count <= 1:
                        tm = tata_p_df[
                            (tata_p_df["Worker_ID"].astype(str).str.strip() == "") &
                            (tata_p_df["Worker_Name"].apply(normalize_name_key) == normalize_name_key(wname))
                        ]
                    else:
                        tm = pd.DataFrame()

                if not tm.empty:
                    f17_days = float(pd.to_numeric(tm["Approved_Days"], errors="coerce").fillna(0.0).sum())
                    f17_net = float(pd.to_numeric(tm["Net_Amount_Paid"], errors="coerce").fillna(0.0).sum())

            is_f17_higher = False

            if wwtype == "MONTHLY_FIXED":
                working_days_in_month = count_working_days_for_worker(y_i, m_i, w_wo)
                per_day_fixed = wrate / float(working_days_in_month)
                total_paid_days = min(float(working_days_in_month), punch_days + non_punch_days + paid_leave_days)
                gross_total = round(per_day_fixed * total_paid_days, 0)
                pf_ded = 0.0
                esic_ded = 0.0
                if f17_net > gross_total and f17_net > 0:
                    is_f17_higher = True
                adjustable_pool = max(0.0, gross_total - f17_net)
                adv_deducted = min(total_adv_due, adjustable_pool)
                closing_adv = max(0.0, total_adv_due - adv_deducted)
                non_punch_take_home = max(0.0, adjustable_pool - adv_deducted)
                total_net_payable = f17_net + non_punch_take_home
            else:
                total_paid_days = punch_days + non_punch_days
                punch_gross = round(punch_days * wrate, 0)
                ot_pay = (wrate / 8.0) * ot_hrs
                non_punch_gross = round((non_punch_days * wrate) + ot_pay, 0)
                gross_total = punch_gross + non_punch_gross

                pf_ded, esic_ded = calculate_statutory_pf_esic(punch_gross, stat_cfg)
                agreed_net_before_adv = max(0.0, gross_total - pf_ded - esic_ded)

                if f17_net > 0:
                    if f17_net > agreed_net_before_adv and non_punch_days == 0:
                        is_f17_higher = True
                    balance_topup_pool = max(0.0, agreed_net_before_adv - f17_net)
                else:
                    balance_topup_pool = agreed_net_before_adv

                adv_deducted = min(total_adv_due, balance_topup_pool)
                closing_adv = max(0.0, total_adv_due - adv_deducted)
                non_punch_take_home = max(0.0, balance_topup_pool - adv_deducted)
                total_net_payable = f17_net + non_punch_take_home

            carry_fwd_map[wid] = closing_adv

            if ym == target_ym:
                results_for_target[wid] = {
                    "Worker_ID": wid, "Worker_Name": wname, "Father_Husband_Name": wfather,
                    "Division": wdiv, "Designation": wrole, "Skill_Category": wskill,
                    "Wage_Type": wwtype, "Base_Rate": wrate, "Week_Off_Day": w_wo,
                    "Status": str(w.get("Status", "ACTIVE")).upper(),
                    "Bank_Account_No": b_acc, "Bank_IFSC_Code": b_ifsc, "Bank_Branch_Details": b_branch,
                    "Punch_Days": punch_days, "Non_Punch_Days": non_punch_days,
                    "Paid_Leave_Days": paid_leave_days, "Total_Days": total_paid_days,
                    "OT_Hours": ot_hrs, "Form_XVII_Days": f17_days, "Form_XVII_Net": f17_net,
                    "Is_F17_Higher": is_f17_higher,
                    "Gross_Wages": gross_total, "PF_Deduction": pf_ded, "ESIC_Deduction": esic_ded,
                    "Opening_Advance": opening_adv, "Month_New_Advance": new_adv,
                    "Adv_Cash_UPI": adv_cat_totals["Cash/UPI"],
                    "Adv_PPE_Tools": adv_cat_totals["PPE/Tools"],
                    "Adv_Fuel": adv_cat_totals["Fuel"],
                    "Adv_Theft_Loss": adv_cat_totals["Theft/Loss"],
                    "Total_Advance_Due": total_adv_due, "Advance_Deducted": adv_deducted,
                    "Closing_Carry_Forward": closing_adv, "Non_Punch_Net_Pay": non_punch_take_home,
                    "Net_Payable": total_net_payable
                }
    return results_for_target


# ----------------- PDF GENERATORS (BANK LETTER, 8-UP ID CARDS, BRIEF 3-UP SALARY SLIPS) -----------------
def generate_bank_authority_letter_pdf(bank_batch_type, records_list, cheque_no, cheque_date, letterhead_fn, letter_subtitle="SUB: Transfer of payment from our account to below A/C"):
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    letterhead_fn(pdf)

    pdf.set_y(56)
    pdf.set_left_margin(20)
    pdf.set_right_margin(20)

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(110, 5, "To,", ln=False)
    pdf.cell(60, 5, f"Date: {cheque_date}", align="R", ln=True)
    pdf.cell(170, 5, "The Branch Manager,", ln=True)
    pdf.cell(170, 5, "Bank of India", ln=True)

    pdf.ln(3)
    pdf.set_font("Helvetica", "BU", 10)
    pdf.cell(170, 5.5, "BANK DETAILS", align="C", ln=True)
    pdf.cell(170, 5.5, letter_subtitle, align="C", ln=True)

    pdf.ln(4)
    total_amount = sum([float(r.get("AMOUNT", 0.0) or 0.0) for r in records_list])
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(170, 5, "Dear Sir,", ln=True)
    pdf.set_font("Helvetica", "", 9.5)
    body_txt = (
        f"We request you to transfer Rs. {total_amount:.0f}/- from our Current A/C No. "
        f"{COMPANY_CURRENT_AC} to following account as per the payment details given "
        f"ch.no. {cheque_no} Dated: {cheque_date}"
    )
    pdf.multi_cell(170, 5, body_txt)
    pdf.ln(4)

    col_widths = [12, 46, 22, 36, 24, 30]
    headers = ["SL.NO", "NAME", "AMOUNT", "ACCOUNT NO", "IFSC CODE", "BANK & BRANCH"]

    pdf.set_fill_color(241, 245, 249)
    pdf.set_draw_color(0, 0, 0)
    pdf.set_line_width(0.3)
    pdf.set_font("Helvetica", "B", 8)
    for w, h in zip(col_widths, headers):
        pdf.cell(w, 7, h, border=1, align="C", fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    for idx, r in enumerate(records_list, start=1):
        amt_fmt = f"{float(r.get('AMOUNT', 0.0) or 0.0):.0f}"
        pdf.cell(col_widths[0], 6.5, str(idx), border=1, align="C")
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(col_widths[1], 6.5, str(r.get("NAME", ""))[:26], border=1, align="L")
        pdf.cell(col_widths[2], 6.5, amt_fmt, border=1, align="R")
        pdf.set_font("Courier", "B", 8)
        pdf.cell(col_widths[3], 6.5, str(r.get("BENEFICIARY ACCOUNT NO", "")), border=1, align="C")
        pdf.cell(col_widths[4], 6.5, str(r.get("IFSC CODE", "")), border=1, align="C")
        pdf.set_font("Helvetica", "", 7.5)
        pdf.cell(col_widths[5], 6.5, str(r.get("BANK & BRANCH DETAILS", ""))[:18], border=1, align="L")
        pdf.ln()

    pdf.set_fill_color(248, 250, 252)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(col_widths[0] + col_widths[1], 7, "TOTAL:", border=1, align="R", fill=True)
    pdf.cell(col_widths[2], 7, f"{total_amount:.0f}", border=1, align="R", fill=True)
    pdf.cell(col_widths[3] + col_widths[4] + col_widths[5], 7, "", border=1, fill=True)
    pdf.ln(8)

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(170, 5, "THANKING YOU", ln=True)
    pdf.ln(8)

    y_sign = pdf.get_y()
    pdf.set_xy(20, y_sign)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(65, 5, "M/s INDU SAO", align="C")

    pdf.set_xy(20, y_sign + 18)
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(65, 5, "Proprietor", align="C")

    pdf.set_xy(125, y_sign + 18)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(65, 5, "Bank Sign & Stamp", align="C")

    pdf.set_fill_color(244, 180, 0)
    pdf.rect(0, 288, 210, 2.5, style="F")
    pdf.set_fill_color(56, 163, 241)
    pdf.rect(0, 290.5, 210, 6.5, style="F")

    return bytes(pdf.output())


def generate_atm_id_cards_pdf(workers_df, logo_fn, load_media_fn=None):
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)

    card_w, card_h = 85.6, 54.0
    margin_x, margin_y = 14.0, 14.0
    gap_x, gap_y = 10.8, 16.0

    records = workers_df.to_dict(orient="records")
    for idx, emp in enumerate(records):
        slot = idx % 8
        if slot == 0:
            pdf.add_page()

        col, row = slot % 2, slot // 2
        x0 = margin_x + col * (card_w + gap_x)
        y0 = margin_y + row * (card_h + gap_y)

        pdf.set_draw_color(100, 116, 139)
        pdf.set_line_width(0.35)
        pdf.rect(x0, y0, card_w, card_h, style="D")

        pdf.set_fill_color(56, 163, 241)
        pdf.rect(x0, y0, card_w, 12.5, style="F")
        pdf.set_fill_color(244, 180, 0)
        pdf.rect(x0, y0 + 12.5, card_w, 1.3, style="F")

        card_logo = logo_fn()
        if card_logo:
            pdf.image(card_logo, x=x0 + 2.2, y=y0 + 1.8, w=12.8, h=8.8)

        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_xy(x0 + 16.5, y0 + 1.8)
        pdf.cell(66, 4.5, "M/s INDU SAO", ln=True)
        pdf.set_font("Helvetica", "B", 6.2)
        pdf.set_x(x0 + 16.5)
        pdf.cell(66, 3.5, "TATA STEEL WEST BOKARO | VENDOR CODE: ID47")

        wid = str(emp.get("Worker_ID", ""))
        pdf.set_fill_color(15, 23, 42)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Courier", "B", 8.5)
        pdf.set_xy(x0 + 57.5, y0 + 16.0)
        pdf.cell(25.0, 5.5, wid, align="C", fill=True)

        pdf.set_draw_color(148, 163, 184)
        pdf.set_fill_color(248, 250, 252)
        pdf.rect(x0 + 3.5, y0 + 16.0, 19.0, 23.0, style="DF")

        photo_b64 = resolve_worker_photo_b64(emp, load_media_fn)
        photo_drawn = False
        if photo_b64 and len(photo_b64) > 50:
            try:
                img_stream = io.BytesIO(base64.b64decode(photo_b64))
                pdf.image(img_stream, x=x0 + 3.7, y=y0 + 16.2, w=18.6, h=22.6)
                photo_drawn = True
            except Exception:
                photo_drawn = False

        if not photo_drawn:
            pdf.set_text_color(100, 116, 139)
            pdf.set_font("Helvetica", "", 6)
            pdf.set_xy(x0 + 3.5, y0 + 25.5)
            pdf.cell(19.0, 3.5, "PHOTO", align="C")

        wname = str(emp.get("Full_Name", "")).upper()[:24]
        wfather = str(emp.get("Father_Husband_Name", "")).strip().upper()[:22]
        wrole = str(emp.get("Designation", ""))[:26]
        wdiv = str(emp.get("Division", ""))
        wphone = str(emp.get("Contact_No", "")) or "N/A"
        wref = str(emp.get("Govt_ID_Ref", "")) or wid

        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 9.2)
        pdf.set_xy(x0 + 24.5, y0 + 21.8)
        pdf.cell(59, 4.2, wname)

        pdf.set_font("Helvetica", "B", 7.0)
        pdf.set_text_color(55, 48, 163)
        pdf.set_xy(x0 + 24.5, y0 + 26.2)
        pdf.cell(59, 3.6, wrole)

        pdf.set_text_color(51, 65, 85)
        pdf.set_font("Helvetica", "", 6.4)
        pdf.set_xy(x0 + 24.5, y0 + 30.0)
        if wfather:
            pdf.cell(59, 3.3, f"S/o W/o: {wfather}")
        else:
            pdf.cell(59, 3.3, f"Dept: {wdiv}")
        pdf.set_xy(x0 + 24.5, y0 + 33.5)
        pdf.cell(59, 3.3, f"ID: {wref} | Mob: {wphone}")

        pdf.set_fill_color(241, 245, 249)
        pdf.rect(x0, y0 + 44.5, card_w, 9.5, style="F")
        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "B", 6.2)
        pdf.set_xy(x0 + 3.5, y0 + 46.2)
        pdf.cell(46, 3.5, "ISO 45001:2018 Certified")
        pdf.set_xy(x0 + 3.5, y0 + 49.5)
        pdf.set_font("Helvetica", "", 5.8)
        pdf.cell(46, 3.2, "Sondiha, Chainpur, Ramgarh (JH)")

        pdf.set_font("Helvetica", "B", 6.3)
        pdf.set_xy(x0 + 49.0, y0 + 49.0)
        pdf.cell(35, 3.5, "Authorised Signatory", align="C")

    return bytes(pdf.output())


def generate_compact_salary_slips_pdf(slip_records, wage_period_label, logo_fn, stat_cfg=None):
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)

    cfg = stat_cfg or {}
    epf_pct_disp = f"{float(cfg.get('EPF_RATE_PCT', DEFAULT_EPF_RATE_PCT)):g}%"
    esic_pct_disp = f"{float(cfg.get('ESIC_RATE_PCT', DEFAULT_ESIC_RATE_PCT)):g}%"

    slip_w, slip_h = 186.0, 86.0
    margin_x, margin_y, gap_y = 12.0, 10.0, 9.0

    for idx, s in enumerate(slip_records):
        slot = idx % 3
        if slot == 0:
            pdf.add_page()

        x0 = margin_x
        y0 = margin_y + slot * (slip_h + gap_y)

        pdf.set_draw_color(30, 41, 59)
        pdf.set_line_width(0.4)
        pdf.rect(x0, y0, slip_w, slip_h, style="D")

        pdf.set_fill_color(56, 163, 241)
        pdf.rect(x0, y0, slip_w, 12.5, style="F")
        pdf.set_fill_color(244, 180, 0)
        pdf.rect(x0, y0 + 12.5, slip_w, 1.2, style="F")

        logo_s = logo_fn()
        if logo_s:
            pdf.image(logo_s, x=x0 + 2.5, y=y0 + 1.4, w=14.0, h=9.6)

        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 11.2)
        pdf.set_xy(x0 + 18.5, y0 + 1.8)
        pdf.cell(108, 4.8, "M/s INDU SAO")
        pdf.set_font("Helvetica", "B", 6.6)
        pdf.set_xy(x0 + 18.5, y0 + 6.8)
        pdf.cell(108, 3.8, "Sondiha, Chainpur, Ramgarh (JH) | GST: 20AUOPK2982K1ZC | Vendor: ID47")

        pdf.set_fill_color(15, 23, 42)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7.8)
        pdf.set_xy(x0 + 132.0, y0 + 2.8)
        pdf.cell(51.0, 6.8, f"PAY SLIP: {wage_period_label}", align="C", fill=True)

        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 7.6)
        pdf.set_xy(x0 + 3.0, y0 + 15.2)
        f_txt = f" (S/o W/o {s['Father_Husband_Name']})" if str(s.get("Father_Husband_Name", "")).strip() else ""
        pdf.cell(108, 4.3, f"{s['Worker_Name']}{f_txt} [{s['Worker_ID']}]")
        pdf.cell(72, 4.3, f"{s['Designation']} [{s['Skill_Category']}]", align="R")

        pdf.set_font("Helvetica", "", 7.2)
        pdf.set_xy(x0 + 3.0, y0 + 19.6)
        b_disp = s["Bank_Account_No"] if s["Bank_Account_No"] else "Cash"
        i_disp = s["Bank_IFSC_Code"] if s["Bank_IFSC_Code"] else "N/A"
        pdf.cell(94, 4.0, f"Dept: {s['Division']}  |  Rate: Rs.{s['Base_Rate']:.0f}")
        pdf.cell(86, 4.0, f"A/C: {b_disp} ({i_disp})", align="R")

        t_y = y0 + 25.0
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(100, 116, 139)
        pdf.set_line_width(0.25)
        pdf.set_font("Helvetica", "B", 6.8)

        w_cols = [18, 20, 16, 26, 22, 22, 24, 38]
        h_cols = ["Punch", "Non-Punch", "OT Hrs", "Gross", f"PF ({epf_pct_disp})", f"ESIC ({esic_pct_disp})", "Adv. Ded.", "NET PAYABLE"]
        pdf.set_xy(x0, t_y)
        for wc, hc in zip(w_cols, h_cols):
            pdf.cell(wc, 6.2, hc, border=1, align="C", fill=True)

        pdf.set_xy(x0, t_y + 6.2)
        pdf.set_font("Helvetica", "", 7.4)
        pdf.cell(w_cols[0], 7.2, f"{s['Punch_Days']:.1f} d", border=1, align="C")
        pdf.cell(w_cols[1], 7.2, f"{s['Non_Punch_Days']:.1f} d", border=1, align="C")
        pdf.cell(w_cols[2], 7.2, f"{s['OT_Hours']:.1f} h", border=1, align="C")
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.cell(w_cols[3], 7.2, f"Rs.{s['Gross_Wages']:,.0f}", border=1, align="R")
        pdf.set_font("Helvetica", "", 7.4)
        pdf.cell(w_cols[4], 7.2, f"Rs.{s['PF_Deduction']:,.0f}", border=1, align="R")
        pdf.cell(w_cols[5], 7.2, f"Rs.{s['ESIC_Deduction']:,.0f}", border=1, align="R")
        pdf.cell(w_cols[6], 7.2, f"Rs.{s['Advance_Deducted']:,.0f}", border=1, align="R")
        pdf.set_fill_color(236, 253, 245)
        pdf.set_font("Helvetica", "B", 8.0)
        pdf.cell(w_cols[7], 7.2, f"Rs.{s['Net_Payable']:,.0f}/-", border=1, align="R", fill=True)

        adv_parts = []
        if float(s.get("Opening_Advance", 0)) > 0:
            adv_parts.append(f"Prev. Bal: Rs.{s['Opening_Advance']:,.0f}")
        if float(s.get("Adv_Cash_UPI", 0)) > 0:
            adv_parts.append(f"Cash/UPI: Rs.{s['Adv_Cash_UPI']:,.0f}")
        if float(s.get("Adv_PPE_Tools", 0)) > 0:
            adv_parts.append(f"PPE/Tools: Rs.{s['Adv_PPE_Tools']:,.0f}")
        if float(s.get("Adv_Fuel", 0)) > 0:
            adv_parts.append(f"Fuel: Rs.{s['Adv_Fuel']:,.0f}")
        if float(s.get("Adv_Theft_Loss", 0)) > 0:
            adv_parts.append(f"Theft/Loss: Rs.{s['Adv_Theft_Loss']:,.0f}")
        if float(s.get("Closing_Carry_Forward", 0)) > 0:
            adv_parts.append(f"Bal. Next Month: Rs.{s['Closing_Carry_Forward']:,.0f}")

        if adv_parts:
            pdf.set_font("Helvetica", "B", 6.8)
            pdf.set_text_color(30, 41, 59)
            pdf.set_xy(x0 + 3.0, y0 + 40.5)
            pdf.cell(180, 4.0, "Adv. Breakup: " + "  |  ".join(adv_parts))

        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 7.6)
        pdf.set_xy(x0 + 8.0, y0 + 73.5)
        pdf.cell(55, 4.5, "Employee Sign / Thumb", align="C")

        pdf.set_xy(x0 + 118.0, y0 + 67.5)
        pdf.cell(60, 4.2, "For M/s INDU SAO", align="C")
        pdf.set_xy(x0 + 118.0, y0 + 76.0)
        pdf.cell(60, 4.2, "Authorised Signatory", align="C")

        if slot < 2:
            cut_y = y0 + slip_h + (gap_y / 2.0)
            pdf.set_draw_color(148, 163, 184)
            pdf.set_line_width(0.2)
            for cx in range(int(x0), int(x0 + slip_w), 4):
                pdf.line(cx, cut_y, cx + 2, cut_y)

    return bytes(pdf.output())


# ----------------- MULTI-DIVISION FILTER HELPER -----------------
def filter_workers_by_allowed_division(df, allowed_division):
    if df is None or df.empty or "Division" not in df.columns:
        return df
    allowed_list = parse_allowed_divisions_list(allowed_division)
    if not allowed_list:
        return df
    allowed_lower = {x.lower() for x in allowed_list}
    return df[df["Division"].astype(str).str.strip().str.lower().isin(allowed_lower)].copy()


# ----------------- MAIN RENDER ENTRYPOINT FOR ATTENDANCE MODULE (ALL 8 VIEWS) -----------------
def render_attendance_module(
    current_view, load_fn, save_fn, current_user, user_display_name, current_role,
    letterhead_fn, logo_fn, allowed_division="All Divisions",
    load_media_fn=None, save_media_fn=None
):
    is_admin = (str(current_role).upper() == "ADMIN")
    allowed_div_list = [] if is_admin else parse_allowed_divisions_list(allowed_division)
    is_div_restricted = (len(allowed_div_list) > 0)

    # 1. EMPLOYEE ENROLMENT
    if current_view == "➕ Employee Enrolment":
        st.markdown("#### Employee Enrolment")
        st.caption("Permanent IS-1001 Employee Codes, Strict Uniqueness (Mobile / Bank A/C / 12-Digit ID), and Smart Excel Upsert")

        wage_rates_df = get_active_wage_rates_df(load_fn)
        rate_lookup = dict(zip(wage_rates_df["Skill_Category"], wage_rates_df["Total_Daily_Rate"]))
        entry_mode = st.radio("Enrolment Method", ["Single Employee Form", "Bulk Excel/CSV Upload (Add & Update)"], horizontal=True)

        if entry_mode == "Single Employee Form":
            c_form, c_info = st.columns([1.35, 0.65], gap="large")
            with c_form:
                with st.container(border=True):
                    w_df_current = load_fn("worker_master")
                    next_wid = generate_next_worker_id("", w_df_current)
                    st.caption(f"Assigned Permanent Employee Code: **{next_wid}** (Remains permanent across department transfers)")

                    all_known_divs = get_available_divisions(w_df_current)
                    if is_div_restricted:
                        div_choices = allowed_div_list
                    else:
                        div_choices = all_known_divs + ["Other (Custom Department)"]

                    w_div_sel = st.selectbox("Department / Division", div_choices, disabled=(is_div_restricted and len(div_choices) == 1), key="enrol_div")
                    custom_div_in = ""
                    if w_div_sel == "Other (Custom Department)":
                        custom_div_in = st.text_input("Specify Custom Department / Division Name", placeholder="e.g. Security / Stores / Canteen", key="enrol_custom_div").strip()

                    c_np1, c_np2 = st.columns([1.6, 1.0])
                    with c_np1:
                        w_name = st.text_input("Full Official Name", key="enrol_name").strip()
                        w_father = st.text_input("Father's / Husband's Name", placeholder="Distinguishes duplicate names in Form XVI/XVII", key="enrol_father").strip()
                        w_ref = st.text_input("12-Digit Govt Identity Number (Unique)", placeholder="e.g. 111122223333", key="enrol_ref").strip()
                    with c_np2:
                        w_photo_file = st.file_uploader("Passport Photo (Optional)", type=["jpg", "jpeg", "png"], key="enrol_photo")
                        if w_photo_file:
                            st.image(w_photo_file, width=85)

                    if w_div_sel == "Fleet Operations":
                        role_choices = FLEET_ROLES
                    elif w_div_sel == "Civil Construction":
                        role_choices = CIVIL_ROLES
                    else:
                        role_choices = GENERAL_STAFF_ROLES + [r for r in CIVIL_ROLES if r != "Other (Custom Entry)"]

                    sel_role = st.selectbox("Designation / Role", role_choices, key="enrol_role")
                    custom_role = st.text_input("Specify Custom Role", key="enrol_custom_role").strip() if sel_role == "Other (Custom Entry)" else ""

                    c_w1, c_w2, c_w3 = st.columns([1.0, 1.1, 1.0])
                    with c_w1:
                        w_wage_type = st.selectbox("Wage Model", ["DAILY_WAGE", "MONTHLY_FIXED"], key="enrol_wage_type")
                    with c_w2:
                        if w_wage_type == "DAILY_WAGE":
                            w_skill_cat = st.selectbox("Skill Category", SKILL_CATEGORIES, key="enrol_skill_cat")
                        else:
                            w_skill_cat = "Monthly Fixed"
                            st.text_input("Skill Category", value="Monthly Fixed", disabled=True, key="enrol_skill_fixed")
                    with c_w3:
                        if w_wage_type == "DAILY_WAGE":
                            auto_rate_val = float(rate_lookup.get(w_skill_cat, 565.0))
                            w_rate = st.number_input("Agreed Daily Wage Rate (₹)", min_value=100.0, value=auto_rate_val, step=10.0, key=f"enrol_rate_{w_skill_cat}")
                        else:
                            w_rate = st.number_input("Agreed Monthly Salary (₹)", min_value=1000.0, value=18000.0, step=500.0, key="enrol_rate_monthly")

                    c_wo1, c_wo2 = st.columns(2)
                    with c_wo1:
                        w_week_off = st.selectbox("Fixed Weekly Off Day", WEEK_DAYS_OPTIONS, index=0, key="enrol_week_off")
                    with c_wo2:
                        w_contact = st.text_input("Contact Mobile Number (10 Digits • Unique)", placeholder="e.g. 9835100001", key="enrol_contact").strip()

                    st.markdown("###### Bank Transfer Details (Unique A/C & Validated IFSC)")
                    b_acc = st.text_input("Bank Account Number (Unique • Spaces auto-removed)", placeholder="e.g. 482010110001234", key="enrol_b_acc").strip()
                    c_b1, c_b2 = st.columns(2)
                    with c_b1:
                        b_ifsc = st.text_input("IFSC Code (11 Characters)", placeholder="e.g. BKID0004869", key="enrol_b_ifsc").strip().upper()
                    with c_b2:
                        b_branch = st.text_input("Bank & Branch", placeholder="e.g. BOI SARUBERA", key="enrol_b_branch").strip().upper()

                    w_status = st.selectbox("Employment Status", ["ACTIVE", "INACTIVE"], key="enrol_status")

                    if st.button("Save Employee Record", type="primary", use_container_width=True):
                        final_div = normalize_division_name(custom_div_in) if w_div_sel == "Other (Custom Department)" else w_div_sel
                        final_role = custom_role if sel_role == "Other (Custom Entry)" and custom_role else sel_role

                        cleaned_fields, val_errors = validate_and_clean_employee_fields(w_contact, w_ref, b_acc, b_ifsc)
                        w_df = load_fn("worker_master")
                        uniq_errors = check_employee_uniqueness(cleaned_fields, w_df)
                        all_errs = val_errors + uniq_errors

                        if not w_name:
                            st.error("Employee Name is mandatory.")
                        elif w_div_sel == "Other (Custom Department)" and not custom_div_in:
                            st.error("Please type the custom Department / Division name.")
                        elif sel_role == "Other (Custom Entry)" and not custom_role:
                            st.error("Please specify custom role.")
                        elif all_errs:
                            for err_msg in all_errs:
                                st.error(f"❌ {err_msg}")
                        else:
                            fresh_wid = generate_next_worker_id("", w_df)
                            b64_photo = compress_photo_to_base64(w_photo_file)
                            photo_flag = ""
                            if b64_photo:
                                if save_media_fn and save_media_fn(f"EMP_{fresh_wid}", b64_photo):
                                    photo_flag = "SAVED"
                                else:
                                    photo_flag = b64_photo

                            new_row = {
                                "Worker_ID": fresh_wid, "Full_Name": w_name,
                                "Father_Husband_Name": w_father, "Govt_ID_Ref": cleaned_fields["Govt_ID_Ref"],
                                "Division": final_div, "Designation": final_role, "Wage_Type": w_wage_type,
                                "Skill_Category": w_skill_cat, "Base_Rate": w_rate, "Week_Off_Day": w_week_off,
                                "Contact_No": cleaned_fields["Contact_No"], "Bank_Account_No": cleaned_fields["Bank_Account_No"],
                                "Bank_IFSC_Code": cleaned_fields["Bank_IFSC_Code"],
                                "Bank_Branch_Details": b_branch, "Status": w_status,
                                "Created_Date": datetime.date.today().strftime("%Y-%m-%d"),
                                "Photo_Base64": photo_flag
                            }
                            updated_w_df = pd.concat([w_df, pd.DataFrame([new_row])], ignore_index=True)
                            if save_fn("worker_master", updated_w_df[WORKER_MASTER_COLS]):
                                st.success(f"Employee {w_name} ({fresh_wid}) enrolled in {final_div}!")
                                st.rerun()

            with c_info:
                with st.container(border=True):
                    st.markdown("###### Validation & Uniqueness Rules")
                    st.caption("• **Employee Code:** Permanent `IS-1001` series (never changes when new employees are added).")
                    st.caption("• **Same Name Allowed:** Two employees can have the same `Full_Name`.")
                    st.caption("• **Strictly Unique:** Mobile No (10 digits), 12-Digit Govt ID, and Bank A/C cannot coincide across employees.")
                    st.caption("• **IFSC Code:** 11 chars (`4 letters + 0 + 6 branch chars`).")
                    st.markdown("---")
                    st.markdown("###### Active Daily Wage Rates")
                    for _, rr in wage_rates_df.iterrows():
                        st.caption(f"• **{rr['Skill_Category']}:** ₹{float(rr['Total_Daily_Rate']):,.0f}/day")

        else:
            with st.container(border=True):
                st.markdown("###### 1. Download Template or Export Master Roster")
                st.caption("Tip: Export your current roster from **Master Register & ID Cards**, edit in Excel, add new rows at the bottom (leave `Worker_ID` blank for new employees), and upload below.")
                tpl_bytes, tpl_ext = build_bulk_employee_template_excel(allowed_division if is_div_restricted else "Fleet Operations")
                tpl_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if tpl_ext == "xlsx" else "text/csv"
                st.download_button(
                    label=f"📥 Download Blank Enrolment Template (.{tpl_ext})",
                    data=tpl_bytes,
                    file_name=f"M_s_INDU_SAO_Employee_Enrolment_Template.{tpl_ext}",
                    mime=tpl_mime,
                    type="secondary"
                )

                st.markdown("---")
                st.markdown("###### 2. Upload Completed Employee Roster (Smart Update + Add New)")
                if "bulk_uploader_nonce" not in st.session_state:
                    st.session_state["bulk_uploader_nonce"] = 0
                up_file = st.file_uploader("Upload CSV / XLSX File", type=["csv", "xlsx"], key=f"bulk_roster_up_{st.session_state['bulk_uploader_nonce']}")
                if up_file:
                    b_df = pd.read_csv(up_file, dtype=str) if up_file.name.lower().endswith(".csv") else pd.ExcelFile(up_file).parse(0, dtype=str)
                    b_df.columns = [str(c).strip() for c in b_df.columns]

                    w_df_live = load_fn("worker_master")
                    update_items, new_rows, unchanged_cnt, error_rows = parse_and_validate_bulk_roster_df(
                        b_df, w_df_live, rate_lookup, is_div_restricted, allowed_div_list
                    )

                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("🔄 To Update (Edited)", len(update_items))
                    m2.metric("➕ New Employees", len(new_rows))
                    m3.metric("⏸️ Unchanged (Keep As-Is)", unchanged_cnt)
                    m4.metric("⚠️ Duplicate / Errors", len(error_rows))

                    chosen_updates = []
                    if update_items:
                        st.markdown("###### 🔄 Review Existing Employees to Update (Uncheck any row to leave unchanged)")
                        upd_table_df = pd.DataFrame([
                            {"Apply": True, "Worker_ID": u["Worker_ID"], "Full_Name": u["Full_Name"], "Changed_Fields": u["Changed_Fields"]}
                            for u in update_items
                        ])
                        edited_upd_tbl = st.data_editor(
                            upd_table_df,
                            use_container_width=True,
                            hide_index=True,
                            disabled=["Worker_ID", "Full_Name", "Changed_Fields"],
                            key=f"bulk_upd_chk_{st.session_state['bulk_uploader_nonce']}"
                        )
                        apply_wids = set(edited_upd_tbl[edited_upd_tbl["Apply"] == True]["Worker_ID"].astype(str).tolist())
                        chosen_updates = [u for u in update_items if u["Worker_ID"] in apply_wids]

                    chosen_new_rows = []
                    if new_rows:
                        st.markdown("###### ➕ Review New Employees to Add (Uncheck any row to skip)")
                        new_table_df = pd.DataFrame(new_rows)[["Add", "Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "Division", "Designation", "Base_Rate", "Contact_No", "Bank_Account_No"]]
                        edited_new_tbl = st.data_editor(
                            new_table_df,
                            use_container_width=True,
                            hide_index=True,
                            disabled=["Worker_ID"],
                            key=f"bulk_new_chk_{st.session_state['bulk_uploader_nonce']}"
                        )
                        add_wids = set(edited_new_tbl[edited_new_tbl["Add"] == True]["Worker_ID"].astype(str).tolist())
                        chosen_new_rows = [{k: v for k, v in nr.items() if k != "Add"} for nr in new_rows if nr["Worker_ID"] in add_wids]

                    if error_rows:
                        st.warning(f"⚠️ **{len(error_rows)} rows** have duplicate Mobile / Bank A/C / 12-Digit ID or format errors and will be skipped:")
                        err_df_export = pd.DataFrame(error_rows)
                        st.download_button(
                            label=f"📥 Download {len(error_rows)} Skipped Error Rows (CSV)",
                            data=err_df_export.to_csv(index=False).encode("utf-8"),
                            file_name=f"Skipped_Error_Rows_{datetime.date.today().strftime('%Y%m%d')}.csv",
                            mime="text/csv",
                            type="secondary"
                        )
                        with st.expander(f"🔍 View {len(error_rows)} Skipped / Error Rows Details", expanded=True):
                            st.dataframe(err_df_export[["Excel_Row", "Full_Name", "Error_Reason"]], use_container_width=True, hide_index=True)

                    total_valid_actions = len(chosen_updates) + len(chosen_new_rows)
                    if total_valid_actions > 0:
                        btn_lbl = f"🚀 Commit {len(chosen_updates)} Updates & {len(chosen_new_rows)} New Employees"
                        if error_rows:
                            btn_lbl += f" (Skip {len(error_rows)} Errors)"
                        if st.button(btn_lbl, type="primary", use_container_width=True, key=f"btn_commit_bulk_{st.session_state['bulk_uploader_nonce']}"):
                            latest_db_df = load_fn("worker_master").copy()
                            for u in chosen_updates:
                                mask_u = latest_db_df["Worker_ID"].astype(str).str.strip().str.upper() == u["Worker_ID"].upper()
                                upd_fields_no_id = {k: v for k, v in u["updated_dict"].items() if k != "Worker_ID"}
                                latest_db_df = safe_update_df_rows(latest_db_df, mask_u, upd_fields_no_id)

                            if chosen_new_rows:
                                final_clean_new = []
                                cur_temp_df = latest_db_df.copy()
                                for nr in chosen_new_rows:
                                    u_chk = check_employee_uniqueness(nr, cur_temp_df)
                                    if not u_chk:
                                        nr_copy = dict(nr)
                                        nr_copy["Worker_ID"] = generate_next_worker_id("", cur_temp_df)
                                        final_clean_new.append(nr_copy)
                                        cur_temp_df = pd.concat([cur_temp_df, pd.DataFrame([nr_copy])], ignore_index=True)
                                if final_clean_new:
                                    latest_db_df = pd.concat([latest_db_df, pd.DataFrame(final_clean_new)], ignore_index=True)

                            if save_fn("worker_master", latest_db_df[WORKER_MASTER_COLS]):
                                st.session_state["bulk_uploader_nonce"] += 1
                                st.success(f"Done! Updated **{len(chosen_updates)}** existing employees and added **{len(chosen_new_rows)}** new employees.")
                                st.rerun()
                    elif not error_rows:
                        st.info("No changes or new employees selected to commit.")

    # 2. STATUTORY WAGE RATES & EDITABLE EPF/ESIC CEILING MASTER
    elif current_view == "⚖️ Statutory Wage Rates":
        st.markdown("#### Statutory Minimum Wage & PF/ESIC Ceiling Master")
        wage_rates_df = get_active_wage_rates_df(load_fn)
        stat_cfg = get_active_statutory_config(load_fn)
        w_master = filter_workers_by_allowed_division(load_fn("worker_master"), allowed_division if is_div_restricted else "All Divisions")

        c_kpi1, c_kpi2, c_kpi3, c_kpi4 = st.columns(4)
        kpi_cols = [c_kpi1, c_kpi2, c_kpi3, c_kpi4]
        for idx, cat in enumerate(SKILL_CATEGORIES):
            cnt = len(w_master[(w_master["Status"].astype(str).str.upper() == "ACTIVE") & (w_master["Skill_Category"].astype(str) == cat)]) if not w_master.empty and "Skill_Category" in w_master.columns else 0
            cur_r = float(wage_rates_df[wage_rates_df["Skill_Category"] == cat]["Total_Daily_Rate"].iloc[0])
            kpi_cols[idx].metric(f"{cat}", f"₹{cur_r:,.0f} / day", f"{cnt} Active Workers")

        with st.container(border=True):
            st.markdown("###### 📋 Category-Wise Daily Minimum Wage Rates")
            edited_rates_df = st.data_editor(
                wage_rates_df[WAGE_MASTER_COLS], use_container_width=True, hide_index=True, disabled=["Skill_Category"], key="wage_rate_editor"
            )
            b_col1, b_col2 = st.columns([1.4, 1.0])
            with b_col1:
                if st.button("🚀 Save Rates & Update All Daily Wage Workers", type="primary", use_container_width=True):
                    cleaned_rates, new_rate_map = [], {}
                    for _, r in edited_rates_df.iterrows():
                        cat = str(r["Skill_Category"])
                        b_pay = float(pd.to_numeric(r["Basic_Pay"], errors="coerce") or 0.0)
                        vda_pay = float(pd.to_numeric(r["VDA_Allowance"], errors="coerce") or 0.0)
                        tot_pay = float(pd.to_numeric(r["Total_Daily_Rate"], errors="coerce") or 0.0)
                        orig_row = wage_rates_df[wage_rates_df["Skill_Category"] == cat].iloc[0]
                        if (b_pay != float(orig_row["Basic_Pay"]) or vda_pay != float(orig_row["VDA_Allowance"])) and tot_pay == float(orig_row["Total_Daily_Rate"]):
                            tot_pay = b_pay + vda_pay
                        elif tot_pay <= 0:
                            tot_pay = b_pay + vda_pay
                        new_rate_map[cat] = tot_pay
                        cleaned_rates.append({
                            "Skill_Category": cat, "Basic_Pay": b_pay, "VDA_Allowance": vda_pay, "Total_Daily_Rate": tot_pay,
                            "Effective_From": str(r["Effective_From"]).strip() or datetime.date.today().strftime("%Y-%m-%d"),
                            "Remarks": str(r["Remarks"]).strip()
                        })
                    save_fn("wage_rate_master", pd.DataFrame(cleaned_rates)[WAGE_MASTER_COLS])

                    full_w_master = load_fn("worker_master")
                    updated_count = 0
                    if not full_w_master.empty and "Wage_Type" in full_w_master.columns:
                        full_w_master["Skill_Category"] = full_w_master["Skill_Category"].astype(object)
                        full_w_master["Base_Rate"] = pd.to_numeric(full_w_master["Base_Rate"], errors="coerce").fillna(0.0).astype(float)
                        for idx, wr in full_w_master.iterrows():
                            if str(wr.get("Wage_Type", "")).upper() == "DAILY_WAGE":
                                w_cat = normalize_skill_category(wr.get("Skill_Category", ""), wr.get("Designation", ""), wr.get("Base_Rate", 0), "DAILY_WAGE")
                                full_w_master.at[idx, "Skill_Category"] = w_cat
                                if w_cat in new_rate_map:
                                    full_w_master.at[idx, "Base_Rate"] = float(new_rate_map[w_cat])
                                    updated_count += 1
                        save_fn("worker_master", full_w_master[WORKER_MASTER_COLS])
                    st.success(f"Updated rates for **{updated_count} Daily Wage Workers**!")
                    st.rerun()

            with b_col2:
                if st.button("🔄 Auto-Assign Skill Categories & Defaults", type="secondary", use_container_width=True):
                    full_w_master = load_fn("worker_master")
                    if not full_w_master.empty:
                        full_w_master["Skill_Category"] = full_w_master["Skill_Category"].astype(object)
                        full_w_master["Week_Off_Day"] = full_w_master["Week_Off_Day"].astype(object)
                        assigned = 0
                        for idx, wr in full_w_master.iterrows():
                            norm_cat = normalize_skill_category(wr.get("Skill_Category", ""), wr.get("Designation", ""), wr.get("Base_Rate", 0), wr.get("Wage_Type", "DAILY_WAGE"))
                            if str(wr.get("Skill_Category", "")).strip() != norm_cat:
                                full_w_master.at[idx, "Skill_Category"] = norm_cat
                                assigned += 1
                            if str(wr.get("Week_Off_Day", "")).strip() not in WEEK_DAYS_OPTIONS:
                                full_w_master.at[idx, "Week_Off_Day"] = "Sunday"
                        if save_fn("worker_master", full_w_master[WORKER_MASTER_COLS]):
                            st.success(f"Normalized {assigned} skill categories & default Week-Off days!")
                            st.rerun()

        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("###### 🏛️ Statutory EPF & ESIC Wage Ceiling & Contribution Settings")
            st.caption("Update government EPF / ESIC wage ceilings or percentage rates anytime without modifying code. Applies strictly to Punch wages (Non-Punch wages have zero PF/ESIC).")

            sc1, sc2, sc3, sc4, sc5 = st.columns([1.15, 1.0, 1.15, 1.0, 1.0])
            with sc1:
                new_epf_cap = st.number_input("EPF Wage Ceiling (₹)", min_value=0.0, value=float(stat_cfg["EPF_WAGE_CEILING"]), step=1000.0, disabled=not is_admin)
            with sc2:
                new_epf_pct = st.number_input("EPF Employee Share (%)", min_value=0.0, max_value=25.0, value=float(stat_cfg["EPF_RATE_PCT"]), step=0.25, disabled=not is_admin)
            with sc3:
                new_esic_cap = st.number_input("ESIC Wage Ceiling (₹)", min_value=0.0, value=float(stat_cfg["ESIC_WAGE_CEILING"]), step=1000.0, disabled=not is_admin)
            with sc4:
                new_esic_pct = st.number_input("ESIC Employee Share (%)", min_value=0.0, max_value=10.0, value=float(stat_cfg["ESIC_RATE_PCT"]), step=0.05, disabled=not is_admin)
            with sc5:
                eff_dt_str = st.text_input("Effective From", value=str(stat_cfg.get("Effective_From", "2026-04-01")), disabled=not is_admin).strip()

            if is_admin:
                if st.button("💾 Save EPF & ESIC Ceiling Rules", type="primary"):
                    cfg_rows = [
                        {"Config_Key": "EPF_WAGE_CEILING", "Config_Value": float(new_epf_cap), "Effective_From": eff_dt_str, "Updated_By": current_user, "Remarks": "EPF Monthly Wage Ceiling (INR)"},
                        {"Config_Key": "EPF_RATE_PCT", "Config_Value": float(new_epf_pct), "Effective_From": eff_dt_str, "Updated_By": current_user, "Remarks": "Employee EPF Share (%)"},
                        {"Config_Key": "ESIC_WAGE_CEILING", "Config_Value": float(new_esic_cap), "Effective_From": eff_dt_str, "Updated_By": current_user, "Remarks": "ESIC Gross Eligibility Ceiling (INR)"},
                        {"Config_Key": "ESIC_RATE_PCT", "Config_Value": float(new_esic_pct), "Effective_From": eff_dt_str, "Updated_By": current_user, "Remarks": "Employee ESIC Share (%)"}
                    ]
                    if save_fn("statutory_config", pd.DataFrame(cfg_rows)[STATUTORY_CONFIG_COLS]):
                        st.success(f"Saved! EPF Cap: ₹{new_epf_cap:,.0f} ({new_epf_pct:g}%) | ESIC Cap: ₹{new_esic_cap:,.0f} ({new_esic_pct:g}%).")
                        st.rerun()

    # 3. EMPLOYEE MASTER REGISTER, DUPLICATE CLEANUP WORKBENCH & OPEN PROFILE
    elif current_view == "📋 Employee Master Register":
        w_table_full = load_fn("worker_master")
        w_table = filter_workers_by_allowed_division(w_table_full, allowed_division if is_div_restricted else "All Divisions")
        muster_all = load_fn("muster_roll")
        adv_all = load_fn("worker_advances")
        tata_all = load_fn("tata_form_xvii")
        ppe_all = load_fn("ppe_issue_log")
        stat_cfg = get_active_statutory_config(load_fn)

        if st.session_state.selected_worker_card_id:
            target_wid = st.session_state.selected_worker_card_id
            top_nav1, top_nav2 = st.columns([1.2, 2.5])
            with top_nav1:
                if st.button("← Back to Employee Master", type="secondary", use_container_width=True):
                    st.session_state.selected_worker_card_id = None
                    st.rerun()

            w_match = w_table[w_table["Worker_ID"].astype(str) == target_wid]
            if w_match.empty:
                st.error("Employee record not found or access restricted.")
                return

            emp = w_match.iloc[0]
            emp_name = clean_excel_cell(emp.get("Full_Name", ""))
            emp_father = clean_excel_cell(emp.get("Father_Husband_Name", ""))
            emp_ref = clean_excel_cell(emp.get("Govt_ID_Ref", ""))
            emp_div = clean_excel_cell(emp.get("Division", "Civil Construction")) or "Civil Construction"
            emp_role = clean_excel_cell(emp.get("Designation", ""))
            emp_wage_type = clean_excel_cell(emp.get("Wage_Type", "DAILY_WAGE")) or "DAILY_WAGE"
            emp_skill = normalize_skill_category(emp.get("Skill_Category", ""), emp_role, emp.get("Base_Rate", 0), emp_wage_type)
            emp_rate = float(pd.to_numeric(emp.get("Base_Rate", 0.0), errors="coerce") or 0.0)
            emp_wo = normalize_week_off(emp.get("Week_Off_Day", "Sunday"))
            emp_acc = clean_excel_cell(emp.get("Bank_Account_No", ""))
            emp_ifsc = clean_excel_cell(emp.get("Bank_IFSC_Code", ""))
            emp_branch = clean_excel_cell(emp.get("Bank_Branch_Details", ""))
            emp_contact = clean_excel_cell(emp.get("Contact_No", ""))
            emp_status = (clean_excel_cell(emp.get("Status", "ACTIVE")) or "ACTIVE").upper()
            emp_photo_b64 = resolve_worker_photo_b64(emp, load_media_fn)

            with top_nav2:
                if FPDF_AVAILABLE:
                    st.download_button(
                        label=f"🪪 Download ATM ID Card PDF ({target_wid})",
                        data=generate_atm_id_cards_pdf(w_match, logo_fn, load_media_fn),
                        file_name=f"ID_Card_{target_wid}.pdf", mime="application/pdf", type="primary"
                    )

            with st.container(border=True):
                p_c0, p_c1, p_c2 = st.columns([0.65, 1.85, 1.25])
                with p_c0:
                    if emp_photo_b64 and len(emp_photo_b64) > 50:
                        st.markdown(f'<img src="data:image/jpeg;base64,{emp_photo_b64}" style="width: 92px; height: 110px; object-fit: cover; border-radius: 8px; border: 1px solid #cbd5e1;" />', unsafe_allow_html=True)
                    else:
                        st.markdown('<div style="width: 92px; height: 110px; background: #f1f5f9; border: 1px dashed #94a3b8; border-radius: 8px; display: flex; align-items: center; justify-content: center; font-size: 0.72rem; color: #64748b;">No Photo</div>', unsafe_allow_html=True)
                    new_photo_up = st.file_uploader("Update Photo", type=["jpg", "jpeg", "png"], key=f"upd_photo_{target_wid}", label_visibility="collapsed")
                    if new_photo_up and st.button("Save Photo", key=f"save_ph_{target_wid}", type="primary", use_container_width=True):
                        b64_new = compress_photo_to_base64(new_photo_up)
                        if b64_new:
                            p_flag = b64_new
                            if save_media_fn and save_media_fn(f"EMP_{target_wid}", b64_new):
                                p_flag = "SAVED"
                            w_table_full = safe_update_df_rows(
                                w_table_full,
                                w_table_full["Worker_ID"].astype(str) == target_wid,
                                {"Photo_Base64": p_flag}
                            )
                            if save_fn("worker_master", w_table_full[WORKER_MASTER_COLS]):
                                st.success("Photo updated!")
                                st.rerun()

                with p_c1:
                    f_disp = f" • S/o W/o: **{emp_father}**" if emp_father else ""
                    st.markdown(f"### {emp_name} (`{target_wid}`)")
                    st.markdown(f"**Department:** {emp_div}{f_disp}  |  **Role:** {emp_role}")
                    st.markdown(f"**Category:** `{emp_skill}` ({emp_wage_type})  |  **Rate:** **₹{emp_rate:,.0f}**  |  **Off:** `{emp_wo}`  |  **Status:** `{emp_status}`")

                with p_c2:
                    st.markdown("###### 🏦 Bank Account Mapping")
                    st.markdown(f"**A/C No:** `{emp_acc or 'Not Linked'}`")
                    st.markdown(f"**IFSC:** `{emp_ifsc or 'N/A'}` ({emp_branch or 'Cash Disbursement'})")

            with st.expander("✏️ Edit Employee Details / Shift Department or Delete Record", expanded=False):
                all_edit_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_table_full)
                if emp_div and emp_div not in all_edit_divs:
                    all_edit_divs.append(emp_div)

                with st.form(f"edit_full_emp_form_{target_wid}"):
                    ed_c1, ed_c2, ed_c3 = st.columns(3)
                    with ed_c1:
                        ed_name = st.text_input("Full Official Name", value=emp_name).strip()
                        ed_father = st.text_input("Father's / Husband's Name", value=emp_father).strip()
                        ed_ref = st.text_input("12-Digit Govt Identity Number (Unique)", value=emp_ref).strip()
                        ed_contact = st.text_input("Contact Mobile No (10 Digits • Unique)", value=emp_contact).strip()
                    with ed_c2:
                        ed_div = st.selectbox("Department / Division (Transfer Anytime)", all_edit_divs, index=all_edit_divs.index(emp_div) if emp_div in all_edit_divs else 0, disabled=(is_div_restricted and len(all_edit_divs) == 1))
                        ed_role = st.text_input("Designation / Role", value=emp_role).strip()
                        ed_wo = st.selectbox("Fixed Weekly Off Day", WEEK_DAYS_OPTIONS, index=WEEK_DAYS_OPTIONS.index(emp_wo))
                    with ed_c3:
                        wt_opts = ["DAILY_WAGE", "MONTHLY_FIXED"]
                        ed_wtype = st.selectbox("Wage Model", wt_opts, index=wt_opts.index(emp_wage_type) if emp_wage_type in wt_opts else 0)
                        sk_opts = SKILL_CATEGORIES + ["Monthly Fixed"]
                        ed_skill = st.selectbox("Skill Category", sk_opts, index=sk_opts.index(emp_skill) if emp_skill in sk_opts else 0)
                        ed_rate = st.number_input("Agreed Base Rate (₹)", min_value=0.0, value=emp_rate, step=10.0)

                    eb_c1, eb_c2, eb_c3, eb_c4 = st.columns([1.2, 1.0, 1.2, 0.9])
                    with eb_c1:
                        ed_acc = st.text_input("Bank Account No (Unique)", value=emp_acc).strip()
                    with eb_c2:
                        ed_ifsc = st.text_input("IFSC Code (11 Chars)", value=emp_ifsc).strip().upper()
                    with eb_c3:
                        ed_branch = st.text_input("Bank & Branch Details", value=emp_branch).strip().upper()
                    with eb_c4:
                        stat_opts = ["ACTIVE", "INACTIVE"]
                        ed_status = st.selectbox("Status", stat_opts, index=stat_opts.index(emp_status) if emp_status in stat_opts else 0)

                    if st.form_submit_button("💾 Save Updated Employee Profile", type="primary", use_container_width=True):
                        cleaned_ed, ed_errs = validate_and_clean_employee_fields(ed_contact, ed_ref, ed_acc, ed_ifsc)
                        uniq_ed_errs = check_employee_uniqueness(cleaned_ed, w_table_full, exclude_wid=target_wid)
                        tot_ed_errs = ed_errs + uniq_ed_errs

                        if not ed_name:
                            st.error("Employee Name is required.")
                        elif tot_ed_errs:
                            for em in tot_ed_errs:
                                st.error(f"❌ {em}")
                        else:
                            mask_w = w_table_full["Worker_ID"].astype(str) == target_wid
                            w_table_full = safe_update_df_rows(
                                w_table_full,
                                mask_w,
                                {
                                    "Full_Name": ed_name,
                                    "Father_Husband_Name": ed_father,
                                    "Govt_ID_Ref": cleaned_ed["Govt_ID_Ref"],
                                    "Contact_No": cleaned_ed["Contact_No"],
                                    "Division": ed_div,
                                    "Designation": ed_role,
                                    "Week_Off_Day": ed_wo,
                                    "Status": ed_status,
                                    "Wage_Type": ed_wtype,
                                    "Skill_Category": ed_skill,
                                    "Base_Rate": float(ed_rate),
                                    "Bank_Account_No": cleaned_ed["Bank_Account_No"],
                                    "Bank_IFSC_Code": cleaned_ed["Bank_IFSC_Code"],
                                    "Bank_Branch_Details": ed_branch
                                }
                            )
                            if save_fn("worker_master", w_table_full[WORKER_MASTER_COLS]):
                                st.success("Profile updated!")
                                st.rerun()

                if is_admin:
                    st.markdown("---")
                    del_c1, del_c2, del_c3 = st.columns([1.4, 1.4, 1.0])
                    with del_c1:
                        confirm_del = st.checkbox(f"Confirm delete {emp_name} ({target_wid})", key=f"chk_del_{target_wid}")
                    with del_c2:
                        also_del_logs = st.checkbox("Also delete attendance & advance logs", value=False, key=f"chk_del_logs_{target_wid}")
                    with del_c3:
                        if st.button("🗑️ Delete Permanently", type="secondary", use_container_width=True, key=f"btn_del_{target_wid}"):
                            if confirm_del:
                                save_fn("worker_master", w_table_full[w_table_full["Worker_ID"].astype(str) != target_wid][WORKER_MASTER_COLS])
                                if also_del_logs:
                                    if not muster_all.empty:
                                        save_fn("muster_roll", muster_all[muster_all["Worker_ID"].astype(str) != target_wid][MUSTER_ROLL_COLS])
                                    if not adv_all.empty:
                                        save_fn("worker_advances", adv_all[adv_all["Worker_ID"].astype(str) != target_wid][ADVANCE_LOG_COLS])
                                st.session_state.selected_worker_card_id = None
                                st.rerun()

            today_dt = datetime.date.today()
            cur_payroll_map = compute_monthly_payroll_and_advances(w_table_full, muster_all, adv_all, tata_all, today_dt.year, today_dt.month, stat_cfg)
            emp_cf_bal = cur_payroll_map.get(target_wid, {}).get("Closing_Carry_Forward", 0.0)

            emp_muster = muster_all[muster_all["Worker_ID"].astype(str) == target_wid].copy() if not muster_all.empty else pd.DataFrame()
            if not emp_muster.empty:
                emp_muster["Duty_Location"] = emp_muster["Duty_Location"].apply(normalize_duty_type)

            tot_p = len(emp_muster[emp_muster["Attendance"] == "P"]) if not emp_muster.empty else 0
            tot_hd = len(emp_muster[emp_muster["Attendance"] == "HD"]) if not emp_muster.empty else 0
            tot_l = len(emp_muster[emp_muster["Attendance"] == "L"]) if not emp_muster.empty else 0
            tot_ot = pd.to_numeric(emp_muster["OT_Hours"], errors="coerce").fillna(0).sum() if not emp_muster.empty else 0.0

            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("Present (P)", f"{tot_p} d")
            k2.metric("Half Days (HD)", f"{tot_hd} d")
            k3.metric("Paid Leaves (L)", f"{tot_l} d")
            k4.metric("Overtime (OT)", f"{tot_ot:.1f} hrs")
            k5.metric("Pending Advance Bal.", f"₹{emp_cf_bal:,.0f}")

            if not ppe_all.empty and "Worker_ID" in ppe_all.columns:
                emp_ppe = ppe_all[ppe_all["Worker_ID"].astype(str) == target_wid].copy()
                if not emp_ppe.empty:
                    with st.container(border=True):
                        st.markdown("###### 🦺 Issued PPE & Site Tools History")
                        st.dataframe(
                            emp_ppe[["Issue_Date", "PPE_Item", "Quantity", "Issue_Mode", "Recovery_Amount", "Next_Eligible_Date", "Remarks"]],
                            use_container_width=True, hide_index=True
                        )

            if not emp_muster.empty and is_admin:
                with st.container(border=True):
                    st.markdown("###### 📅 Daily Field Attendance Log (Admin Direct Edit)")
                    emp_muster_sorted = emp_muster.sort_values(by="Date", ascending=False).copy()
                    emp_muster_sorted["OT_Hours"] = pd.to_numeric(emp_muster_sorted["OT_Hours"], errors="coerce").fillna(0.0)
                    edited_emp_df = st.data_editor(
                        emp_muster_sorted[["Date", "Attendance", "Duty_Location", "OT_Hours", "Remarks"]],
                        use_container_width=True, hide_index=True, disabled=["Date"],
                        column_config={
                            "Attendance": st.column_config.SelectboxColumn("Status", options=["P", "HD", "L", "A", "WO"], required=True),
                            "Duty_Location": st.column_config.SelectboxColumn("Punch Type", options=["Punch", "Non-Punch"], required=True),
                            "OT_Hours": st.column_config.NumberColumn("OT (Hrs)", min_value=0.0, max_value=16.0, step=0.5),
                            "Remarks": st.column_config.TextColumn("Remarks")
                        },
                        key=f"editor_att_{target_wid}"
                    )
                    if st.button("💾 Save Attendance Changes", type="primary", use_container_width=True, key=f"save_edit_att_{target_wid}"):
                        full_m_df = load_fn("muster_roll")
                        for _, erow in edited_emp_df.iterrows():
                            d_val = str(erow["Date"])
                            mask = (full_m_df["Worker_ID"].astype(str) == target_wid) & (full_m_df["Date"].astype(str) == d_val)
                            full_m_df = safe_update_df_rows(
                                full_m_df,
                                mask,
                                {
                                    "Attendance": str(erow["Attendance"]),
                                    "Duty_Location": str(erow["Duty_Location"]),
                                    "OT_Hours": float(erow["OT_Hours"] or 0.0),
                                    "Remarks": str(erow["Remarks"] or "")
                                }
                            )
                        if save_fn("muster_roll", full_m_df[MUSTER_ROLL_COLS]):
                            log_attendance_activity(load_fn, save_fn, "PROFILE_EDIT", f"{user_display_name} ({current_user})", "PROFILE_ATT_EDIT", f"Edited {emp_name} ({target_wid})")
                            for k in list(st.session_state.keys()):
                                if str(k).startswith("att_state_"):
                                    del st.session_state[k]
                            st.success("Attendance updated!")
                            st.rerun()

        else:
            st.markdown("#### Employee Master Register & Selective ATM ID Cards")
            if w_table.empty or "Worker_ID" not in w_table.columns:
                st.info("No employee records found for your assigned department(s).")
                return

            dup_review_df = find_duplicate_groups_in_master(w_table)
            if not dup_review_df.empty:
                st.error(f"🚨 **Duplicate Records Detected ({len(dup_review_df)} Rows):** Choose **Keep** or **Delete** and edit any fields directly below:")
                with st.expander("🧹 Interactive Duplicate & Field Review Table (Keep / Delete / Inline Edit)", expanded=True):
                    st.caption("First occurrence is pre-marked `Keep` and extra copies are marked `Delete`. Review or edit any fields before clicking Apply.")
                    edited_dup_df = st.data_editor(
                        dup_review_df,
                        use_container_width=True,
                        hide_index=True,
                        disabled=["Worker_ID", "Conflict_Reason"],
                        column_config={
                            "Action": st.column_config.SelectboxColumn(
                                "Action",
                                options=["Keep", "Delete"],
                                required=True
                            ),
                            "Base_Rate": st.column_config.NumberColumn("Base_Rate", min_value=0.0, step=10.0)
                        },
                        key="interactive_dup_cleanup_editor"
                    )
                    del_count = int((edited_dup_df["Action"] == "Delete").sum())
                    keep_count = int((edited_dup_df["Action"] == "Keep").sum())

                    if st.button(f"💾 Apply Selected Actions (Delete {del_count} Rows & Save {keep_count} Kept Edits)", type="primary", key="btn_apply_dup_cleanup"):
                        latest_w_clean = load_fn("worker_master").copy()
                        wids_to_delete = set(
                            edited_dup_df[edited_dup_df["Action"] == "Delete"]["Worker_ID"].astype(str).str.strip().str.upper().tolist()
                        )
                        if wids_to_delete:
                            latest_w_clean = latest_w_clean[
                                ~latest_w_clean["Worker_ID"].astype(str).str.strip().str.upper().isin(wids_to_delete)
                            ].copy()

                        cleanup_errs = []
                        for _, kr in edited_dup_df[edited_dup_df["Action"] == "Keep"].iterrows():
                            kwid = clean_excel_cell(kr["Worker_ID"])
                            c_f, v_errs = validate_and_clean_employee_fields(
                                kr.get("Contact_No", ""),
                                kr.get("Govt_ID_Ref", ""),
                                kr.get("Bank_Account_No", ""),
                                kr.get("Bank_IFSC_Code", "")
                            )
                            u_errs = check_employee_uniqueness(c_f, latest_w_clean, exclude_wid=kwid)
                            if v_errs or u_errs:
                                cleanup_errs.append(f"{kr['Full_Name']} ({kwid}): " + "; ".join(v_errs + u_errs))
                            else:
                                mask_k = latest_w_clean["Worker_ID"].astype(str).str.strip().str.upper() == kwid.upper()
                                latest_w_clean = safe_update_df_rows(
                                    latest_w_clean,
                                    mask_k,
                                    {
                                        "Full_Name": clean_excel_cell(kr["Full_Name"]),
                                        "Father_Husband_Name": clean_excel_cell(kr["Father_Husband_Name"]),
                                        "Govt_ID_Ref": c_f["Govt_ID_Ref"],
                                        "Division": normalize_division_name(kr["Division"]),
                                        "Designation": clean_excel_cell(kr["Designation"]),
                                        "Base_Rate": float(pd.to_numeric(kr["Base_Rate"], errors="coerce") or 0.0),
                                        "Contact_No": c_f["Contact_No"],
                                        "Bank_Account_No": c_f["Bank_Account_No"],
                                        "Bank_IFSC_Code": c_f["Bank_IFSC_Code"],
                                        "Status": clean_excel_cell(kr["Status"]).upper() or "ACTIVE"
                                    }
                                )

                        if cleanup_errs:
                            for ce in cleanup_errs:
                                st.warning(f"❌ {ce}")
                        else:
                            if save_fn("worker_master", latest_w_clean[WORKER_MASTER_COLS]):
                                st.success(f"Cleanup complete! Deleted {len(wids_to_delete)} duplicate rows and saved kept edits.")
                                st.rerun()

            avail_reg_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_table)
            flt_c1, flt_c2, flt_c3, flt_c4 = st.columns([1.1, 1.0, 1.0, 1.6])
            with flt_c1:
                div_filter_opts = avail_reg_divs if (is_div_restricted and len(avail_reg_divs) == 1) else (["All"] + avail_reg_divs)
                f_div = st.selectbox("Department / Division", div_filter_opts, disabled=(is_div_restricted and len(avail_reg_divs) == 1), key="reg_div_f")
            with flt_c2:
                f_skill = st.selectbox("Skill Category", ["All"] + SKILL_CATEGORIES + ["Monthly Fixed"], key="reg_skill_f")
            with flt_c3:
                f_status = st.selectbox("Status", ["All", "ACTIVE", "INACTIVE"], index=1, key="reg_stat_f")
            with flt_c4:
                f_search = st.text_input("Search Employee", placeholder="Filter by Name, Father Name, IS-ID, or Account...").strip().lower()

            disp_table = w_table.copy()
            if f_div != "All":
                disp_table = disp_table[disp_table["Division"].astype(str).str.strip() == f_div]
            if f_skill != "All":
                disp_table = disp_table[disp_table["Skill_Category"].astype(str) == f_skill]
            if f_status != "All":
                disp_table = disp_table[disp_table["Status"].astype(str).str.upper() == f_status]
            if f_search:
                disp_table = disp_table[
                    disp_table["Full_Name"].astype(str).str.lower().str.contains(f_search) |
                    disp_table["Father_Husband_Name"].astype(str).str.lower().str.contains(f_search) |
                    disp_table["Worker_ID"].astype(str).str.lower().str.contains(f_search) |
                    disp_table["Bank_Account_No"].astype(str).str.lower().str.contains(f_search)
                ]

            act_c1, act_c2 = st.columns([1.25, 1.35], gap="medium")
            with act_c1:
                with st.container(border=True):
                    st.markdown("###### 🔍 Open Profile (Edit / Shift Dept / Photo / PPE)")
                    emp_choices = {
                        f"{r['Worker_ID']} — {r['Full_Name']}" + (f" (S/o W/o {r['Father_Husband_Name']})" if str(r.get("Father_Husband_Name", "")).strip() else f" ({r['Designation']})"): str(r["Worker_ID"])
                        for _, r in disp_table.iterrows()
                    }
                    if emp_choices:
                        sc1, sc2 = st.columns([2.2, 1.0])
                        with sc1:
                            sel_emp_label = st.selectbox("Select Employee ID", list(emp_choices.keys()), label_visibility="collapsed")
                        with sc2:
                            if st.button("Open Profile →", type="primary", use_container_width=True):
                                st.session_state.selected_worker_card_id = emp_choices[sel_emp_label]
                                st.rerun()

            with act_c2:
                with st.container(border=True):
                    st.markdown("###### 🪪 Selective 8-Up ATM ID Cards (A4 PDF)")
                    all_card_options = {f"{r['Worker_ID']} — {r['Full_Name']}": str(r["Worker_ID"]) for _, r in disp_table.iterrows()}
                    sel_card_labels = st.multiselect("Select Employees for ID Cards", options=list(all_card_options.keys()), placeholder="Leave empty for all filtered...")
                    target_wids_for_cards = [all_card_options[lbl] for lbl in sel_card_labels] if sel_card_labels else list(all_card_options.values())
                    cards_subset_df = disp_table[disp_table["Worker_ID"].astype(str).isin(target_wids_for_cards)]

                    if FPDF_AVAILABLE and not cards_subset_df.empty:
                        if st.button(f"⚡ Prepare ID Cards PDF ({len(cards_subset_df)} Cards)", type="secondary", use_container_width=True):
                            st.session_state["prepared_id_cards_pdf"] = generate_atm_id_cards_pdf(cards_subset_df, logo_fn, load_media_fn)
                            st.session_state["prepared_id_cards_cnt"] = len(cards_subset_df)
                        if st.session_state.get("prepared_id_cards_pdf"):
                            pages_cnt = (st.session_state.get("prepared_id_cards_cnt", 1) + 7) // 8
                            st.download_button(
                                label=f"📥 Download ID Cards PDF ({st.session_state.get('prepared_id_cards_cnt')} Cards • {pages_cnt} Page)",
                                data=st.session_state["prepared_id_cards_pdf"],
                                file_name=f"M_s_INDU_SAO_ID_Cards_{datetime.date.today().strftime('%Y%m%d')}.pdf",
                                mime="application/pdf", type="primary", use_container_width=True
                            )

            disp_table_view = disp_table.copy()
            disp_table_view["Photo"] = disp_table_view["Photo_Base64"].apply(lambda x: "✅" if str(x).strip() else "—")
            disp_table_view["Week_Off_Day"] = disp_table_view["Week_Off_Day"].apply(normalize_week_off)
            req_cols = ["Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "Photo", "Division", "Designation", "Base_Rate", "Contact_No", "Bank_Account_No", "Status"]
            st.dataframe(disp_table_view[[c for c in req_cols if c in disp_table_view.columns]], use_container_width=True, hide_index=True)

            if not disp_table.empty:
                export_cols_present = [c for c in EXPORT_ROSTER_COLS if c in disp_table.columns]
                export_clean_df = disp_table[export_cols_present].copy()
                for c_clean in export_clean_df.columns:
                    if c_clean != "Base_Rate":
                        export_clean_df[c_clean] = export_clean_df[c_clean].apply(clean_excel_cell)
                roster_bytes, roster_ext = export_df_to_excel_bytes(export_clean_df, sheet_name="Master_Roster")
                roster_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if roster_ext == "xlsx" else "text/csv"
                st.download_button(
                    label=f"📥 Export Master Roster to Excel ({len(export_clean_df)} Employees • .{roster_ext})",
                    data=roster_bytes,
                    file_name=f"M_s_INDU_SAO_Master_Roster_{datetime.date.today().strftime('%Y%m%d')}.{roster_ext}",
                    mime=roster_mime,
                    type="secondary"
                )

    # 4. DAILY MUSTER ROLL (FIELD ATTENDANCE)
    elif current_view == "Daily Muster Roll (Field Attendance)":
        st.markdown("#### Daily Muster Roll (Field Attendance)")
        w_full = load_fn("worker_master")
        w_active = filter_workers_by_allowed_division(w_full, allowed_division if is_div_restricted else "All Divisions")
        if w_active is not None and not w_active.empty and "Status" in w_active.columns:
            w_active = w_active[w_active["Status"].astype(str).str.upper() == "ACTIVE"].copy()

        if w_active is None or w_active.empty:
            st.warning("No ACTIVE employees found for your assigned division(s).")
            return

        c1, c2, c3 = st.columns([1.1, 1.3, 1.2])
        att_date = c1.date_input("Attendance Date", value=datetime.date.today(), key="dmr_date")
        date_str = att_date.strftime("%Y-%m-%d")
        day_name = att_date.strftime("%A")

        avail_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_active)
        div_opts = avail_divs if (is_div_restricted and len(avail_divs) == 1) else (["All Divisions"] + avail_divs)
        sel_div = c2.selectbox("Department / Division", div_opts, disabled=(is_div_restricted and len(avail_divs) == 1), key="dmr_div")
        default_duty = c3.selectbox("Default Duty Mode", ["Punch", "Non-Punch"], key="dmr_duty")

        w_sub = w_active if sel_div == "All Divisions" else w_active[w_active["Division"].astype(str).str.strip() == sel_div].copy()
        if w_sub.empty:
            st.info(f"No active employees in {sel_div}.")
            return

        muster_df = load_fn("muster_roll")
        day_records = muster_df[muster_df["Date"].astype(str) == date_str] if (muster_df is not None and not muster_df.empty and "Date" in muster_df.columns) else pd.DataFrame()
        day_map = {clean_excel_cell(r.get("Worker_ID", "")): r for _, r in day_records.iterrows()}

        rows_for_editor = []
        for _, w in w_sub.iterrows():
            wid = clean_excel_cell(w.get("Worker_ID", ""))
            wo_day = normalize_week_off(w.get("Week_Off_Day", "Sunday"))
            if wid in day_map:
                er = day_map[wid]
                att_v = clean_excel_cell(er.get("Attendance", "P")) or "P"
                duty_v = normalize_duty_type(er.get("Duty_Location", default_duty))
                ot_v = float(pd.to_numeric(er.get("OT_Hours", 0.0), errors="coerce") or 0.0)
                rem_v = clean_excel_cell(er.get("Remarks", ""))
            else:
                att_v = "WO" if wo_day == day_name else "P"
                duty_v = default_duty
                ot_v = 0.0
                rem_v = ""

            rows_for_editor.append({
                "Worker_ID": wid,
                "Full_Name": clean_excel_cell(w.get("Full_Name", "")),
                "Division": clean_excel_cell(w.get("Division", "")),
                "Designation": clean_excel_cell(w.get("Designation", "")),
                "Attendance": att_v,
                "Duty_Location": duty_v,
                "OT_Hours": ot_v,
                "Remarks": rem_v
            })

        ed_df = pd.DataFrame(rows_for_editor)
        st.caption(f"Marking Attendance for **{date_str} ({day_name})** • Employees Listed: **{len(ed_df)}**")

        edited_dmr = st.data_editor(
            ed_df,
            use_container_width=True,
            hide_index=True,
            disabled=["Worker_ID", "Full_Name", "Division", "Designation"],
            column_config={
                "Attendance": st.column_config.SelectboxColumn("Status", options=["P", "HD", "L", "A", "WO"], required=True),
                "Duty_Location": st.column_config.SelectboxColumn("Duty Type", options=["Punch", "Non-Punch"], required=True),
                "OT_Hours": st.column_config.NumberColumn("OT Hrs", min_value=0.0, max_value=16.0, step=0.5),
                "Remarks": st.column_config.TextColumn("Remarks")
            },
            key=f"dmr_editor_{date_str}_{sel_div}"
        )

        if st.button(f"💾 Save Field Attendance ({date_str})", type="primary", use_container_width=True):
            target_wids = set(edited_dmr["Worker_ID"].astype(str).tolist())
            if muster_df is not None and not muster_df.empty:
                keep_mask = ~((muster_df["Date"].astype(str) == date_str) & (muster_df["Worker_ID"].astype(str).isin(target_wids)))
                clean_muster = muster_df[keep_mask].copy()
            else:
                clean_muster = pd.DataFrame(columns=MUSTER_ROLL_COLS)

            new_rows = []
            for _, r in edited_dmr.iterrows():
                new_rows.append({
                    "Date": date_str,
                    "Worker_ID": str(r["Worker_ID"]),
                    "Worker_Name": str(r["Full_Name"]),
                    "Division": str(r["Division"]),
                    "Attendance": str(r["Attendance"]),
                    "OT_Hours": float(r["OT_Hours"] or 0.0),
                    "Duty_Location": str(r["Duty_Location"]),
                    "Advance_Amount": 0.0,
                    "Payment_Mode": "",
                    "Supervisor": current_user,
                    "Remarks": str(r["Remarks"] or "")
                })

            final_muster = pd.concat([clean_muster, pd.DataFrame(new_rows)], ignore_index=True)
            if save_fn("muster_roll", final_muster[MUSTER_ROLL_COLS]):
                log_attendance_activity(load_fn, save_fn, "MUSTER_SAVE", f"{user_display_name} ({current_user})", "DAILY_MUSTER", f"Saved {len(new_rows)} records for {date_str}")
                st.success(f"Attendance saved for **{len(new_rows)} workers** on {date_str}!")
                st.rerun()

    # 5. MONTHLY ATTENDANCE MATRIX & FORM XVI PUNCH SYNC
    elif current_view == "Monthly Attendance Matrix":
        st.markdown("#### Monthly Attendance Matrix & Tata Form XVI Punch Import")
        w_full = load_fn("worker_master")
        w_df = filter_workers_by_allowed_division(w_full, allowed_division if is_div_restricted else "All Divisions")
        muster_df = load_fn("muster_roll")

        c1, c2, c3 = st.columns(3)
        today = datetime.date.today()
        sel_y = c1.selectbox("Year", [today.year - 1, today.year, today.year + 1], index=1, key="mat_y")
        sel_m = c2.selectbox("Month", list(range(1, 13)), index=today.month - 1, format_func=lambda m: calendar.month_name[m], key="mat_m")
        avail_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_df)
        div_opts = avail_divs if (is_div_restricted and len(avail_divs) == 1) else (["All"] + avail_divs)
        sel_d = c3.selectbox("Department", div_opts, disabled=(is_div_restricted and len(avail_divs) == 1), key="mat_d")

        if w_df is None or w_df.empty:
            st.info("No employees found.")
            return

        if sel_d != "All":
            w_df = w_df[w_df["Division"].astype(str).str.strip() == sel_d].copy()

        ym = f"{sel_y}-{sel_m:02d}"
        days_cnt = calendar.monthrange(sel_y, sel_m)[1]

        with st.expander("📥 Import Tata Steel Form XVI (Biometric Punch Roll PDF / Excel)", expanded=False):
            f16_up = st.file_uploader("Upload Form XVI PDF / XLSX / CSV", type=["pdf", "xlsx", "csv"], key=f"f16_up_{ym}")
            if f16_up:
                parsed_f16 = parse_tata_form_xvi_file(f16_up, ym)
                if parsed_f16.empty:
                    st.warning("Could not extract punch records from the uploaded file.")
                else:
                    st.dataframe(parsed_f16, use_container_width=True, hide_index=True)
                    if st.button("🚀 Sync Form XVI Punch Dates into Muster Roll", type="primary"):
                        name_to_emp = {normalize_name_key(r["Full_Name"]): r for _, r in w_full.iterrows()}
                        m_base = muster_df.copy() if (muster_df is not None and not muster_df.empty) else pd.DataFrame(columns=MUSTER_ROLL_COLS)
                        synced_cnt = 0
                        new_punch_rows = []
                        dates_to_replace = set()

                        for _, pr in parsed_f16.iterrows():
                            emp_r = name_to_emp.get(normalize_name_key(pr["Worker_Name"]))
                            if emp_r is None:
                                continue
                            wid = clean_excel_cell(emp_r["Worker_ID"])
                            p_dates = [d.strip() for d in str(pr["Punch_Dates_List"]).split(",") if d.strip()]
                            for pd_str in p_dates:
                                dates_to_replace.add((wid, pd_str))
                                new_punch_rows.append({
                                    "Date": pd_str, "Worker_ID": wid, "Worker_Name": clean_excel_cell(emp_r["Full_Name"]),
                                    "Division": clean_excel_cell(emp_r["Division"]), "Attendance": "P", "OT_Hours": 0.0,
                                    "Duty_Location": "Punch", "Advance_Amount": 0.0, "Payment_Mode": "",
                                    "Supervisor": current_user, "Remarks": "Form XVI Sync"
                                })
                            synced_cnt += 1

                        if new_punch_rows:
                            if not m_base.empty:
                                m_base = m_base[~m_base.apply(lambda r: (clean_excel_cell(r["Worker_ID"]), clean_excel_cell(r["Date"])) in dates_to_replace, axis=1)]
                            m_final = pd.concat([m_base, pd.DataFrame(new_punch_rows)], ignore_index=True)
                            if save_fn("muster_roll", m_final[MUSTER_ROLL_COLS]):
                                st.success(f"Synced Form XVI Punch attendance for **{synced_cnt} matched workers**!")
                                st.rerun()

        m_sub = muster_df[muster_df["Date"].astype(str).str.startswith(ym)] if (muster_df is not None and not muster_df.empty and "Date" in muster_df.columns) else pd.DataFrame()
        att_map = {(clean_excel_cell(r["Worker_ID"]), clean_excel_cell(r["Date"])): clean_excel_cell(r["Attendance"]) for _, r in m_sub.iterrows()} if not m_sub.empty else {}

        mat_rows = []
        for _, w in w_df.iterrows():
            wid = clean_excel_cell(w["Worker_ID"])
            row = {"Worker_ID": wid, "Full_Name": clean_excel_cell(w["Full_Name"]), "Division": clean_excel_cell(w["Division"])}
            p_tot, hd_tot, l_tot, a_tot = 0, 0, 0, 0
            for d in range(1, days_cnt + 1):
                dk = f"{ym}-{d:02d}"
                mk = att_map.get((wid, dk), "-")
                row[f"{d:02d}"] = mk
                if mk == "P":
                    p_tot += 1
                elif mk == "HD":
                    hd_tot += 1
                elif mk == "L":
                    l_tot += 1
                elif mk == "A":
                    a_tot += 1
            row["Paid_Days"] = p_tot + (0.5 * hd_tot) + l_tot
            row["Absent"] = a_tot
            mat_rows.append(row)

        mat_df = pd.DataFrame(mat_rows)
        st.dataframe(mat_df, use_container_width=True, hide_index=True)

        tpl_b, tpl_ext = build_monthly_muster_template_excel(w_df, sel_y, sel_m)
        st.download_button(
            label=f"📥 Export Monthly Muster Sheet ({ym}.{tpl_ext})",
            data=tpl_b,
            file_name=f"Muster_Matrix_{ym}.{tpl_ext}",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if tpl_ext == "xlsx" else "text/csv",
            type="secondary"
        )

    # 6. PPE & SAFETY GEAR ISSUE
    elif current_view == "🦺 PPE & Safety Gear Issue":
        st.markdown("#### PPE & Safety Gear Issue Register (Validity & Recovery Tracking)")
        w_df = filter_workers_by_allowed_division(load_fn("worker_master"), allowed_division if is_div_restricted else "All Divisions")
        ppe_pol_df = get_active_ppe_policies_df(load_fn)
        ppe_log_df = load_fn("ppe_issue_log")

        if w_df is None or w_df.empty:
            st.info("No employees found.")
            return

        with st.container(border=True):
            st.markdown("###### Issue Safety Gear / Tools")
            emp_opts = {f"{r['Worker_ID']} — {r['Full_Name']} ({r['Division']})": r for _, r in w_df.iterrows()}
            c1, c2, c3, c4 = st.columns([1.6, 1.2, 0.7, 1.1])
            sel_emp_k = c1.selectbox("Select Employee", list(emp_opts.keys()), key="ppe_emp")
            sel_ppe = c2.selectbox("PPE / Tool Item", ppe_pol_df["PPE_Item"].tolist(), key="ppe_item")
            qty = c3.number_input("Qty", min_value=1, value=1, step=1, key="ppe_qty")
            issue_mode = c4.selectbox("Issue Type", ["Free Issue (Valid Period)", "Chargeable (Salary Deduction)"], key="ppe_mode")

            pol_r = ppe_pol_df[ppe_pol_df["PPE_Item"] == sel_ppe].iloc[0]
            val_days = int(pol_r["Validity_Days"])
            rec_amt = float(pol_r["Recovery_Cost"]) * qty if "Chargeable" in issue_mode else 0.0
            iss_dt = datetime.date.today()
            next_elig = iss_dt + datetime.timedelta(days=val_days)

            c5, c6, c7 = st.columns([1.0, 1.0, 1.6])
            old_ret = c5.checkbox("Old Item Returned", value=True, key="ppe_old")
            c6.info(f"Validity: **{val_days}d** • Recovery: **₹{rec_amt:,.0f}**")
            rem = c7.text_input("Remarks", key="ppe_rem").strip()

            if st.button("💾 Save PPE Issue & Auto-Link Recovery", type="primary"):
                emp_r = emp_opts[sel_emp_k]
                iss_id = f"PPE-{int(datetime.datetime.now().timestamp())}"
                new_ppe = pd.DataFrame([{
                    "Issue_ID": iss_id,
                    "Issue_Date": iss_dt.strftime("%Y-%m-%d"),
                    "Worker_ID": clean_excel_cell(emp_r["Worker_ID"]),
                    "Worker_Name": clean_excel_cell(emp_r["Full_Name"]),
                    "Division": clean_excel_cell(emp_r["Division"]),
                    "PPE_Item": sel_ppe,
                    "Quantity": qty,
                    "Issue_Mode": mode if "mode" in locals() else issue_mode,
                    "Recovery_Amount": rec_amt,
                    "Validity_Days": val_days,
                    "Next_Eligible_Date": next_elig.strftime("%Y-%m-%d"),
                    "Old_Item_Returned": "Yes" if old_ret else "No",
                    "Issued_By": current_user,
                    "Remarks": rem
                }])
                upd_ppe = pd.concat([ppe_log_df, new_ppe], ignore_index=True)
                if save_fn("ppe_issue_log", upd_ppe[PPE_ISSUE_COLS]):
                    if rec_amt > 0:
                        adv_df = load_fn("worker_advances")
                        new_adv = pd.DataFrame([{
                            "Txn_ID": f"ADV-{iss_id}",
                            "Date": iss_dt.strftime("%Y-%m-%d"),
                            "Worker_ID": clean_excel_cell(emp_r["Worker_ID"]),
                            "Worker_Name": clean_excel_cell(emp_r["Full_Name"]),
                            "Division": clean_excel_cell(emp_r["Division"]),
                            "Amount": rec_amt,
                            "Payment_Mode": "PPE/Tools Recovery",
                            "Supervisor": current_user,
                            "Remarks": f"{sel_ppe} x{qty}"
                        }])
                        save_fn("worker_advances", pd.concat([adv_df, new_adv], ignore_index=True)[ADVANCE_LOG_COLS])
                    st.success(f"Recorded {sel_ppe} for {emp_r['Full_Name']}!")
                    st.rerun()

        if ppe_log_df is not None and not ppe_log_df.empty:
            st.markdown("###### Issued PPE & Tool Ledger")
            disp_ppe = filter_workers_by_allowed_division(ppe_log_df, allowed_division if is_div_restricted else "All Divisions")
            st.dataframe(disp_ppe.iloc[::-1], use_container_width=True, hide_index=True)

    # 7. ADVANCE & EXPENSE REGISTER
    elif current_view == "Advance & Expense Register":
        st.markdown("#### Advance & Expense Register (Auto Carry-Forward Enabled)")
        w_df = filter_workers_by_allowed_division(load_fn("worker_master"), allowed_division if is_div_restricted else "All Divisions")
        adv_df = load_fn("worker_advances")

        if w_df is None or w_df.empty:
            st.info("No employees found.")
            return

        with st.container(border=True):
            emp_opts = {f"{r['Worker_ID']} — {r['Full_Name']} ({r['Division']})": r for _, r in w_df.iterrows()}
            c1, c2, c3, c4 = st.columns([1.6, 1.0, 1.0, 1.2])
            sel_emp_k = c1.selectbox("Employee", list(emp_opts.keys()), key="adv_emp")
            adv_dt = c2.date_input("Date", value=datetime.date.today(), key="adv_dt")
            amt = c3.number_input("Amount (₹)", min_value=10.0, value=500.0, step=50.0, key="adv_amt")
            pmode = c4.selectbox("Category / Mode", ["Cash", "UPI / Bank Transfer", "Fuel Recovery", "PPE/Tools Recovery", "Theft/Loss Recovery"], key="adv_mode")
            rem = st.text_input("Remarks / Voucher Ref", key="adv_rem").strip()

            if st.button("💾 Record Advance / Recovery", type="primary"):
                er = emp_opts[sel_emp_k]
                txn_id = f"ADV-{int(datetime.datetime.now().timestamp())}"
                new_adv = pd.DataFrame([{
                    "Txn_ID": txn_id,
                    "Date": adv_dt.strftime("%Y-%m-%d"),
                    "Worker_ID": clean_excel_cell(er["Worker_ID"]),
                    "Worker_Name": clean_excel_cell(er["Full_Name"]),
                    "Division": clean_excel_cell(er["Division"]),
                    "Amount": float(amt),
                    "Payment_Mode": pmode,
                    "Supervisor": current_user,
                    "Remarks": rem
                }])
                upd_adv = pd.concat([adv_df, new_adv], ignore_index=True)
                if save_fn("worker_advances", upd_adv[ADVANCE_LOG_COLS]):
                    st.success(f"Recorded ₹{amt:,.0f} for {er['Full_Name']}!")
                    st.rerun()

        if adv_df is not None and not adv_df.empty:
            st.markdown("###### Advance & Recovery Ledger")
            disp_adv = filter_workers_by_allowed_division(adv_df, allowed_division if is_div_restricted else "All Divisions")
            st.dataframe(disp_adv.iloc[::-1], use_container_width=True, hide_index=True)

    # 8. MONTHLY WAGES & PAYOUT SUMMARY (FULL PAYROLL, FORM XVII SYNC, 3-UP SLIPS & BANK LETTER)
    elif current_view == "Monthly Wages & Payout Summary":
        st.markdown("#### Monthly Wages, Form XVII Reconciliation, 3-Up Salary Slips & Bank Letters")
        w_full = load_fn("worker_master")
        w_df = filter_workers_by_allowed_division(w_full, allowed_division if is_div_restricted else "All Divisions")
        muster_df = load_fn("muster_roll")
        adv_df = load_fn("worker_advances")
        tata_df = load_fn("tata_form_xvii")
        stat_cfg = get_active_statutory_config(load_fn)

        if w_df is None or w_df.empty:
            st.info("No employees found.")
            return

        c1, c2, c3 = st.columns(3)
        today = datetime.date.today()
        sel_y = c1.selectbox("Year", [today.year - 1, today.year, today.year + 1], index=1, key="wages_y")
        sel_m = c2.selectbox("Month", list(range(1, 13)), index=today.month - 1, format_func=lambda m: calendar.month_name[m], key="wages_m")
        avail_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_df)
        div_opts = avail_divs if (is_div_restricted and len(avail_divs) == 1) else (["All"] + avail_divs)
        sel_d = c3.selectbox("Department", div_opts, disabled=(is_div_restricted and len(avail_divs) == 1), key="wages_d")

        if sel_d != "All":
            w_df = w_df[w_df["Division"].astype(str).str.strip() == sel_d].copy()

        ym = f"{sel_y}-{sel_m:02d}"
        period_lbl = f"{calendar.month_name[sel_m][:3].upper()}-{sel_y}"

        with st.expander("📥 Upload Tata Steel Form XVII (Approved Wage Register PDF)", expanded=False):
            f17_up = st.file_uploader("Upload Form XVII PDF", type=["pdf"], key=f"f17_up_{ym}")
            if f17_up:
                parsed_f17 = parse_tata_form_xvii_pdf(f17_up)
                if parsed_f17.empty:
                    st.warning("Could not parse wage rows from the Form XVII PDF.")
                else:
                    st.dataframe(parsed_f17, use_container_width=True, hide_index=True)
                    if st.button("💾 Save Form XVII Approved Payouts", type="primary"):
                        name_to_wid = {normalize_name_key(r["Full_Name"]): clean_excel_cell(r["Worker_ID"]) for _, r in w_full.iterrows()}
                        t_base = tata_df.copy() if (tata_df is not None and not tata_df.empty) else pd.DataFrame(columns=TATA_COMPLIANCE_COLS)
                        if not t_base.empty:
                            t_base = t_base[t_base["Wages_Period"].astype(str) != ym]
                        new_t_rows = []
                        for _, tr in parsed_f17.iterrows():
                            new_t_rows.append({
                                "Wages_Period": ym,
                                "Worker_ID": name_to_wid.get(normalize_name_key(tr["Worker_Name"]), ""),
                                "Worker_Name": tr["Worker_Name"],
                                "Register_Sl_No": tr["Register_Sl_No"],
                                "Approved_Days": float(tr["Approved_Days"]),
                                "Net_Amount_Paid": float(tr["Net_Amount_Paid"]),
                                "Uploaded_At": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                            })
                        t_final = pd.concat([t_base, pd.DataFrame(new_t_rows)], ignore_index=True)
                        if save_fn("tata_form_xvii", t_final[TATA_COMPLIANCE_COLS]):
                            st.success(f"Saved {len(new_t_rows)} Form XVII records for {period_lbl}!")
                            st.rerun()

        payroll_map = compute_monthly_payroll_and_advances(w_df, muster_df, adv_df, tata_df, sel_y, sel_m, stat_cfg)
        pay_list = list(payroll_map.values())
        if not pay_list:
            st.info("No payroll records computed for this period.")
            return

        pay_df = pd.DataFrame(pay_list)
        active_pay_df = pay_df[(pay_df["Gross_Wages"] > 0) | (pay_df["Total_Advance_Due"] > 0) | (pay_df["Form_XVII_Net"] > 0)].copy()
        if active_pay_df.empty:
            active_pay_df = pay_df.copy()

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Gross Wages", f"₹{active_pay_df['Gross_Wages'].sum():,.0f}")
        k2.metric("PF + ESIC", f"₹{(active_pay_df['PF_Deduction'].sum() + active_pay_df['ESIC_Deduction'].sum()):,.0f}")
        k3.metric("Form XVII Paid", f"₹{active_pay_df['Form_XVII_Net'].sum():,.0f}")
        k4.metric("Adv. Deducted", f"₹{active_pay_df['Advance_Deducted'].sum():,.0f}")
        k5.metric("Balance Net Payable", f"₹{active_pay_df['Non_Punch_Net_Pay'].sum():,.0f}")

        disp_cols = [
            "Worker_ID", "Worker_Name", "Division", "Punch_Days", "Non_Punch_Days", "OT_Hours",
            "Gross_Wages", "PF_Deduction", "ESIC_Deduction", "Form_XVII_Net",
            "Opening_Advance", "Month_New_Advance", "Advance_Deducted", "Closing_Carry_Forward",
            "Non_Punch_Net_Pay", "Net_Payable"
        ]
        st.dataframe(active_pay_df[[c for c in disp_cols if c in active_pay_df.columns]], use_container_width=True, hide_index=True)

        if FPDF_AVAILABLE:
            col_pdf1, col_pdf2 = st.columns(2, gap="medium")
            with col_pdf1:
                with st.container(border=True):
                    st.markdown("###### 🧾 3-Up Compact Salary Slips (A4 PDF)")
                    slip_eligible = active_pay_df[active_pay_df["Gross_Wages"] > 0].to_dict(orient="records")
                    if slip_eligible:
                        slips_pdf = generate_compact_salary_slips_pdf(slip_eligible, period_lbl, logo_fn, stat_cfg)
                        st.download_button(
                            label=f"📥 Download Salary Slips PDF ({len(slip_eligible)} Employees)",
                            data=slips_pdf,
                            file_name=f"Salary_Slips_{ym}.pdf",
                            mime="application/pdf",
                            type="primary",
                            use_container_width=True
                        )
                    else:
                        st.caption("No employees with gross wages > 0.")

            with col_pdf2:
                with st.container(border=True):
                    st.markdown("###### 🏦 Bank Payment Authority Letter (BOI Format)")
                    b1, b2 = st.columns(2)
                    chq_no = b1.text_input("Cheque No.", value="000101", key="bank_chq").strip()
                    chq_dt = b2.date_input("Cheque Date", value=today, key="bank_dt").strftime("%d-%m-%Y")
                    bank_rows = []
                    for _, r in active_pay_df.iterrows():
                        pay_val = float(r["Non_Punch_Net_Pay"])
                        if pay_val > 0 and is_valid_bank_for_transfer(r["Bank_Account_No"], r["Bank_IFSC_Code"]):
                            bank_rows.append({
                                "NAME": r["Worker_Name"],
                                "AMOUNT": pay_val,
                                "BENEFICIARY ACCOUNT NO": r["Bank_Account_No"],
                                "IFSC CODE": r["Bank_IFSC_Code"],
                                "BANK & BRANCH DETAILS": r["Bank_Branch_Details"]
                            })
                    if bank_rows:
                        bank_pdf = generate_bank_authority_letter_pdf("NEFT/RTGS", bank_rows, chq_no, chq_dt, letterhead_fn)
                        st.download_button(
                            label=f"📥 Download Bank Letter PDF ({len(bank_rows)} Accounts • ₹{sum(x['AMOUNT'] for x in bank_rows):,.0f})",
                            data=bank_pdf,
                            file_name=f"Bank_Authority_Letter_{ym}.pdf",
                            mime="application/pdf",
                            type="primary",
                            use_container_width=True
                        )
                    else:
                        st.caption("No payable workers with valid Bank A/C & IFSC.")
