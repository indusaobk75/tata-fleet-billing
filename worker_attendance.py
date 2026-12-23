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

FUEL_ALLOWANCE_COLS = [
    "Worker_ID", "Worker_Name", "Division", "Monthly_Fuel_Allowance", "Updated_By", "Updated_At"
]

PAYROLL_LOCK_COLS = [
    "Wages_Period", "Status", "Locked_By", "Locked_At", "Form_XVII_Total", "Net_Payout_Total", "Remarks"
]

PAYROLL_SNAPSHOT_COLS = [
    "Wages_Period", "Worker_ID", "Worker_Name", "Father_Husband_Name", "Division", "Designation",
    "Skill_Category", "Wage_Type", "Base_Rate", "Punch_Days", "Non_Punch_Days", "Paid_Leave_Days",
    "OT_Hours", "Form_XVII_Days", "Form_XVII_Net", "Fuel_Allowance", "Gross_Wages",
    "PF_Deduction", "ESIC_Deduction", "Opening_Advance", "Month_New_Advance",
    "Advance_Deducted", "Closing_Carry_Forward", "Non_Punch_Net_Pay", "Net_Payable",
    "Bank_Account_No", "Bank_IFSC_Code", "Bank_Branch_Details", "Locked_At"
]

WORKER_RATE_HISTORY_COLS = [
    "Worker_ID", "Skill_Category", "Wage_Type", "Base_Rate", "Effective_From", "Updated_By", "Remarks"
]

WORKER_MASTER_COLS = [
    "Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "SP_Pass_No", "UAN_No", "Division", "Designation",
    "Wage_Type", "Skill_Category", "Base_Rate", "Week_Off_Day", "Contact_No",
    "Bank_Account_No", "Bank_IFSC_Code", "Bank_Branch_Details", "Status", "Created_Date", "Photo_Base64"
]

EXPORT_ROSTER_COLS = [
    "Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "SP_Pass_No", "UAN_No", "Division", "Designation",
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


# ----------------- SAFE PANDAS UPDATE, PDF TEXT SANITIZER & VALIDATION HELPERS -----------------
def _pdf_safe_str(val):
    s = str(val or "")
    s = s.replace("₹", "Rs.").replace("→", "->").replace("—", "-").replace("–", "-").replace("•", "*")
    return s.encode("latin-1", "replace").decode("latin-1")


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
    s = str(val).strip().lstrip("'")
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


def _norm_payroll_ymd(val):
    s = clean_excel_cell(val)
    if not s:
        return ""
    m1 = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m1:
        return f"{int(m1.group(1)):04d}-{int(m1.group(2)):02d}-{int(m1.group(3)):02d}"
    m2 = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})", s)
    if m2:
        return f"{int(m2.group(3)):04d}-{int(m2.group(2)):02d}-{int(m2.group(1)):02d}"
    return s[:10]


def get_locked_periods_map(load_fn):
    lock_map = {}
    try:
        df = load_fn("payroll_month_locks")
        if df is not None and not df.empty and "Wages_Period" in df.columns and "Status" in df.columns:
            for _, r in df.iterrows():
                ym = str(r.get("Wages_Period", "")).strip()
                st_val = str(r.get("Status", "")).strip().upper()
                if ym and st_val == "PAID_LOCKED":
                    lock_map[ym] = {
                        "Locked_By": str(r.get("Locked_By", "")).strip(),
                        "Locked_At": str(r.get("Locked_At", "")).strip(),
                        "Remarks": str(r.get("Remarks", "")).strip()
                    }
    except Exception:
        pass
    return lock_map


def is_date_in_locked_month(date_str, lock_map):
    ym = _norm_payroll_ymd(date_str)[:7]
    return bool(ym and ym in (lock_map or {}))


def record_worker_rate_revision(load_fn, save_fn, wid, skill_cat, wage_type, new_rate, effective_from, updated_by, remarks=""):
    try:
        hist_df = load_fn("worker_rate_history")
        if hist_df is None or hist_df.empty or "Worker_ID" not in hist_df.columns:
            hist_df = pd.DataFrame(columns=WORKER_RATE_HISTORY_COLS)
        eff_norm = _norm_payroll_ymd(effective_from) or datetime.date.today().strftime("%Y-%m-%d")
        wid_s = str(wid).strip()
        hist_df = hist_df[
            ~((hist_df["Worker_ID"].astype(str).str.strip() == wid_s) & (hist_df["Effective_From"].apply(_norm_payroll_ymd) == eff_norm))
        ].copy()
        new_row = {
            "Worker_ID": wid_s,
            "Skill_Category": str(skill_cat or "").strip(),
            "Wage_Type": str(wage_type or "DAILY_WAGE").strip().upper(),
            "Base_Rate": float(new_rate or 0.0),
            "Effective_From": eff_norm,
            "Updated_By": str(updated_by or "").strip(),
            "Remarks": str(remarks or "").strip()
        }
        upd_hist = pd.concat([hist_df, pd.DataFrame([new_row])], ignore_index=True)
        save_fn("worker_rate_history", upd_hist[WORKER_RATE_HISTORY_COLS])
    except Exception:
        pass


def resolve_effective_rate_for_month(wid, skill_cat, current_wtype, current_rate, period_end_ymd, rate_hist_df, wage_rates_df):
    eff_wtype = str(current_wtype or "DAILY_WAGE").upper()
    eff_rate = float(current_rate or 0.0)
    wid_s = str(wid).strip()
    sk_s = str(skill_cat or "").strip()

    if rate_hist_df is not None and not rate_hist_df.empty and "Effective_From" in rate_hist_df.columns:
        h_df = rate_hist_df.copy()
        h_df["_eff"] = h_df["Effective_From"].apply(_norm_payroll_ymd)
        h_df = h_df[(h_df["_eff"] != "") & (h_df["_eff"] <= period_end_ymd)]
        if not h_df.empty:
            w_hits = h_df[h_df["Worker_ID"].astype(str).str.strip() == wid_s].sort_values(by="_eff")
            if not w_hits.empty:
                last_w = w_hits.iloc[-1]
                r_val = float(pd.to_numeric(last_w.get("Base_Rate", 0.0), errors="coerce") or 0.0)
                if r_val > 0:
                    eff_rate = r_val
                    wt_h = str(last_w.get("Wage_Type", "")).strip().upper()
                    if wt_h in ["DAILY_WAGE", "MONTHLY_FIXED"]:
                        eff_wtype = wt_h
                    return eff_wtype, eff_rate

            if eff_wtype == "DAILY_WAGE" and sk_s:
                cat_hits = h_df[
                    (h_df["Worker_ID"].astype(str).str.strip() == "CATEGORY_DEFAULT") &
                    (h_df["Skill_Category"].astype(str).str.strip() == sk_s)
                ].sort_values(by="_eff")
                if not cat_hits.empty:
                    last_c = cat_hits.iloc[-1]
                    r_val = float(pd.to_numeric(last_c.get("Base_Rate", 0.0), errors="coerce") or 0.0)
                    if r_val > 0:
                        eff_rate = r_val
                        return eff_wtype, eff_rate

    return eff_wtype, eff_rate


def load_locked_snapshots_for_period(load_fn, target_ym):
    snap_map = {}
    try:
        y_i, m_i = int(target_ym.split("-")[0]), int(target_ym.split("-")[1])
        m_abbr = calendar.month_name[m_i][:3].lower()
        y_short = str(y_i)[-2:]

        def _snap_period_ok(val):
            s = _norm_payroll_ymd(val) if re.match(r"^\d{1,4}[-/]", str(val).strip()) else str(val).strip().lower()
            sl = str(val).strip().lower()
            return s.startswith(target_ym) or (target_ym in sl) or (f"{m_abbr}-{y_i}" in sl) or (f"{m_abbr}-{y_short}" in sl)

        df = load_fn("payroll_locked_snapshots")
        if df is not None and not df.empty and "Wages_Period" in df.columns and "Worker_ID" in df.columns:
            sub = df[df["Wages_Period"].apply(_snap_period_ok)]
            for _, r in sub.iterrows():
                wid = str(r.get("Worker_ID", "")).strip()
                if wid:
                    snap_map[wid] = {
                        "Wages_Period": target_ym,
                        "Worker_ID": wid,
                        "Worker_Name": str(r.get("Worker_Name", "")).strip(),
                        "Father_Husband_Name": str(r.get("Father_Husband_Name", "")).strip(),
                        "Division": str(r.get("Division", "")).strip(),
                        "Designation": str(r.get("Designation", "")).strip(),
                        "Skill_Category": str(r.get("Skill_Category", "")).strip(),
                        "Wage_Type": str(r.get("Wage_Type", "DAILY_WAGE")).strip().upper(),
                        "Base_Rate": float(pd.to_numeric(r.get("Base_Rate", 0.0), errors="coerce") or 0.0),
                        "Punch_Days": float(pd.to_numeric(r.get("Punch_Days", 0.0), errors="coerce") or 0.0),
                        "Non_Punch_Days": float(pd.to_numeric(r.get("Non_Punch_Days", 0.0), errors="coerce") or 0.0),
                        "Paid_Leave_Days": float(pd.to_numeric(r.get("Paid_Leave_Days", 0.0), errors="coerce") or 0.0),
                        "Total_Days": float(pd.to_numeric(r.get("Punch_Days", 0.0), errors="coerce") or 0.0)
                            + float(pd.to_numeric(r.get("Non_Punch_Days", 0.0), errors="coerce") or 0.0)
                            + float(pd.to_numeric(r.get("Paid_Leave_Days", 0.0), errors="coerce") or 0.0),
                        "OT_Hours": float(pd.to_numeric(r.get("OT_Hours", 0.0), errors="coerce") or 0.0),
                        "Form_XVII_Days": float(pd.to_numeric(r.get("Form_XVII_Days", 0.0), errors="coerce") or 0.0),
                        "Form_XVII_Net": float(pd.to_numeric(r.get("Form_XVII_Net", 0.0), errors="coerce") or 0.0),
                        "Fuel_Allowance": float(pd.to_numeric(r.get("Fuel_Allowance", 0.0), errors="coerce") or 0.0),
                        "Gross_Wages": float(pd.to_numeric(r.get("Gross_Wages", 0.0), errors="coerce") or 0.0),
                        "PF_Deduction": float(pd.to_numeric(r.get("PF_Deduction", 0.0), errors="coerce") or 0.0),
                        "ESIC_Deduction": float(pd.to_numeric(r.get("ESIC_Deduction", 0.0), errors="coerce") or 0.0),
                        "Opening_Advance": float(pd.to_numeric(r.get("Opening_Advance", 0.0), errors="coerce") or 0.0),
                        "Month_New_Advance": float(pd.to_numeric(r.get("Month_New_Advance", 0.0), errors="coerce") or 0.0),
                        "Total_Advance_Due": float(pd.to_numeric(r.get("Opening_Advance", 0.0), errors="coerce") or 0.0)
                            + float(pd.to_numeric(r.get("Month_New_Advance", 0.0), errors="coerce") or 0.0),
                        "Advance_Deducted": float(pd.to_numeric(r.get("Advance_Deducted", 0.0), errors="coerce") or 0.0),
                        "Closing_Carry_Forward": float(pd.to_numeric(r.get("Closing_Carry_Forward", 0.0), errors="coerce") or 0.0),
                        "Non_Punch_Net_Pay": float(pd.to_numeric(r.get("Non_Punch_Net_Pay", 0.0), errors="coerce") or 0.0),
                        "Net_Payable": float(pd.to_numeric(r.get("Net_Payable", 0.0), errors="coerce") or 0.0),
                        "Bank_Account_No": str(r.get("Bank_Account_No", "")).strip(),
                        "Bank_IFSC_Code": str(r.get("Bank_IFSC_Code", "")).strip().upper(),
                        "Bank_Branch_Details": str(r.get("Bank_Branch_Details", "")).strip().upper(),
                        "Status": "ACTIVE",
                        "Is_F17_Higher": False,
                        "Adv_Cash_UPI": 0.0,
                        "Adv_PPE_Tools": 0.0,
                        "Adv_Fuel": 0.0,
                        "Adv_Theft_Loss": 0.0
                    }
    except Exception:
        pass
    return snap_map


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
        elif c_norm in ["govtidref", "govtid", "govtidentity", "govtidentitynumber", "idnumber", "idno", "uid", "aadhar", "aadhaar", "aadharno", "aadhaarno"]:
            target = "Govt_ID_Ref"
        elif c_norm in ["sppassno", "sppass", "gatepass", "gatepassno", "rfid", "rfidno", "passno"]:
            target = "SP_Pass_No"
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
        elif c_norm in ["sppassno", "sppass", "gatepass", "gatepassno", "rfid", "rfidno", "passno"]:
            target = "SP_Pass_No"
        elif c_norm in ["uan", "uanno", "uannumber", "pfuan", "epfuan"]:
            target = "UAN_No"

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


def _normalize_fuzzy_person_name(val):
    s = normalize_name_key(val)
    s = re.sub(r"([A-Z])\1+", r"\1", s)
    s = s.replace("EE", "I").replace("OO", "U")
    return s


def _collapse_name_chars(val):
    return re.sub(r"[^A-Z0-9]", "", normalize_name_key(val))


def snap_pdf_row_to_master(raw_wname, raw_fname, w_master_df):
    w_clean = normalize_name_key(raw_wname)
    f_clean = normalize_name_key(raw_fname)
    if w_master_df is None or w_master_df.empty or "Full_Name" not in w_master_df.columns:
        return "", w_clean, f_clean

    w_col = _collapse_name_chars(w_clean)
    f_col = _collapse_name_chars(f_clean)
    wf_col = w_col + f_col
    wf_sorted = "".join(sorted(wf_col))
    w_fuz = _normalize_fuzzy_person_name(w_clean).replace(" ", "")

    exact_hits = []
    fuzzy_hits = []
    sub_hits = []
    anagram_hits = []

    for _, r in w_master_df.iterrows():
        m_wid = str(r.get("Worker_ID", "")).strip()
        m_name = normalize_name_key(r.get("Full_Name", ""))
        m_fath = normalize_name_key(r.get("Father_Husband_Name", ""))
        m_ncol = _collapse_name_chars(m_name)
        m_fcol = _collapse_name_chars(m_fath)
        m_nfuz = _normalize_fuzzy_person_name(m_name).replace(" ", "")

        if not m_ncol:
            continue
        if w_col == m_ncol:
            exact_hits.append((m_wid, m_name, m_fath, m_fcol))
        elif w_fuz == m_nfuz:
            fuzzy_hits.append((m_wid, m_name, m_fath, m_fcol))
        elif len(m_ncol) >= 6 and (m_ncol in w_col):
            sub_hits.append((m_wid, m_name, m_fath, m_fcol))
        elif (
            len(m_ncol) >= 8
            and all(ch in wf_col for ch in m_ncol)
            and sum(min(wf_col.count(c), m_ncol.count(c)) for c in set(m_ncol)) >= len(m_ncol) - 1
            and (
                not m_fcol
                or sum(min(wf_col.count(c), (m_ncol + m_fcol).count(c)) for c in set(m_ncol + m_fcol)) >= len(m_ncol + m_fcol) - 2
            )
        ):
            anagram_hits.append((m_wid, m_name, m_fath, m_fcol))
        elif f_col and m_fcol and len(wf_sorted) >= 12 and wf_sorted == "".join(sorted(m_ncol + m_fcol)):
            anagram_hits.append((m_wid, m_name, m_fath, m_fcol))

    cands = exact_hits or fuzzy_hits or sub_hits or anagram_hits
    if len(cands) == 1:
        return cands[0][0], cands[0][1], (cands[0][2] or f_clean)
    elif len(cands) > 1:
        if f_col:
            f_matched = [c for c in cands if c[3] and (c[3] == f_col or c[3] in f_col or f_col in c[3])]
            if len(f_matched) == 1:
                return f_matched[0][0], f_matched[0][1], f_matched[0][2]
        return "", cands[0][1], f_clean
    return "", w_clean, f_clean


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


def get_fuel_allowance_map(load_fn):
    f_map = {}
    try:
        df = load_fn("worker_fuel_allowances")
        if df is not None and not df.empty and "Worker_ID" in df.columns and "Monthly_Fuel_Allowance" in df.columns:
            for _, r in df.iterrows():
                wid = str(r.get("Worker_ID", "")).strip()
                amt = float(pd.to_numeric(r.get("Monthly_Fuel_Allowance", 0.0), errors="coerce") or 0.0)
                if wid and amt > 0:
                    f_map[wid] = amt
    except Exception:
        pass
    return f_map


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
            "Govt_ID_Ref": "234567891234",
            "SP_Pass_No": "WS0823841468",
            "UAN_No": "",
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
            "Govt_ID_Ref": "345678912345",
            "SP_Pass_No": "",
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
        "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "SP_Pass_No", "UAN_No", "Division", "Designation",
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

        sp_val = clean_excel_cell(b_row.get("SP_Pass_No", "")).upper()
        if not sp_val and matched_existing is not None:
            sp_val = clean_excel_cell(matched_existing.get("SP_Pass_No", "")).upper()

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
                "SP_Pass_No": sp_val,
                "UAN_No": uan_val,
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
                "SP_Pass_No": sp_val,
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
                    if val in ["P", "PRESENT", "1", "1.0", "HD", "HALF", "P/2", "IN", "NH", "NHP", "FLP"]:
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

    elif fname.endswith(".pdf"):
        import pdfplumber
        uploaded_file.seek(0)
        saved_day_x_centers = {}

        with pdfplumber.open(uploaded_file) as pdf:
            for page in pdf.pages:
                words = page.extract_words(x_tolerance=5, y_tolerance=3, keep_blank_chars=False, use_text_flow=False)
                if not words:
                    continue

                cand_hdr_tokens = []
                for w in words:
                    w_top = float(w["top"])
                    w_bot = float(w["bottom"])
                    w_cx = (float(w["x0"]) + float(w["x1"])) / 2.0
                    if w_top < 270 and w_cx > 120:
                        raw_t = str(w["text"]).strip()
                        if raw_t in ["102", "107"]:
                            raw_t = raw_t[1:]
                        if re.fullmatch(r"0?[1-9]|[12][0-9]|3[01]", raw_t):
                            d_val = int(raw_t)
                            if 1 <= d_val <= max_days:
                                cand_hdr_tokens.append({
                                    "day": d_val,
                                    "cx": w_cx,
                                    "ymid": (w_top + w_bot) / 2.0,
                                    "bottom": w_bot
                                })

                best_band = []
                for anchor in cand_hdr_tokens:
                    band = [t for t in cand_hdr_tokens if abs(t["ymid"] - anchor["ymid"]) <= 22.0]
                    if len({t["day"] for t in band}) > len({t["day"] for t in best_band}):
                        best_band = band

                if len({t["day"] for t in best_band}) >= 15:
                    day_x_centers = {}
                    header_y_max = 0.0
                    for t in sorted(best_band, key=lambda x: x["cx"]):
                        day_x_centers[t["day"]] = t["cx"]
                        header_y_max = max(header_y_max, t["bottom"])
                    saved_day_x_centers = dict(day_x_centers)
                elif saved_day_x_centers:
                    day_x_centers = dict(saved_day_x_centers)
                    header_y_max = 20.0
                else:
                    continue

                sorted_days = sorted(day_x_centers.keys())
                col_step = (day_x_centers[sorted_days[-1]] - day_x_centers[sorted_days[0]]) / max(1, (sorted_days[-1] - sorted_days[0]))
                min_grid_x = day_x_centers[sorted_days[0]] - (col_step * 0.65)
                max_grid_x = day_x_centers[sorted_days[-1]] + (col_step * 0.65)

                sex_words = [
                    w for w in words
                    if str(w["text"]).strip().lower() in ["male", "female"] and float(w["top"]) > header_y_max
                ]
                sex_words.sort(key=lambda x: float(x["top"]))

                for idx_s, sw in enumerate(sex_words):
                    y_mid = (float(sw["top"]) + float(sw["bottom"])) / 2.0
                    prev_mid = ((float(sex_words[idx_s - 1]["top"]) + float(sex_words[idx_s - 1]["bottom"])) / 2.0) if idx_s > 0 else header_y_max
                    next_mid = ((float(sex_words[idx_s + 1]["top"]) + float(sex_words[idx_s + 1]["bottom"])) / 2.0) if idx_s + 1 < len(sex_words) else (float(page.height) - 25.0)

                    band_top = max(header_y_max + 1.0, (prev_mid + y_mid) / 2.0)
                    band_bot = (y_mid + next_mid) / 2.0

                    band_words = [
                        w for w in words
                        if band_top <= ((float(w["top"]) + float(w["bottom"])) / 2.0) < band_bot
                    ]

                    sex_x0 = float(sw["x0"])
                    left_words = [w for w in band_words if float(w["x1"]) <= sex_x0 + 2.0 and float(w["x0"]) > 30.0]
                    left_words.sort(key=lambda w: (round(float(w["top"]) / 4.0), float(w["x0"])))
                    if not left_words:
                        continue

                    min_lx = min(float(w["x0"]) for w in left_words)
                    x_split = min_lx + ((sex_x0 - min_lx) * 0.52)
                    name_toks = [w["text"].strip() for w in left_words if ((float(w["x0"]) + float(w["x1"])) / 2.0) < x_split and not w["text"].strip().isdigit()]
                    fath_toks = [w["text"].strip() for w in left_words if ((float(w["x0"]) + float(w["x1"])) / 2.0) >= x_split and not w["text"].strip().isdigit()]

                    w_name = normalize_name_key(" ".join(name_toks))
                    f_name = normalize_name_key(" ".join(fath_toks))
                    w_name = re.sub(r"^.*?\bWORKER\b\s*", "", w_name).strip()
                    f_name = re.sub(r"^.*?\bNAME\b\s*", "", f_name).strip()
                    if not w_name or "TOTAL" in w_name:
                        continue

                    right_words = [w for w in band_words if float(w["x0"]) > max_grid_x]
                    right_words.sort(key=lambda w: (round(float(w["top"]) / 4.0), float(w["x0"])))

                    cert_total_att = None
                    for rw in right_words:
                        rt = str(rw["text"]).strip()
                        if rt.isdigit() and 0 <= int(rt) <= max_days:
                            cert_total_att = float(rt)
                            break

                    right_txt = " ".join([w["text"].strip() for w in right_words])
                    p_rem = re.search(r"(?<![A-Z])P\s*:\s*-?\s*(\d+)", right_txt, re.IGNORECASE)
                    flp_rem = re.search(r"FLP\s*:\s*-?\s*(\d+)", right_txt, re.IGNORECASE)
                    nh_rem = re.search(r"NHP?\s*:\s*-?\s*(\d+)", right_txt, re.IGNORECASE)
                    rem_p_cnt = (float(p_rem.group(1)) if p_rem else 0.0) + (float(flp_rem.group(1)) if flp_rem else 0.0) + (float(nh_rem.group(1)) if nh_rem else 0.0)

                    grid_words = [w for w in band_words if min_grid_x <= ((float(w["x0"]) + float(w["x1"])) / 2.0) <= max_grid_x]
                    punch_days_set = set()
                    for gw in grid_words:
                        gt = str(gw["text"]).strip().upper().rstrip(",.")
                        if gt in ["P", "FLP", "NH", "NHP", "HD", "P/2"]:
                            g_cx = (float(gw["x0"]) + float(gw["x1"])) / 2.0
                            nearest_d = min(day_x_centers.keys(), key=lambda d: abs(day_x_centers[d] - g_cx))
                            if abs(day_x_centers[nearest_d] - g_cx) <= (col_step * 0.65):
                                punch_days_set.add(nearest_d)

                    if cert_total_att is not None and cert_total_att == 0:
                        continue
                    final_count = cert_total_att if (cert_total_att is not None and 0 < cert_total_att <= max_days) else (rem_p_cnt if 0 < rem_p_cnt <= max_days else float(len(punch_days_set)))
                    if final_count <= 0 or final_count > max_days:
                        continue

                    punch_dates = [f"{target_ym}-{d_n:02d}" for d_n in sorted(punch_days_set)]
                    parsed_records.append({
                        "Worker_Name": w_name,
                        "Father_Husband_Name": f_name,
                        "Punch_Days_Count": float(final_count),
                        "Punch_Dates_List": ",".join(punch_dates)
                    })

    return pd.DataFrame(parsed_records)


def parse_tata_form_xvii_pdf(uploaded_pdf_file):
    try:
        import pdfplumber
        uploaded_pdf_file.seek(0)
        records = []
        with pdfplumber.open(uploaded_pdf_file) as pdf:
            for page in pdf.pages:
                words = page.extract_words(x_tolerance=5, y_tolerance=3, keep_blank_chars=False, use_text_flow=False)
                if not words:
                    continue

                rate_words = [
                    w for w in words
                    if re.search(r"\d{3}\+\d{3}", str(w["text"]).strip())
                ]
                rate_words.sort(key=lambda w: float(w["top"]))
                if not rate_words:
                    continue

                name_x0, name_x1 = 38.0, 195.0
                desig_hdr = [w for w in words if "DESIGNATION" in str(w["text"]).upper() and float(w["top"]) < float(rate_words[0]["top"])]
                if desig_hdr:
                    name_x1 = float(desig_hdr[0]["x0"]) - 2.0

                net_hdr = [w for w in words if "NET" in str(w["text"]).upper() and float(w["top"]) < float(rate_words[0]["top"])]
                net_x0 = float(net_hdr[0]["x0"]) - 15.0 if net_hdr else (float(page.width) - 130.0)

                first_row_y = float(rate_words[0]["top"])
                hdr_bottoms = [
                    float(w["bottom"]) for w in words
                    if float(w["bottom"]) < (first_row_y - 6.0) and float(w["top"]) > (first_row_y - 45.0)
                ]
                table_top_y = max(hdr_bottoms) if hdr_bottoms else (first_row_y - 22.0)

                for idx_r, rw in enumerate(rate_words):
                    y_mid = (float(rw["top"]) + float(rw["bottom"])) / 2.0
                    prev_mid = ((float(rate_words[idx_r - 1]["top"]) + float(rate_words[idx_r - 1]["bottom"])) / 2.0) if idx_r > 0 else table_top_y
                    next_mid = ((float(rate_words[idx_r + 1]["top"]) + float(rate_words[idx_r + 1]["bottom"])) / 2.0) if idx_r + 1 < len(rate_words) else (float(rw["bottom"]) + 24.0)

                    band_top = max(table_top_y + 0.5, (prev_mid + y_mid) / 2.0)
                    band_bot = (y_mid + next_mid) / 2.0

                    row_words = [
                        w for w in words
                        if band_top <= ((float(w["top"]) + float(w["bottom"])) / 2.0) < band_bot
                    ]

                    name_words = [
                        w for w in row_words
                        if name_x0 <= ((float(w["x0"]) + float(w["x1"])) / 2.0) <= name_x1
                        and not str(w["text"]).strip().isdigit()
                    ]
                    name_words.sort(key=lambda w: (round(float(w["top"]) / 4.0), float(w["x0"])))
                    clean_name = normalize_name_key(" ".join([w["text"].strip() for w in name_words]))
                    clean_name = re.sub(
                        r"\b(HIGHLY\s+SKILLED|SEMI\s*-?\s*SKILLED|UN\s*-?\s*SKILLED|UNSKILLED|SKILLED|MASON\s+GRADE\s*[I12V]+|DRIVER\s+(?:LMV|HMV)|OPERATOR|HELPER|FITTER|WELDER|CARPENTER|SUPERVISOR)\b.*$",
                        "",
                        clean_name,
                        flags=re.IGNORECASE
                    ).strip()
                    clean_name = re.sub(r"\d+$", "", clean_name).strip()

                    if not clean_name or "TOTAL" in clean_name or "WORKMAN" in clean_name:
                        continue

                    rw_x0 = float(rw["x0"])
                    left_num_words = [
                        w for w in row_words
                        if float(w["x1"]) <= rw_x0 + 2.0
                        and float(w["x0"]) > name_x1
                        and re.fullmatch(r"\d+(\.\d+)?", str(w["text"]).strip())
                    ]
                    left_num_words.sort(key=lambda w: float(w["x0"]))
                    days_worked = float(left_num_words[-1]["text"]) if left_num_words else 0.0

                    net_words = [
                        w for w in row_words
                        if ((float(w["x0"]) + float(w["x1"])) / 2.0) >= net_x0
                        and re.fullmatch(r"\d+(\.\d+)?", str(w["text"]).strip())
                    ]
                    net_words.sort(key=lambda w: float(w["x0"]))
                    net_amount = float(net_words[0]["text"]) if net_words else 0.0

                    if net_amount > 0:
                        records.append({
                            "Worker_Name": clean_name,
                            "Register_Sl_No": "",
                            "Approved_Days": days_worked,
                            "Net_Amount_Paid": net_amount
                        })
        if records:
            return pd.DataFrame(records)
    except Exception:
        pass

    return pd.DataFrame()


