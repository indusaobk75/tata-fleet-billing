import io
import re
import calendar
import datetime
import pandas as pd
import streamlit as st

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

DEFAULT_EPF_WAGE_CEILING = 25000.0
DEFAULT_EPF_RATE_PCT = 12.0
DEFAULT_ESIC_WAGE_CEILING = 21000.0
DEFAULT_ESIC_RATE_PCT = 0.75
DEFAULT_EPS_RATE_PCT = 8.33

PF_ACTIVE_MEMBERS_COLS = [
    "UAN",
    "EPFO_Member_Name",
    "Father_Name",
    "Mapped_Worker_ID",
    "EPS_Eligible",
    "Updated_At"
]

PF_ECR_COLS = [
    "Worker_ID",
    "UAN",
    "MEMBER_NAME",
    "GROSS_WAGES",
    "EPF_WAGES",
    "EPS_WAGES",
    "EDLI_WAGES",
    "EE_SHARE",
    "EPS_CONTRIBUTION",
    "ER_DIFF",
    "NCP_DAYS",
    "REFUND"
]


def _clean_cell(val):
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


def _strip_salutation(name_str):
    s = re.sub(r"\s+", " ", _clean_cell(name_str).upper()).strip()
    s = re.sub(r"^(MR|MRS|MS|MISS|SMT|SHRI|SRI|DR)\.?\s+", "", s).strip()
    return s


def _norm_name(val):
    return _strip_salutation(val)


def _collapse_name(val):
    return re.sub(r"[^A-Z0-9]", "", _strip_salutation(val))


def _norm_eps_flag(val):
    s = _clean_cell(val).upper()
    if s in ["NO", "N", "FALSE", "0"]:
        return "No"
    return "Yes"


def _num(val):
    try:
        v = float(pd.to_numeric(str(val).replace(",", "").strip(), errors="coerce"))
        return v if pd.notna(v) else 0.0
    except Exception:
        return 0.0


def _get_epf_config(load_fn):
    cfg = {
        "EPF_WAGE_CEILING": DEFAULT_EPF_WAGE_CEILING,
        "EPF_RATE_PCT": DEFAULT_EPF_RATE_PCT,
        "ESIC_WAGE_CEILING": DEFAULT_ESIC_WAGE_CEILING,
        "ESIC_RATE_PCT": DEFAULT_ESIC_RATE_PCT,
    }
    try:
        df = load_fn("statutory_config")
        if df is not None and not df.empty and "Config_Key" in df.columns:
            for _, r in df.iterrows():
                k = str(r.get("Config_Key", "")).strip()
                if k in cfg:
                    v = pd.to_numeric(r.get("Config_Value"), errors="coerce")
                    if pd.notna(v) and float(v) >= 0:
                        cfg[k] = float(v)
    except Exception:
        pass
    return cfg


def _estimate_gross_from_net(f17_net, epf_cap, ee_pct, esic_cap, esic_pct):
    """Reverse-calculates gross wages from Form XVII net, respecting both EPF and ESIC ceilings."""
    if f17_net <= 0:
        return 0.0
    epf_dec = float(ee_pct) / 100.0
    esic_dec = float(esic_pct) / 100.0

    est_g = round(f17_net / max(0.5, 1.0 - epf_dec - esic_dec), 0)
    if epf_cap > 0 and est_g > epf_cap:
        est_g = round((f17_net + (epf_cap * epf_dec)) / max(0.5, 1.0 - esic_dec), 0)

    if esic_cap > 0 and est_g > esic_cap:
        if epf_cap > 0 and f17_net > (epf_cap * (1.0 - epf_dec)):
            est_g = round(f17_net + (epf_cap * epf_dec), 0)
        else:
            est_g = round(f17_net / max(0.5, 1.0 - epf_dec), 0)

    return float(max(0.0, est_g))


def _resolve_gross_and_pf(xr, w_row, epf_cap, ee_pct, esic_cap, esic_pct):
    """
    Priority 1: Direct Gross / Total (or Basic + DA) & P.F. columns from Form XVII.
    Priority 2: Approved_Days * Daily Rate (from Form XVII or Worker Master).
    Priority 3: ESIC-ceiling-aware reverse estimate from Net_Amount_Paid.
    """
    # Priority 1: Direct Form XVII columns
    gross_direct = 0.0
    for col in ["Gross_Wages", "Total_Wages", "Total", "Total_Earnings"]:
        if col in xr and _num(xr.get(col)) > 0:
            gross_direct = _num(xr.get(col))
            break
    if gross_direct <= 0:
        basic_v = _num(xr.get("Basic_Wages", 0))
        da_v = _num(xr.get("Dearness_Allowance", 0))
        if (basic_v + da_v) > 0:
            gross_direct = basic_v + da_v

    pf_direct = 0.0
    for col in ["PF_Deduction", "EPF_Employee", "PF", "EE_SHARE"]:
        if col in xr and _num(xr.get(col)) > 0:
            pf_direct = _num(xr.get(col))
            break

    if gross_direct > 0:
        epf_w = min(gross_direct, epf_cap) if epf_cap > 0 else gross_direct
        ee_share = round(pf_direct, 0) if pf_direct > 0 else round(epf_w * (ee_pct / 100.0), 0)
        return float(round(gross_direct, 0)), float(round(epf_w, 0)), float(ee_share)

    # Priority 2: Approved_Days * Daily Rate
    appr_days = _num(xr.get("Approved_Days", 0))
    daily_rate = _num(xr.get("Daily_Rate", 0)) or _num(xr.get("Base_Rate", 0))
    if daily_rate <= 0 and w_row is not None:
        daily_rate = _num(w_row.get("Base_Rate", 0))

    if appr_days > 0 and daily_rate > 0:
        gross_calc = round(appr_days * daily_rate, 0)
        epf_w = min(gross_calc, epf_cap) if epf_cap > 0 else gross_calc
        ee_share = round(epf_w * (ee_pct / 100.0), 0)
        return float(gross_calc), float(round(epf_w, 0)), float(ee_share)

    # Priority 3: Reverse-estimate from Net_Amount_Paid
    f17_net = _num(xr.get("Net_Amount_Paid", 0))
    gross_est = _estimate_gross_from_net(f17_net, epf_cap, ee_pct, esic_cap, esic_pct)
    epf_w = min(gross_est, epf_cap) if epf_cap > 0 else gross_est
    ee_share = round(epf_w * (ee_pct / 100.0), 0)
    return float(gross_est), float(round(epf_w, 0)), float(ee_share)


def _auto_map_uan_columns(df):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    rename_map = {}
    used = set(df.columns.tolist())

    for col in df.columns:
        c_norm = re.sub(r"[\s\-_\/\.]+", "", str(col).strip().lower())
        target = None
        if c_norm in ["uan", "uanno", "uannumber", "pfuan", "epfuan"]:
            target = "UAN_No"
        elif c_norm in ["membername", "fullname", "name", "employeename", "workername", "nameofmember"]:
            target = "Full_Name"
        elif c_norm in ["fatherhusbandname", "fathername", "husbandname", "fathersname", "fathhusbname", "fhname"]:
            target = "Father_Husband_Name"
        elif c_norm in ["workerid", "empid", "employeecode", "empcode", "id"]:
            target = "Worker_ID"

        if target and target != col and target not in used:
            rename_map[col] = target
            used.add(target)

    return df.rename(columns=rename_map)


def _safe_update_uan_in_master(w_df, uan_updates_dict):
    w_df = w_df.copy()
    if "UAN_No" not in w_df.columns:
        w_df["UAN_No"] = ""
    w_df["UAN_No"] = w_df["UAN_No"].astype(object)
    for wid, uan_v in uan_updates_dict.items():
        mask = w_df["Worker_ID"].astype(str).str.strip() == str(wid).strip()
        w_df.loc[mask, "UAN_No"] = str(uan_v).strip()
    return w_df