# ----------------- PAYROLL, W.E.F. RATE HISTORY & FROZEN SNAPSHOT ENGINE -----------------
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


def compute_monthly_payroll_and_advances(
    w_master, muster_df, adv_df, tata_df, sel_year, month_num,
    stat_cfg=None, fuel_map=None, rate_hist_df=None, wage_rates_df=None,
    locked_snaps_all=None, use_frozen_for_target=True
):
    target_ym = f"{sel_year}-{month_num:02d}"
    fuel_lookup = fuel_map or {}
    snaps_by_period = locked_snaps_all or {}

    m_clean = muster_df.copy() if (muster_df is not None and not muster_df.empty) else pd.DataFrame()
    if not m_clean.empty:
        if "Date" in m_clean.columns:
            m_clean["Date"] = m_clean["Date"].apply(_norm_payroll_ymd)
        if "Worker_ID" in m_clean.columns:
            m_clean["Worker_ID"] = m_clean["Worker_ID"].astype(str).str.strip()
        if "Duty_Location" in m_clean.columns:
            m_clean["Duty_Location"] = m_clean["Duty_Location"].apply(normalize_duty_type)
        if "Attendance" in m_clean.columns:
            m_clean["Attendance"] = m_clean["Attendance"].astype(str).str.strip().str.upper()

    a_clean = adv_df.copy() if (adv_df is not None and not adv_df.empty) else pd.DataFrame()
    if not a_clean.empty:
        if "Date" in a_clean.columns:
            a_clean["Date"] = a_clean["Date"].apply(_norm_payroll_ymd)
        if "Worker_ID" in a_clean.columns:
            a_clean["Worker_ID"] = a_clean["Worker_ID"].astype(str).str.strip()

    all_periods = set([target_ym])
    if not a_clean.empty and "Date" in a_clean.columns:
        for d in a_clean["Date"].astype(str):
            if len(d) >= 7 and d[:7] <= target_ym:
                all_periods.add(d[:7])
    if not m_clean.empty and "Date" in m_clean.columns:
        for d in m_clean["Date"].astype(str):
            if len(d) >= 7 and d[:7] <= target_ym:
                all_periods.add(d[:7])
    for sym in snaps_by_period.keys():
        if sym <= target_ym:
            all_periods.add(sym)
    sorted_periods = sorted(list(all_periods))

    carry_fwd_map = {}
    results_for_target = {}

    for ym in sorted_periods:
        y_i = int(ym.split("-")[0])
        m_i = int(ym.split("-")[1])
        last_d_i = calendar.monthrange(y_i, m_i)[1]
        period_end_ymd = f"{y_i:04d}-{m_i:02d}-{last_d_i:02d}"
        m_abbr = calendar.month_name[m_i][:3].lower()
        y_short = str(y_i)[-2:]

        period_snaps = snaps_by_period.get(ym, {})
        has_frozen_snap = bool(period_snaps) and (ym != target_ym or use_frozen_for_target)

        def _p_match(v):
            s = str(v).strip().lower()
            return (ym in s) or (f"{m_abbr}-{y_i}" in s) or (f"{m_abbr}-{y_short}" in s)

        tata_p_df = pd.DataFrame(columns=TATA_COMPLIANCE_COLS)
        if tata_df is not None and not tata_df.empty and "Wages_Period" in tata_df.columns:
            tata_p_df = tata_df[tata_df["Wages_Period"].apply(_p_match)]

        for _, w in w_master.iterrows():
            wid = str(w["Worker_ID"]).strip()

            if has_frozen_snap and wid in period_snaps:
                snap_rec = dict(period_snaps[wid])
                snap_rec["Status"] = str(w.get("Status", "ACTIVE")).upper()
                carry_fwd_map[wid] = float(snap_rec.get("Closing_Carry_Forward", 0.0))
                if ym == target_ym:
                    results_for_target[wid] = snap_rec
                continue

            wname = str(w["Full_Name"])
            wfather = str(w.get("Father_Husband_Name", "")).strip()
            wdiv = str(w.get("Division", ""))
            wrole = str(w.get("Designation", ""))
            wskill = str(w.get("Skill_Category", ""))
            cur_wwtype = str(w.get("Wage_Type", "DAILY_WAGE")).upper()
            cur_wrate = float(pd.to_numeric(w.get("Base_Rate", 0.0), errors="coerce") or 0.0)
            wwtype, wrate = resolve_effective_rate_for_month(
                wid, wskill, cur_wwtype, cur_wrate, period_end_ymd, rate_hist_df, wage_rates_df
            )

            w_wo = normalize_week_off(w.get("Week_Off_Day", "Sunday"))
            b_acc = str(w.get("Bank_Account_No", "")).strip()
            b_ifsc = str(w.get("Bank_IFSC_Code", "")).strip().upper()
            b_branch = str(w.get("Bank_Branch_Details", "")).strip().upper()

            opening_adv = carry_fwd_map.get(wid, 0.0)

            new_adv = 0.0
            adv_cat_totals = {"Cash/UPI": 0.0, "PPE/Tools": 0.0, "Fuel": 0.0, "Theft/Loss": 0.0}
            if not a_clean.empty and "Date" in a_clean.columns and "Worker_ID" in a_clean.columns:
                wa = a_clean[(a_clean["Worker_ID"] == wid) & (a_clean["Date"].str.startswith(ym))]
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
            if not m_clean.empty and "Date" in m_clean.columns and "Worker_ID" in m_clean.columns:
                wm = m_clean[(m_clean["Worker_ID"] == wid) & (m_clean["Date"].str.startswith(ym))].copy()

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
                    same_name_count = len(w_master[w_master["Full_Name"].apply(_collapse_name_chars) == _collapse_name_chars(wname)])
                    if same_name_count <= 1:
                        tm = tata_p_df[
                            (tata_p_df["Worker_ID"].astype(str).str.strip() == "") &
                            (tata_p_df["Worker_Name"].apply(_collapse_name_chars) == _collapse_name_chars(wname))
                        ]
                    else:
                        tm = pd.DataFrame()

                if not tm.empty:
                    f17_days = float(pd.to_numeric(tm["Approved_Days"], errors="coerce").fillna(0.0).sum())
                    f17_net = float(pd.to_numeric(tm["Net_Amount_Paid"], errors="coerce").fillna(0.0).sum())

            working_days_in_month = count_working_days_for_worker(y_i, m_i, w_wo)
            monthly_fuel_cap = float(fuel_lookup.get(wid, 0.0))

            is_f17_higher = False

            if wwtype == "MONTHLY_FIXED":
                per_day_fixed = wrate / float(working_days_in_month)
                total_paid_days = min(float(working_days_in_month), max(punch_days + non_punch_days + paid_leave_days, f17_days))
                fuel_allowance_earned = round(min(monthly_fuel_cap, (monthly_fuel_cap / float(working_days_in_month)) * total_paid_days), 0) if (monthly_fuel_cap > 0 and total_paid_days > 0) else 0.0

                agreed_fixed_gross = round(min(wrate, per_day_fixed * total_paid_days), 0)

                stat_daily_r = 0.0
                if wage_rates_df is not None and not wage_rates_df.empty and "Skill_Category" in wage_rates_df.columns:
                    sk_match = wage_rates_df[wage_rates_df["Skill_Category"].astype(str).str.strip() == str(wskill).strip()]
                    if not sk_match.empty:
                        stat_daily_r = float(pd.to_numeric(sk_match.iloc[0].get("Total_Daily_Rate", 0.0), errors="coerce") or 0.0)

                f16_days_basis = max(punch_days, f17_days)
                if f16_days_basis > 0 and stat_daily_r > 0:
                    punch_gross = round(f16_days_basis * stat_daily_r, 0)
                    pf_ded, esic_ded = calculate_statutory_pf_esic(punch_gross, stat_cfg)
                elif f17_net > 0:
                    epf_pct_f = float((stat_cfg or {}).get("EPF_RATE_PCT", DEFAULT_EPF_RATE_PCT)) / 100.0
                    esic_pct_f = float((stat_cfg or {}).get("ESIC_RATE_PCT", DEFAULT_ESIC_RATE_PCT)) / 100.0
                    denom = max(0.5, 1.0 - epf_pct_f - esic_pct_f)
                    punch_gross = round(f17_net / denom, 0)
                    pf_ded, esic_ded = calculate_statutory_pf_esic(punch_gross, stat_cfg)
                else:
                    punch_gross = 0.0
                    pf_ded, esic_ded = 0.0, 0.0

                if punch_gross > agreed_fixed_gross and non_punch_days == 0 and paid_leave_days == 0:
                    is_f17_higher = True

                non_punch_topup_gross = max(0.0, agreed_fixed_gross - punch_gross) + fuel_allowance_earned
                gross_total = punch_gross + non_punch_topup_gross

                adv_deducted = min(total_adv_due, non_punch_topup_gross)
                closing_adv = max(0.0, total_adv_due - adv_deducted)
                non_punch_take_home = max(0.0, non_punch_topup_gross - adv_deducted)
                effective_f17_bank = f17_net if f17_net > 0 else max(0.0, punch_gross - pf_ded - esic_ded)
                total_net_payable = effective_f17_bank + non_punch_take_home
            else:
                total_paid_days = punch_days + non_punch_days + paid_leave_days
                effective_present_days = max(total_paid_days, f17_days)
                eligible_fuel_days = min(float(working_days_in_month), effective_present_days)
                fuel_allowance_earned = round(min(monthly_fuel_cap, (monthly_fuel_cap / float(working_days_in_month)) * eligible_fuel_days), 0) if (monthly_fuel_cap > 0 and eligible_fuel_days > 0) else 0.0

                punch_gross_agreed = round(punch_days * wrate, 0)
                ot_pay = (wrate / 8.0) * ot_hrs
                non_punch_gross = round(((non_punch_days + paid_leave_days) * wrate) + ot_pay + fuel_allowance_earned, 0)
                gross_total = punch_gross_agreed + non_punch_gross

                if f17_net > 0:
                    stat_daily_r = 0.0
                    if wage_rates_df is not None and not wage_rates_df.empty and "Skill_Category" in wage_rates_df.columns:
                        sk_match = wage_rates_df[wage_rates_df["Skill_Category"].astype(str).str.strip() == str(wskill).strip()]
                        if not sk_match.empty:
                            stat_daily_r = float(pd.to_numeric(sk_match.iloc[0].get("Total_Daily_Rate", 0.0), errors="coerce") or 0.0)

                    f17_days_basis = f17_days if f17_days > 0 else punch_days
                    if f17_days_basis > 0 and stat_daily_r > 0 and abs(round(f17_days_basis * stat_daily_r, 0) - sum(calculate_statutory_pf_esic(round(f17_days_basis * stat_daily_r, 0), stat_cfg)) - f17_net) <= 5.0:
                        stat_punch_gross = round(f17_days_basis * stat_daily_r, 0)
                        pf_ded, esic_ded = calculate_statutory_pf_esic(stat_punch_gross, stat_cfg)
                    else:
                        epf_cap_f = float((stat_cfg or {}).get("EPF_WAGE_CEILING", DEFAULT_EPF_WAGE_CEILING))
                        epf_pct_f = float((stat_cfg or {}).get("EPF_RATE_PCT", DEFAULT_EPF_RATE_PCT)) / 100.0
                        esic_cap_f = float((stat_cfg or {}).get("ESIC_WAGE_CEILING", DEFAULT_ESIC_WAGE_CEILING))
                        esic_pct_f = float((stat_cfg or {}).get("ESIC_RATE_PCT", DEFAULT_ESIC_RATE_PCT)) / 100.0

                        est_g = round(f17_net / max(0.5, 1.0 - epf_pct_f - esic_pct_f), 0)
                        if epf_cap_f > 0 and est_g > epf_cap_f:
                            est_g = round((f17_net + (epf_cap_f * epf_pct_f)) / max(0.5, 1.0 - esic_pct_f), 0)
                        if esic_cap_f > 0 and est_g > esic_cap_f:
                            est_g = round(f17_net + (epf_cap_f * epf_pct_f if epf_cap_f > 0 else est_g * epf_pct_f), 0)
                        pf_ded, esic_ded = calculate_statutory_pf_esic(est_g, stat_cfg)
                else:
                    pf_ded, esic_ded = calculate_statutory_pf_esic(punch_gross_agreed, stat_cfg)

                agreed_net_before_adv = max(0.0, gross_total - pf_ded - esic_ded)

                if f17_net > 0:
                    if f17_net > (agreed_net_before_adv - fuel_allowance_earned) and non_punch_days == 0 and paid_leave_days == 0:
                        is_f17_higher = True
                    raw_diff = agreed_net_before_adv - f17_net
                    if 0 < raw_diff <= 2.0 and non_punch_days == 0 and paid_leave_days == 0 and ot_hrs == 0 and fuel_allowance_earned == 0:
                        balance_topup_pool = 0.0
                    else:
                        balance_topup_pool = max(0.0, raw_diff)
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
                    "Fuel_Allowance_Cap": monthly_fuel_cap,
                    "Fuel_Allowance": fuel_allowance_earned,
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


# ----------------- PDF GENERATORS (BANK LETTER, 8-UP ID CARDS, BRIEF 3-UP SALARY SLIPS, NOC) -----------------
def generate_bank_authority_letter_pdf(bank_batch_type, records_list, cheque_no, cheque_date, letterhead_fn, letter_subtitle="SUB: Transfer of payment from our account to below A/C"):
    records_list = sorted(records_list, key=lambda x: str(x.get("NAME", "")).strip().upper())

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    letterhead_fn(pdf)

    left_m = 12.0
    right_m = 12.0
    usable_w = 210.0 - left_m - right_m  # 186 mm
    pdf.set_left_margin(left_m)
    pdf.set_right_margin(right_m)
    pdf.set_xy(left_m, 56.0)

    pdf.set_font("Helvetica", "B", 10.0)
    pdf.cell(120, 4.4, "To,", ln=False)
    pdf.cell(66, 4.4, _pdf_safe_str(f"Date: {cheque_date}"), align="R", ln=True)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 4.4, "The Branch Manager,", ln=True)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 4.4, "Bank of India", ln=True)

    pdf.ln(1.2)
    pdf.set_font("Helvetica", "BU", 10.5)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 4.8, "BANK DETAILS", align="C", ln=True)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 4.8, _pdf_safe_str(letter_subtitle), align="C", ln=True)

    pdf.ln(1.5)
    total_amount = sum([float(r.get("AMOUNT", 0.0) or 0.0) for r in records_list])
    pdf.set_font("Helvetica", "B", 10.0)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 4.4, "Dear Sir,", ln=True)
    pdf.set_font("Helvetica", "", 10.0)
    pdf.set_x(left_m)
    body_txt = _pdf_safe_str(
        f"We request you to transfer Rs. {total_amount:,.0f}/- from our Current A/C No. "
        f"{COMPANY_CURRENT_AC} to following account as per the payment details given "
        f"ch.no. {cheque_no} Dated: {cheque_date}"
    )
    pdf.multi_cell(usable_w, 4.4, body_txt)
    pdf.ln(1.8)

    col_widths = [13, 52, 23, 39, 27, 32]
    headers = ["SL.NO", "NAME", "AMOUNT", "ACCOUNT NO", "IFSC CODE", "BANK & BRANCH"]
    row_h = 5.6

    def _draw_table_header():
        pdf.set_x(left_m)
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(0, 0, 0)
        pdf.set_line_width(0.35)
        pdf.set_font("Helvetica", "B", 9.0)
        for w, h in zip(col_widths, headers):
            pdf.cell(w, 6.2, h, border=1, align="C", fill=True)
        pdf.ln()

    def _draw_footer_bars():
        pdf.set_fill_color(244, 180, 0)
        pdf.rect(0, 288, 210, 2.5, style="F")
        pdf.set_fill_color(56, 163, 241)
        pdf.rect(0, 290.5, 210, 6.5, style="F")

    _draw_table_header()

    for idx, r in enumerate(records_list, start=1):
        if pdf.get_y() + row_h > 276:
            _draw_footer_bars()
            pdf.add_page()
            pdf.set_xy(left_m, 14)
            _draw_table_header()

        pdf.set_x(left_m)
        amt_fmt = f"{float(r.get('AMOUNT', 0.0) or 0.0):.0f}"
        name_up = _pdf_safe_str(str(r.get("NAME", "")).strip().upper()[:26])
        branch_up = _pdf_safe_str(str(r.get("BANK & BRANCH DETAILS", "")).strip().upper()[:17])

        pdf.set_font("Helvetica", "", 9.2)
        pdf.cell(col_widths[0], row_h, str(idx), border=1, align="C")
        pdf.set_font("Helvetica", "B", 9.2)
        pdf.cell(col_widths[1], row_h, name_up, border=1, align="L")
        pdf.cell(col_widths[2], row_h, amt_fmt, border=1, align="R")
        pdf.set_font("Courier", "B", 9.2)
        pdf.cell(col_widths[3], row_h, _pdf_safe_str(r.get("BENEFICIARY ACCOUNT NO", "")), border=1, align="C")
        pdf.cell(col_widths[4], row_h, _pdf_safe_str(r.get("IFSC CODE", "")), border=1, align="C")
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(col_widths[5], row_h, branch_up, border=1, align="L")
        pdf.ln()

    if pdf.get_y() + 40 > 286:
        _draw_footer_bars()
        pdf.add_page()
        pdf.set_xy(left_m, 18)

    pdf.set_x(left_m)
    pdf.set_fill_color(248, 250, 252)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(col_widths[0] + col_widths[1], 6.5, "TOTAL:", border=1, align="R", fill=True)
    pdf.cell(col_widths[2], 6.5, f"{total_amount:.0f}", border=1, align="R", fill=True)
    pdf.cell(col_widths[3] + col_widths[4] + col_widths[5], 6.5, "", border=1, fill=True)
    pdf.ln(8.5)

    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 4.8, "THANKING YOU", ln=True)
    pdf.ln(2.5)

    y_sign = pdf.get_y()
    pdf.set_xy(left_m, y_sign)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(68, 4.8, "M/s INDU SAO", align="C")

    pdf.set_xy(left_m, y_sign + 18.0)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(68, 4.8, "Proprietor", align="C")

    pdf.set_xy(210.0 - right_m - 68, y_sign + 18.0)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(68, 4.8, "Bank Sign & Stamp", align="C")

    _draw_footer_bars()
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

        wid = _pdf_safe_str(emp.get("Worker_ID", ""))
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

        wname = _pdf_safe_str(str(emp.get("Full_Name", "")).upper()[:24])
        wfather = _pdf_safe_str(str(emp.get("Father_Husband_Name", "")).strip().upper()[:22])
        wrole = _pdf_safe_str(str(emp.get("Designation", ""))[:26])
        wdiv = _pdf_safe_str(emp.get("Division", ""))
        wphone = _pdf_safe_str(emp.get("Contact_No", "") or "N/A")
        wref = _pdf_safe_str(emp.get("Govt_ID_Ref", "") or wid)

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


def generate_compact_salary_slips_pdf(slip_records, wage_period_label, logo_fn, stat_cfg=None, is_supplementary=False):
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
        pdf.set_font("Helvetica", "B", 7.4 if is_supplementary else 7.8)
        pdf.set_xy(x0 + 126.0 if is_supplementary else x0 + 132.0, y0 + 2.8)
        badge_txt = _pdf_safe_str(f"ARREAR SLIP: {wage_period_label}" if is_supplementary else f"PAY SLIP: {wage_period_label}")
        pdf.cell(57.0 if is_supplementary else 51.0, 6.8, badge_txt, align="C", fill=True)

        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 7.6)
        pdf.set_xy(x0 + 3.0, y0 + 15.2)
        f_txt = f" (S/o W/o {s['Father_Husband_Name']})" if str(s.get("Father_Husband_Name", "")).strip() else ""
        pdf.cell(108, 4.3, _pdf_safe_str(f"{s['Worker_Name']}{f_txt} [{s['Worker_ID']}]"))
        pdf.cell(72, 4.3, _pdf_safe_str(f"{s['Designation']} [{s['Skill_Category']}]"), align="R")

        pdf.set_font("Helvetica", "", 7.2)
        pdf.set_xy(x0 + 3.0, y0 + 19.6)
        b_disp = s["Bank_Account_No"] if s["Bank_Account_No"] else "Cash"
        i_disp = s["Bank_IFSC_Code"] if s["Bank_IFSC_Code"] else "N/A"
        fuel_tag = f"  |  Fuel Allw: Rs.{s['Fuel_Allowance']:,.0f}" if float(s.get("Fuel_Allowance", 0)) > 0 else ""
        pdf.cell(104, 4.0, _pdf_safe_str(f"Dept: {s['Division']}  |  Rate: Rs.{s['Base_Rate']:.0f}{fuel_tag}"))
        pdf.cell(76, 4.0, _pdf_safe_str(f"A/C: {b_disp} ({i_disp})"), align="R")

        t_y = y0 + 25.0
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(100, 116, 139)
        pdf.set_line_width(0.25)
        pdf.set_font("Helvetica", "B", 6.8)

        if is_supplementary:
            w_cols = [20, 22, 28, 22, 22, 34, 38]
            h_cols = ["Punch", "Non-Punch", "Revised Gross", f"PF ({epf_pct_disp})", f"ESIC ({esic_pct_disp})", "Already Paid", "ARREAR PAYABLE"]
            pdf.set_xy(x0, t_y)
            for wc, hc in zip(w_cols, h_cols):
                pdf.cell(wc, 6.2, hc, border=1, align="C", fill=True)

            pdf.set_xy(x0, t_y + 6.2)
            pdf.set_font("Helvetica", "", 7.4)
            pdf.cell(w_cols[0], 7.2, f"{s['Punch_Days']:.1f} d", border=1, align="C")
            pdf.cell(w_cols[1], 7.2, f"{s['Non_Punch_Days']:.1f} d", border=1, align="C")
            pdf.set_font("Helvetica", "B", 7.5)
            pdf.cell(w_cols[2], 7.2, f"Rs.{s['Gross_Wages']:,.0f}", border=1, align="R")
            pdf.set_font("Helvetica", "", 7.4)
            pdf.cell(w_cols[3], 7.2, f"Rs.{s['PF_Deduction']:,.0f}", border=1, align="R")
            pdf.cell(w_cols[4], 7.2, f"Rs.{s['ESIC_Deduction']:,.0f}", border=1, align="R")
            pdf.cell(w_cols[5], 7.2, f"Rs.{s.get('Already_Paid_Net', 0.0):,.0f}", border=1, align="R")
            pdf.set_fill_color(236, 253, 245)
            pdf.set_font("Helvetica", "B", 8.0)
            pdf.cell(w_cols[6], 7.2, f"Rs.{s.get('Arrear_Balance_Due', 0.0):,.0f}/-", border=1, align="R", fill=True)

            pdf.set_font("Helvetica", "B", 6.8)
            pdf.set_text_color(30, 41, 59)
            pdf.set_xy(x0 + 3.0, y0 + 40.5)
            rsn_safe = _pdf_safe_str(s.get("Arrear_Reason", "Retroactive Rate / Attendance Adjustment"))
            pdf.cell(180, 4.0, f"Reason: {rsn_safe}")
        else:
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
            if float(s.get("Fuel_Allowance", 0)) > 0:
                adv_parts.append(f"Fuel Allw (Pro-Rata): Rs.{s['Fuel_Allowance']:,.0f}")
            if float(s.get("Opening_Advance", 0)) > 0:
                adv_parts.append(f"Prev. Bal: Rs.{s['Opening_Advance']:,.0f}")
            if float(s.get("Adv_Cash_UPI", 0)) > 0:
                adv_parts.append(f"Cash/UPI: Rs.{s['Adv_Cash_UPI']:,.0f}")
            if float(s.get("Adv_PPE_Tools", 0)) > 0:
                adv_parts.append(f"PPE/Tools: Rs.{s['Adv_PPE_Tools']:,.0f}")
            if float(s.get("Adv_Fuel", 0)) > 0:
                adv_parts.append(f"Fuel Adv: Rs.{s['Adv_Fuel']:,.0f}")
            if float(s.get("Adv_Theft_Loss", 0)) > 0:
                adv_parts.append(f"Theft/Loss: Rs.{s['Adv_Theft_Loss']:,.0f}")
            if float(s.get("Closing_Carry_Forward", 0)) > 0:
                adv_parts.append(f"Bal. Next Month: Rs.{s['Closing_Carry_Forward']:,.0f}")

            if adv_parts:
                pdf.set_font("Helvetica", "B", 6.8)
                pdf.set_text_color(30, 41, 59)
                pdf.set_xy(x0 + 3.0, y0 + 40.5)
                pdf.cell(180, 4.0, _pdf_safe_str("Breakup: " + "  |  ".join(adv_parts)))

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


def generate_noc_letter_pdf(emp_row, ref_no, issue_date_str, sp_pass_no, letterhead_fn, custom_remarks=""):
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()
    letterhead_fn(pdf)

    left_m = 16.0
    right_m = 16.0
    usable_w = 210.0 - left_m - right_m  # 178 mm
    pdf.set_left_margin(left_m)
    pdf.set_right_margin(right_m)
    pdf.set_xy(left_m, 60.0)

    # Reference No
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.cell(120, 6.0, _pdf_safe_str(f"Reference no- {ref_no}"), ln=True)
    pdf.ln(3.0)

    # Recipient Block + Date on Right
    y_to = pdf.get_y()
    pdf.set_xy(left_m, y_to)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.cell(110, 5.5, "To,", ln=False)
    pdf.cell(68, 5.5, _pdf_safe_str(f"Date: {issue_date_str}"), align="R", ln=True)

    pdf.set_x(left_m)
    pdf.cell(usable_w, 5.5, "The Sr. Manager, HRM", ln=True)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 5.5, "Tata Steel Ltd.", ln=True)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 5.5, "West Bokaro Division", ln=True)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 5.5, "Ghatotand", ln=True)

    pdf.ln(8.0)

    # Subject
    pdf.set_font("Helvetica", "BU", 11.0)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 6.5, "Subject - NOC for Transferring of worker's RFID card & Gatepass", ln=True)

    pdf.ln(6.0)

    # Salutation & Body
    w_name = _pdf_safe_str(str(emp_row.get("Full_Name", "")).strip().title())
    w_desig = _pdf_safe_str(str(emp_row.get("Designation", "Worker")).strip())
    sp_no = _pdf_safe_str(str(sp_pass_no or "N/A").strip().upper())

    pdf.set_font("Helvetica", "", 11.0)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 6.0, "Dear Sir,", ln=True)
    pdf.ln(3.0)

    body_text = (
        f"This letter is to certify that {w_name} has been working with us as {w_desig}. "
        f"His/Her SP pass no. is {sp_no}. The company has benefited from his/her presence "
        f"at the mentioned designation. We at M/s INDU SAO have completely No Objection "
        f"upon him/her if he/she joins any other organization. This NOC is issued as per "
        f"the request of the employee and in case of any query, feel free to contact us."
    )
    if custom_remarks:
        body_text += f" {custom_remarks}"

    pdf.set_x(left_m)
    pdf.multi_cell(usable_w, 6.8, _pdf_safe_str(body_text))

    pdf.ln(14.0)

    # Closing Signature Block
    pdf.set_font("Helvetica", "B", 11.0)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 5.5, "Yours Sincerely,", ln=True)
    pdf.ln(2.5)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 5.5, "M/s INDU SAO", ln=True)
    pdf.ln(16.0)
    pdf.set_x(left_m)
    pdf.cell(usable_w, 5.5, "Proprietor", ln=True)

    # Bottom Accent Bars
    pdf.set_fill_color(244, 180, 0)
    pdf.rect(0, 288, 210, 2.5, style="F")
    pdf.set_fill_color(56, 163, 241)
    pdf.rect(0, 290.5, 210, 6.5, style="F")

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