def _build_ecr_txt_bytes(ecr_df):
    lines = []
    for _, r in ecr_df.iterrows():
        row_vals = [
            _clean_cell(r["UAN"]),
            _norm_name(r["MEMBER_NAME"]),
            str(int(round(float(r["GROSS_WAGES"])))),
            str(int(round(float(r["EPF_WAGES"])))),
            str(int(round(float(r["EPS_WAGES"])))),
            str(int(round(float(r["EDLI_WAGES"])))),
            str(int(round(float(r["EE_SHARE"])))),
            str(int(round(float(r["EPS_CONTRIBUTION"])))),
            str(int(round(float(r["ER_DIFF"])))),
            str(int(round(float(r["NCP_DAYS"])))),
            str(int(round(float(r["REFUND"]))))
        ]
        lines.append("#~#".join(row_vals))
    return ("\n".join(lines)).encode("utf-8")


def _build_verification_excel_bytes(ecr_df, period_label):
    buf = io.BytesIO()
    export_df = ecr_df[PF_ECR_COLS].copy()

    if not OPENPYXL_AVAILABLE:
        return export_df.to_csv(index=False).encode("utf-8"), "csv"

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        export_df.to_excel(writer, sheet_name=f"PF_ECR_{period_label}"[:31], index=False)
        ws = writer.sheets[f"PF_ECR_{period_label}"[:31]]

        hdr_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        hdr_font = Font(color="FFFFFF", bold=True, size=10)
        tot_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
        tot_font = Font(bold=True, size=10)
        thin = Side(border_style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        for col_idx in range(1, len(PF_ECR_COLS) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

        num_cols = [4, 5, 6, 7, 8, 9, 10, 11, 12]
        last_row = ws.max_row
        for r_idx in range(2, last_row + 1):
            for c_idx in range(1, len(PF_ECR_COLS) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.border = border
                if c_idx == 2:
                    cell.number_format = "@"
                    cell.alignment = Alignment(horizontal="center")
                elif c_idx in num_cols:
                    cell.number_format = "#,##0"
                    cell.alignment = Alignment(horizontal="right")

        tot_row = last_row + 1
        ws.cell(row=tot_row, column=1, value="TOTAL").font = tot_font
        for c_idx in [1, 2, 3]:
            ws.cell(row=tot_row, column=c_idx).fill = tot_fill
        for c_idx in range(1, len(PF_ECR_COLS) + 1):
            ws.cell(row=tot_row, column=c_idx).border = border
            if c_idx in num_cols:
                col_letter = openpyxl.utils.get_column_letter(c_idx)
                c = ws.cell(row=tot_row, column=c_idx, value=f"=SUM({col_letter}2:{col_letter}{last_row})")
                c.fill = tot_fill
                c.font = tot_font
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right")

        col_widths = {
            "A": 12, "B": 16, "C": 28, "D": 14, "E": 13, "F": 13,
            "G": 13, "H": 12, "I": 17, "J": 12, "K": 11, "L": 10
        }
        for col_l, w in col_widths.items():
            ws.column_dimensions[col_l].width = w
        ws.freeze_panes = "A2"

    return buf.getvalue(), "xlsx"


def render_pf_module(load_fn, save_fn, current_user, user_display_name, current_role, allowed_division="All Divisions"):
    st.markdown("#### 🏛️ PF / EPF Compliance & ECR Generator")
    st.caption("Maintain a permanently saved EPFO Active Members directory, manage EPS eligibility, auto-map UANs, and generate Form XVII-based ECR `.txt` and Verification Excel `.xlsx` files.")

    w_master = load_fn("worker_master")
    tata_df = load_fn("tata_form_xvii")
    pf_active_df = load_fn("pf_active_members")
    epf_cfg = _get_epf_config(load_fn)

    if w_master is None or w_master.empty or "Worker_ID" not in w_master.columns:
        st.warning("Worker Master Register is empty. Please enroll employees first.")
        return

    if "UAN_No" not in w_master.columns:
        w_master["UAN_No"] = ""

    if pf_active_df is None or pf_active_df.empty:
        pf_active_df = pd.DataFrame(columns=PF_ACTIVE_MEMBERS_COLS)
    else:
        for col in PF_ACTIVE_MEMBERS_COLS:
            if col not in pf_active_df.columns:
                pf_active_df[col] = "Yes" if col == "EPS_Eligible" else ""
        pf_active_df["EPS_Eligible"] = pf_active_df["EPS_Eligible"].apply(_norm_eps_flag)

    saved_count = len(pf_active_df[pf_active_df["UAN"].astype(str).str.strip() != ""])

    tab_uan, tab_ecr = st.tabs([
        f"1. 📤 EPFO Active Members ({saved_count} Saved)",
        "2. 📄 Form XVII → ECR (.txt) & Verification Excel (.xlsx)"
    ])

    # ---------------- TAB 1: PERMANENT EPFO ACTIVE MEMBERS DIRECTORY ----------------
    with tab_uan:
        st.markdown("###### Upload / Update EPFO Active Members Excel or CSV")
        st.caption("Upload your active members sheet whenever you update the EPFO portal. Existing `EPS_Eligible` settings (`Yes`/`No`) are preserved automatically on re-upload.")

        if saved_count > 0:
            with st.expander(f"📋 View & Edit Saved EPFO Active Members / EPS Eligibility ({saved_count} Records)", expanded=False):
                st.caption("Set **`EPS_Eligible`** to **`No`** for Non-EPS workers (e.g. age 58+ or post-2014 joiners above ₹15,000 joining wage). For `No`, EPS wages and EPS contribution are set to `0` and the full employer share goes to `ER_DIFF`.")
                disp_saved = pf_active_df.sort_values(by="EPFO_Member_Name", key=lambda col: col.astype(str).str.upper()).reset_index(drop=True)
                edited_saved = st.data_editor(
                    disp_saved[PF_ACTIVE_MEMBERS_COLS],
                    use_container_width=True,
                    hide_index=True,
                    disabled=["UAN", "EPFO_Member_Name", "Father_Name", "Mapped_Worker_ID", "Updated_At"],
                    column_config={
                        "EPS_Eligible": st.column_config.SelectboxColumn(
                            "EPS Eligible",
                            options=["Yes", "No"],
                            required=True
                        )
                    },
                    key="pf_saved_eps_editor"
                )
                if st.button("💾 Save EPS Eligibility Changes", type="secondary", key="btn_save_eps_flags"):
                    if save_fn("pf_active_members", edited_saved[PF_ACTIVE_MEMBERS_COLS]):
                        st.success("Updated EPS eligibility settings successfully.")
                        st.rerun()

        up_uan = st.file_uploader("Upload Active Employees Excel / CSV", type=["xlsx", "xls", "csv"], key="pf_uan_excel_up")
        if up_uan:
            try:
                raw_df = pd.read_csv(up_uan, dtype=str) if up_uan.name.lower().endswith(".csv") else pd.ExcelFile(up_uan).parse(0, dtype=str)
                mapped_df = _auto_map_uan_columns(raw_df)
            except Exception as e:
                st.error(f"Error reading file: {e}")
                return

            if "UAN_No" not in mapped_df.columns or "Full_Name" not in mapped_df.columns:
                st.error("Could not find **UAN** and **Name / Member Name** columns. Please check the file headers.")
                st.dataframe(mapped_df.head(5), use_container_width=True)
                return

            existing_eps_by_uan = {
                _clean_cell(r.get("UAN", "")): _norm_eps_flag(r.get("EPS_Eligible", "Yes"))
                for _, r in pf_active_df.iterrows()
                if _clean_cell(r.get("UAN", ""))
            }

            active_records_by_uan = {}
            matched_updates = {}
            preview_rows = []
            unmatched_rows = []
            now_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            for _, rr in mapped_df.iterrows():
                u_val = re.sub(r"[\s\-]", "", _clean_cell(rr.get("UAN_No", "")))
                raw_excel_name = _clean_cell(rr.get("Full_Name", "")).upper()
                n_val = _norm_name(raw_excel_name)
                f_val = _norm_name(rr.get("Father_Husband_Name", ""))
                wid_in = _clean_cell(rr.get("Worker_ID", "")).upper()

                if not n_val or not u_val:
                    continue

                hit = pd.DataFrame()
                if wid_in:
                    hit = w_master[w_master["Worker_ID"].astype(str).str.strip().str.upper() == wid_in]
                if hit.empty:
                    name_hits = w_master[w_master["Full_Name"].apply(_collapse_name) == _collapse_name(n_val)]
                    if len(name_hits) == 1:
                        hit = name_hits
                    elif len(name_hits) > 1 and f_val:
                        f_hits = name_hits[name_hits["Father_Husband_Name"].apply(_collapse_name) == _collapse_name(f_val)]
                        if len(f_hits) == 1:
                            hit = f_hits

                mapped_wid = ""
                if len(hit) == 1:
                    m_wid = str(hit.iloc[0]["Worker_ID"]).strip()
                    old_uan = _clean_cell(hit.iloc[0].get("UAN_No", ""))
                    matched_updates[m_wid] = u_val
                    mapped_wid = m_wid
                    preview_rows.append({
                        "Worker_ID": m_wid,
                        "Worker_Master_Name": str(hit.iloc[0]["Full_Name"]),
                        "EPFO_Member_Name": n_val,
                        "Old_UAN": old_uan or "Blank",
                        "New_UAN": u_val,
                        "Status": "🔄 Update" if old_uan != u_val else "✅ Match"
                    })
                else:
                    unmatched_rows.append({
                        "Name_in_Excel": raw_excel_name,
                        "Clean_Name": n_val,
                        "Father_Name": f_val,
                        "UAN_No": u_val,
                        "Candidates": hit if not hit.empty else w_master
                    })

                active_records_by_uan[u_val] = {
                    "UAN": u_val,
                    "EPFO_Member_Name": n_val,
                    "Father_Name": f_val,
                    "Mapped_Worker_ID": mapped_wid,
                    "EPS_Eligible": existing_eps_by_uan.get(u_val, "Yes"),
                    "Updated_At": now_ts
                }

            manual_resolved = {}
            if unmatched_rows:
                with st.expander(f"⚠️ {len(unmatched_rows)} Duplicate / Unmatched Employees — Map via Dropdown", expanded=True):
                    st.caption("Select the matching Worker ID for duplicate names (or leave as Skip if the member is not in your Master Register; they will still be saved in the EPFO Active Members list for zero-wage NCP rows):")
                    for idx_u, u_item in enumerate(unmatched_rows):
                        cand_df = u_item["Candidates"]
                        opt_map = {"-- Skip / Do Not Map --": ""}
                        for _, cw in cand_df.sort_values(by="Full_Name").iterrows():
                            f_txt = f" | S/o W/o: {cw['Father_Husband_Name']}" if str(cw.get("Father_Husband_Name", "")).strip() else ""
                            ac_txt = f" | A/C: ...{str(cw.get('Bank_Account_No', ''))[-4:]}" if str(cw.get("Bank_Account_No", "")).strip() else ""
                            opt_map[f"{cw['Worker_ID']} — {cw['Full_Name']}{f_txt}{ac_txt}"] = str(cw["Worker_ID"]).strip()

                        sel_lbl = st.selectbox(
                            f"Excel: **{u_item['Name_in_Excel']}** | UAN: `{u_item['UAN_No']}`",
                            options=list(opt_map.keys()),
                            key=f"pf_unmatched_sel_{idx_u}_{u_item['UAN_No']}"
                        )
                        chosen_wid = opt_map[sel_lbl]
                        if chosen_wid:
                            manual_resolved[chosen_wid] = u_item["UAN_No"]
                            if u_item["UAN_No"] in active_records_by_uan:
                                active_records_by_uan[u_item["UAN_No"]]["Mapped_Worker_ID"] = chosen_wid

            all_uan_to_save = dict(matched_updates)
            all_uan_to_save.update(manual_resolved)

            m1, m2, m3 = st.columns(3)
            m1.metric("Auto-Matched", len(matched_updates))
            m2.metric("Manually Mapped", len(manual_resolved))
            m3.metric("Total in Uploaded Excel", len(active_records_by_uan))

            if preview_rows:
                preview_df = pd.DataFrame(preview_rows).sort_values(by="EPFO_Member_Name", key=lambda col: col.str.upper()).reset_index(drop=True)
                with st.expander(f"✅ Auto-Matched Preview ({len(preview_df)} Employees)", expanded=False):
                    st.dataframe(preview_df, use_container_width=True, hide_index=True)

            if active_records_by_uan:
                if st.button(f"💾 Save {len(active_records_by_uan)} Active Members & Map {len(all_uan_to_save)} UANs", type="primary", use_container_width=True):
                    new_active_df = pd.DataFrame(list(active_records_by_uan.values()))[PF_ACTIVE_MEMBERS_COLS]
                    new_active_df = new_active_df.sort_values(by="EPFO_Member_Name", key=lambda col: col.str.upper()).reset_index(drop=True)

                    saved_active = save_fn("pf_active_members", new_active_df)
                    saved_master = True
                    if all_uan_to_save:
                        upd_w = _safe_update_uan_in_master(w_master, all_uan_to_save)
                        saved_master = save_fn("worker_master", upd_w)

                    if saved_active and saved_master:
                        st.success(f"Saved {len(new_active_df)} active members permanently to `pf_active_members` and updated {len(all_uan_to_save)} UAN(s) in `worker_master`.")
                        st.rerun()

    # ---------------- TAB 2: FORM XVII -> ECR .TXT & VERIFICATION EXCEL ----------------
    with tab_ecr:
        c1, c2, c3, c4 = st.columns([1.0, 1.1, 1.0, 1.0])
        with c1:
            sel_yr = st.selectbox("Year", [2025, 2026, 2027], index=1, key="pf_ecr_yr")
        with c2:
            sel_mo = st.selectbox("Month", list(calendar.month_name)[1:], index=datetime.date.today().month - 1, key="pf_ecr_mo")
        with c3:
            epf_cap = st.number_input("EPF/EPS Wage Cap (₹)", min_value=0.0, value=float(epf_cfg["EPF_WAGE_CEILING"]), step=1000.0, key="pf_ecr_cap")
        with c4:
            ee_pct = st.number_input("Employee PF (%)", min_value=0.0, max_value=25.0, value=float(epf_cfg["EPF_RATE_PCT"]), step=0.25, key="pf_ecr_pct")

        include_zero_active = st.checkbox(
            f"Include all remaining saved EPFO Active Members with 0 Wages & full NCP Days ({saved_count} saved in Tab 1)",
            value=(saved_count > 0),
            disabled=(saved_count == 0),
            help="Upload and save the EPFO Active Members Excel once in Tab 1."
        )

        mo_num = list(calendar.month_name).index(sel_mo)
        target_ym = f"{sel_yr}-{mo_num:02d}"
        period_label = f"{sel_mo[:3].upper()}-{sel_yr}"
        days_in_month = calendar.monthrange(sel_yr, mo_num)[1]

        def _p_match(v):
            s = str(v).strip().lower()
            return (target_ym in s) or (period_label.lower() in s) or (f"{sel_mo[:3].lower()}-{str(sel_yr)[-2:]}" in s)

        if tata_df is None or tata_df.empty or "Wages_Period" not in tata_df.columns:
            st.info(f"No Form XVII data found for `{period_label}`. Please upload Form XVII in the Payroll tab first.")
            return

        f17_sub = tata_df[tata_df["Wages_Period"].apply(_p_match)].copy()
        if f17_sub.empty:
            st.warning(f"No saved Form XVII data found for `{period_label}`.")
            return

        w_by_id = {str(r["Worker_ID"]).strip(): r for _, r in w_master.iterrows()}
        w_by_name = {}
        for _, r in w_master.iterrows():
            k = _collapse_name(r.get("Full_Name", ""))
            if k:
                w_by_name.setdefault(k, []).append(r)

        epfo_name_by_uan = {}
        eps_eligible_by_uan = {}
        epfo_active_rows = []
        for _, ar in pf_active_df.iterrows():
            u_a = _clean_cell(ar.get("UAN", ""))
            n_a = _norm_name(ar.get("EPFO_Member_Name", ""))
            e_a = _norm_eps_flag(ar.get("EPS_Eligible", "Yes"))
            if u_a and n_a:
                epfo_name_by_uan[u_a] = n_a
                eps_eligible_by_uan[u_a] = e_a
                epfo_active_rows.append({"UAN": u_a, "EPFO_Member_Name": n_a})

        esic_cap = float(epf_cfg.get("ESIC_WAGE_CEILING", DEFAULT_ESIC_WAGE_CEILING))
        esic_pct = float(epf_cfg.get("ESIC_RATE_PCT", DEFAULT_ESIC_RATE_PCT))

        ecr_rows = []
        included_uans = set()
        missing_uan_count = 0
        non_eps_count = 0

        # 1. All Form XVII workers (3-tier exact Gross/PF resolution)
        for _, xr in f17_sub.iterrows():
            wid = str(xr.get("Worker_ID", "")).strip()
            w_name_17 = _norm_name(xr.get("Worker_Name", ""))
            appr_days = _num(xr.get("Approved_Days", 0.0))

            w_row = w_by_id.get(wid)
            if w_row is None:
                cands = w_by_name.get(_collapse_name(w_name_17), [])
                if len(cands) == 1:
                    w_row = cands[0]
                    wid = str(w_row["Worker_ID"]).strip()

            uan_val = _clean_cell(w_row.get("UAN_No", "")) if w_row is not None else ""
            if uan_val:
                included_uans.add(uan_val)
            else:
                missing_uan_count += 1

            # Strictly prioritize EPFO Active Member Name to prevent portal name-mismatch errors
            if uan_val and uan_val in epfo_name_by_uan:
                member_name_final = epfo_name_by_uan[uan_val]
            elif w_row is not None:
                member_name_final = _norm_name(w_row.get("Full_Name", w_name_17))
            else:
                member_name_final = w_name_17

            gross_w, epf_w, ee_share = _resolve_gross_and_pf(xr, w_row, epf_cap, ee_pct, esic_cap, esic_pct)
            edli_w = epf_w

            is_eps = (eps_eligible_by_uan.get(uan_val, "Yes") == "Yes") if uan_val else True
            if is_eps:
                eps_w = epf_w
                eps_contrib = round(eps_w * (DEFAULT_EPS_RATE_PCT / 100.0), 0)
            else:
                eps_w = 0.0
                eps_contrib = 0.0
                non_eps_count += 1

            er_diff = max(0.0, ee_share - eps_contrib)
            ncp_days = max(0, int(round(days_in_month - appr_days)))

            ecr_rows.append({
                "Worker_ID": wid or "UNMAPPED",
                "UAN": uan_val,
                "MEMBER_NAME": member_name_final,
                "GROSS_WAGES": gross_w,
                "EPF_WAGES": epf_w,
                "EPS_WAGES": eps_w,
                "EDLI_WAGES": edli_w,
                "EE_SHARE": ee_share,
                "EPS_CONTRIBUTION": eps_contrib,
                "ER_DIFF": er_diff,
                "NCP_DAYS": ncp_days,
                "REFUND": 0
            })

        # 2. Append remaining saved EPFO Active Members with 0 wages & full NCP days
        zero_added = 0
        if include_zero_active and epfo_active_rows:
            for item in epfo_active_rows:
                u_a = item["UAN"]
                if u_a and u_a not in included_uans:
                    ecr_rows.append({
                        "Worker_ID": "EPFO-ONLY",
                        "UAN": u_a,
                        "MEMBER_NAME": item["EPFO_Member_Name"],
                        "GROSS_WAGES": 0,
                        "EPF_WAGES": 0,
                        "EPS_WAGES": 0,
                        "EDLI_WAGES": 0,
                        "EE_SHARE": 0,
                        "EPS_CONTRIBUTION": 0,
                        "ER_DIFF": 0,
                        "NCP_DAYS": days_in_month,
                        "REFUND": 0
                    })
                    included_uans.add(u_a)
                    zero_added += 1

        ecr_df = pd.DataFrame(ecr_rows)[PF_ECR_COLS]
        ecr_df = ecr_df.sort_values(
            by=["MEMBER_NAME", "UAN"],
            key=lambda col: col.astype(str).str.upper()
        ).reset_index(drop=True)

        # Pre-export compliance checks
        dup_uans = ecr_df[ecr_df["UAN"].astype(str).str.strip() != ""]
        dup_uans = dup_uans[dup_uans.duplicated(subset=["UAN"], keep=False)]["UAN"].unique().tolist()

        if missing_uan_count > 0:
            st.warning(f"⚠️ **{missing_uan_count} Form XVII worker(s)** have a blank `UAN`. Map them in Tab 1 before uploading to the EPFO portal.")
        if dup_uans:
            st.error(f"🚫 **Duplicate UAN detected in ECR:** `{', '.join(dup_uans[:10])}`. Resolve duplicate mappings in Tab 1 before filing.")
        if non_eps_count > 0:
            st.info(f"ℹ️ **{non_eps_count} worker(s)** marked as **Non-EPS** (`EPS_Eligible = No`): EPS wages/contribution set to `0`, full employer share routed to `ER_DIFF`.")
        if zero_added > 0:
            st.info(f"ℹ️ Added **{zero_added} remaining saved EPFO Active Member(s)** with `0 Wages` and `{days_in_month} NCP Days`, sorted alphabetically (A–Z).")

        # Quick reconciliation KPIs
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total ECR Members", len(ecr_df))
        k2.metric("Total Gross Wages", f"₹{ecr_df['GROSS_WAGES'].sum():,.0f}")
        k3.metric("Total EE Share (12%)", f"₹{ecr_df['EE_SHARE'].sum():,.0f}")
        k4.metric("Total EPS + ER Diff", f"₹{(ecr_df['EPS_CONTRIBUTION'].sum() + ecr_df['ER_DIFF'].sum()):,.0f}")

        st.dataframe(ecr_df, use_container_width=True, hide_index=True)

        dl1, dl2 = st.columns(2)
        with dl1:
            txt_bytes = _build_ecr_txt_bytes(ecr_df)
            st.download_button(
                label=f"📥 Download EPFO ECR Text File ({period_label} • {len(ecr_df)} Rows • .txt)",
                data=txt_bytes,
                file_name=f"ECR_{period_label}.txt",
                mime="text/plain",
                type="primary",
                use_container_width=True
            )
        with dl2:
            xl_bytes, xl_ext = _build_verification_excel_bytes(ecr_df, period_label)
            xl_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if xl_ext == "xlsx" else "text/csv"
            st.download_button(
                label=f"📥 Download PF Verification Excel ({period_label} • .{xl_ext})",
                data=xl_bytes,
                file_name=f"PF_Verification_{period_label}.{xl_ext}",
                mime=xl_mime,
                type="secondary",
                use_container_width=True
            )