# ----------------- MAIN RENDER ENTRYPOINT FOR ATTENDANCE MODULE -----------------
def render_attendance_module(
    current_view, load_fn, save_fn, current_user, user_display_name, current_role,
    letterhead_fn, logo_fn, allowed_division="All Divisions",
    load_media_fn=None, save_media_fn=None
):
    is_admin = (str(current_role).upper() == "ADMIN")
    allowed_div_list = [] if is_admin else parse_allowed_divisions_list(allowed_division)
    is_div_restricted = (len(allowed_div_list) > 0)
    locked_periods_map = get_locked_periods_map(load_fn)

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
                        w_ref = st.text_input("12-Digit Govt Identity Number (Unique)", placeholder="e.g. 234567891234", key="enrol_ref").strip()
                        w_sp_pass = st.text_input("SP Pass / Gatepass No. (Optional)", placeholder="e.g. WS0823841468", key="enrol_sp_pass").strip().upper()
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

                            today_s = datetime.date.today().strftime("%Y-%m-%d")
                            new_row = {
                                "Worker_ID": fresh_wid, "Full_Name": w_name,
                                "Father_Husband_Name": w_father, "Govt_ID_Ref": cleaned_fields["Govt_ID_Ref"],
                                "SP_Pass_No": w_sp_pass,
                                "Division": final_div, "Designation": final_role, "Wage_Type": w_wage_type,
                                "Skill_Category": w_skill_cat, "Base_Rate": w_rate, "Week_Off_Day": w_week_off,
                                "Contact_No": cleaned_fields["Contact_No"], "Bank_Account_No": cleaned_fields["Bank_Account_No"],
                                "Bank_IFSC_Code": cleaned_fields["Bank_IFSC_Code"],
                                "Bank_Branch_Details": b_branch, "Status": w_status,
                                "Created_Date": today_s,
                                "Photo_Base64": photo_flag
                            }
                            updated_w_df = pd.concat([w_df, pd.DataFrame([new_row])], ignore_index=True)
                            if save_fn("worker_master", updated_w_df[WORKER_MASTER_COLS]):
                                record_worker_rate_revision(load_fn, save_fn, fresh_wid, w_skill_cat, w_wage_type, w_rate, "2026-01-01", current_user, "Initial Enrolment Rate")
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
                        st.caption(f"• **{rr['Skill_Category']}:** ₹{float(rr['Total_Daily_Rate']):,.0f}/day (W.E.F. {rr.get('Effective_From', '')})")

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
                        new_table_df = pd.DataFrame(new_rows)[["Add", "Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "SP_Pass_No", "Division", "Designation", "Base_Rate", "Contact_No", "Bank_Account_No"]]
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

                    bulk_wef_date = st.date_input("W.E.F. Effective Date for Rate Changes", value=datetime.date.today().replace(day=1), key="bulk_wef_dt")

                    total_valid_actions = len(chosen_updates) + len(chosen_new_rows)
                    if total_valid_actions > 0:
                        btn_lbl = f"🚀 Commit {len(chosen_updates)} Updates & {len(chosen_new_rows)} New Employees"
                        if error_rows:
                            btn_lbl += f" (Skip {len(error_rows)} Errors)"
                        if st.button(btn_lbl, type="primary", use_container_width=True, key=f"btn_commit_bulk_{st.session_state['bulk_uploader_nonce']}"):
                            latest_db_df = load_fn("worker_master").copy()
                            wef_s = bulk_wef_date.strftime("%Y-%m-%d")
                            for u in chosen_updates:
                                mask_u = latest_db_df["Worker_ID"].astype(str).str.strip().str.upper() == u["Worker_ID"].upper()
                                upd_fields_no_id = {k: v for k, v in u["updated_dict"].items() if k != "Worker_ID"}
                                latest_db_df = safe_update_df_rows(latest_db_df, mask_u, upd_fields_no_id)
                                if "Base_Rate" in u["Changed_Fields"] or "Wage_Type" in u["Changed_Fields"]:
                                    record_worker_rate_revision(
                                        load_fn, save_fn, u["Worker_ID"],
                                        upd_fields_no_id.get("Skill_Category", ""),
                                        upd_fields_no_id.get("Wage_Type", "DAILY_WAGE"),
                                        upd_fields_no_id.get("Base_Rate", 0.0),
                                        wef_s, current_user, "Bulk Roster Rate Revision"
                                    )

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

    # 2. STATUTORY WAGE RATES (WITH W.E.F. EFFECTIVE DATE) & EDITABLE EPF/ESIC CEILING MASTER
    elif current_view == "⚖️ Statutory Wage Rates":
        st.markdown("#### Statutory Minimum Wage (W.E.F.) & PF/ESIC Ceiling Master")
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
            st.markdown("###### 📋 Category-Wise Daily Minimum Wage Rates (With Effect From — W.E.F.)")
            st.caption("Set the **Effective_From (YYYY-MM-DD)** date for each category. Paid & Locked months prior to `Effective_From` remain untouched; back-dated revisions automatically generate an Arrear Balance Sheet.")
            edited_rates_df = st.data_editor(
                wage_rates_df[WAGE_MASTER_COLS], use_container_width=True, hide_index=True, disabled=["Skill_Category"], key="wage_rate_editor"
            )
            b_col1, b_col2 = st.columns([1.4, 1.0])
            with b_col1:
                if st.button("🚀 Save Rates (W.E.F.) & Update Daily Wage Workers", type="primary", use_container_width=True):
                    cleaned_rates, new_rate_map, new_eff_map = [], {}, {}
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
                        eff_s = _norm_payroll_ymd(r["Effective_From"]) or datetime.date.today().strftime("%Y-%m-%d")
                        new_rate_map[cat] = tot_pay
                        new_eff_map[cat] = eff_s
                        cleaned_rates.append({
                            "Skill_Category": cat, "Basic_Pay": b_pay, "VDA_Allowance": vda_pay, "Total_Daily_Rate": tot_pay,
                            "Effective_From": eff_s,
                            "Remarks": str(r["Remarks"]).strip()
                        })
                        record_worker_rate_revision(load_fn, save_fn, "CATEGORY_DEFAULT", cat, "DAILY_WAGE", tot_pay, eff_s, current_user, f"Statutory Rate Revision ({cat})")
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
                                    old_r_w = float(full_w_master.at[idx, "Base_Rate"])
                                    new_r_w = float(new_rate_map[w_cat])
                                    full_w_master.at[idx, "Base_Rate"] = new_r_w
                                    if abs(old_r_w - new_r_w) > 0.01:
                                        record_worker_rate_revision(
                                            load_fn, save_fn, str(wr["Worker_ID"]).strip(),
                                            w_cat, "DAILY_WAGE", new_r_w, new_eff_map[w_cat],
                                            current_user, f"W.E.F. {new_eff_map[w_cat]} Rate Update"
                                        )
                                    updated_count += 1
                        save_fn("worker_master", full_w_master[WORKER_MASTER_COLS])
                    st.success(f"Updated W.E.F. rates for **{updated_count} Daily Wage Workers**!")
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
            st.caption("Update government EPF / ESIC wage ceilings or percentage rates anytime without modifying code. Applies strictly to Form XVII / Punch wages (Non-Punch & Enhanced Rate Top-Ups have zero extra PF/ESIC).")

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

    # 3. EMPLOYEE MASTER REGISTER, DUPLICATE CLEANUP WORKBENCH & OPEN PROFILE (WITH NOC GENERATOR & W.E.F. RATE DATE)
    elif current_view == "📋 Employee Master Register":
        w_table_full = load_fn("worker_master")
        w_table = filter_workers_by_allowed_division(w_table_full, allowed_division if is_div_restricted else "All Divisions")
        muster_all = load_fn("muster_roll")
        adv_all = load_fn("worker_advances")
        tata_all = load_fn("tata_form_xvii")
        ppe_all = load_fn("ppe_issue_log")
        stat_cfg = get_active_statutory_config(load_fn)
        fuel_map = get_fuel_allowance_map(load_fn)
        rate_hist_all = load_fn("worker_rate_history")
        wage_rates_all = get_active_wage_rates_df(load_fn)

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
            emp_sp_pass = clean_excel_cell(emp.get("SP_Pass_No", "")).upper()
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
                    st.markdown(f"**Department:** {emp_div}{f_disp}  |  **Role:** {emp_role}")
                    st.markdown(f"**Category:** `{emp_skill}` ({emp_wage_type})  |  **Rate:** **₹{emp_rate:,.0f}**  |  **Off:** `{emp_wo}`  |  **Status:** `{emp_status}`")
                    if emp_sp_pass:
                        st.markdown(f"**SP Pass / Gatepass No.:** `{emp_sp_pass}`")

                with p_c2:
                    st.markdown("###### 🏦 Bank Account Mapping")
                    st.markdown(f"**A/C No:** `{emp_acc or 'Not Linked'}`")
                    st.markdown(f"**IFSC:** `{emp_ifsc or 'N/A'}` ({emp_branch or 'Cash Disbursement'})")

            with st.expander("✏️ Edit Employee Details / Rate Revision (W.E.F.) or Delete Record", expanded=False):
                all_edit_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_table_full)
                if emp_div and emp_div not in all_edit_divs:
                    all_edit_divs.append(emp_div)

                with st.form(f"edit_full_emp_form_{target_wid}"):
                    ed_c1, ed_c2, ed_c3 = st.columns(3)
                    with ed_c1:
                        ed_name = st.text_input("Full Official Name", value=emp_name).strip()
                        ed_father = st.text_input("Father's / Husband's Name", value=emp_father).strip()
                        ed_ref = st.text_input("12-Digit Govt Identity Number (Unique)", value=emp_ref).strip()
                        ed_sp_pass = st.text_input("SP Pass / Gatepass No.", value=emp_sp_pass).strip().upper()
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
                        ed_rate_wef = st.date_input("Rate Effective From (W.E.F.)", value=datetime.date.today().replace(day=1))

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
                                    "SP_Pass_No": ed_sp_pass,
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
                                if abs(float(ed_rate) - emp_rate) > 0.01 or ed_wtype != emp_wage_type:
                                    wef_str = ed_rate_wef.strftime("%Y-%m-%d")
                                    record_worker_rate_revision(
                                        load_fn, save_fn, target_wid, ed_skill, ed_wtype, float(ed_rate),
                                        wef_str, current_user, f"Profile Rate Revision (Old ₹{emp_rate:,.0f} -> ₹{float(ed_rate):,.0f})"
                                    )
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

            with st.expander("📄 Generate NOC Letter (RFID / Gatepass Transfer)", expanded=False):
                st.caption("Agar SP Pass No. Master Register mein nahi hai toh yahan daalna zaroori hoga. NOC issue hote hi employee automatic INACTIVE ho jayega.")
                noc_c1, noc_c2, noc_c3, noc_c4 = st.columns([1.1, 1.0, 1.1, 1.1])
                with noc_c1:
                    noc_ref = st.text_input("Reference No.", value=f"ID/51/2026-28/{target_wid.replace('IS-', '')}", key=f"noc_ref_{target_wid}").strip()
                with noc_c2:
                    noc_dt = st.date_input("Issue Date", value=datetime.date.today(), format="DD/MM/YYYY", key=f"noc_dt_{target_wid}").strftime("%d/%m/%Y")
                with noc_c3:
                    noc_desig = st.text_input("Designation on NOC", value=emp_role, key=f"noc_desig_{target_wid}").strip()
                with noc_c4:
                    noc_sp = st.text_input("SP Pass / Gatepass No. *", value=emp_sp_pass, placeholder="Required, e.g. WS0823841468", key=f"noc_sp_{target_wid}").strip().upper()

                noc_rem = st.text_input("Additional Remarks (Optional)", placeholder="Leave blank for standard wording...", key=f"noc_rem_{target_wid}").strip()

                if not noc_sp:
                    st.warning("⚠️ NOC generate karne ke liye upar **SP Pass / Gatepass No.** bharna zaroori hai.")
                elif FPDF_AVAILABLE:
                    if st.button(f"📄 Prepare NOC & Mark {emp_name} INACTIVE", type="primary", use_container_width=True, key=f"btn_prep_noc_{target_wid}"):
                        emp_for_noc = dict(emp)
                        emp_for_noc["Designation"] = noc_desig or emp_role
                        noc_pdf_bytes = generate_noc_letter_pdf(emp_for_noc, noc_ref, noc_dt, noc_sp, letterhead_fn, noc_rem)

                        w_table_upd = safe_update_df_rows(
                            w_table_full,
                            w_table_full["Worker_ID"].astype(str) == target_wid,
                            {
                                "SP_Pass_No": noc_sp,
                                "Status": "INACTIVE"
                            }
                        )
                        if save_fn("worker_master", w_table_upd[WORKER_MASTER_COLS]):
                            log_attendance_activity(
                                load_fn, save_fn,
                                datetime.date.today().strftime("%Y-%m-%d"),
                                f"{user_display_name} ({current_user})",
                                "NOC_ISSUED_INACTIVE",
                                f"Issued NOC ({noc_ref}) | SP Pass: {noc_sp} | Marked {target_wid} INACTIVE"
                            )
                            st.session_state[f"ready_noc_pdf_{target_wid}"] = noc_pdf_bytes
                            st.success(f"✅ NOC ready! **{emp_name} ({target_wid})** ko `SP_Pass_No: {noc_sp}` ke saath **INACTIVE** mark kar diya gaya hai.")

                    if st.session_state.get(f"ready_noc_pdf_{target_wid}"):
                        st.download_button(
                            label=f"📥 Download NOC PDF ({emp_name})",
                            data=st.session_state[f"ready_noc_pdf_{target_wid}"],
                            file_name=f"NOC_{target_wid}_{emp_name.replace(' ', '_')}.pdf",
                            mime="application/pdf",
                            type="primary",
                            use_container_width=True,
                            key=f"btn_dl_noc_{target_wid}"
                        )

            today_dt = datetime.date.today()
            snaps_cache = {ym_k: load_locked_snapshots_for_period(load_fn, ym_k) for ym_k in locked_periods_map.keys()}
            cur_payroll_map = compute_monthly_payroll_and_advances(
                w_table_full, muster_all, adv_all, tata_all, today_dt.year, today_dt.month,
                stat_cfg, fuel_map, rate_hist_all, wage_rates_all, snaps_cache, True
            )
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
                        locked_hits = [str(erow["Date"]) for _, erow in edited_emp_df.iterrows() if is_date_in_locked_month(str(erow["Date"]), locked_periods_map)]
                        if locked_hits:
                            st.error(f"🔒 Cannot edit dates in PAID & LOCKED month(s): {', '.join(sorted(list({x[:7] for x in locked_hits})))}")
                        else:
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
                    st.markdown("###### 🔍 Open Profile (Edit / Shift Dept / Photo / PPE / NOC)")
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
            req_cols = ["Worker_ID", "Full_Name", "Father_Husband_Name", "Govt_ID_Ref", "SP_Pass_No", "Photo", "Division", "Designation", "Base_Rate", "Contact_No", "Bank_Account_No", "Status"]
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
                # 4. DAILY FIELD MUSTER ROLL (DAILY + WORKER-WISE FULL MONTH + BULK EXCEL)
    elif current_view == "Daily Muster Roll (Field Attendance)":
        st.markdown("#### Daily Field Muster Roll")
        st.caption("Daily Entry, Worker-Wise Full Month Calendar, Bulk Monthly Excel Upload, and 90-Day Audit Trail")

        w_master = filter_workers_by_allowed_division(load_fn("worker_master"), allowed_division if is_div_restricted else "All Divisions")
        if w_master.empty or "Worker_ID" not in w_master.columns:
            st.warning("No employees available in your assigned department(s).")
            return

        active_workers_all = w_master[w_master["Status"].astype(str).str.upper() == "ACTIVE"].copy()
        muster_df = load_fn("muster_roll")

        avail_m_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_master)
        if is_div_restricted and len(avail_m_divs) == 1:
            m_div_opts = avail_m_divs
        else:
            m_div_opts = ["All Assigned Departments" if is_div_restricted else "All Divisions"] + avail_m_divs

        tab_daily, tab_worker_month, tab_bulk_month = st.tabs([
            "📅 Daily Duty Entry",
            "🗓️ Worker-Wise Full Month Calendar",
            "📥 Bulk Monthly Excel Upload"
        ])

        # --- TAB 1: DAILY DUTY ENTRY ---
        with tab_daily:
            active_workers = active_workers_all.copy()
            top_m1, top_m2, top_m3 = st.columns([1.1, 1.2, 1.2])
            with top_m1:
                muster_date = st.date_input("Select Date", value=datetime.date.today(), key="muster_dt_pick")
                muster_date_str = muster_date.strftime("%Y-%m-%d")
                selected_weekday_name = muster_date.strftime("%A")
            with top_m2:
                sel_division = st.selectbox("Department / Division", m_div_opts, disabled=(len(m_div_opts) == 1), key="muster_div_filter")
            with top_m3:
                st.metric(f"Active Crew ({selected_weekday_name})", len(active_workers))

            is_all_scope = sel_division in ["All Divisions", "All Assigned Departments"]
            if not is_all_scope:
                active_workers = active_workers[active_workers["Division"].astype(str).str.strip() == sel_division]

            allowed_wids_set = set(active_workers["Worker_ID"].astype(str).tolist())
            day_records = muster_df[muster_df["Date"].astype(str) == muster_date_str] if not muster_df.empty and "Date" in muster_df.columns else pd.DataFrame()
            if not day_records.empty and "Worker_ID" in day_records.columns:
                div_day_records = day_records[day_records["Worker_ID"].astype(str).isin(allowed_wids_set)].copy()
            else:
                div_day_records = pd.DataFrame()

            is_month_locked_daily = is_date_in_locked_month(muster_date_str, locked_periods_map)
            is_date_already_logged = (not div_day_records.empty)
            supervisor_locked_out = is_month_locked_daily or (is_date_already_logged and (not is_admin))

            admin_unlock_wo = False
            if is_admin and not is_month_locked_daily:
                admin_unlock_wo = st.checkbox(f"🔓 Admin Approval: Unlock Weekly-Off Duty for {muster_date.strftime('%d %b %Y')} ({selected_weekday_name})", value=False, key=f"adm_wo_unlock_{muster_date_str}")

            ym_prefix = muster_date.strftime("%Y-%m")
            m_dates_sub = muster_df[muster_df["Date"].astype(str).str.startswith(ym_prefix)] if not muster_df.empty and "Date" in muster_df.columns else pd.DataFrame()
            if not m_dates_sub.empty and "Worker_ID" in m_dates_sub.columns:
                m_dates_sub = m_dates_sub[m_dates_sub["Worker_ID"].astype(str).isin(allowed_wids_set)]
            logged_dates_this_month = sorted(m_dates_sub["Date"].astype(str).unique().tolist()) if not m_dates_sub.empty else []

            if is_month_locked_daily:
                st.error(f"🔒 **MONTH PAID & LOCKED ({ym_prefix})** — Attendance for **{muster_date.strftime('%d %b %Y')}** is frozen. Unlock in *Wages, Slips & Bank Letters → Payroll & Reconciliation* (Admin) to edit.")
            elif is_date_already_logged:
                sup_by = str(div_day_records.iloc[0].get("Supervisor", "Admin"))
                p_cnt = len(div_day_records[div_day_records["Attendance"] == "P"])
                wo_cnt = len(div_day_records[div_day_records["Attendance"] == "WO"])
                if supervisor_locked_out:
                    st.error(f"🔒 **LOCKED (ALREADY SUBMITTED)** for **{muster_date.strftime('%d %b %Y')}** ({len(div_day_records)} workers • {p_cnt} Present, {wo_cnt} Week-Off • Logged by `{sup_by}`). Contact Admin for changes.")
                else:
                    st.success(f"🟢 **SAVED / ALREADY LOGGED** for **{muster_date.strftime('%d %b %Y')}** ({len(div_day_records)} workers • {p_cnt} Present, {wo_cnt} Week-Off • Logged by `{sup_by}`). Admin Edit Mode Active.")
            else:
                st.warning(f"🟡 **PENDING — NOT LOGGED YET** for **{muster_date.strftime('%d %b %Y')} ({selected_weekday_name})**.")

            days_in_m = calendar.monthrange(muster_date.year, muster_date.month)[1]
            logged_day_nums = {int(d.split("-")[2]) for d in logged_dates_this_month if len(d.split("-")) == 3}
            badges_html = "".join([
                f"<span style='display:inline-block; background:#dcfce7; color:#166534; border:1px solid #86efac; border-radius:5px; padding:1px 6px; margin:2px; font-size:0.74rem; font-weight:700;'>{d_num:02d} ✓</span>"
                if d_num in logged_day_nums else
                f"<span style='display:inline-block; background:#f8fafc; color:#94a3b8; border:1px solid #e2e8f0; border-radius:5px; padding:1px 6px; margin:2px; font-size:0.74rem;'>{d_num:02d}</span>"
                for d_num in range(1, days_in_m + 1)
            ])
            st.markdown(f"<div style='background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:8px 12px; margin-bottom:10px;'><div style='font-size:0.76rem; font-weight:600; color:#334155; margin-bottom:4px;'>📅 {muster_date.strftime('%B %Y')} Entry Status ({sel_division}):</div><div>{badges_html}</div></div>", unsafe_allow_html=True)

            cache_key = f"att_state_{muster_date_str}_{sel_division}"
            if cache_key not in st.session_state:
                st.session_state[cache_key] = {}
                for _, w in active_workers.iterrows():
                    wid = str(w["Worker_ID"])
                    w_wo_day = normalize_week_off(w.get("Week_Off_Day", "Sunday"))
                    def_att = "WO" if (w_wo_day == selected_weekday_name) else "P"
                    def_ot, def_loc = 0.0, "Punch"
                    if not day_records.empty and "Worker_ID" in day_records.columns:
                        match_prev = day_records[day_records["Worker_ID"].astype(str) == wid]
                        if not match_prev.empty:
                            r0 = match_prev.iloc[0]
                            def_att = str(r0.get("Attendance", def_att))
                            def_ot = float(r0.get("OT_Hours", 0.0) or 0.0)
                            def_loc = normalize_duty_type(r0.get("Duty_Location", "Punch"))
                    st.session_state[cache_key][wid] = {"att": def_att, "ot": def_ot, "loc": def_loc}

            if not supervisor_locked_out:
                with st.container(border=True):
                    st.markdown("###### ⚡ Selective Quick-Mark Tool")
                    worker_map = {
                        f"{r['Worker_ID']} — {r['Full_Name']}" + (f" (S/o W/o {r['Father_Husband_Name']})" if str(r.get("Father_Husband_Name", "")).strip() else ""): str(r["Worker_ID"])
                        for _, r in active_workers.iterrows()
                    }
                    wo_lookup_map = {str(r["Worker_ID"]): (normalize_week_off(r.get("Week_Off_Day", "Sunday")) == selected_weekday_name) for _, r in active_workers.iterrows()}

                    sm_c1, sm_c2, sm_c3 = st.columns([2.0, 1.3, 1.0])
                    with sm_c1:
                        chosen_labels = st.multiselect("Choose Workers", options=list(worker_map.keys()), placeholder="Leave empty for ALL unlocked workers...", label_visibility="collapsed")
                    with sm_c2:
                        bulk_action = st.selectbox("Quick Action", ["Present — Punch", "Present — Non-Punch", "Half Day (HD) — Punch", "Half Day (HD) — Non-Punch", "Paid Leave (L)", "Absent (A)", "Week Off (WO)"], label_visibility="collapsed")
                    with sm_c3:
                        if st.button("Apply to Selected", type="primary", use_container_width=True):
                            target_wids = [worker_map[l] for l in chosen_labels] if chosen_labels else list(worker_map.values())
                            for wid in target_wids:
                                if wo_lookup_map.get(wid, False) and not admin_unlock_wo:
                                    continue
                                if wid in st.session_state[cache_key]:
                                    if bulk_action == "Present — Punch":
                                        st.session_state[cache_key][wid].update({"att": "P", "loc": "Punch"})
                                    elif bulk_action == "Present — Non-Punch":
                                        st.session_state[cache_key][wid].update({"att": "P", "loc": "Non-Punch"})
                                    elif bulk_action == "Half Day (HD) — Punch":
                                        st.session_state[cache_key][wid].update({"att": "HD", "loc": "Punch"})
                                    elif bulk_action == "Half Day (HD) — Non-Punch":
                                        st.session_state[cache_key][wid].update({"att": "HD", "loc": "Non-Punch"})
                                    elif bulk_action == "Paid Leave (L)":
                                        st.session_state[cache_key][wid]["att"] = "L"
                                    elif bulk_action == "Absent (A)":
                                        st.session_state[cache_key][wid]["att"] = "A"
                                    elif bulk_action == "Week Off (WO)":
                                        st.session_state[cache_key][wid]["att"] = "WO"
                            st.rerun()

            grid_cols = st.columns(2, gap="medium")
            att_options_list = ["P", "HD", "L", "A", "WO"]

            for idx, (_, w_row) in enumerate(active_workers.iterrows()):
                col_target = grid_cols[idx % 2]
                wid = str(w_row["Worker_ID"])
                wname, wdiv = str(w_row["Full_Name"]), str(w_row["Division"])
                wfather = str(w_row.get("Father_Husband_Name", "")).strip()
                wrole, wskill = str(w_row["Designation"]), str(w_row.get("Skill_Category", ""))
                w_wo_day = normalize_week_off(w_row.get("Week_Off_Day", "Sunday"))
                is_wo_locked = (w_wo_day == selected_weekday_name) and (not admin_unlock_wo)
                card_disabled = supervisor_locked_out or is_wo_locked

                cur_state = st.session_state[cache_key].get(wid, {})
                if is_wo_locked and cur_state.get("att") not in ["WO"]:
                    has_saved_working = False
                    if not day_records.empty and "Worker_ID" in day_records.columns:
                        prev_r = day_records[day_records["Worker_ID"].astype(str) == wid]
                        if not prev_r.empty and str(prev_r.iloc[0].get("Attendance")) in ["P", "HD"]:
                            has_saved_working = True
                    if not has_saved_working:
                        cur_state["att"] = "WO"
                        cur_state["ot"] = 0.0

                cur_att_val = cur_state.get("att", "P") if cur_state.get("att", "P") in att_options_list else "P"
                cur_loc_norm = normalize_duty_type(cur_state.get("loc", "Punch"))

                with col_target:
                    with st.container(border=True):
                        lock_tag = f"  •  <span style='color:#dc2626; font-size:0.74rem; font-weight:600;'>🔒 Weekly Off ({w_wo_day})</span>" if is_wo_locked else ""
                        f_sub = f" (S/o W/o {wfather})" if wfather else ""
                        st.markdown(f"**{wname}**{f_sub} (`{wid}`) • <span style='font-size: 0.78rem; color: #4f46e5; font-weight: 500;'>{wdiv}</span>{lock_tag}", unsafe_allow_html=True)
                        st.caption(f"{wrole} ({wskill}) • Assigned Off: {w_wo_day}")

                        r_c1, r_c2, r_c3 = st.columns([1.1, 1.3, 1.0])
                        with r_c1:
                            cur_state["att"] = st.selectbox("Status", att_options_list, index=att_options_list.index(cur_att_val), disabled=card_disabled, key=f"att_s_{wid}")
                        with r_c2:
                            cur_state["loc"] = st.selectbox("Punch Type", ["Punch", "Non-Punch"], index=["Punch", "Non-Punch"].index(cur_loc_norm), disabled=card_disabled, key=f"loc_s_{wid}")
                        with r_c3:
                            cur_state["ot"] = st.number_input("OT (Hrs)", min_value=0.0, max_value=16.0, step=0.5, value=float(cur_state.get("ot", 0.0)), disabled=card_disabled, key=f"ot_s_{wid}")
                st.session_state[cache_key][wid] = cur_state

            if not supervisor_locked_out:
                if st.button("Save Daily Muster Roll", type="primary", use_container_width=True):
                    marked_rows = []
                    p_tot, hd_tot, l_tot, a_tot, wo_tot = 0, 0, 0, 0, 0
                    for _, w_row in active_workers.iterrows():
                        wid = str(w_row["Worker_ID"])
                        s_data = st.session_state[cache_key].get(wid, {})
                        att_v = s_data.get("att", "P")
                        if att_v == "P": p_tot += 1
                        elif att_v == "HD": hd_tot += 1
                        elif att_v == "L": l_tot += 1
                        elif att_v == "A": a_tot += 1
                        elif att_v == "WO": wo_tot += 1

                        marked_rows.append({
                            "Date": muster_date_str, "Worker_ID": wid, "Worker_Name": str(w_row["Full_Name"]),
                            "Division": str(w_row["Division"]), "Attendance": att_v, "OT_Hours": s_data.get("ot", 0.0),
                            "Duty_Location": normalize_duty_type(s_data.get("loc", "Punch")),
                            "Advance_Amount": 0.0, "Payment_Mode": "Cash", "Supervisor": current_user,
                            "Remarks": "Admin WO Approved" if (normalize_week_off(w_row.get("Week_Off_Day", "Sunday")) == selected_weekday_name and att_v in ["P", "HD"]) else ""
                        })

                    all_m = load_fn("muster_roll")
                    if not all_m.empty and "Date" in all_m.columns and "Worker_ID" in all_m.columns:
                        w_ids = [r["Worker_ID"] for r in marked_rows]
                        all_m = all_m[~((all_m["Date"].astype(str) == muster_date_str) & (all_m["Worker_ID"].astype(str).isin(w_ids)))]

                    updated_m = pd.concat([all_m, pd.DataFrame(marked_rows)], ignore_index=True)
                    if save_fn("muster_roll", updated_m[MUSTER_ROLL_COLS]):
                        act_lbl = "ADMIN_UPDATE" if is_date_already_logged else "NEW_SUBMISSION"
                        sum_txt = f"{sel_division}: P={p_tot}, HD={hd_tot}, L={l_tot}, A={a_tot}, WO={wo_tot}"
                        log_attendance_activity(load_fn, save_fn, muster_date_str, f"{user_display_name} ({current_user})", act_lbl, sum_txt)
                        st.success(f"Daily Muster Roll for {muster_date_str} saved!")
                        st.rerun()

            if is_admin:
                with st.expander("📜 Attendance Submission Audit Log (Last 90 Days • Auto-Purged)", expanded=False):
                    aud_log_df = load_fn("attendance_audit_log")
                    if aud_log_df.empty or "Timestamp" not in aud_log_df.columns:
                        st.info("No attendance audit logs recorded yet.")
                    else:
                        st.dataframe(aud_log_df.iloc[::-1][["Timestamp", "Attendance_Date", "Logged_By_User", "Action_Type", "Summary"]], use_container_width=True, hide_index=True)

        # --- TAB 2: WORKER-WISE FULL MONTH CALENDAR ---
        with tab_worker_month:
            st.markdown("###### 🗓️ Single Worker Full-Month Attendance Calendar (Day 1 to 30/31)")
            st.caption("Select an employee and month to view, fill, or edit their entire month's attendance and OT in one table.")

            wm_c1, wm_c2, wm_c3 = st.columns([1.8, 1.0, 1.1])
            worker_cal_map = {
                f"{r['Worker_ID']} — {r['Full_Name']} ({r['Division']})": r
                for _, r in active_workers_all.iterrows()
            }
            if not worker_cal_map:
                st.info("No active employees available.")
            else:
                with wm_c1:
                    sel_cal_w_lbl = st.selectbox("Select Employee", list(worker_cal_map.keys()), key="wm_cal_emp_sel")
                with wm_c2:
                    wm_year = st.selectbox("Year", [2025, 2026, 2027], index=1, key="wm_cal_yr")
                with wm_c3:
                    wm_month = st.selectbox("Month", list(calendar.month_name)[1:], index=datetime.date.today().month - 1, key="wm_cal_mo")

                sel_w_row = worker_cal_map[sel_cal_w_lbl]
                cal_wid = str(sel_w_row["Worker_ID"])
                cal_wname = str(sel_w_row["Full_Name"])
                cal_wdiv = str(sel_w_row["Division"])
                cal_wo_day = normalize_week_off(sel_w_row.get("Week_Off_Day", "Sunday"))

                wm_m_num = list(calendar.month_name).index(wm_month)
                wm_ym = f"{wm_year}-{wm_m_num:02d}"
                wm_days = calendar.monthrange(wm_year, wm_m_num)[1]

                existing_wm = pd.DataFrame()
                if not muster_df.empty and "Worker_ID" in muster_df.columns and "Date" in muster_df.columns:
                    existing_wm = muster_df[
                        (muster_df["Worker_ID"].astype(str) == cal_wid) &
                        (muster_df["Date"].astype(str).str.startswith(wm_ym))
                    ].copy()

                existing_by_dt = {}
                for _, er in existing_wm.iterrows():
                    existing_by_dt[str(er["Date"])] = er

                is_wm_locked = (wm_ym in locked_periods_map)
                has_existing_month_logs = len(existing_by_dt) > 0
                can_edit_wm = (not is_wm_locked) and (is_admin or (not has_existing_month_logs))

                if is_wm_locked:
                    st.error(f"🔒 **{wm_month} {wm_year} is PAID & LOCKED.** Unlock the month in Payroll to edit.")
                elif has_existing_month_logs and not is_admin:
                    st.warning("🔒 Existing attendance entries for this worker/month are locked for Supervisors. Contact Admin for edits.")

                cal_rows = []
                for d_i in range(1, wm_days + 1):
                    dt_obj = datetime.date(wm_year, wm_m_num, d_i)
                    dt_str = dt_obj.strftime("%Y-%m-%d")
                    wday_str = dt_obj.strftime("%A")
                    if dt_str in existing_by_dt:
                        rec0 = existing_by_dt[dt_str]
                        att_d = str(rec0.get("Attendance", "P"))
                        loc_d = normalize_duty_type(rec0.get("Duty_Location", "Punch"))
                        ot_d = float(pd.to_numeric(rec0.get("OT_Hours", 0.0), errors="coerce") or 0.0)
                        rem_d = str(rec0.get("Remarks", ""))
                    else:
                        att_d = "WO" if (wday_str == cal_wo_day) else "P"
                        loc_d = "Punch"
                        ot_d = 0.0
                        rem_d = ""
                    cal_rows.append({
                        "Date": dt_str,
                        "Day": wday_str[:3],
                        "Attendance": att_d,
                        "Punch_Type": loc_d,
                        "OT_Hours": ot_d,
                        "Remarks": rem_d
                    })

                cal_df = pd.DataFrame(cal_rows)
                edited_cal_df = st.data_editor(
                    cal_df,
                    use_container_width=True,
                    hide_index=True,
                    disabled=["Date", "Day"] if can_edit_wm else True,
                    column_config={
                        "Attendance": st.column_config.SelectboxColumn("Status", options=["P", "HD", "L", "A", "WO"], required=True),
                        "Punch_Type": st.column_config.SelectboxColumn("Punch Type", options=["Punch", "Non-Punch"], required=True),
                        "OT_Hours": st.column_config.NumberColumn("OT (Hrs)", min_value=0.0, max_value=16.0, step=0.5),
                        "Remarks": st.column_config.TextColumn("Remarks")
                    },
                    key=f"wm_cal_editor_{cal_wid}_{wm_ym}"
                )

                if can_edit_wm:
                    if st.button(f"💾 Save Full Month Attendance for {cal_wname} ({wm_month} {wm_year})", type="primary", use_container_width=True, key=f"save_wm_cal_{cal_wid}_{wm_ym}"):
                        new_month_recs = []
                        for _, cr in edited_cal_df.iterrows():
                            new_month_recs.append({
                                "Date": str(cr["Date"]),
                                "Worker_ID": cal_wid,
                                "Worker_Name": cal_wname,
                                "Division": cal_wdiv,
                                "Attendance": str(cr["Attendance"]),
                                "OT_Hours": float(cr["OT_Hours"] or 0.0),
                                "Duty_Location": normalize_duty_type(cr["Punch_Type"]),
                                "Advance_Amount": 0.0,
                                "Payment_Mode": "Cash",
                                "Supervisor": current_user,
                                "Remarks": str(cr["Remarks"] or "")
                            })

                        all_m = load_fn("muster_roll")
                        if not all_m.empty and "Date" in all_m.columns and "Worker_ID" in all_m.columns:
                            all_m = all_m[~((all_m["Worker_ID"].astype(str) == cal_wid) & (all_m["Date"].astype(str).str.startswith(wm_ym)))]
                        updated_m = pd.concat([all_m, pd.DataFrame(new_month_recs)], ignore_index=True)
                        if save_fn("muster_roll", updated_m[MUSTER_ROLL_COLS]):
                            log_attendance_activity(load_fn, save_fn, wm_ym, f"{user_display_name} ({current_user})", "WORKER_FULL_MONTH", f"Saved {wm_days} days for {cal_wname} ({cal_wid})")
                            for k in list(st.session_state.keys()):
                                if str(k).startswith("att_state_"):
                                    del st.session_state[k]
                            st.success(f"Saved full month ({wm_month} {wm_year}) attendance for {cal_wname}!")
                            st.rerun()

        # --- TAB 3: BULK MONTHLY EXCEL TEMPLATE & UPLOAD ---
        with tab_bulk_month:
            st.markdown("###### 📥 Bulk Monthly Attendance Excel Register (All Workers)")
            st.caption("Download a pre-filled monthly Excel sheet for all active employees (`P`, `HD`, `L`, `A`, `WO`), edit offline in Excel, and upload back.")

            bm_c1, bm_c2, bm_c3 = st.columns([1.0, 1.2, 1.3])
            with bm_c1:
                bm_year = st.selectbox("Year", [2025, 2026, 2027], index=1, key="bm_xl_yr")
            with bm_c2:
                bm_month = st.selectbox("Month", list(calendar.month_name)[1:], index=datetime.date.today().month - 1, key="bm_xl_mo")
            with bm_c3:
                bm_div = st.selectbox("Department / Division", m_div_opts, disabled=(len(m_div_opts) == 1), key="bm_xl_dv")

            bm_m_num = list(calendar.month_name).index(bm_month)
            bm_ym = f"{bm_year}-{bm_m_num:02d}"
            bm_days = calendar.monthrange(bm_year, bm_m_num)[1]
            is_bm_locked = (bm_ym in locked_periods_map)

            bm_workers = active_workers_all.copy()
            if bm_div not in ["All Divisions", "All Assigned Departments"]:
                bm_workers = bm_workers[bm_workers["Division"].astype(str).str.strip() == bm_div]

            tpl_rows = []
            for _, wr in bm_workers.iterrows():
                wid = str(wr["Worker_ID"])
                w_wo = normalize_week_off(wr.get("Week_Off_Day", "Sunday"))
                w_existing = muster_df[(muster_df["Worker_ID"].astype(str) == wid) & (muster_df["Date"].astype(str).str.startswith(bm_ym))] if (not muster_df.empty and "Worker_ID" in muster_df.columns) else pd.DataFrame()
                day_ex_map = {int(str(r["Date"]).split("-")[2]): str(r["Attendance"]) for _, r in w_existing.iterrows() if len(str(r["Date"]).split("-")) == 3}
                def_loc_xl = normalize_duty_type(w_existing.iloc[0].get("Duty_Location", "Punch")) if not w_existing.empty else "Punch"

                r_dict = {
                    "Worker_ID": wid,
                    "Full_Name": str(wr["Full_Name"]),
                    "Division": str(wr["Division"]),
                    "Punch_Type": def_loc_xl
                }
                for d_i in range(1, bm_days + 1):
                    if d_i in day_ex_map:
                        r_dict[f"{d_i:02d}"] = day_ex_map[d_i]
                    else:
                        wday_n = datetime.date(bm_year, bm_m_num, d_i).strftime("%A")
                        r_dict[f"{d_i:02d}"] = "WO" if (wday_n == w_wo) else "P"
                tpl_rows.append(r_dict)

            if tpl_rows:
                tpl_bytes, tpl_ext = export_df_to_excel_bytes(pd.DataFrame(tpl_rows), sheet_name=f"Attendance_{bm_ym}")
                tpl_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if tpl_ext == "xlsx" else "text/csv"
                st.download_button(
                    label=f"📥 Download {bm_month} {bm_year} Monthly Attendance Sheet ({len(tpl_rows)} Workers • .{tpl_ext})",
                    data=tpl_bytes,
                    file_name=f"M_s_INDU_SAO_Monthly_Attendance_{bm_ym}.{tpl_ext}",
                    mime=tpl_mime,
                    type="secondary"
                )

            st.markdown("---")
            if is_bm_locked:
                st.error(f"🔒 **{bm_month} {bm_year} is PAID & LOCKED.** Bulk import is disabled for locked months.")
            else:
                up_att_xl = st.file_uploader("Upload Completed Monthly Attendance Sheet (XLSX / CSV)", type=["xlsx", "csv"], key="bm_xl_uploader")
                if up_att_xl:
                    up_df = pd.read_csv(up_att_xl, dtype=str) if up_att_xl.name.lower().endswith(".csv") else pd.ExcelFile(up_att_xl).parse(0, dtype=str)
                    up_df.columns = [str(c).strip() for c in up_df.columns]
                    st.dataframe(up_df.head(8), use_container_width=True, hide_index=True)

                    if st.button(f"🚀 Import & Save {bm_month} {bm_year} Monthly Attendance", type="primary", use_container_width=True, key="btn_commit_bm_xl"):
                        w_lookup_bm = {str(r["Worker_ID"]).strip(): r for _, r in active_workers_all.iterrows()}
                        imported_recs = []
                        target_wids_bm = set()

                        for _, ur in up_df.iterrows():
                            wid_u = clean_excel_cell(ur.get("Worker_ID", "")).upper()
                            if not wid_u or wid_u not in w_lookup_bm:
                                continue
                            w_info = w_lookup_bm[wid_u]
                            target_wids_bm.add(wid_u)
                            p_type_u = normalize_duty_type(ur.get("Punch_Type", "Punch"))

                            for d_i in range(1, bm_days + 1):
                                col_k = f"{d_i:02d}" if f"{d_i:02d}" in up_df.columns else (str(d_i) if str(d_i) in up_df.columns else None)
                                if not col_k:
                                    continue
                                att_code = clean_excel_cell(ur.get(col_k, "")).upper()
                                if att_code not in ["P", "HD", "L", "A", "WO"]:
                                    continue
                                dt_s = f"{bm_ym}-{d_i:02d}"
                                imported_recs.append({
                                    "Date": dt_s,
                                    "Worker_ID": wid_u,
                                    "Worker_Name": str(w_info["Full_Name"]),
                                    "Division": str(w_info["Division"]),
                                    "Attendance": att_code,
                                    "OT_Hours": 0.0,
                                    "Duty_Location": p_type_u,
                                    "Advance_Amount": 0.0,
                                    "Payment_Mode": "Cash",
                                    "Supervisor": current_user,
                                    "Remarks": "Bulk Monthly Excel Upload"
                                })

                        if imported_recs:
                            all_m = load_fn("muster_roll")
                            if not all_m.empty and "Date" in all_m.columns and "Worker_ID" in all_m.columns:
                                all_m = all_m[~((all_m["Worker_ID"].astype(str).isin(target_wids_bm)) & (all_m["Date"].astype(str).str.startswith(bm_ym)))]
                            updated_m = pd.concat([all_m, pd.DataFrame(imported_recs)], ignore_index=True)
                            if save_fn("muster_roll", updated_m[MUSTER_ROLL_COLS]):
                                log_attendance_activity(load_fn, save_fn, bm_ym, f"{user_display_name} ({current_user})", "BULK_MONTH_EXCEL", f"Imported {len(target_wids_bm)} workers for {bm_ym}")
                                for k in list(st.session_state.keys()):
                                    if str(k).startswith("att_state_"):
                                        del st.session_state[k]
                                st.success(f"Imported attendance for **{len(target_wids_bm)} workers** ({bm_month} {bm_year})!")
                                st.rerun()
                        else:
                            st.error("No matching active Worker_IDs or valid attendance codes (P, HD, L, A, WO) found in uploaded file.")

    # 5. MONTHLY ATTENDANCE MATRIX (ADMIN EDITABLE DROPDOWNS)
    elif current_view == "Monthly Attendance Matrix":
        st.markdown("#### Monthly Attendance Matrix (Excel Register)")
        w_master = filter_workers_by_allowed_division(load_fn("worker_master"), allowed_division if is_div_restricted else "All Divisions")
        muster_df = filter_workers_by_allowed_division(load_fn("muster_roll"), allowed_division if is_div_restricted else "All Divisions")

        avail_mat_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_master)
        if is_div_restricted and len(avail_mat_divs) == 1:
            mat_div_opts = avail_mat_divs
        else:
            mat_div_opts = ["All Assigned Departments" if is_div_restricted else "All Divisions"] + avail_mat_divs

        mc1, mc2, mc3, mc4 = st.columns([0.9, 1.1, 1.3, 1.2])
        with mc1:
            mat_year = st.selectbox("Year", [2025, 2026, 2027], index=1, key="mat_yr")
        with mc2:
            mat_month = st.selectbox("Month", list(calendar.month_name)[1:], index=datetime.date.today().month - 1, key="mat_mo")
        with mc3:
            mat_div = st.selectbox("Department / Division", mat_div_opts, disabled=(len(mat_div_opts) == 1), key="mat_dv")
        with mc4:
            default_new_punch_type = st.selectbox(
                "New Cell Punch Type",
                ["Punch", "Non-Punch"],
                disabled=(not is_admin),
                help="Applied only when marking a previously blank cell in the Matrix.",
                key="mat_default_punch_type"
            )

        m_num = list(calendar.month_name).index(mat_month)
        ym_str = f"{mat_year}-{m_num:02d}"
        days_cnt = calendar.monthrange(mat_year, m_num)[1]
        is_mat_locked = (ym_str in locked_periods_map)

        if is_mat_locked:
            st.error(f"🔒 **{mat_month} {mat_year} is PAID & LOCKED.** Matrix editing is frozen.")

        if muster_df.empty or "Date" not in muster_df.columns:
            st.info(f"No attendance data recorded for {mat_month} {mat_year}.")
            return

        m_sub = muster_df[muster_df["Date"].astype(str).str.startswith(ym_str)].copy()
        m_sub["Duty_Location"] = m_sub["Duty_Location"].apply(normalize_duty_type)
        if mat_div not in ["All Divisions", "All Assigned Departments"] and "Division" in m_sub.columns:
            m_sub = m_sub[m_sub["Division"].astype(str).str.strip() == mat_div]

        present_wids = m_sub[m_sub["Attendance"].isin(["P", "HD", "L"])]["Worker_ID"].astype(str).unique().tolist() if not m_sub.empty else []
        if not present_wids:
            st.warning(f"No employee has any Present ('P', 'HD', or 'L') days in {mat_month} {mat_year}.")
            return

        existing_cell_meta = {}
        matrix_rows = []
        for wid in sorted(present_wids):
            w_logs = m_sub[m_sub["Worker_ID"].astype(str) == wid]
            w_name = str(w_logs.iloc[0].get("Worker_Name", ""))
            w_div_val = str(w_logs.iloc[0].get("Division", ""))
            w_desig, w_skill_v, w_fath_v = "", "", ""
            if not w_master.empty and "Worker_ID" in w_master.columns:
                wm_hit = w_master[w_master["Worker_ID"].astype(str) == wid]
                if not wm_hit.empty:
                    w_name = str(wm_hit.iloc[0].get("Full_Name", w_name))
                    w_fath_v = str(wm_hit.iloc[0].get("Father_Husband_Name", ""))
                    w_desig = str(wm_hit.iloc[0].get("Designation", ""))
                    w_skill_v = str(wm_hit.iloc[0].get("Skill_Category", ""))

            row_dict = {
                "Worker ID": wid,
                "Employee Name": w_name,
                "Father/Husband": w_fath_v,
                "Category": w_skill_v,
                "Designation": w_desig,
                "Department": w_div_val
            }
            day_map = {}
            for _, lr in w_logs.iterrows():
                parts_d = str(lr["Date"]).split("-")
                if len(parts_d) == 3:
                    d_int = int(parts_d[2])
                    att_s = str(lr["Attendance"]).strip()
                    day_map[d_int] = att_s
                    existing_cell_meta[(wid, d_int)] = {
                        "att": att_s,
                        "loc": normalize_duty_type(lr.get("Duty_Location", default_new_punch_type)),
                        "ot": float(pd.to_numeric(lr.get("OT_Hours", 0.0), errors="coerce") or 0.0),
                        "rem": str(lr.get("Remarks", ""))
                    }

            for d_i in range(1, days_cnt + 1):
                row_dict[f"{d_i:02d}"] = day_map.get(d_i, "")

            punch_p = len(w_logs[(w_logs["Duty_Location"] == "Punch") & (w_logs["Attendance"] == "P")]) + (len(w_logs[(w_logs["Duty_Location"] == "Punch") & (w_logs["Attendance"] == "HD")]) * 0.5)
            non_punch_p = len(w_logs[(w_logs["Duty_Location"] == "Non-Punch") & (w_logs["Attendance"] == "P")]) + (len(w_logs[(w_logs["Duty_Location"] == "Non-Punch") & (w_logs["Attendance"] == "HD")]) * 0.5)
            paid_l = len(w_logs[w_logs["Attendance"] == "L"])
            tot_ot = pd.to_numeric(w_logs["OT_Hours"], errors="coerce").fillna(0.0).sum()

            row_dict["Punch Days"] = punch_p
            row_dict["Non-Punch Days"] = non_punch_p
            row_dict["Paid Leave"] = paid_l
            row_dict["Total Days"] = punch_p + non_punch_p + paid_l
            row_dict["OT Hrs"] = float(tot_ot)
            matrix_rows.append(row_dict)

        matrix_df = pd.DataFrame(matrix_rows)

        if is_admin and not is_mat_locked:
            st.caption("✏️ **Admin Direct Edit Mode:** Click any date cell (`01`–`31`) to change attendance status (`P`, `HD`, `L`, `A`, `WO`, or blank) or adjust `OT Hrs`, then click **Save Matrix Changes**.")
            day_col_names = [f"{d_i:02d}" for d_i in range(1, days_cnt + 1)]
            read_only_cols = ["Worker ID", "Employee Name", "Father/Husband", "Category", "Designation", "Department", "Punch Days", "Non-Punch Days", "Paid Leave", "Total Days"]

            mat_col_cfg = {}
            for dc in day_col_names:
                mat_col_cfg[dc] = st.column_config.SelectboxColumn(
                    dc,
                    options=["", "P", "HD", "L", "A", "WO"],
                    width="small"
                )
            mat_col_cfg["OT Hrs"] = st.column_config.NumberColumn("OT Hrs", min_value=0.0, max_value=200.0, step=0.5)

            edited_matrix_df = st.data_editor(
                matrix_df,
                use_container_width=True,
                hide_index=True,
                disabled=read_only_cols,
                column_config=mat_col_cfg,
                key=f"editable_matrix_{ym_str}_{mat_div}"
            )

            m_act1, m_act2 = st.columns([1.2, 1.2])
            with m_act1:
                if st.button(f"💾 Save Matrix Changes ({mat_month} {mat_year})", type="primary", use_container_width=True, key=f"btn_save_matrix_{ym_str}_{mat_div}"):
                    full_m_all = load_fn("muster_roll")
                    if full_m_all.empty or "Date" not in full_m_all.columns:
                        full_m_all = pd.DataFrame(columns=MUSTER_ROLL_COLS)

                    edited_wids_set = set(edited_matrix_df["Worker ID"].astype(str).str.strip().tolist())
                    full_m_all = full_m_all[
                        ~(
                            full_m_all["Worker_ID"].astype(str).str.strip().isin(edited_wids_set) &
                            full_m_all["Date"].astype(str).str.startswith(ym_str)
                        )
                    ].copy()

                    rebuilt_rows = []
                    changed_cells_cnt = 0

                    for _, er in edited_matrix_df.iterrows():
                        wid_e = str(er["Worker ID"]).strip()
                        wname_e = str(er["Employee Name"]).strip()
                        wdiv_e = str(er["Department"]).strip()
                        new_ot_total = float(pd.to_numeric(er.get("OT Hrs", 0.0), errors="coerce") or 0.0)

                        active_days_for_ot = []
                        worker_day_records = []

                        for d_i in range(1, days_cnt + 1):
                            dc = f"{d_i:02d}"
                            new_att = clean_excel_cell(er.get(dc, "")).upper()
                            prev_meta = existing_cell_meta.get((wid_e, d_i))

                            if prev_meta and prev_meta["att"] != new_att:
                                changed_cells_cnt += 1
                            elif (not prev_meta) and new_att != "":
                                changed_cells_cnt += 1

                            if new_att in ["P", "HD", "L", "A", "WO"]:
                                dt_s = f"{ym_str}-{d_i:02d}"
                                loc_use = prev_meta["loc"] if prev_meta else default_new_punch_type
                                ot_use = prev_meta["ot"] if prev_meta else 0.0
                                rem_use = prev_meta["rem"] if prev_meta else "Matrix Edit"
                                rec_obj = {
                                    "Date": dt_s,
                                    "Worker_ID": wid_e,
                                    "Worker_Name": wname_e,
                                    "Division": wdiv_e,
                                    "Attendance": new_att,
                                    "OT_Hours": ot_use,
                                    "Duty_Location": loc_use,
                                    "Advance_Amount": 0.0,
                                    "Payment_Mode": "Cash",
                                    "Supervisor": current_user,
                                    "Remarks": rem_use
                                }
                                worker_day_records.append(rec_obj)
                                if new_att in ["P", "HD"]:
                                    active_days_for_ot.append(rec_obj)

                        old_ot_sum = sum(r["OT_Hours"] for r in worker_day_records)
                        if abs(new_ot_total - old_ot_sum) > 0.01:
                            changed_cells_cnt += 1
                            for r in worker_day_records:
                                r["OT_Hours"] = 0.0
                            if new_ot_total > 0:
                                if active_days_for_ot:
                                    active_days_for_ot[-1]["OT_Hours"] = new_ot_total
                                elif worker_day_records:
                                    worker_day_records[-1]["OT_Hours"] = new_ot_total

                        rebuilt_rows.extend(worker_day_records)

                    final_m_save = pd.concat([full_m_all, pd.DataFrame(rebuilt_rows)], ignore_index=True)
                    if save_fn("muster_roll", final_m_save[MUSTER_ROLL_COLS]):
                        log_attendance_activity(load_fn, save_fn, ym_str, f"{user_display_name} ({current_user})", "MATRIX_DIRECT_EDIT", f"Updated {changed_cells_cnt} cells in {mat_div}")
                        for k in list(st.session_state.keys()):
                            if str(k).startswith("att_state_"):
                                del st.session_state[k]
                        st.success(f"Matrix saved! Updated {changed_cells_cnt} cell(s) for {mat_month} {mat_year}.")
                        st.rerun()

            with m_act2:
                st.download_button(
                    label=f"📥 Export {mat_month} {mat_year} Attendance Register (CSV)",
                    data=edited_matrix_df.to_csv(index=False).encode("utf-8"),
                    file_name=f"M_s_INDU_SAO_Attendance_Matrix_{ym_str}.csv", mime="text/csv", type="secondary", use_container_width=True
                )
        else:
            st.dataframe(matrix_df, use_container_width=True, hide_index=True)
            st.download_button(
                label=f"📥 Export {mat_month} {mat_year} Attendance Register (CSV)",
                data=matrix_df.to_csv(index=False).encode("utf-8"),
                file_name=f"M_s_INDU_SAO_Attendance_Matrix_{ym_str}.csv", mime="text/csv", type="primary"
            )

    # 6. PPE, SAFETY GEAR & SITE TOOLS ISSUE REGISTER
    elif current_view == "🦺 PPE & Safety Gear Issue":
        st.markdown("#### PPE, Safety Gear & Site Tools Issue Register")
        st.caption("Track safety gear & site tools (Measuring Tapes, Helmets, Shoes, etc.) with validity timelines, custom item creation, and wage recovery")

        w_master = filter_workers_by_allowed_division(load_fn("worker_master"), allowed_division if is_div_restricted else "All Divisions")
        ppe_policy_df = get_active_ppe_policies_df(load_fn)
        ppe_log_df = load_fn("ppe_issue_log")

        active_w = w_master[w_master["Status"].astype(str).str.upper() == "ACTIVE"].copy() if not w_master.empty and "Status" in w_master.columns else pd.DataFrame()
        if active_w.empty:
            st.warning("No active employees found in your assigned department(s).")
            return

        c_ppe1, c_ppe2 = st.columns([1.15, 1.85], gap="large")

        with c_ppe1:
            with st.container(border=True):
                st.markdown("###### 🦺 Issue Safety Gear / Site Tool")
                w_map = {f"{r['Worker_ID']} — {r['Full_Name']}": (str(r["Worker_ID"]), str(r["Full_Name"]), str(r["Division"])) for _, r in active_w.iterrows()}
                sel_w_lbl = st.selectbox("Select Employee", list(w_map.keys()), key="ppe_w_sel")
                w_id, w_name, w_div = w_map[sel_w_lbl]

                item_list = ppe_policy_df["PPE_Item"].astype(str).tolist() + ["➕ Add New Item / Tool..."]
                sel_item_raw = st.selectbox("Select Item / Tool", item_list, key="ppe_item_sel")

                is_creating_new_item = (sel_item_raw == "➕ Add New Item / Tool...")
                if is_creating_new_item:
                    new_item_name = st.text_input("New Item / Tool Name", placeholder="e.g. Measuring Tape (5m) / Spirit Level", key="ppe_new_item_name").strip()
                    ni_c1, ni_c2 = st.columns(2)
                    with ni_c1:
                        val_days = int(st.number_input("Free Validity (Days)", min_value=1, max_value=1825, value=180, step=15, key="ppe_new_val_days"))
                    with ni_c2:
                        rec_unit_cost = float(st.number_input("Lost/Early Recovery Cost (₹)", min_value=0.0, value=150.0, step=10.0, key="ppe_new_rec_cost"))
                    exch_rule = f"{val_days} Days Validity; Return Old Item"
                    sel_item = new_item_name
                else:
                    sel_item = sel_item_raw
                    pol_row = ppe_policy_df[ppe_policy_df["PPE_Item"].astype(str) == sel_item].iloc[0]
                    val_days = int(pol_row["Validity_Days"])
                    rec_unit_cost = float(pol_row["Recovery_Cost"])
                    exch_rule = str(pol_row["Exchange_Rule"])

                p_c1, p_c2 = st.columns(2)
                with p_c1:
                    iss_date = st.date_input("Issue Date", value=datetime.date.today(), key="ppe_iss_dt")
                with p_c2:
                    iss_qty = st.number_input("Quantity", min_value=1, max_value=20, value=1, step=1, key="ppe_qty")

                is_eligible_free = True
                next_due_dt = iss_date + datetime.timedelta(days=val_days)
                days_remaining = 0

                if sel_item and not ppe_log_df.empty and "Worker_ID" in ppe_log_df.columns and "PPE_Item" in ppe_log_df.columns:
                    prev_issues = ppe_log_df[
                        (ppe_log_df["Worker_ID"].astype(str) == w_id) &
                        (ppe_log_df["PPE_Item"].astype(str) == sel_item)
                    ].copy()
                    if not prev_issues.empty:
                        last_rec = prev_issues.iloc[-1]
                        last_dt_str = str(last_rec.get("Issue_Date", ""))
                        last_due_str = str(last_rec.get("Next_Eligible_Date", ""))
                        try:
                            last_due_parsed = datetime.datetime.strptime(last_due_str, "%Y-%m-%d").date()
                            if iss_date < last_due_parsed:
                                is_eligible_free = False
                                days_remaining = (last_due_parsed - iss_date).days
                                st.error(
                                    f"🔴 **Within Validity Lock ({days_remaining} Days Remaining)**\n\n"
                                    f"Last Issued: `{last_dt_str}` | Next Free Issue Due: **`{last_due_str}`**\n\n"
                                    f"Policy: *{exch_rule}*"
                                )
                            else:
                                st.success(
                                    f"🟢 **Eligible for Free Issue (FOC)**\n\n"
                                    f"Previous item issued on `{last_dt_str}` has completed its {val_days}-day validity period."
                                )
                        except Exception:
                            st.success(f"🟢 **Eligible for Free Issue (FOC)** • Validity: {val_days} Days")
                    else:
                        st.success(f"🟢 **First-Time Issue — Eligible Free of Cost (FOC)** • Validity: {val_days} Days")
                else:
                    st.success(f"🟢 **First-Time Issue — Eligible Free of Cost (FOC)** • Validity: {val_days} Days")

                mode_options = [
                    "FREE (Eligible / First Issue)",
                    "PAID / LOST RECOVERY (Deduct from Wages)",
                    "DAMAGED EXCHANGE (Old Returned)"
                ]
                default_mode_idx = 0 if is_eligible_free else 1
                iss_mode = st.selectbox("Issue Mode", mode_options, index=default_mode_idx, key=f"ppe_mode_{w_id}_{sel_item}_{is_eligible_free}")

                old_returned = st.checkbox("Old / Damaged Item Returned by Employee", value=False, key="ppe_old_ret")

                if iss_mode.startswith("PAID"):
                    rec_amount = st.number_input("Recovery Amount to Deduct from Wages (₹)", min_value=0.0, value=float(rec_unit_cost * iss_qty), step=10.0, key=f"ppe_rec_{sel_item}_{iss_qty}")
                else:
                    rec_amount = 0.0

                ppe_rem = st.text_input("Remarks / Condition Note", placeholder="e.g. Site layout work / Lost on site", key="ppe_rem").strip()

                if st.button("💾 Confirm & Issue Item", type="primary", use_container_width=True):
                    iss_date_str = iss_date.strftime("%Y-%m-%d")
                    if is_creating_new_item and not sel_item:
                        st.error("Please type the name of the new item / tool.")
                    elif rec_amount > 0 and is_date_in_locked_month(iss_date_str, locked_periods_map):
                        st.error(f"🔒 {iss_date_str[:7]} is PAID & LOCKED. Choose an open month date for wage recovery.")
                    elif iss_mode.startswith("DAMAGED") and not old_returned and not ppe_rem:
                        st.error("Please confirm old item return or enter a damage justification remark.")
                    elif (not is_eligible_free) and iss_mode.startswith("FREE") and (not is_admin):
                        st.error("This item is still within its validity period. Select 'Paid / Lost Recovery' or 'Damaged Exchange', or request Admin approval.")
                    else:
                        if is_creating_new_item and sel_item not in ppe_policy_df["PPE_Item"].astype(str).tolist():
                            new_pol_row = {
                                "PPE_Item": sel_item,
                                "Validity_Days": int(val_days),
                                "Recovery_Cost": float(rec_unit_cost),
                                "Exchange_Rule": exch_rule,
                                "Remarks": "Added via Issue Form"
                            }
                            upd_pol_df = pd.concat([ppe_policy_df, pd.DataFrame([new_pol_row])], ignore_index=True)
                            save_fn("ppe_policy_master", upd_pol_df[PPE_POLICY_COLS])

                        new_ppe_row = {
                            "Issue_ID": f"PPE-{int(time.time())}",
                            "Issue_Date": iss_date_str,
                            "Worker_ID": w_id,
                            "Worker_Name": w_name,
                            "Division": w_div,
                            "PPE_Item": sel_item,
                            "Quantity": int(iss_qty),
                            "Issue_Mode": iss_mode,
                            "Recovery_Amount": float(rec_amount),
                            "Validity_Days": val_days,
                            "Next_Eligible_Date": next_due_dt.strftime("%Y-%m-%d"),
                            "Old_Item_Returned": "Yes" if old_returned else "No",
                            "Issued_By": current_user,
                            "Remarks": ppe_rem
                        }
                        upd_ppe = pd.concat([ppe_log_df, pd.DataFrame([new_ppe_row])], ignore_index=True)
                        saved_ok = save_fn("ppe_issue_log", upd_ppe[PPE_ISSUE_COLS])

                        if saved_ok and rec_amount > 0:
                            adv_cur = load_fn("worker_advances")
                            new_adv_ded = {
                                "Txn_ID": f"PPE-REC-{int(time.time())}",
                                "Date": iss_date_str,
                                "Worker_ID": w_id,
                                "Worker_Name": w_name,
                                "Division": w_div,
                                "Amount": float(rec_amount),
                                "Payment_Mode": "PPE/Tools",
                                "Supervisor": current_user,
                                "Remarks": f"PPE/Tool Recovery: {sel_item} (Qty {iss_qty})"
                            }
                            upd_adv = pd.concat([adv_cur, pd.DataFrame([new_adv_ded])], ignore_index=True)
                            save_fn("worker_advances", upd_adv[ADVANCE_LOG_COLS])

                        if saved_ok:
                            st.success(f"Issued {iss_qty} x {sel_item} to {w_name} (Next Free Issue Date: {next_due_dt.strftime('%Y-%m-%d')}).")
                            st.rerun()

        with c_ppe2:
            with st.container(border=True):
                st.markdown("###### 📋 Recent PPE & Site Tools Issuance Log")
                disp_ppe = filter_workers_by_allowed_division(ppe_log_df, allowed_division if is_div_restricted else "All Divisions")
                if disp_ppe.empty or "Issue_ID" not in disp_ppe.columns:
                    st.info("No PPE or site tools issued yet.")
                else:
                    show_cols = ["Issue_Date", "Worker_ID", "Worker_Name", "PPE_Item", "Quantity", "Issue_Mode", "Recovery_Amount", "Next_Eligible_Date"]
                    st.dataframe(disp_ppe.iloc[::-1][show_cols], use_container_width=True, hide_index=True)

                    csv_ppe = disp_ppe.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        label="📥 Export PPE & Tools Register (CSV)",
                        data=csv_ppe,
                        file_name=f"M_s_INDU_SAO_PPE_Tools_Register_{datetime.date.today().strftime('%Y%m%d')}.csv",
                        mime="text/csv",
                        type="secondary"
                    )

            with st.expander("⚙️ PPE & Site Tools Master List (Click '+ Add row' below table to add new items)", expanded=False):
                st.caption("Add new items (Measuring Tapes, Raincoats, Tools, etc.) or edit free validity days and recovery rates.")
                edited_pol = st.data_editor(
                    ppe_policy_df[PPE_POLICY_COLS],
                    use_container_width=True,
                    hide_index=True,
                    num_rows="dynamic" if is_admin else "fixed",
                    disabled=[] if is_admin else PPE_POLICY_COLS,
                    key="ppe_policy_editor"
                )
                if is_admin and st.button("💾 Save PPE & Tools Master List", type="primary"):
                    clean_pol = edited_pol[edited_pol["PPE_Item"].astype(str).str.strip() != ""].copy()
                    clean_pol["Validity_Days"] = pd.to_numeric(clean_pol["Validity_Days"], errors="coerce").fillna(180).astype(int)
                    clean_pol["Recovery_Cost"] = pd.to_numeric(clean_pol["Recovery_Cost"], errors="coerce").fillna(0.0)
                    if save_fn("ppe_policy_master", clean_pol[PPE_POLICY_COLS]):
                        st.success("PPE & Site Tools master list updated!")
                        st.rerun()

    # 7. ADVANCE, SITE THEFT/LOSS SHARED RECOVERY & CARRY-FORWARD LEDGER
    elif current_view == "Advance & Expense Register":
        st.markdown("#### Advance, Site Loss Recovery & Carry-Forward Ledger")
        w_master = filter_workers_by_allowed_division(load_fn("worker_master"), allowed_division if is_div_restricted else "All Divisions")
        muster_df = load_fn("muster_roll")
        adv_history = load_fn("worker_advances")
        tata_df = load_fn("tata_form_xvii")
        stat_cfg = get_active_statutory_config(load_fn)
        fuel_map = get_fuel_allowance_map(load_fn)
        rate_hist_all = load_fn("worker_rate_history")
        wage_rates_all = get_active_wage_rates_df(load_fn)
        snaps_cache = {ym_k: load_locked_snapshots_for_period(load_fn, ym_k) for ym_k in locked_periods_map.keys()}

        active_w_df = w_master[w_master["Status"].astype(str).str.upper() == "ACTIVE"].copy() if not w_master.empty and "Worker_ID" in w_master.columns else pd.DataFrame()
        worker_options = {f"{r['Full_Name']} ({r['Worker_ID']})": (r['Worker_ID'], r['Full_Name'], r['Division']) for _, r in active_w_df.iterrows()} if not active_w_df.empty else {}

        c_adv1, c_adv2 = st.columns([1.05, 1.95], gap="large")
        with c_adv1:
            with st.container(border=True):
                st.markdown("###### 💵 Disburse Individual Advance")
                if worker_options:
                    with st.form("disburse_adv_form"):
                        a_date = st.date_input("Date", value=datetime.date.today())
                        sel_w = st.selectbox("Employee", list(worker_options.keys()))
                        a_amt = st.number_input("Amount (₹)", min_value=50.0, step=100.0, value=500.0)
                        a_mode = st.selectbox("Category / Mode", ["Cash", "Online UPI", "Bank Transfer", "Fuel Advance", "PPE/Tools", "Theft / Loss Recovery"])
                        a_rem = st.text_input("Remarks").strip()
                        if st.form_submit_button("Record Transaction", type="primary", use_container_width=True):
                            a_dt_str = a_date.strftime("%Y-%m-%d")
                            if is_date_in_locked_month(a_dt_str, locked_periods_map):
                                st.error(f"🔒 {a_dt_str[:7]} is PAID & LOCKED. Please select a date in an open month.")
                            else:
                                w_id, w_name, w_div = worker_options[sel_w]
                                new_adv = {
                                    "Txn_ID": f"ADV-{int(time.time())}", "Date": a_dt_str,
                                    "Worker_ID": w_id, "Worker_Name": w_name, "Division": w_div,
                                    "Amount": a_amt, "Payment_Mode": a_mode, "Supervisor": current_user, "Remarks": a_rem
                                }
                                updated_adv = pd.concat([adv_history, pd.DataFrame([new_adv])], ignore_index=True)
                                if save_fn("worker_advances", updated_adv[ADVANCE_LOG_COLS]):
                                    st.success("Transaction recorded.")
                                    st.rerun()

            st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

            with st.container(border=True):
                st.markdown("###### 🚨 Site Theft / Loss Shared Recovery")
                st.caption("Auto-fetches workers engaged on the incident date and splits recovery equally or custom-wise.")

                avail_th_divs = allowed_div_list if is_div_restricted else get_available_divisions(w_master)
                th_div_opts = avail_th_divs if (is_div_restricted and len(avail_th_divs) == 1) else (["All Divisions"] + avail_th_divs)

                th_c1, th_c2 = st.columns(2)
                with th_c1:
                    th_date = st.date_input("Incident Date", value=datetime.date.today(), key="theft_dt_pick")
                    th_date_str = th_date.strftime("%Y-%m-%d")
                with th_c2:
                    th_div = st.selectbox("Site / Division", th_div_opts, disabled=(len(th_div_opts) == 1), key="theft_div_pick")

                th_item = st.text_input("Stolen / Lost Item Description", placeholder="e.g. Copper Wire Coil / Bosch Grinder", key="theft_item_txt").strip()
                th_tot_loss = st.number_input("Total Recovery Amount (₹)", min_value=0.0, value=2000.0, step=100.0, key="theft_tot_amt")
                th_split_mode = st.radio("Split Method", ["Equal Split", "Custom Split"], horizontal=True, key="theft_split_mode")

                scoped_active_w = active_w_df.copy()
                if th_div != "All Divisions" and not scoped_active_w.empty:
                    scoped_active_w = scoped_active_w[scoped_active_w["Division"].astype(str).str.strip() == th_div]

                engaged_wids_default = []
                if not muster_df.empty and "Date" in muster_df.columns and "Worker_ID" in muster_df.columns:
                    m_hit = muster_df[
                        (muster_df["Date"].astype(str) == th_date_str) &
                        (muster_df["Attendance"].isin(["P", "HD"]))
                    ]
                    if not m_hit.empty:
                        engaged_set = set(m_hit["Worker_ID"].astype(str).tolist())
                        engaged_wids_default = [str(r["Worker_ID"]) for _, r in scoped_active_w.iterrows() if str(r["Worker_ID"]) in engaged_set]

                all_th_worker_map = {
                    f"{r['Worker_ID']} — {r['Full_Name']}": (str(r["Worker_ID"]), str(r["Full_Name"]), str(r["Division"]))
                    for _, r in scoped_active_w.iterrows()
                }
                default_th_labels = [
                    lbl for lbl, (wid_v, _, _) in all_th_worker_map.items() if wid_v in engaged_wids_default
                ]

                if engaged_wids_default:
                    st.info(f"📋 Auto-detected **{len(engaged_wids_default)} workers** present on `{th_date_str}`.")
                else:
                    st.caption(f"No attendance logged yet for `{th_date_str}` — select engaged workers manually below:")

                sel_th_labels = st.multiselect(
                    "Engaged Workers Responsible",
                    options=list(all_th_worker_map.keys()),
                    default=default_th_labels,
                    key=f"theft_w_multi_{th_date_str}_{th_div}"
                )

                if sel_th_labels and th_tot_loss > 0:
                    cnt_sel = len(sel_th_labels)
                    equal_share = round(th_tot_loss / cnt_sel, 0)
                    split_preview_rows = []
                    for i_s, lbl in enumerate(sel_th_labels):
                        wid_v, wname_v, wdiv_v = all_th_worker_map[lbl]
                        share_amt = round(th_tot_loss - (equal_share * (cnt_sel - 1)), 0) if i_s == cnt_sel - 1 else equal_share
                        split_preview_rows.append({
                            "Worker_ID": wid_v,
                            "Worker_Name": wname_v,
                            "Division": wdiv_v,
                            "Recovery_Amount": float(max(0.0, share_amt))
                        })

                    split_df = pd.DataFrame(split_preview_rows)
                    if th_split_mode == "Custom Split":
                        edited_split_df = st.data_editor(
                            split_df,
                            use_container_width=True,
                            hide_index=True,
                            disabled=["Worker_ID", "Worker_Name", "Division"],
                            key=f"theft_custom_ed_{th_date_str}_{cnt_sel}"
                        )
                    else:
                        st.dataframe(split_df[["Worker_ID", "Worker_Name", "Recovery_Amount"]], use_container_width=True, hide_index=True)
                        edited_split_df = split_df

                    tot_assigned = float(pd.to_numeric(edited_split_df["Recovery_Amount"], errors="coerce").fillna(0.0).sum())
                    st.caption(f"Total Recovery Allocated: **₹{tot_assigned:,.0f}** across **{cnt_sel} workers**")

                    if st.button("💾 Post Shared Recovery to Advance Ledger", type="primary", use_container_width=True, key="btn_post_theft_rec"):
                        if is_date_in_locked_month(th_date_str, locked_periods_map):
                            st.error(f"🔒 {th_date_str[:7]} is PAID & LOCKED. Select an incident date in an open month.")
                        elif not th_item:
                            st.error("Please enter the stolen/lost item description.")
                        elif tot_assigned <= 0:
                            st.error("Total recovery amount must be greater than ₹0.")
                        else:
                            base_ts = int(time.time())
                            new_rec_rows = []
                            for idx_r, sr in edited_split_df.iterrows():
                                amt_r = float(pd.to_numeric(sr["Recovery_Amount"], errors="coerce") or 0.0)
                                if amt_r > 0:
                                    new_rec_rows.append({
                                        "Txn_ID": f"THF-{base_ts}-{idx_r + 1}",
                                        "Date": th_date_str,
                                        "Worker_ID": str(sr["Worker_ID"]),
                                        "Worker_Name": str(sr["Worker_Name"]),
                                        "Division": str(sr["Division"]),
                                        "Amount": amt_r,
                                        "Payment_Mode": "Theft / Loss Recovery",
                                        "Supervisor": current_user,
                                        "Remarks": f"Site Loss/Theft Recovery: {th_item} ({th_date_str})"
                                    })
                            if new_rec_rows:
                                updated_adv = pd.concat([adv_history, pd.DataFrame(new_rec_rows)], ignore_index=True)
                                if save_fn("worker_advances", updated_adv[ADVANCE_LOG_COLS]):
                                    st.success(f"Posted ₹{tot_assigned:,.0f} recovery across {len(new_rec_rows)} workers!")
                                    st.rerun()

        with c_adv2:
            with st.container(border=True):
                st.markdown("###### 📊 Worker-Wise Advance & Recovery Balance (Carry-Forward Status)")
                today_dt = datetime.date.today()
                payroll_now = compute_monthly_payroll_and_advances(
                    w_master, muster_df, adv_history, tata_df, today_dt.year, today_dt.month,
                    stat_cfg, fuel_map, rate_hist_all, wage_rates_all, snaps_cache, True
                )
                bal_rows = [
                    {
                        "Worker ID": wid, "Name": p["Worker_Name"], "Opening Adv. (₹)": p["Opening_Advance"],
                        "This Month Adv. (₹)": p["Month_New_Advance"], "Adjusted in Wages (₹)": p["Advance_Deducted"],
                        "Carry Forward Next Month (₹)": p["Closing_Carry_Forward"]
                    }
                    for wid, p in payroll_now.items() if p["Total_Advance_Due"] > 0 or p["Closing_Carry_Forward"] > 0
                ]
                if bal_rows:
                    st.dataframe(pd.DataFrame(bal_rows), use_container_width=True, hide_index=True)
                else:
                    st.info("All employee advances and recoveries are fully settled (₹0 pending balance).")

            with st.container(border=True):
                st.markdown("###### Recent Advance & Recovery Transactions")
                disp_adv = filter_workers_by_allowed_division(adv_history, allowed_division if is_div_restricted else "All Divisions")
                if not disp_adv.empty and "Txn_ID" in disp_adv.columns:
                    st.dataframe(disp_adv.iloc[::-1][["Date", "Worker_Name", "Amount", "Payment_Mode", "Supervisor", "Remarks"]].head(20), use_container_width=True, hide_index=True)

    # 8. MONTHLY WAGES, FORM XVI + XVII SYNC, RECONCILIATION (ARREAR & RECOVERY) & BANK LETTERS
    elif current_view == "Monthly Wages & Payout Summary":
        st.markdown("#### Monthly Wages, Biometric Sync & Payouts")
        w_master_full = load_fn("worker_master")
        w_master = filter_workers_by_allowed_division(w_master_full, allowed_division if is_div_restricted else "All Divisions")
        muster_df = load_fn("muster_roll")
        adv_df = load_fn("worker_advances")
        f16_df = load_fn("tata_form_xvi")
        tata_df = load_fn("tata_form_xvii")
        stat_cfg = get_active_statutory_config(load_fn)
        fuel_map = get_fuel_allowance_map(load_fn)
        rate_hist_all = load_fn("worker_rate_history")
        wage_rates_all = get_active_wage_rates_df(load_fn)

        epf_cap_disp = f"₹{float(stat_cfg['EPF_WAGE_CEILING']):,.0f}"
        epf_pct_disp = f"{float(stat_cfg['EPF_RATE_PCT']):g}%"
        esic_cap_disp = f"₹{float(stat_cfg['ESIC_WAGE_CEILING']):,.0f}"
        esic_pct_disp = f"{float(stat_cfg['ESIC_RATE_PCT']):g}%"

        f_c1, f_c2 = st.columns([1, 1])
        with f_c1:
            sel_year = st.selectbox("Year", [2025, 2026, 2027], index=1)
        with f_c2:
            sel_month = st.selectbox("Month", list(calendar.month_name)[1:], index=datetime.date.today().month - 1)

        month_num = list(calendar.month_name).index(sel_month)
        target_ym = f"{sel_year}-{month_num:02d}"
        wage_period_str = f"{sel_month[:3].upper()}-{sel_year}"
        target_short = f"{sel_month[:3].lower()}-{str(sel_year)[-2:]}"

        is_cur_month_locked = (target_ym in locked_periods_map)
        lock_info = locked_periods_map.get(target_ym, {})
        snaps_cache = {ym_k: load_locked_snapshots_for_period(load_fn, ym_k) for ym_k in locked_periods_map.keys()}
        existing_period_snap = load_locked_snapshots_for_period(load_fn, target_ym)
        if existing_period_snap and target_ym not in snaps_cache:
            snaps_cache[target_ym] = existing_period_snap

        def period_matches(val):
            s = str(val).strip().lower()
            return (target_ym in s) or (wage_period_str.lower() in s) or (target_short in s)

        f16_month_df = f16_df[f16_df["Wages_Period"].apply(period_matches)].copy() if (not f16_df.empty and "Wages_Period" in f16_df.columns) else pd.DataFrame(columns=TATA_FORM_XVI_COLS)
        is_f16_uploaded_for_month = (not f16_month_df.empty)

        f17_month_saved = tata_df[tata_df["Wages_Period"].apply(period_matches)].copy() if (not tata_df.empty and "Wages_Period" in tata_df.columns) else pd.DataFrame(columns=TATA_COMPLIANCE_COLS)
        is_f17_saved = (not f17_month_saved.empty)

        payroll_results = compute_monthly_payroll_and_advances(
            w_master, muster_df, adv_df, tata_df, sel_year, month_num,
            stat_cfg, fuel_map, rate_hist_all, wage_rates_all, snaps_cache, True
        )

        # Compute Arrears & Overpayments by comparing Locked Paid Snapshot vs Live Recalculation
        arrear_records = []
        overpaid_records = []
        live_recalc_results = {}

        next_m_year = sel_year + 1 if month_num == 12 else sel_year
        next_m_num = 1 if month_num == 12 else month_num + 1
        next_m_first_dt = f"{next_m_year:04d}-{next_m_num:02d}-01"
        overpay_rem_tag = f"Post-Lock Overpayment Recovery ({wage_period_str})"

        already_posted_overpay_wids = set()
        if adv_df is not None and not adv_df.empty and "Worker_ID" in adv_df.columns and "Remarks" in adv_df.columns:
            op_hits = adv_df[adv_df["Remarks"].astype(str).str.strip() == overpay_rem_tag]
            already_posted_overpay_wids = set(op_hits["Worker_ID"].astype(str).str.strip().tolist())

        if is_cur_month_locked and snaps_cache.get(target_ym):
            live_recalc_results = compute_monthly_payroll_and_advances(
                w_master, muster_df, adv_df, tata_df, sel_year, month_num,
                stat_cfg, fuel_map, rate_hist_all, wage_rates_all, snaps_cache, False
            )
            frozen_target_snaps = snaps_cache.get(target_ym, {})
            for wid_a, live_p in live_recalc_results.items():
                if wid_a not in frozen_target_snaps:
                    continue
                paid_snap = frozen_target_snaps[wid_a]
                paid_net_v = float(paid_snap.get("Net_Payable", 0.0))
                rev_net_v = float(live_p.get("Net_Payable", 0.0))
                diff_v = round(rev_net_v - paid_net_v, 0)

                reasons_adj = []
                if abs(float(live_p["Base_Rate"]) - float(paid_snap["Base_Rate"])) > 0.01:
                    reasons_adj.append(f"Rate Rs.{paid_snap['Base_Rate']:g} -> Rs.{live_p['Base_Rate']:g}")
                if abs(float(live_p["Total_Days"]) - float(paid_snap["Total_Days"])) > 0.01:
                    reasons_adj.append(f"Days {paid_snap['Total_Days']:g} -> {live_p['Total_Days']:g}")
                if abs(float(live_p["OT_Hours"]) - float(paid_snap["OT_Hours"])) > 0.01:
                    reasons_adj.append(f"OT {paid_snap['OT_Hours']:g}h -> {live_p['OT_Hours']:g}h")
                if abs(float(live_p["Advance_Deducted"]) - float(paid_snap["Advance_Deducted"])) > 0.01:
                    reasons_adj.append(f"Adv Ded Rs.{paid_snap['Advance_Deducted']:g} -> Rs.{live_p['Advance_Deducted']:g}")
                if not reasons_adj:
                    reasons_adj.append("Post-Lock Attendance / Rate Adjustment")
                reason_str = ", ".join(reasons_adj)

                if diff_v >= 1.0:
                    arr_item = dict(live_p)
                    arr_item["Already_Paid_Net"] = paid_net_v
                    arr_item["Arrear_Balance_Due"] = diff_v
                    arr_item["Arrear_Reason"] = reason_str
                    arrear_records.append(arr_item)

                elif diff_v <= -1.0:
                    overpay_amt = abs(diff_v)
                    overpaid_records.append({
                        "Deduct_Next_Month": (wid_a not in already_posted_overpay_wids),
                        "Worker_ID": wid_a,
                        "Name": live_p["Worker_Name"],
                        "Division": live_p["Division"],
                        "Already_Paid (₹)": paid_net_v,
                        "Revised_Net (₹)": rev_net_v,
                        "Deduct_Amount (₹)": overpay_amt,
                        "Reason": reason_str,
                        "Status": "✅ Already Posted" if wid_a in already_posted_overpay_wids else "⏳ Pending"
                    })

        recon_rows = []
        f17_boi_batch, f17_neft_batch = [], []
        np_boi_batch, np_neft_batch = [], []
        f17_missing_bank_list = []
        np_missing_bank_list = []
        salary_slip_records = []

        for wid, p in payroll_results.items():
            if p["Status"] != "ACTIVE" and p["Total_Days"] == 0 and p["Form_XVII_Net"] == 0 and p["Closing_Carry_Forward"] == 0:
                continue
            punch_days, f17_days, f17_net = p["Punch_Days"], p["Form_XVII_Days"], p["Form_XVII_Net"]
            np_net = p["Non_Punch_Net_Pay"]

            if is_cur_month_locked and wid in snaps_cache.get(target_ym, {}):
                status_badge = "🔒 Paid & Frozen"
            elif p["Is_F17_Higher"]:
                status_badge = "🔵 Form XVII Higher (Update Master Rate)"
            elif f17_days == punch_days and f17_days > 0:
                status_badge = "🟢 Matched"
            elif f17_days == 0 and punch_days > 0:
                status_badge = "🔴 No Punch (Field Only)"
            else:
                status_badge = f"🟡 Variance ({punch_days - f17_days:+.1f} d)"

            if p["Total_Days"] > 0 or f17_net > 0 or p["Total_Advance_Due"] > 0:
                salary_slip_records.append(p)

            recon_rows.append({
                "Worker ID": wid, "Name": p["Worker_Name"], "Father/Husband": p.get("Father_Husband_Name", ""),
                "Punch": punch_days, "Non-Punch": p["Non_Punch_Days"],
                "Leave (L)": p["Paid_Leave_Days"], "Form XVII": f17_days, "Status": status_badge,
                "Fuel Allw (₹)": p.get("Fuel_Allowance", 0.0),
                "Form XVII Bank (₹)": f17_net, "Balance Top-Up / Non-Punch Net (₹)": np_net,
                "Adv. Ded. (₹)": p["Advance_Deducted"], "Carry Fwd Adv (₹)": p["Closing_Carry_Forward"]
            })

            has_valid_bank = is_valid_bank_for_transfer(p["Bank_Account_No"], p["Bank_IFSC_Code"])

            if f17_net > 0:
                if has_valid_bank:
                    item_17 = {
                        "NAME": p["Worker_Name"], "AMOUNT": f17_net, "BENEFICIARY ACCOUNT NO": p["Bank_Account_No"],
                        "IFSC CODE": p["Bank_IFSC_Code"], "BANK & BRANCH DETAILS": p["Bank_Branch_Details"]
                    }
                    if p["Bank_IFSC_Code"].startswith("BKID"):
                        f17_boi_batch.append(item_17)
                    else:
                        f17_neft_batch.append(item_17)
                else:
                    missing_reason = []
                    if not clean_excel_cell(p["Bank_Account_No"]):
                        missing_reason.append("Missing Account No")
                    elif not re.fullmatch(r"\d{9,18}", clean_excel_cell(p["Bank_Account_No"])):
                        missing_reason.append("Invalid Account No")
                    if not clean_excel_cell(p["Bank_IFSC_Code"]):
                        missing_reason.append("Missing IFSC")
                    elif not re.fullmatch(r"^[A-Z]{4}0[A-Z0-9]{6}$", clean_excel_cell(p["Bank_IFSC_Code"]).upper()):
                        missing_reason.append("Invalid IFSC")

                    f17_missing_bank_list.append({
                        "Worker_ID": wid,
                        "Full_Name": p["Worker_Name"],
                        "Father_Husband_Name": p.get("Father_Husband_Name", ""),
                        "Form_XVII_Net": f17_net,
                        "Issue": ", ".join(missing_reason),
                        "Bank_Account_No": clean_excel_cell(p["Bank_Account_No"]),
                        "Bank_IFSC_Code": clean_excel_cell(p["Bank_IFSC_Code"]),
                        "Bank_Branch_Details": clean_excel_cell(p["Bank_Branch_Details"])
                    })

            if np_net > 0:
                if has_valid_bank:
                    item_np = {
                        "NAME": p["Worker_Name"], "AMOUNT": np_net, "BENEFICIARY ACCOUNT NO": p["Bank_Account_No"],
                        "IFSC CODE": p["Bank_IFSC_Code"], "BANK & BRANCH DETAILS": p["Bank_Branch_Details"]
                    }
                    if p["Bank_IFSC_Code"].startswith("BKID"):
                        np_boi_batch.append(item_np)
                    else:
                        np_neft_batch.append(item_np)
                else:
                    np_missing_bank_list.append({
                        "Worker ID": wid,
                        "Name": p["Worker_Name"],
                        "Non-Punch Net (₹)": np_net,
                        "Bank A/C": clean_excel_cell(p["Bank_Account_No"]) or "Missing",
                        "IFSC": clean_excel_cell(p["Bank_IFSC_Code"]) or "Missing"
                    })

        lock_tag_tab = " • 🔒 PAID" if is_cur_month_locked else ""
        adj_cnt_tot = len(arrear_records) + len(overpaid_records)
        recon_adj_tag = f" • ⚖️ {adj_cnt_tot} Adj." if adj_cnt_tot > 0 else ""
        sync_badge = f"XVI {'✅' if is_f16_uploaded_for_month else '⚠️'} | XVII {'✅' if is_f17_saved else '⚠️'}"
        tab_sync, tab_recon, tab_payouts, tab_fuel = st.tabs([
            f"📥 1. Form XVI & XVII Sync ({sync_badge})",
            f"📊 2. Payroll & Reconciliation ({len(recon_rows)}{lock_tag_tab}{recon_adj_tag})",
            f"🧾 3. Salary Slips & Bank Letters",
            f"⛽ 4. Fuel Allowance ({len(fuel_map)})"
        ])

        # ---------------- TAB 1: FORM XVI & FORM XVII SYNC ----------------
        with tab_sync:
            if is_cur_month_locked:
                st.error(f"🔒 **{wage_period_str} is PAID & LOCKED.** Form XVI and Form XVII imports are frozen. Unlock the month in Tab 2 (Admin) if re-sync is required.")

            with st.container(border=True):
                st.markdown(f"###### Step 1: Import Tata Steel FORM XVI (Biometric Muster Roll — {wage_period_str})")
                st.caption("Reads exact date columns (28/30/31 days), counts only P/FLP/NH/HD (ignores O/Ab/blank), upgrades Non-Punch → Punch, and auto-downgrades unverified Punch → Non-Punch.")
                if not is_cur_month_locked:
                    xvi_file = st.file_uploader("Upload Tata Steel Form XVI (PDF / CSV / XLSX)", type=["pdf", "csv", "xlsx"], key="f16_uploader")
                    if xvi_file:
                        parsed_16 = parse_tata_form_xvi_file(xvi_file, target_ym)
                        if parsed_16.empty:
                            st.error("Unable to parse active worker punch records from this Form XVI file.")
                        else:
                            full_w_all = load_fn("worker_master")
                            resolved_f16_wids = {}
                            ambiguous_f16_rows = []

                            for idx16, r16 in parsed_16.iterrows():
                                snapped_wid, clean_wn, clean_fn = snap_pdf_row_to_master(
                                    r16["Worker_Name"],
                                    r16.get("Father_Husband_Name", ""),
                                    full_w_all
                                )
                                parsed_16.at[idx16, "Worker_Name"] = clean_wn
                                parsed_16.at[idx16, "Father_Husband_Name"] = clean_fn

                                same_in_pdf = len(parsed_16[parsed_16["Worker_Name"].apply(_collapse_name_chars) == _collapse_name_chars(clean_wn)])
                                if snapped_wid and same_in_pdf == 1:
                                    resolved_f16_wids[idx16] = snapped_wid
                                else:
                                    wm_hits = full_w_all[full_w_all["Full_Name"].apply(_collapse_name_chars) == _collapse_name_chars(clean_wn)] if not full_w_all.empty else pd.DataFrame()
                                    if len(wm_hits) > 1 or same_in_pdf > 1:
                                        ambiguous_f16_rows.append((idx16, parsed_16.loc[idx16], wm_hits if not wm_hits.empty else full_w_all))
                                    else:
                                        resolved_f16_wids[idx16] = snapped_wid

                            st.success(f"Extracted {len(parsed_16)} active workers • Total Certified Days: {parsed_16['Punch_Days_Count'].sum():.0f}")

                            if ambiguous_f16_rows:
                                st.warning(f"⚠️ **Duplicate / Unmatched Name Resolver ({len(ambiguous_f16_rows)} Records):** Confirm exact Worker ID below:")
                                for idx16, r16, cand_df in ambiguous_f16_rows:
                                    opt_map = {"-- Skip / Unmapped --": ""}
                                    for _, cw in cand_df.iterrows():
                                        f_lbl = f" | S/o W/o: {cw['Father_Husband_Name']}" if str(cw.get("Father_Husband_Name", "")).strip() else ""
                                        opt_map[f"{cw['Worker_ID']} — {cw['Full_Name']}{f_lbl} ({cw['Designation']})"] = str(cw["Worker_ID"])
                                    chosen_opt = st.selectbox(
                                        f"PDF Row: **{r16['Worker_Name']}** | Father/Husband: **{r16.get('Father_Husband_Name') or 'N/A'}** | Days: **{r16['Punch_Days_Count']:.0f}**",
                                        list(opt_map.keys()),
                                        key=f"f16_dup_res_{idx16}"
                                    )
                                    resolved_f16_wids[idx16] = opt_map[chosen_opt]

                            st.dataframe(parsed_16[["Worker_Name", "Father_Husband_Name", "Punch_Days_Count"]].head(10), use_container_width=True, hide_index=True)

                            if st.button("🔄 Sync Form XVI & Auto-Correct Muster Roll", type="primary", use_container_width=True):
                                full_m_all = load_fn("muster_roll")
                                if not full_m_all.empty:
                                    if "Duty_Location" in full_m_all.columns:
                                        full_m_all["Duty_Location"] = full_m_all["Duty_Location"].apply(normalize_duty_type)
                                    if "Date" in full_m_all.columns:
                                        full_m_all["Date"] = full_m_all["Date"].apply(_norm_payroll_ymd)

                                f16_rows_to_save = []
                                upgraded_to_punch_cnt = 0
                                downgraded_to_nonpunch_cnt = 0
                                synced_worker_dates = {}
                                synced_worker_counts = {}

                                for idx16, r16 in parsed_16.iterrows():
                                    wn_up = normalize_name_key(r16["Worker_Name"])
                                    fn_up = normalize_name_key(r16.get("Father_Husband_Name", ""))
                                    p_dates = [_norm_payroll_ymd(d) for d in str(r16["Punch_Dates_List"]).split(",") if _norm_payroll_ymd(d)]
                                    matched_wid = resolved_f16_wids.get(idx16, "")
                                    p_cnt_16 = float(r16["Punch_Days_Count"])

                                    f16_rows_to_save.append({
                                        "Wages_Period": target_ym,
                                        "Worker_ID": matched_wid,
                                        "Worker_Name": wn_up,
                                        "Father_Husband_Name": fn_up,
                                        "Punch_Days_Count": p_cnt_16,
                                        "Punch_Dates_List": ",".join(p_dates),
                                        "Uploaded_At": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    })

                                    if matched_wid:
                                        synced_worker_dates.setdefault(matched_wid, set()).update(p_dates)
                                        synced_worker_counts[matched_wid] = synced_worker_counts.get(matched_wid, 0.0) + p_cnt_16

                                if not full_m_all.empty and "Worker_ID" in full_m_all.columns and "Date" in full_m_all.columns:
                                    full_m_all["_wid_clean"] = full_m_all["Worker_ID"].astype(str).str.strip()

                                    for m_wid, valid_p_dates in synced_worker_dates.items():
                                        if valid_p_dates:
                                            mask_up = (
                                                (full_m_all["_wid_clean"] == m_wid) &
                                                (full_m_all["Date"].isin(valid_p_dates)) &
                                                (full_m_all["Duty_Location"] == "Non-Punch")
                                            )
                                            up_n = int(mask_up.sum())
                                            if up_n > 0:
                                                full_m_all = safe_update_df_rows(
                                                    full_m_all,
                                                    mask_up,
                                                    {"Duty_Location": "Punch", "Remarks": "Auto-Synced to Punch via Form XVI"}
                                                )
                                                upgraded_to_punch_cnt += up_n

                                    for m_wid, target_p_days in synced_worker_counts.items():
                                        cur_p_mask = (
                                            (full_m_all["_wid_clean"] == m_wid) &
                                            (full_m_all["Date"].str.startswith(target_ym)) &
                                            (full_m_all["Duty_Location"] == "Punch") &
                                            (full_m_all["Attendance"].isin(["P", "HD"]))
                                        )
                                        cur_p_cnt = float(len(full_m_all[cur_p_mask & (full_m_all["Attendance"] == "P")])) + (0.5 * float(len(full_m_all[cur_p_mask & (full_m_all["Attendance"] == "HD")])))
                                        deficit = target_p_days - cur_p_cnt
                                        if deficit > 0.1:
                                            np_cand_idx = full_m_all[
                                                (full_m_all["_wid_clean"] == m_wid) &
                                                (full_m_all["Date"].str.startswith(target_ym)) &
                                                (full_m_all["Duty_Location"] == "Non-Punch") &
                                                (full_m_all["Attendance"].isin(["P", "HD"]))
                                            ].index.tolist()
                                            take_n = min(len(np_cand_idx), int(round(deficit)))
                                            if take_n > 0:
                                                chosen_idx = np_cand_idx[:take_n]
                                                mask_def = full_m_all.index.isin(chosen_idx)
                                                full_m_all = safe_update_df_rows(
                                                    full_m_all,
                                                    mask_def,
                                                    {"Duty_Location": "Punch", "Remarks": "Auto-Synced to Punch via Form XVI Count"}
                                                )
                                                upgraded_to_punch_cnt += take_n

                                    for _, wr in w_master.iterrows():
                                        chk_wid = str(wr["Worker_ID"]).strip()
                                        valid_dates_for_w = synced_worker_dates.get(chk_wid, set())
                                        if valid_dates_for_w:
                                            mask_down = (
                                                (full_m_all["_wid_clean"] == chk_wid) &
                                                (full_m_all["Date"].str.startswith(target_ym)) &
                                                (full_m_all["Duty_Location"] == "Punch") &
                                                (~full_m_all["Date"].isin(valid_dates_for_w))
                                            )
                                            down_n = int(mask_down.sum())
                                            if down_n > 0:
                                                full_m_all = safe_update_df_rows(
                                                    full_m_all,
                                                    mask_down,
                                                    {"Duty_Location": "Non-Punch", "Remarks": "Auto-Converted to Non-Punch (Absent in Form XVI)"}
                                                )
                                                downgraded_to_nonpunch_cnt += down_n

                                    full_m_all = full_m_all.drop(columns=["_wid_clean"], errors="ignore")

                                if upgraded_to_punch_cnt > 0 or downgraded_to_nonpunch_cnt > 0:
                                    save_fn("muster_roll", full_m_all[MUSTER_ROLL_COLS])

                                other_f16 = f16_df[~f16_df["Wages_Period"].apply(period_matches)].copy() if (not f16_df.empty and "Wages_Period" in f16_df.columns) else pd.DataFrame(columns=TATA_FORM_XVI_COLS)
                                final_f16 = pd.concat([other_f16, pd.DataFrame(f16_rows_to_save)], ignore_index=True)

                                if save_fn("tata_form_xvi", final_f16[TATA_FORM_XVI_COLS]):
                                    st.success(
                                        f"Synced {wage_period_str}! Upgraded {upgraded_to_punch_cnt} 'Non-Punch' → 'Punch' | "
                                        f"Converted {downgraded_to_nonpunch_cnt} unverified 'Punch' → 'Non-Punch'."
                                    )
                                    st.rerun()

            if is_f16_uploaded_for_month:
                with st.expander(f"🔍 View Form XVI Biometric Audit Report ({len(f16_month_df)} Records)", expanded=False):
                    audit_rows = []
                    m_ym = muster_df[muster_df["Date"].astype(str).str.startswith(target_ym)].copy() if (not muster_df.empty and "Date" in muster_df.columns) else pd.DataFrame()
                    if not m_ym.empty:
                        m_ym["Duty_Location"] = m_ym["Duty_Location"].apply(normalize_duty_type)

                    for _, wr in w_master.iterrows():
                        wid = str(wr["Worker_ID"])
                        wn = normalize_name_key(wr["Full_Name"])
                        f16_hit = f16_month_df[f16_month_df["Worker_ID"].astype(str).str.strip() == wid]
                        if f16_hit.empty:
                            same_cnt = len(w_master[w_master["Full_Name"].apply(_collapse_name_chars) == _collapse_name_chars(wn)])
                            if same_cnt <= 1:
                                f16_hit = f16_month_df[f16_month_df["Worker_Name"].apply(_collapse_name_chars) == _collapse_name_chars(wn)]

                        f16_dates = set()
                        f16_tot_days = 0.0
                        if not f16_hit.empty:
                            f16_tot_days = float(pd.to_numeric(f16_hit["Punch_Days_Count"], errors="coerce").fillna(0.0).sum())
                            for dl in f16_hit["Punch_Dates_List"].astype(str):
                                for d_item in dl.split(","):
                                    if d_item.strip():
                                        f16_dates.add(d_item.strip())

                        sup_punch_dates = set()
                        sup_punch_days = 0.0
                        if not m_ym.empty:
                            wm_p = m_ym[(m_ym["Worker_ID"].astype(str) == wid) & (m_ym["Duty_Location"] == "Punch") & (m_ym["Attendance"].isin(["P", "HD"]))]
                            sup_punch_dates = set(wm_p["Date"].astype(str).tolist())
                            sup_punch_days = len(wm_p[wm_p["Attendance"] == "P"]) + (len(wm_p[wm_p["Attendance"] == "HD"]) * 0.5)

                        if f16_tot_days == 0 and sup_punch_days == 0:
                            continue

                        ghost_dates = sorted(list(sup_punch_dates - f16_dates)) if f16_dates else []
                        missing_field_dates = sorted(list(f16_dates - sup_punch_dates)) if f16_dates else []

                        if f16_tot_days == sup_punch_days and not ghost_dates:
                            aud_status = "🟢 Verified Match"
                        elif sup_punch_days > f16_tot_days:
                            aud_status = f"🔴 Ghost Punch (+{sup_punch_days - f16_tot_days:.1f} d)"
                        else:
                            aud_status = f"🟡 Missing in Field Log ({f16_tot_days - sup_punch_days:+.1f} d)"

                        audit_rows.append({
                            "Worker ID": wid,
                            "Employee Name": wn,
                            "Form XVI Punch": f16_tot_days,
                            "Field Punch": sup_punch_days,
                            "Audit Status": aud_status,
                            "Unverified Dates": ", ".join([d[-2:] for d in ghost_dates]) if ghost_dates else "—",
                            "Missing Field Dates": ", ".join([d[-2:] for d in missing_field_dates]) if missing_field_dates else "—"
                        })

                    if audit_rows:
                        st.dataframe(pd.DataFrame(audit_rows), use_container_width=True, hide_index=True)

            st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

            with st.container(border=True):
                st.markdown(
                    f"###### Step 2: Import Tata Steel FORM XVII (Register of Wages — {wage_period_str}) — "
                    f"{'✅ Saved' if is_f17_saved else '⚠️ Pending'}"
                )

                if is_f17_saved:
                    saved_cnt_17 = len(f17_month_saved)
                    saved_days_17 = pd.to_numeric(f17_month_saved["Approved_Days"], errors="coerce").fillna(0.0).sum()
                    saved_net_17 = pd.to_numeric(f17_month_saved["Net_Amount_Paid"], errors="coerce").fillna(0.0).sum()
                    last_up_17 = str(f17_month_saved["Uploaded_At"].iloc[-1]) if "Uploaded_At" in f17_month_saved.columns else ""
                    st.success(
                        f"✅ **Form XVII Active for {wage_period_str}:** **{saved_cnt_17} Workers** • "
                        f"Total Approved Days: **{saved_days_17:.0f}** • Total Net Wages: **₹{saved_net_17:,.0f}**"
                        + (f" *(Last Updated: {last_up_17})*" if last_up_17 else "")
                    )
                    with st.expander(f"📋 View Saved Form XVII Records ({saved_cnt_17} Workers)", expanded=False):
                        disp_17_cols = [c for c in ["Worker_ID", "Worker_Name", "Register_Sl_No", "Approved_Days", "Net_Amount_Paid", "Uploaded_At"] if c in f17_month_saved.columns]
                        st.dataframe(f17_month_saved[disp_17_cols], use_container_width=True, hide_index=True)
                        if is_admin and not is_cur_month_locked and st.button(f"🗑️ Clear {wage_period_str} Form XVII Data", type="secondary", key=f"clr_f17_{target_ym}"):
                            rem_tata = tata_df[~tata_df["Wages_Period"].apply(period_matches)].copy()
                            if rem_tata.empty:
                                rem_tata = pd.DataFrame([{
                                    "Wages_Period": "CLEARED", "Worker_ID": "", "Worker_Name": "",
                                    "Register_Sl_No": "", "Approved_Days": 0.0, "Net_Amount_Paid": 0.0,
                                    "Uploaded_At": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                }])
                            if save_fn("tata_form_xvii", rem_tata[TATA_COMPLIANCE_COLS]):
                                st.success(f"Cleared Form XVII data for {wage_period_str}.")
                                st.rerun()

                if not is_cur_month_locked:
                    if not is_f16_uploaded_for_month:
                        st.info("Upload and sync Form XVI in Step 1 above first.")
                    else:
                        xvii_file = st.file_uploader("Upload Form XVII (PDF / CSV / XLSX)", type=["pdf", "csv", "xlsx"], key="f17_uploader")
                        if xvii_file:
                            x_df = pd.DataFrame()
                            if xvii_file.name.lower().endswith(".pdf"):
                                x_df = parse_tata_form_xvii_pdf(xvii_file)
                            elif xvii_file.name.lower().endswith(".csv"):
                                x_df = pd.read_csv(xvii_file, dtype=str)
                                x_df.columns = [str(c).strip().replace(" ", "_") for c in x_df.columns]
                            else:
                                xl = pd.ExcelFile(xvii_file)
                                target_sheet = xl.sheet_names[0]
                                for s_name in xl.sheet_names:
                                    temp_df = xl.parse(s_name, nrows=2)
                                    clean_cols = [str(c).strip().replace(" ", "_") for c in temp_df.columns]
                                    if "Net_Amount_Paid" in clean_cols or "Net_Amount" in clean_cols:
                                        target_sheet = s_name
                                        break
                                x_df = xl.parse(target_sheet, dtype=str)
                                x_df.columns = [str(c).strip().replace(" ", "_") for c in x_df.columns]

                            if x_df.empty or ("Net_Amount_Paid" not in x_df.columns and "Net_Amount" not in x_df.columns):
                                st.error("Unable to extract wage records from this Form XVII file. Please verify the file format.")
                            else:
                                net_col = "Net_Amount_Paid" if "Net_Amount_Paid" in x_df.columns else "Net_Amount"
                                name_col_guess = "Worker_Name" if "Worker_Name" in x_df.columns else ("Name_of_Workman" if "Name_of_Workman" in x_df.columns else ("Name" if "Name" in x_df.columns else None))
                                if name_col_guess:
                                    x_df = x_df[~x_df[name_col_guess].astype(str).str.upper().str.contains("TOTAL", na=False)].reset_index(drop=True)

                                full_w_all = load_fn("worker_master")
                                resolved_f17_wids = {}
                                ambiguous_f17_rows = []

                                for idx17, xr in x_df.iterrows():
                                    raw_nm_17 = str(xr.get(name_col_guess, "")) if name_col_guess else ""
                                    snapped_wid17, clean_wn17, _ = snap_pdf_row_to_master(raw_nm_17, "", full_w_all)
                                    if name_col_guess:
                                        x_df.at[idx17, name_col_guess] = clean_wn17

                                    appr_d = float(pd.to_numeric(xr.get("Approved_Days") or xr.get("No_of_days_worked") or 0.0, errors="coerce") or 0.0)
                                    wm_hits = full_w_all[full_w_all["Full_Name"].apply(_collapse_name_chars) == _collapse_name_chars(clean_wn17)] if (not full_w_all.empty and "Full_Name" in full_w_all.columns) else pd.DataFrame()
                                    same_in_17 = len(x_df[x_df[name_col_guess].apply(_collapse_name_chars) == _collapse_name_chars(clean_wn17)]) if name_col_guess else 1

                                    if snapped_wid17 and same_in_17 == 1:
                                        resolved_f17_wids[idx17] = snapped_wid17
                                    elif len(wm_hits) > 1 or same_in_17 > 1:
                                        f16_same = f16_month_df[
                                            (f16_month_df["Worker_Name"].apply(_collapse_name_chars) == _collapse_name_chars(clean_wn17)) &
                                            (pd.to_numeric(f16_month_df["Punch_Days_Count"], errors="coerce") == appr_d) &
                                            (f16_month_df["Worker_ID"].astype(str).str.strip() != "")
                                        ]
                                        default_guess_wid = str(f16_same.iloc[0]["Worker_ID"]) if len(f16_same) == 1 else ""
                                        ambiguous_f17_rows.append((idx17, x_df.loc[idx17], wm_hits if not wm_hits.empty else full_w_all, default_guess_wid))
                                    else:
                                        resolved_f17_wids[idx17] = snapped_wid17

                                net_sum = pd.to_numeric(x_df[net_col], errors="coerce").fillna(0).sum()
                                st.info(f"📄 Ready to Import: **{len(x_df)} records** • Net Payable: **₹{net_sum:,.0f}**")

                                if ambiguous_f17_rows:
                                    st.warning(f"⚠️ **Duplicate Name Resolver ({len(ambiguous_f17_rows)} Same-Name Entries):** Confirm exact Worker ID below:")
                                    for idx17, xr, cand_df, def_wid in ambiguous_f17_rows:
                                        opt_map = {"-- Unmapped --": ""}
                                        def_idx = 0
                                        for _, cw in cand_df.iterrows():
                                            f_lbl = f" | S/o W/o: {cw['Father_Husband_Name']}" if str(cw.get("Father_Husband_Name", "")).strip() else ""
                                            ac_lbl = f" | A/C: ...{str(cw.get('Bank_Account_No', ''))[-4:]}" if str(cw.get("Bank_Account_No", "")).strip() else ""
                                            lbl_str = f"{cw['Worker_ID']} — {cw['Full_Name']}{f_lbl}{ac_lbl}"
                                            opt_map[lbl_str] = str(cw["Worker_ID"])
                                            if def_wid and str(cw["Worker_ID"]) == def_wid:
                                                def_idx = len(opt_map) - 1

                                        reg_sl = clean_excel_cell(xr.get("Register_Sl_No", ""))
                                        d_val = float(pd.to_numeric(xr.get("Approved_Days", 0), errors="coerce") or 0)
                                        n_val = float(pd.to_numeric(xr.get(net_col, 0), errors="coerce") or 0)
                                        chosen_17 = st.selectbox(
                                            f"Form XVII Row: **{xr.get(name_col_guess)}** | Reg. Sl. No: **`{reg_sl or 'N/A'}`** | Days: **{d_val:.0f}** | Net Pay: **₹{n_val:,.0f}**",
                                            list(opt_map.keys()),
                                            index=def_idx,
                                            key=f"f17_dup_res_{idx17}"
                                        )
                                        resolved_f17_wids[idx17] = opt_map[chosen_17]

                                unmapped_indices = [idx17 for idx17 in range(len(x_df)) if not resolved_f17_wids.get(idx17, "")]
                                if unmapped_indices and not full_w_all.empty:
                                    st.error(f"🚨 **{len(unmapped_indices)} Form XVII row(s)** did not auto-match Master Register — map directly below:")
                                    all_master_opts = {"-- Leave Unmapped --": ""}
                                    for _, mw in full_w_all.sort_values(by="Full_Name").iterrows():
                                        f_s = f" (S/o W/o {mw['Father_Husband_Name']})" if str(mw.get("Father_Husband_Name", "")).strip() else ""
                                        all_master_opts[f"{mw['Worker_ID']} — {mw['Full_Name']}{f_s}"] = str(mw["Worker_ID"])
                                    for u_idx in unmapped_indices:
                                        ur_row = x_df.loc[u_idx]
                                        u_sel = st.selectbox(
                                            f"Map Form XVII Row: **{ur_row.get(name_col_guess)}** | Days: **{ur_row.get('Approved_Days')}** | Net Pay: **₹{float(pd.to_numeric(ur_row.get(net_col, 0), errors='coerce') or 0):,.0f}**",
                                            list(all_master_opts.keys()),
                                            key=f"f17_unmapped_fix_{u_idx}"
                                        )
                                        resolved_f17_wids[u_idx] = all_master_opts[u_sel]

                                if not f16_month_df.empty:
                                    f17_matched_ids = {v for v in resolved_f17_wids.values() if v}
                                    f17_clean_names = {_collapse_name_chars(v) for v in x_df[name_col_guess].tolist()} if name_col_guess else set()
                                    missing_from_17 = []
                                    for _, r16_chk in f16_month_df.iterrows():
                                        w16_id = str(r16_chk.get("Worker_ID", "")).strip()
                                        w16_nm = normalize_name_key(r16_chk.get("Worker_Name", ""))
                                        w16_days = float(pd.to_numeric(r16_chk.get("Punch_Days_Count", 0), errors="coerce") or 0)
                                        in_17_by_id = (w16_id != "" and w16_id in f17_matched_ids)
                                        in_17_by_nm = (_collapse_name_chars(w16_nm) != "" and _collapse_name_chars(w16_nm) in f17_clean_names)
                                        if not in_17_by_id and not in_17_by_nm:
                                            missing_from_17.append({
                                                "Worker_ID": w16_id or "Unmapped",
                                                "Worker_Name": w16_nm,
                                                "Father_Husband_Name": r16_chk.get("Father_Husband_Name", ""),
                                                "Form_XVI_Days": w16_days
                                            })
                                    if missing_from_17:
                                        st.warning(f"🔎 **In Form XVI but Missing in Form XVII ({len(missing_from_17)} Worker):**")
                                        st.dataframe(pd.DataFrame(missing_from_17), use_container_width=True, hide_index=True)

                                st.dataframe(x_df.head(8), use_container_width=True, hide_index=True)

                                import_mode = st.radio("Import Mode", ["Replace Month Data", "Append / Merge with Existing Month"], horizontal=True)
                                if st.button("Commit Form XVII Compliance Data", type="primary", use_container_width=True):
                                    new_records = []
                                    for idx17, xr in x_df.iterrows():
                                        w_name_raw = normalize_name_key(xr.get("Worker_Name") or xr.get("Name_of_Workman") or xr.get("Name") or "")
                                        if not w_name_raw or "TOTAL" in w_name_raw:
                                            continue
                                        appr_days = float(pd.to_numeric(xr.get("Approved_Days") or xr.get("No_of_days_worked") or 0.0, errors="coerce") or 0.0)
                                        net_paid = float(pd.to_numeric(xr.get("Net_Amount_Paid") or xr.get("Net_Amount") or 0.0, errors="coerce") or 0.0)
                                        if net_paid <= 0:
                                            continue
                                        matched_wid = resolved_f17_wids.get(idx17, "")
                                        reg_sl_v = clean_excel_cell(xr.get("Register_Sl_No", ""))
                                        new_records.append({
                                            "Wages_Period": target_ym, "Worker_ID": matched_wid,
                                            "Worker_Name": w_name_raw, "Register_Sl_No": reg_sl_v,
                                            "Approved_Days": appr_days, "Net_Amount_Paid": net_paid,
                                            "Uploaded_At": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                        })

                                    new_df = pd.DataFrame(new_records)
                                    if import_mode.startswith("Replace"):
                                        if not tata_df.empty and "Wages_Period" in tata_df.columns:
                                            tata_df = tata_df[~tata_df["Wages_Period"].apply(period_matches)]
                                        final_tata = pd.concat([tata_df, new_df], ignore_index=True)
                                    else:
                                        existing_m = tata_df[tata_df["Wages_Period"].apply(period_matches)].copy() if not tata_df.empty and "Wages_Period" in tata_df.columns else pd.DataFrame(columns=TATA_COMPLIANCE_COLS)
                                        other_m = tata_df[~tata_df["Wages_Period"].apply(period_matches)].copy() if not tata_df.empty and "Wages_Period" in tata_df.columns else tata_df.copy()
                                        combined_m = pd.concat([existing_m, new_df], ignore_index=True)
                                        combined_m["Approved_Days"] = pd.to_numeric(combined_m["Approved_Days"], errors="coerce").fillna(0.0)
                                        combined_m["Net_Amount_Paid"] = pd.to_numeric(combined_m["Net_Amount_Paid"], errors="coerce").fillna(0.0)
                                        combined_m["_grp_key"] = combined_m.apply(lambda r: str(r["Worker_ID"]).strip() if str(r["Worker_ID"]).strip() else str(r["Worker_Name"]).strip(), axis=1)
                                        merged_month_df = combined_m.groupby("_grp_key", as_index=False).agg({
                                            "Wages_Period": "first", "Worker_ID": "first", "Worker_Name": "first",
                                            "Register_Sl_No": "first", "Approved_Days": "sum", "Net_Amount_Paid": "sum", "Uploaded_At": "last"
                                        })
                                        final_tata = pd.concat([other_m, merged_month_df[TATA_COMPLIANCE_COLS]], ignore_index=True)

                                    if save_fn("tata_form_xvii", final_tata[TATA_COMPLIANCE_COLS]):
                                        st.success(f"Committed {len(new_records)} records!")
                                        st.rerun()

        # ---------------- TAB 2: PAYROLL, SELECTIVE ARREAR / RECOVERY & FROZEN SNAPSHOT LOCK ----------------
        selected_arrear_records = []
        arrear_boi_batch, arrear_neft_batch = [], []

        with tab_recon:
            if is_cur_month_locked:
                st.error(
                    f"🔒 **{wage_period_str} IS MARKED AS PAID & LOCKED (FROZEN SNAPSHOT ACTIVE)** "
                    f"(Locked by `{lock_info.get('Locked_By', 'Admin')}` on `{lock_info.get('Locked_At', '')}`). "
                    f"Original Paid Snapshot is preserved; review Selective Arrears & Overpayment Recoveries below."
                )
                if is_admin:
                    with st.expander("🔓 Admin Emergency Unlock (Re-open Month to Edit Attendance)", expanded=False):
                        unlock_reason = st.text_input("Reason for Unlocking Month", placeholder="e.g. Attendance correction for worker", key=f"unlock_rsn_{target_ym}").strip()
                        if st.button(f"🔓 Unlock {wage_period_str}", type="secondary", key=f"btn_unlock_{target_ym}"):
                            if not unlock_reason:
                                st.error("Please enter a reason to unlock.")
                            else:
                                lock_df = load_fn("payroll_month_locks")
                                if lock_df is not None and not lock_df.empty and "Wages_Period" in lock_df.columns:
                                    lock_df = lock_df[lock_df["Wages_Period"].astype(str).str.strip() != target_ym].copy()
                                else:
                                    lock_df = pd.DataFrame(columns=PAYROLL_LOCK_COLS)
                                if lock_df.empty:
                                    lock_df = pd.DataFrame([{
                                        "Wages_Period": "UNLOCKED_PLACEHOLDER",
                                        "Status": "UNLOCKED",
                                        "Locked_By": f"{user_display_name} ({current_user})",
                                        "Locked_At": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                        "Form_XVII_Total": 0.0,
                                        "Net_Payout_Total": 0.0,
                                        "Remarks": f"Unlocked {wage_period_str}: {unlock_reason}"
                                    }])
                                if save_fn("payroll_month_locks", lock_df[PAYROLL_LOCK_COLS]):
                                    log_attendance_activity(load_fn, save_fn, target_ym, f"{user_display_name} ({current_user})", "MONTH_UNLOCKED", unlock_reason)
                                    st.success(f"{wage_period_str} unlocked!")
                                    st.rerun()

            if recon_rows:
                recon_df_view = pd.DataFrame(recon_rows)
                k_r1, k_r2, k_r3, k_r4 = st.columns(4)
                k_r1.metric("Form XVII Bank Total", f"₹{recon_df_view['Form XVII Bank (₹)'].sum():,.0f}")
                k_r2.metric("Non-Punch / Top-Up Net", f"₹{recon_df_view['Balance Top-Up / Non-Punch Net (₹)'].sum():,.0f}")
                k_r3.metric("Fuel Allowance Total", f"₹{recon_df_view['Fuel Allw (₹)'].sum():,.0f}")
                k_r4.metric("Advance Adjusted", f"₹{recon_df_view['Adv. Ded. (₹)'].sum():,.0f}")

                st.dataframe(recon_df_view, use_container_width=True, hide_index=True)

                # --- SELECTIVE ARREAR RECONCILIATION TABLE (IN TAB 2) ---
                if arrear_records:
                    st.markdown("---")
                    st.warning(
                        f"💰 **Selective Supplementary / Arrear Reconciliation ({wage_period_str}):** "
                        f"Tick **Pay in Bank?** for employees whose arrear cheque / bank transfer you want to generate in Tab 3 (or mark as Paid once transferred):"
                    )
                    with st.container(border=True):
                        arr_edit_df = pd.DataFrame([
                            {
                                "Pay_in_Bank": True,
                                "Worker ID": r["Worker_ID"],
                                "Name": r["Worker_Name"],
                                "Revised Rate (₹)": r["Base_Rate"],
                                "Already Paid (₹)": r["Already_Paid_Net"],
                                "Revised Net (₹)": r["Net_Payable"],
                                "Arrear Payable (₹)": r["Arrear_Balance_Due"],
                                "Reason": r["Arrear_Reason"]
                            }
                            for r in arrear_records
                        ])
                        edited_arr_df = st.data_editor(
                            arr_edit_df,
                            use_container_width=True,
                            hide_index=True,
                            disabled=["Worker ID", "Name", "Revised Rate (₹)", "Already Paid (₹)", "Revised Net (₹)", "Reason"],
                            column_config={
                                "Pay_in_Bank": st.column_config.CheckboxColumn("Pay in Bank?", default=True),
                                "Arrear Payable (₹)": st.column_config.NumberColumn("Arrear Payable (₹)", min_value=0.0, step=10.0)
                            },
                            key=f"selective_arr_ed_{target_ym}"
                        )

                        selected_arr_wids = set(edited_arr_df[edited_arr_df["Pay_in_Bank"] == True]["Worker ID"].astype(str).tolist())
                        override_arr_amt = dict(zip(edited_arr_df["Worker ID"].astype(str), pd.to_numeric(edited_arr_df["Arrear Payable (₹)"], errors="coerce").fillna(0.0)))

                        for r in arrear_records:
                            if r["Worker_ID"] in selected_arr_wids:
                                r_copy = dict(r)
                                r_copy["Arrear_Balance_Due"] = float(override_arr_amt.get(r["Worker_ID"], r["Arrear_Balance_Due"]))
                                if r_copy["Arrear_Balance_Due"] > 0:
                                    selected_arrear_records.append(r_copy)
                                    if is_valid_bank_for_transfer(r_copy["Bank_Account_No"], r_copy["Bank_IFSC_Code"]):
                                        b_entry = {
                                            "NAME": r_copy["Worker_Name"],
                                            "AMOUNT": r_copy["Arrear_Balance_Due"],
                                            "BENEFICIARY ACCOUNT NO": r_copy["Bank_Account_No"],
                                            "IFSC CODE": r_copy["Bank_IFSC_Code"],
                                            "BANK & BRANCH DETAILS": r_copy["Bank_Branch_Details"]
                                        }
                                        if r_copy["Bank_IFSC_Code"].startswith("BKID"):
                                            arrear_boi_batch.append(b_entry)
                                        else:
                                            arrear_neft_batch.append(b_entry)

                        tot_sel_arr = sum([x["Arrear_Balance_Due"] for x in selected_arrear_records])
                        st.info(
                            f"Selected for Arrear Payout: **{len(selected_arrear_records)} of {len(arrear_records)} employee(s)** • "
                            f"Total Arrear Amount: **₹{tot_sel_arr:,.0f}** → Go to **Tab 3 (Salary Slips & Bank Letters)** to download Arrear Slips & Cheque Letters or mark as Paid."
                        )

                # --- SELECTIVE OVERPAYMENT / CARRY-FORWARD RECOVERY TABLE (IN TAB 2) ---
                if overpaid_records:
                    st.markdown("---")
                    st.error(
                        f"🔻 **Selective Overpayment / Reduced Attendance Recovery ({wage_period_str}):** "
                        f"Tick **Deduct Next Month?** only for employees whose extra paid amount you want to recover in **{next_m_first_dt}** wages:"
                    )
                    with st.container(border=True):
                        op_df_init = pd.DataFrame(overpaid_records)
                        edited_op_df = st.data_editor(
                            op_df_init,
                            use_container_width=True,
                            hide_index=True,
                            disabled=["Worker_ID", "Name", "Division", "Already_Paid (₹)", "Revised_Net (₹)", "Reason", "Status"],
                            column_config={
                                "Deduct_Next_Month": st.column_config.CheckboxColumn("Deduct Next Month?", default=True),
                                "Deduct_Amount (₹)": st.column_config.NumberColumn("Deduct Amount (₹)", min_value=0.0, step=10.0)
                            },
                            key=f"selective_op_ed_{target_ym}"
                        )

                        chosen_op_rows = edited_op_df[
                            (edited_op_df["Deduct_Next_Month"] == True) &
                            (pd.to_numeric(edited_op_df["Deduct_Amount (₹)"], errors="coerce").fillna(0.0) > 0)
                        ]
                        tot_chosen_op = float(pd.to_numeric(chosen_op_rows["Deduct_Amount (₹)"], errors="coerce").fillna(0.0).sum())
                        st.caption(f"Selected to Deduct Next Month: **{len(chosen_op_rows)} of {len(overpaid_records)} employee(s)** • Total Recovery: **₹{tot_chosen_op:,.0f}**")

                        if not chosen_op_rows.empty and is_admin:
                            if st.button(f"💸 Post {len(chosen_op_rows)} Selected Recovery(s) (₹{tot_chosen_op:,.0f}) to Next Month Advance ({next_m_first_dt})", type="primary", key=f"btn_post_op_cf_{target_ym}"):
                                adv_cur_op = load_fn("worker_advances")
                                if adv_cur_op.empty or "Txn_ID" not in adv_cur_op.columns:
                                    adv_cur_op = pd.DataFrame(columns=ADVANCE_LOG_COLS)
                                base_ts_op = int(time.time())
                                new_op_rows = []
                                for idx_op, opr in chosen_op_rows.iterrows():
                                    op_wid_s = str(opr["Worker_ID"]).strip()
                                    adv_cur_op = adv_cur_op[
                                        ~((adv_cur_op["Worker_ID"].astype(str).str.strip() == op_wid_s) & (adv_cur_op["Remarks"].astype(str).str.strip() == overpay_rem_tag))
                                    ].copy()
                                    new_op_rows.append({
                                        "Txn_ID": f"OP-CF-{base_ts_op}-{idx_op + 1}",
                                        "Date": next_m_first_dt,
                                        "Worker_ID": op_wid_s,
                                        "Worker_Name": str(opr["Name"]).strip(),
                                        "Division": str(opr["Division"]).strip(),
                                        "Amount": float(pd.to_numeric(opr["Deduct_Amount (₹)"], errors="coerce") or 0.0),
                                        "Payment_Mode": "Bank Transfer",
                                        "Supervisor": current_user,
                                        "Remarks": overpay_rem_tag
                                    })
                                merged_op_adv = pd.concat([adv_cur_op, pd.DataFrame(new_op_rows)], ignore_index=True)
                                if save_fn("worker_advances", merged_op_adv[ADVANCE_LOG_COLS]):
                                    st.success(f"Posted {len(new_op_rows)} selected recovery entries (₹{tot_chosen_op:,.0f}) to {next_m_first_dt} Carry-Forward Advance Ledger!")
                                    st.rerun()

                # --- SELECTIVE MISMATCH & FULL COMPANY COST RESOLVER ---
                already_posted_excess_wids = set()
                rem_tag_chk = f"Form XVII Compliance Excess ({wage_period_str})"
                if adv_df is not None and not adv_df.empty and "Worker_ID" in adv_df.columns and "Remarks" in adv_df.columns:
                    posted_hits = adv_df[adv_df["Remarks"].astype(str).str.strip() == rem_tag_chk]
                    already_posted_excess_wids = set(posted_hits["Worker_ID"].astype(str).str.strip().tolist())

                epf_cap_cfg = float(stat_cfg.get("EPF_WAGE_CEILING", DEFAULT_EPF_WAGE_CEILING))
                esic_cap_cfg = float(stat_cfg.get("ESIC_WAGE_CEILING", DEFAULT_ESIC_WAGE_CEILING))

                mismatch_candidates = []
                for wid_m, pm in payroll_results.items():
                    f17_d = float(pm.get("Form_XVII_Days", 0.0))
                    f17_n = float(pm.get("Form_XVII_Net", 0.0))
                    tot_att_d = float(pm.get("Total_Days", 0.0))
                    w_rate_m = float(pm.get("Base_Rate", 0.0))
                    if f17_n <= 0:
                        continue

                    if pm["Wage_Type"] == "MONTHLY_FIXED":
                        earned_net = float(pm.get("Gross_Wages", 0.0)) - float(pm.get("PF_Deduction", 0.0)) - float(pm.get("ESIC_Deduction", 0.0))
                        earned_punch_gross = earned_net
                    else:
                        p_g = round(pm["Punch_Days"] * w_rate_m, 0)
                        ot_p = (w_rate_m / 8.0) * pm["OT_Hours"]
                        np_g = round(((pm["Non_Punch_Days"] + pm["Paid_Leave_Days"]) * w_rate_m) + ot_p, 0)
                        pf_d, esic_d = calculate_statutory_pf_esic(p_g, stat_cfg)
                        earned_net = max(0.0, (p_g + np_g) - pf_d - esic_d)
                        earned_punch_gross = p_g

                    net_excess = round(max(0.0, f17_n - earned_net), 0)
                    day_gap = round(f17_d - tot_att_d, 1)

                    if net_excess > 2.0 or day_gap > 0:
                        if pm["Wage_Type"] == "MONTHLY_FIXED":
                            extra_gross = net_excess
                            emp_pf_cost = 0.0
                            emp_esic_cost = 0.0
                        else:
                            extra_days = max(0.0, day_gap)
                            extra_gross = round(extra_days * w_rate_m, 0) if extra_days > 0 else net_excess
                            f17_punch_gross = round(f17_d * w_rate_m, 0)

                            pf_base_after = min(f17_punch_gross, epf_cap_cfg) if epf_cap_cfg > 0 else f17_punch_gross
                            pf_base_before = min(earned_punch_gross, epf_cap_cfg) if epf_cap_cfg > 0 else earned_punch_gross
                            emp_pf_cost = round(max(0.0, pf_base_after - pf_base_before) * 0.13, 0)

                            esic_after = round(f17_punch_gross * 0.0325, 0) if (esic_cap_cfg <= 0 or f17_punch_gross <= esic_cap_cfg) else 0.0
                            esic_before = round(earned_punch_gross * 0.0325, 0) if (esic_cap_cfg <= 0 or earned_punch_gross <= esic_cap_cfg) else 0.0
                            emp_esic_cost = max(0.0, esic_after - esic_before)

                        full_company_cost = round(extra_gross + emp_pf_cost + emp_esic_cost, 0)

                        is_posted_now = (wid_m in already_posted_excess_wids)
                        if is_posted_now:
                            default_act = "✅ Already Posted to Advance Ledger"
                        elif tot_att_d == 0:
                            default_act = "🔄 Sync Attendance to Form XVII (Missing Field Entry)"
                        else:
                            default_act = "💸 Post Full Company Cost to Advance Ledger"

                        mismatch_candidates.append({
                            "Worker_ID": wid_m,
                            "Name": pm["Worker_Name"],
                            "Field_Days": tot_att_d,
                            "Form_XVII_Days": f17_d,
                            "Extra_Gross (₹)": extra_gross,
                            "Emp_PF_ESIC (₹)": emp_pf_cost + emp_esic_cost,
                            "Full_Company_Cost (₹)": full_company_cost,
                            "Action": default_act
                        })

                if st.session_state.get(f"mm_flash_msg_{target_ym}"):
                    st.success(st.session_state.pop(f"mm_flash_msg_{target_ym}"))

                if mismatch_candidates and not is_cur_month_locked and is_admin:
                    st.markdown("---")
                    with st.container(border=True):
                        st.markdown("###### ⚖️ Selective Form XVII Mismatch & Full Company Cost Resolver")
                        st.caption(
                            "**Full Company Cost Recovery:** Recovers Extra Gross Wage + Employer PF (13%) + Employer ESIC (3.25%) into the Advance Ledger "
                            "so the company bears zero statutory loss—or choose **Sync Attendance to Form XVII** if field attendance was missed."
                        )
                        mm_df = pd.DataFrame(mismatch_candidates)
                        edited_mm_df = st.data_editor(
                            mm_df,
                            use_container_width=True,
                            hide_index=True,
                            disabled=["Worker_ID", "Name", "Field_Days", "Form_XVII_Days", "Extra_Gross (₹)", "Emp_PF_ESIC (₹)", "Full_Company_Cost (₹)"],
                            column_config={
                                "Action": st.column_config.SelectboxColumn(
                                    "Action",
                                    options=[
                                        "🔄 Sync Attendance to Form XVII (Missing Field Entry)",
                                        "💸 Post Full Company Cost to Advance Ledger",
                                        "✅ Already Posted to Advance Ledger",
                                        "⏭️ Ignore / Keep As-Is"
                                    ],
                                    required=True
                                )
                            },
                            key=f"mm_resolver_editor_{target_ym}_{len(already_posted_excess_wids)}"
                        )

                        if st.button(f"🚀 Apply Selected Mismatch Actions ({wage_period_str})", type="primary", key=f"btn_apply_mm_{target_ym}"):
                            sync_att_rows = edited_mm_df[edited_mm_df["Action"].str.startswith("🔄")]
                            post_adv_rows = edited_mm_df[edited_mm_df["Action"].str.startswith("💸")]

                            att_synced_cnt = 0
                            adv_posted_cnt = 0
                            adv_posted_tot = 0.0

                            if not sync_att_rows.empty:
                                full_m_cur = load_fn("muster_roll")
                                if full_m_cur.empty or "Date" not in full_m_cur.columns:
                                    full_m_cur = pd.DataFrame(columns=MUSTER_ROLL_COLS)
                                else:
                                    full_m_cur["Date"] = full_m_cur["Date"].apply(_norm_payroll_ymd)

                                new_muster_entries = []
                                w_lookup_all = {str(r["Worker_ID"]).strip(): r for _, r in w_master_full.iterrows()}

                                for _, sr in sync_att_rows.iterrows():
                                    s_wid = str(sr["Worker_ID"]).strip()
                                    target_d_cnt = int(round(float(sr["Form_XVII_Days"])))
                                    if target_d_cnt <= 0 or s_wid not in w_lookup_all:
                                        continue

                                    w_meta = w_lookup_all[s_wid]
                                    w_wo_day = normalize_week_off(w_meta.get("Week_Off_Day", "Sunday"))

                                    f16_w = f16_month_df[f16_month_df["Worker_ID"].astype(str).str.strip() == s_wid]
                                    exact_dates = []
                                    if not f16_w.empty:
                                        for dl in f16_w["Punch_Dates_List"].astype(str):
                                            for d_tok in dl.split(","):
                                                dn = _norm_payroll_ymd(d_tok)
                                                if dn.startswith(target_ym) and dn not in exact_dates:
                                                    exact_dates.append(dn)

                                    if len(exact_dates) < target_d_cnt:
                                        days_in_mo = calendar.monthrange(sel_year, month_num)[1]
                                        for d_i in range(1, days_in_mo + 1):
                                            dt_obj = datetime.date(sel_year, month_num, d_i)
                                            dt_s = dt_obj.strftime("%Y-%m-%d")
                                            if dt_obj.strftime("%A") != w_wo_day and dt_s not in exact_dates:
                                                exact_dates.append(dt_s)
                                            if len(exact_dates) >= target_d_cnt:
                                                break

                                    chosen_dates = sorted(exact_dates[:target_d_cnt])
                                    full_m_cur = full_m_cur[
                                        ~((full_m_cur["Worker_ID"].astype(str).str.strip() == s_wid) & (full_m_cur["Date"].str.startswith(target_ym)))
                                    ].copy()

                                    for dt_fill in chosen_dates:
                                        new_muster_entries.append({
                                            "Date": dt_fill,
                                            "Worker_ID": s_wid,
                                            "Worker_Name": str(w_meta["Full_Name"]),
                                            "Division": str(w_meta["Division"]),
                                            "Attendance": "P",
                                            "OT_Hours": 0.0,
                                            "Duty_Location": "Punch",
                                            "Advance_Amount": 0.0,
                                            "Payment_Mode": "Cash",
                                            "Supervisor": current_user,
                                            "Remarks": "Auto-Filled from Form XVII Compliance"
                                        })
                                    att_synced_cnt += 1

                                if new_muster_entries:
                                    merged_m_save = pd.concat([full_m_cur, pd.DataFrame(new_muster_entries)], ignore_index=True)
                                    save_fn("muster_roll", merged_m_save[MUSTER_ROLL_COLS])

                            if not post_adv_rows.empty:
                                adv_cur_df = load_fn("worker_advances")
                                if adv_cur_df.empty or "Txn_ID" not in adv_cur_df.columns:
                                    adv_cur_df = pd.DataFrame(columns=ADVANCE_LOG_COLS)

                                w_lookup_all = {str(r["Worker_ID"]).strip(): r for _, r in w_master_full.iterrows()}
                                base_ts = int(time.time())
                                new_adv_rows = []

                                for idx_a, ar in post_adv_rows.iterrows():
                                    a_wid = str(ar["Worker_ID"]).strip()
                                    ex_amt = float(pd.to_numeric(ar["Full_Company_Cost (₹)"], errors="coerce") or 0.0)
                                    if ex_amt <= 0 or a_wid not in w_lookup_all:
                                        continue

                                    rem_tag = f"Form XVII Compliance Excess ({wage_period_str})"
                                    adv_cur_df = adv_cur_df[
                                        ~((adv_cur_df["Worker_ID"].astype(str).str.strip() == a_wid) & (adv_cur_df["Remarks"].astype(str).str.strip() == rem_tag))
                                    ].copy()

                                    w_meta = w_lookup_all[a_wid]
                                    new_adv_rows.append({
                                        "Txn_ID": f"F17-EX-{base_ts}-{idx_a + 1}",
                                        "Date": next_m_first_dt,
                                        "Worker_ID": a_wid,
                                        "Worker_Name": str(w_meta["Full_Name"]),
                                        "Division": str(w_meta["Division"]),
                                        "Amount": ex_amt,
                                        "Payment_Mode": "Bank Transfer",
                                        "Supervisor": current_user,
                                        "Remarks": rem_tag
                                    })
                                    adv_posted_cnt += 1
                                    adv_posted_tot += ex_amt

                                if new_adv_rows:
                                    merged_adv_save = pd.concat([adv_cur_df, pd.DataFrame(new_adv_rows)], ignore_index=True)
                                    if not save_fn("worker_advances", merged_adv_save[ADVANCE_LOG_COLS]):
                                        st.error("Failed to save to worker_advances sheet.")
                                        st.stop()

                            if att_synced_cnt > 0 or adv_posted_cnt > 0:
                                st.session_state[f"mm_flash_msg_{target_ym}"] = (
                                    f"Done! Synced attendance for **{att_synced_cnt} worker(s)** and posted **₹{adv_posted_tot:,.0f}** "
                                    f"full company cost across **{adv_posted_cnt} worker(s)** (dated `{next_m_first_dt}`)."
                                )
                                st.rerun()
                            else:
                                st.info("No pending rows selected (rows already posted or set to Ignore).")

                st.markdown("---")
                act_b1, act_b2 = st.columns([1.1, 1.5])
                with act_b1:
                    st.download_button(
                        label=f"📥 Export {wage_period_str} Payroll Sheet (CSV)",
                        data=recon_df_view.to_csv(index=False).encode("utf-8"),
                        file_name=f"M_s_INDU_SAO_Payroll_{wage_period_str}.csv",
                        mime="text/csv",
                        type="secondary",
                        use_container_width=True
                    )
                with act_b2:
                    if not is_cur_month_locked and is_admin:
                        has_prior_paid_snap = bool(existing_period_snap)
                        if has_prior_paid_snap:
                            st.info(f"ℹ️ **Original Paid Snapshot Found ({len(existing_period_snap)} workers):** Choose how to re-lock after your attendance/rate edits:")
                            rl_c1, rl_c2 = st.columns(2)
                            with rl_c1:
                                if st.button("🔒 Re-Lock & Keep Original Paid Snapshot (Generate Arrear / Carry-Fwd)", type="primary", use_container_width=True, key=f"btn_relock_keep_{target_ym}"):
                                    now_lock_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                    lock_df = load_fn("payroll_month_locks")
                                    if lock_df.empty or "Wages_Period" not in lock_df.columns:
                                        lock_df = pd.DataFrame(columns=PAYROLL_LOCK_COLS)
                                    else:
                                        lock_df = lock_df[lock_df["Wages_Period"].astype(str).str.strip() != target_ym].copy()
                                    f17_snap_tot = sum(float(v.get("Form_XVII_Net", 0.0)) for v in existing_period_snap.values())
                                    net_snap_tot = sum(float(v.get("Net_Payable", 0.0)) for v in existing_period_snap.values())
                                    new_lock_row = {
                                        "Wages_Period": target_ym,
                                        "Status": "PAID_LOCKED",
                                        "Locked_By": f"{user_display_name} ({current_user})",
                                        "Locked_At": now_lock_ts,
                                        "Form_XVII_Total": f17_snap_tot,
                                        "Net_Payout_Total": net_snap_tot,
                                        "Remarks": f"Re-Locked Preserving Original Paid Snapshot ({len(existing_period_snap)} workers) for {wage_period_str}"
                                    }
                                    upd_lock_df = pd.concat([lock_df, pd.DataFrame([new_lock_row])], ignore_index=True)
                                    if save_fn("payroll_month_locks", upd_lock_df[PAYROLL_LOCK_COLS]):
                                        log_attendance_activity(load_fn, save_fn, target_ym, f"{user_display_name} ({current_user})", "MONTH_RELOCKED_PRESERVE", f"Preserved original paid snapshot for {wage_period_str}")
                                        st.success(f"🔒 Re-locked {wage_period_str} preserving original paid figures! Review Selective Arrears & Carry-Forward Advances above.")
                                        st.rerun()
                            with rl_c2:
                                btn_lock_label = f"🔄 Overwrite Snapshot & Lock {wage_period_str}"
                                trigger_new_snap_lock = st.button(btn_lock_label, type="secondary", use_container_width=True, key=f"btn_lock_month_{target_ym}")
                        else:
                            trigger_new_snap_lock = st.button(f"🔒 Mark {wage_period_str} as PAID & LOCK (Freeze Snapshot)", type="primary", use_container_width=True, key=f"btn_lock_month_{target_ym}")

                        if trigger_new_snap_lock:
                            all_company_payroll = compute_monthly_payroll_and_advances(
                                w_master_full, muster_df, adv_df, tata_df, sel_year, month_num,
                                stat_cfg, fuel_map, rate_hist_all, wage_rates_all, snaps_cache, False
                            )
                            now_lock_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            snap_rows_to_save = []
                            for s_wid, sp in all_company_payroll.items():
                                if sp["Status"] != "ACTIVE" and sp["Total_Days"] == 0 and sp["Form_XVII_Net"] == 0 and sp["Closing_Carry_Forward"] == 0:
                                    continue
                                snap_rows_to_save.append({
                                    "Wages_Period": target_ym,
                                    "Worker_ID": s_wid,
                                    "Worker_Name": sp["Worker_Name"],
                                    "Father_Husband_Name": sp.get("Father_Husband_Name", ""),
                                    "Division": sp["Division"],
                                    "Designation": sp["Designation"],
                                    "Skill_Category": sp["Skill_Category"],
                                    "Wage_Type": sp["Wage_Type"],
                                    "Base_Rate": float(sp["Base_Rate"]),
                                    "Punch_Days": float(sp["Punch_Days"]),
                                    "Non_Punch_Days": float(sp["Non_Punch_Days"]),
                                    "Paid_Leave_Days": float(sp["Paid_Leave_Days"]),
                                    "OT_Hours": float(sp["OT_Hours"]),
                                    "Form_XVII_Days": float(sp["Form_XVII_Days"]),
                                    "Form_XVII_Net": float(sp["Form_XVII_Net"]),
                                    "Fuel_Allowance": float(sp.get("Fuel_Allowance", 0.0)),
                                    "Gross_Wages": float(sp["Gross_Wages"]),
                                    "PF_Deduction": float(sp["PF_Deduction"]),
                                    "ESIC_Deduction": float(sp["ESIC_Deduction"]),
                                    "Opening_Advance": float(sp["Opening_Advance"]),
                                    "Month_New_Advance": float(sp["Month_New_Advance"]),
                                    "Advance_Deducted": float(sp["Advance_Deducted"]),
                                    "Closing_Carry_Forward": float(sp["Closing_Carry_Forward"]),
                                    "Non_Punch_Net_Pay": float(sp["Non_Punch_Net_Pay"]),
                                    "Net_Payable": float(sp["Net_Payable"]),
                                    "Bank_Account_No": sp["Bank_Account_No"],
                                    "Bank_IFSC_Code": sp["Bank_IFSC_Code"],
                                    "Bank_Branch_Details": sp["Bank_Branch_Details"],
                                    "Locked_At": now_lock_ts
                                })

                            existing_snaps_df = load_fn("payroll_locked_snapshots")
                            if not existing_snaps_df.empty and "Wages_Period" in existing_snaps_df.columns:
                                existing_snaps_df = existing_snaps_df[existing_snaps_df["Wages_Period"].astype(str).str.strip() != target_ym].copy()
                            else:
                                existing_snaps_df = pd.DataFrame(columns=PAYROLL_SNAPSHOT_COLS)
                            final_snaps_df = pd.concat([existing_snaps_df, pd.DataFrame(snap_rows_to_save)], ignore_index=True)
                            save_fn("payroll_locked_snapshots", final_snaps_df[PAYROLL_SNAPSHOT_COLS])

                            lock_df = load_fn("payroll_month_locks")
                            if lock_df.empty or "Wages_Period" not in lock_df.columns:
                                lock_df = pd.DataFrame(columns=PAYROLL_LOCK_COLS)
                            else:
                                lock_df = lock_df[lock_df["Wages_Period"].astype(str).str.strip() != target_ym].copy()

                            f17_tot_v = float(recon_df_view["Form XVII Bank (₹)"].sum())
                            np_tot_v = float(recon_df_view["Balance Top-Up / Non-Punch Net (₹)"].sum())
                            new_lock_row = {
                                "Wages_Period": target_ym,
                                "Status": "PAID_LOCKED",
                                "Locked_By": f"{user_display_name} ({current_user})",
                                "Locked_At": now_lock_ts,
                                "Form_XVII_Total": f17_tot_v,
                                "Net_Payout_Total": f17_tot_v + np_tot_v,
                                "Remarks": f"Marked Paid & Frozen Snapshot ({len(snap_rows_to_save)} workers) for {wage_period_str}"
                            }
                            upd_lock_df = pd.concat([lock_df, pd.DataFrame([new_lock_row])], ignore_index=True)
                            if save_fn("payroll_month_locks", upd_lock_df[PAYROLL_LOCK_COLS]):
                                log_attendance_activity(load_fn, save_fn, target_ym, f"{user_display_name} ({current_user})", "MONTH_PAID_LOCKED", f"Frozen {len(snap_rows_to_save)} workers | F17=₹{f17_tot_v:,.0f}, TopUp=₹{np_tot_v:,.0f}")
                                st.success(f"🔒 {wage_period_str} is now PAID & LOCKED with frozen snapshot!")
                                st.rerun()
            else:
                st.info(f"No attendance or payroll data found for {wage_period_str}.")

        # ---------------- TAB 3: SALARY SLIPS, BANK LETTERS & ARREAR PAYOUTS ----------------
        with tab_payouts:
            if selected_arrear_records:
                tot_sel_arr_p3 = sum([float(r["Arrear_Balance_Due"]) for r in selected_arrear_records])
                st.warning(
                    f"💰 **Supplementary / Arrear Cheque & Slips ({wage_period_str}):** "
                    f"**{len(selected_arrear_records)} selected employee(s)** • Total Arrear Payout: **₹{tot_sel_arr_p3:,.0f}** "
                    f"*(Manage selection in Tab 2 → Selective Arrear Reconciliation)*"
                )
                with st.container(border=True):
                    ar_c1, ar_c2, ar_c3 = st.columns([1.1, 1.1, 1.1])
                    with ar_c1:
                        chq_no_arr = st.text_input("Cheque No (Arrear Payout)", value="238885", key=f"chq_arr_{target_ym}").strip()
                    with ar_c2:
                        chq_dt_arr = st.date_input("Cheque Date", value=datetime.date.today(), format="DD.MM.YYYY", key=f"dt_arr_{target_ym}").strftime("%d.%m.%Y")
                    with ar_c3:
                        if FPDF_AVAILABLE:
                            st.download_button(
                                label=f"🧾 Download Arrear Slips PDF ({len(selected_arrear_records)})",
                                data=generate_compact_salary_slips_pdf(selected_arrear_records, wage_period_str, logo_fn, stat_cfg, is_supplementary=True),
                                file_name=f"M_s_INDU_SAO_Arrear_Slips_{wage_period_str}.pdf",
                                mime="application/pdf", type="primary", use_container_width=True
                            )

                    ab_c1, ab_c2 = st.columns(2)
                    with ab_c1:
                        if arrear_boi_batch and FPDF_AVAILABLE:
                            tot_aboi = sum([x["AMOUNT"] for x in arrear_boi_batch])
                            st.download_button(
                                label=f"📥 Download Arrear BOI Letter ({len(arrear_boi_batch)} Workers • Rs.{tot_aboi:,.0f})",
                                data=generate_bank_authority_letter_pdf("BOI", arrear_boi_batch, chq_no_arr, chq_dt_arr, letterhead_fn, f"SUB: Transfer of Supplementary / Arrear Wages ({wage_period_str}) to below A/C"),
                                file_name=f"Arrear_Balance_BOI_Letter_{wage_period_str}.pdf",
                                mime="application/pdf", type="primary", use_container_width=True
                            )
                    with ab_c2:
                        if arrear_neft_batch and FPDF_AVAILABLE:
                            tot_aneft = sum([x["AMOUNT"] for x in arrear_neft_batch])
                            st.download_button(
                                label=f"📥 Download Arrear NEFT Letter ({len(arrear_neft_batch)} Workers • Rs.{tot_aneft:,.0f})",
                                data=generate_bank_authority_letter_pdf("NEFT", arrear_neft_batch, chq_no_arr, chq_dt_arr, letterhead_fn, f"SUB: NEFT Transfer of Supplementary / Arrear Wages ({wage_period_str}) to below A/C"),
                                file_name=f"Arrear_Balance_NEFT_Letter_{wage_period_str}.pdf",
                                mime="application/pdf", type="primary", use_container_width=True
                            )

                    if is_admin:
                        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
                        if st.button(
                            f"✅ Mark {len(selected_arrear_records)} Selected Arrear(s) as PAID (Clear from Arrear Ledger)",
                            type="secondary",
                            use_container_width=True,
                            key=f"btn_mark_arr_paid_{target_ym}"
                        ):
                            snaps_df_upd = load_fn("payroll_locked_snapshots")
                            if not snaps_df_upd.empty and "Wages_Period" in snaps_df_upd.columns and "Worker_ID" in snaps_df_upd.columns:
                                now_arr_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                paid_wids_log = []
                                for arr_r in selected_arrear_records:
                                    awid = str(arr_r["Worker_ID"]).strip()
                                    live_full = live_recalc_results.get(awid, arr_r)
                                    paid_so_far = float(arr_r.get("Already_Paid_Net", 0.0))
                                    arr_paid_now = float(arr_r.get("Arrear_Balance_Due", 0.0))
                                    new_settled_net = round(paid_so_far + arr_paid_now, 0)
                                    new_np_net = max(0.0, new_settled_net - float(live_full.get("Form_XVII_Net", 0.0)))

                                    mask_s = (
                                        (snaps_df_upd["Wages_Period"].astype(str).str.strip() == target_ym) &
                                        (snaps_df_upd["Worker_ID"].astype(str).str.strip() == awid)
                                    )
                                    snaps_df_upd = safe_update_df_rows(
                                        snaps_df_upd,
                                        mask_s,
                                        {
                                            "Base_Rate": float(live_full.get("Base_Rate", arr_r["Base_Rate"])),
                                            "Punch_Days": float(live_full.get("Punch_Days", arr_r["Punch_Days"])),
                                            "Non_Punch_Days": float(live_full.get("Non_Punch_Days", arr_r["Non_Punch_Days"])),
                                            "Paid_Leave_Days": float(live_full.get("Paid_Leave_Days", arr_r["Paid_Leave_Days"])),
                                            "OT_Hours": float(live_full.get("OT_Hours", arr_r["OT_Hours"])),
                                            "Gross_Wages": float(live_full.get("Gross_Wages", arr_r["Gross_Wages"])),
                                            "PF_Deduction": float(live_full.get("PF_Deduction", arr_r["PF_Deduction"])),
                                            "ESIC_Deduction": float(live_full.get("ESIC_Deduction", arr_r["ESIC_Deduction"])),
                                            "Advance_Deducted": float(live_full.get("Advance_Deducted", arr_r["Advance_Deducted"])),
                                            "Closing_Carry_Forward": float(live_full.get("Closing_Carry_Forward", arr_r["Closing_Carry_Forward"])),
                                            "Non_Punch_Net_Pay": new_np_net,
                                            "Net_Payable": new_settled_net,
                                            "Locked_At": now_arr_ts
                                        }
                                    )
                                    paid_wids_log.append(f"{awid}:Rs.{arr_paid_now:,.0f}")

                                if save_fn("payroll_locked_snapshots", snaps_df_upd[PAYROLL_SNAPSHOT_COLS]):
                                    log_attendance_activity(
                                        load_fn, save_fn, target_ym,
                                        f"{user_display_name} ({current_user})",
                                        "ARREAR_MARKED_PAID",
                                        f"Settled {len(paid_wids_log)} arrear(s) for {wage_period_str}: {', '.join(paid_wids_log)}"
                                    )
                                    st.success(f"✅ Marked {len(selected_arrear_records)} arrear payout(s) (₹{tot_sel_arr_p3:,.0f}) as PAID and cleared from the Arrear Ledger!")
                                    st.rerun()
                st.markdown("---")

            with st.container(border=True):
                st.markdown(f"###### 🧾 Worker Salary Slips (3 Slips per A4 Page • PF {epf_cap_disp} Cap @ {epf_pct_disp} & ESIC {esic_cap_disp} Cap @ {esic_pct_disp} on Punch Only)")
                if salary_slip_records and FPDF_AVAILABLE:
                    slip_options = {f"{r['Worker_ID']} — {r['Worker_Name']} (Net: ₹{r['Net_Payable']:,.0f})": r["Worker_ID"] for r in salary_slip_records}
                    sc_1, sc_2 = st.columns([2.1, 1.1])
                    with sc_1:
                        sel_slip_labels = st.multiselect("Select Employees for Slips", options=list(slip_options.keys()), placeholder="Leave empty for all...", label_visibility="collapsed")
                    with sc_2:
                        chosen_slip_wids = [slip_options[l] for l in sel_slip_labels] if sel_slip_labels else list(slip_options.values())
                        filtered_slips = [r for r in salary_slip_records if r["Worker_ID"] in chosen_slip_wids]
                        st.download_button(
                            label=f"📥 Download Salary Slips PDF ({len(filtered_slips)} Slips)",
                            data=generate_compact_salary_slips_pdf(filtered_slips, wage_period_str, logo_fn, stat_cfg, is_supplementary=False),
                            file_name=f"M_s_INDU_SAO_Salary_Slips_{wage_period_str}.pdf", mime="application/pdf", type="primary", use_container_width=True
                        )

            st.markdown("###### 🏦 Bank Covering Letters — Set 1: Compliance Register Payouts (Alphabetical A–Z)")

            if f17_missing_bank_list:
                tot_missing_17 = sum([x["Form_XVII_Net"] for x in f17_missing_bank_list])
                st.error(
                    f"🚨 **{len(f17_missing_bank_list)} workers** (Total: **₹{tot_missing_17:,.0f}**) have missing/invalid Bank A/C or IFSC:"
                )
                with st.container(border=True):
                    miss_df = pd.DataFrame(f17_missing_bank_list)
                    edited_miss_df = st.data_editor(
                        miss_df,
                        use_container_width=True,
                        hide_index=True,
                        disabled=["Worker_ID", "Full_Name", "Father_Husband_Name", "Form_XVII_Net", "Issue"],
                        key=f"quick_bank_fix_{target_ym}"
                    )
                    if st.button("💾 Save Bank Details & Refresh Bank Letters", type="primary", key=f"btn_save_bank_fix_{target_ym}"):
                        fix_errors = []
                        updates_to_apply = {}
                        latest_wm = load_fn("worker_master")
                        for _, mr in edited_miss_df.iterrows():
                            wid_m = str(mr["Worker_ID"]).strip()
                            acc_m = clean_excel_cell(mr["Bank_Account_No"])
                            ifsc_m = clean_excel_cell(mr["Bank_IFSC_Code"]).upper()
                            br_m = clean_excel_cell(mr["Bank_Branch_Details"]).upper()
                            if acc_m or ifsc_m:
                                c_res, c_errs = validate_and_clean_employee_fields("", "", acc_m, ifsc_m)
                                u_errs = check_employee_uniqueness(c_res, latest_wm, exclude_wid=wid_m)
                                all_f_errs = c_errs + u_errs
                                if all_f_errs:
                                    fix_errors.append(f"{mr['Full_Name']} ({wid_m}): " + "; ".join(all_f_errs))
                                else:
                                    updates_to_apply[wid_m] = (c_res["Bank_Account_No"], c_res["Bank_IFSC_Code"], br_m)

                        if fix_errors:
                            for fe in fix_errors:
                                st.warning(f"❌ {fe}")
                        elif updates_to_apply:
                            for wid_u, (u_acc, u_ifsc, u_br) in updates_to_apply.items():
                                mask_u = latest_wm["Worker_ID"].astype(str) == wid_u
                                latest_wm = safe_update_df_rows(
                                    latest_wm,
                                    mask_u,
                                    {
                                        "Bank_Account_No": u_acc,
                                        "Bank_IFSC_Code": u_ifsc,
                                        "Bank_Branch_Details": u_br
                                    }
                                )
                            if save_fn("worker_master", latest_wm[WORKER_MASTER_COLS]):
                                st.success(f"Updated bank details for {len(updates_to_apply)} workers!")
                                st.rerun()

            p_c1, p_c2 = st.columns(2)
            with p_c1:
                chq_no_17 = st.text_input("Cheque Number (Set 1 Wages)", value="238883", key="bank_chq_no_17").strip()
            with p_c2:
                chq_date_17 = st.date_input("Cheque Date (Set 1 Wages)", value=datetime.date.today(), format="DD.MM.YYYY", key="bank_chq_dt_17").strftime("%d.%m.%Y")

            tot_f17_boi = sum([r["AMOUNT"] for r in f17_boi_batch])
            tot_f17_neft = sum([r["AMOUNT"] for r in f17_neft_batch])

            dl_c1, dl_c2 = st.columns(2)
            with dl_c1:
                if f17_boi_batch and FPDF_AVAILABLE:
                    st.download_button(
                        label=f"📥 Download BOI Wages Letter ({len(f17_boi_batch)} Workers • ₹{tot_f17_boi:,.0f})",
                        data=generate_bank_authority_letter_pdf("BOI", f17_boi_batch, chq_no_17, chq_date_17, letterhead_fn, f"SUB: Transfer of Wages ({wage_period_str}) to below A/C"),
                        file_name=f"BOI_Wages_Transfer_Letter_{wage_period_str}.pdf", mime="application/pdf", type="primary", use_container_width=True
                    )
            with dl_c2:
                if f17_neft_batch and FPDF_AVAILABLE:
                    st.download_button(
                        label=f"📥 Download NEFT Wages Letter ({len(f17_neft_batch)} Workers • ₹{tot_f17_neft:,.0f})",
                        data=generate_bank_authority_letter_pdf("NEFT", f17_neft_batch, chq_no_17, chq_date_17, letterhead_fn, f"SUB: NEFT Transfer of Wages ({wage_period_str}) to below A/C"),
                        file_name=f"NEFT_Wages_Transfer_Letter_{wage_period_str}.pdf", mime="application/pdf", type="primary", use_container_width=True
                    )

            if np_boi_batch or np_neft_batch or np_missing_bank_list:
                st.markdown("---")
                st.markdown("###### 🏦 Bank Covering Letters — Set 2: Internal Non-Punch, Fixed, Fuel & Top-Up Payouts (Alphabetical A–Z)")
                if np_missing_bank_list:
                    st.warning(f"⚠️ **{len(np_missing_bank_list)} Non-Punch / Top-Up workers** have no valid Bank A/C linked and will be paid via **Cash**:")
                    st.dataframe(pd.DataFrame(np_missing_bank_list), use_container_width=True, hide_index=True)

                np_c1, np_c2 = st.columns(2)
                with np_c1:
                    chq_no_np = st.text_input("Cheque Number (Internal Balance Payout)", value="238884", key="bank_chq_no_np").strip()
                with np_c2:
                    chq_date_np = st.date_input("Cheque Date (Internal Balance Payout)", value=datetime.date.today(), format="DD.MM.YYYY", key="bank_chq_dt_np").strftime("%d.%m.%Y")

                tot_np_boi = sum([r["AMOUNT"] for r in np_boi_batch])
                tot_np_neft = sum([r["AMOUNT"] for r in np_neft_batch])

                ndl_c1, ndl_c2 = st.columns(2)
                with ndl_c1:
                    if np_boi_batch and FPDF_AVAILABLE:
                        st.download_button(
                            label=f"📥 Download Non-Punch / Top-Up BOI Letter ({len(np_boi_batch)} Workers • ₹{tot_np_boi:,.0f})",
                            data=generate_bank_authority_letter_pdf("BOI", np_boi_batch, chq_no_np, chq_date_np, letterhead_fn, f"SUB: Transfer of Balance / Non-Punch Wages ({wage_period_str}) to below A/C"),
                            file_name=f"NonPunch_TopUp_BOI_Letter_{wage_period_str}.pdf", mime="application/pdf", type="secondary", use_container_width=True
                        )
                with ndl_c2:
                    if np_neft_batch and FPDF_AVAILABLE:
                        st.download_button(
                            label=f"📥 Download Non-Punch / Top-Up NEFT Letter ({len(np_neft_batch)} Workers • ₹{tot_np_neft:,.0f})",
                            data=generate_bank_authority_letter_pdf("NEFT", np_neft_batch, chq_no_np, chq_date_np, letterhead_fn, f"SUB: NEFT Transfer of Balance / Non-Punch Wages ({wage_period_str}) to below A/C"),
                            file_name=f"NonPunch_TopUp_NEFT_Letter_{wage_period_str}.pdf", mime="application/pdf", type="secondary", use_container_width=True
                        )

        # ---------------- TAB 4: MONTHLY FIXED FUEL ALLOWANCE (PRO-RATA) ----------------
        with tab_fuel:
            st.markdown("###### ⛽ Monthly Fixed Fuel Allowance Setup (Option 1: Pro-Rata by Month Working Days)")
            st.caption("Select employees who receive a fixed monthly fuel allowance (e.g., ₹1,500 or ₹2,000). Payable fuel allowance scales pro-rata with working days present in the month and adds automatically to Salary Slips and Set 2 Bank Letters.")

            active_w_fuel = w_master[w_master["Status"].astype(str).str.upper() == "ACTIVE"].copy() if not w_master.empty else pd.DataFrame()
            if not active_w_fuel.empty:
                fuel_opt_map = {
                    f"{r['Worker_ID']} — {r['Full_Name']} ({r['Division']})": r
                    for _, r in active_w_fuel.iterrows()
                }
                default_fuel_labels = [
                    lbl for lbl, r in fuel_opt_map.items() if str(r["Worker_ID"]).strip() in fuel_map
                ]
                sel_fuel_labels = st.multiselect(
                    "Select Employees for Monthly Fuel Allowance",
                    options=list(fuel_opt_map.keys()),
                    default=default_fuel_labels,
                    key="fuel_allw_multiselect"
                )

                if sel_fuel_labels:
                    fuel_edit_rows = []
                    for lbl in sel_fuel_labels:
                        r = fuel_opt_map[lbl]
                        wid_f = str(r["Worker_ID"]).strip()
                        fuel_edit_rows.append({
                            "Worker_ID": wid_f,
                            "Worker_Name": str(r["Full_Name"]),
                            "Division": str(r["Division"]),
                            "Monthly_Fuel_Allowance": float(fuel_map.get(wid_f, 1500.0))
                        })
                    edited_fuel_df = st.data_editor(
                        pd.DataFrame(fuel_edit_rows),
                        use_container_width=True,
                        hide_index=True,
                        disabled=["Worker_ID", "Worker_Name", "Division"] if is_admin else True,
                        column_config={
                            "Monthly_Fuel_Allowance": st.column_config.NumberColumn("Monthly Fuel Cap (₹)", min_value=0.0, step=100.0)
                        },
                        key="fuel_allw_table_editor"
                    )
                else:
                    edited_fuel_df = pd.DataFrame(columns=["Worker_ID", "Worker_Name", "Division", "Monthly_Fuel_Allowance"])

                if is_admin:
                    if st.button("💾 Save Fuel Allowance List", type="primary", key="btn_save_fuel_allw_list"):
                        existing_fuel_df = load_fn("worker_fuel_allowances")
                        scoped_wids_set = set(active_w_fuel["Worker_ID"].astype(str).str.strip().tolist())
                        if not existing_fuel_df.empty and "Worker_ID" in existing_fuel_df.columns:
                            kept_other_divs = existing_fuel_df[~existing_fuel_df["Worker_ID"].astype(str).str.strip().isin(scoped_wids_set)].copy()
                        else:
                            kept_other_divs = pd.DataFrame(columns=FUEL_ALLOWANCE_COLS)

                        now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        new_fuel_records = []
                        for _, fr in edited_fuel_df.iterrows():
                            amt_f = float(pd.to_numeric(fr.get("Monthly_Fuel_Allowance", 0.0), errors="coerce") or 0.0)
                            if amt_f > 0:
                                new_fuel_records.append({
                                    "Worker_ID": str(fr["Worker_ID"]).strip(),
                                    "Worker_Name": str(fr["Worker_Name"]).strip(),
                                    "Division": str(fr["Division"]).strip(),
                                    "Monthly_Fuel_Allowance": amt_f,
                                    "Updated_By": current_user,
                                    "Updated_At": now_ts
                                })

                        final_fuel_save = pd.concat([kept_other_divs, pd.DataFrame(new_fuel_records)], ignore_index=True)
                        if final_fuel_save.empty:
                            final_fuel_save = pd.DataFrame(columns=FUEL_ALLOWANCE_COLS)
                        if save_fn("worker_fuel_allowances", final_fuel_save[FUEL_ALLOWANCE_COLS]):
                            st.success(f"Saved Fuel Allowance for {len(new_fuel_records)} employee(s)!")
                            st.rerun()
