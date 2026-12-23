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
DEFAULT_ESIC_RATE_PCT = 0.75
DEFAULT_EPS_RATE_PCT = 8.33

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


def _get_epf_config(load_fn):
    cfg = {
        "EPF_WAGE_CEILING": DEFAULT_EPF_WAGE_CEILING,
        "EPF_RATE_PCT": DEFAULT_EPF_RATE_PCT,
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
    st.caption("Auto-map UANs from the EPFO Active Members Excel and generate Form XVII-based ECR `.txt` and Verification Excel `.xlsx` files.")

    w_master = load_fn("worker_master")
    tata_df = load_fn("tata_form_xvii")
    epf_cfg = _get_epf_config(load_fn)

    if w_master is None or w_master.empty or "Worker_ID" not in w_master.columns:
        st.warning("Worker Master Register is empty. Please enroll employees first.")
        return

    if "UAN_No" not in w_master.columns:
        w_master["UAN_No"] = ""

    tab_uan, tab_ecr = st.tabs([
        "1. 📤 Active Employees Excel (UAN Auto-Map)",
        "2. 📄 Form XVII → ECR (.txt) & Verification Excel (.xlsx)"
    ])

    # ---------------- TAB 1: ACTIVE EMPLOYEES EXCEL UAN AUTO-MAP ----------------
    with tab_uan:
        st.markdown("###### Upload Active Employees Excel / CSV (UAN Auto-Map)")
        st.caption("Salutations (`MR.`, `MS.`, `MRS.`, `SMT.`, `SHRI`, `DR.`) are automatically stripped before matching names. All uploaded active members are retained in memory for Tab 2 zero-wage NCP rows.")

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

            active_excel_records = []
            matched_updates = {}
            preview_rows = []
            unmatched_rows = []

            for _, rr in mapped_df.iterrows():
                u_val = re.sub(r"[\s\-]", "", _clean_cell(rr.get("UAN_No", "")))
                raw_excel_name = _clean_cell(rr.get("Full_Name", "")).upper()
                n_val = _norm_name(raw_excel_name)
                f_val = _norm_name(rr.get("Father_Husband_Name", ""))
                wid_in = _clean_cell(rr.get("Worker_ID", "")).upper()

                if not n_val or not u_val:
                    continue

                active_excel_records.append({
                    "UAN": u_val,
                    "MEMBER_NAME": n_val,
                    "FATHER_NAME": f_val
                })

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

                if len(hit) == 1:
                    m_wid = str(hit.iloc[0]["Worker_ID"]).strip()
                    old_uan = _clean_cell(hit.iloc[0].get("UAN_No", ""))
                    matched_updates[m_wid] = u_val
                    preview_rows.append({
                        "Worker_ID": m_wid,
                        "Full_Name": str(hit.iloc[0]["Full_Name"]),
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

            st.session_state["pf_active_excel_list"] = active_excel_records

            manual_resolved = {}
            if unmatched_rows:
                with st.expander(f"⚠️ {len(unmatched_rows)} Duplicate / Unmatched Employees — Map via Dropdown", expanded=True):
                    st.caption("Select the matching Worker ID for duplicate names (or leave as Skip if the member is not in your Master Register; they can still be included in Tab 2 with 0 wages and full NCP days):")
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

            all_to_save = dict(matched_updates)
            all_to_save.update(manual_resolved)

            m1, m2, m3 = st.columns(3)
            m1.metric("Auto-Matched", len(matched_updates))
            m2.metric("Manually Mapped", len(manual_resolved))
            m3.metric("Total in Active Excel", len(active_excel_records))

            if preview_rows:
                preview_df = pd.DataFrame(preview_rows).sort_values(by="Full_Name", key=lambda col: col.str.upper()).reset_index(drop=True)
                with st.expander(f"✅ Auto-Matched Preview ({len(preview_df)} Employees)", expanded=False):
                    st.dataframe(preview_df, use_container_width=True, hide_index=True)

            if all_to_save:
                if st.button(f"💾 Save {len(all_to_save)} UANs to Master Register", type="primary", use_container_width=True):
                    upd_w = _safe_update_uan_in_master(w_master, all_to_save)
                    if save_fn("worker_master", upd_w):
                        st.success(f"Success! Saved UAN numbers for {len(all_to_save)} employees.")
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

        active_excel_list = st.session_state.get("pf_active_excel_list", [])
        include_zero_active = st.checkbox(
            f"Include all remaining Active Excel employees with 0 Wages & full NCP Days ({len(active_excel_list)} loaded from Tab 1)",
            value=bool(active_excel_list),
            disabled=(len(active_excel_list) == 0),
            help="Upload the EPFO Active Employees Excel in Tab 1 first to enable this option."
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

        esic_pct_dec = float(epf_cfg.get("ESIC_RATE_PCT", DEFAULT_ESIC_RATE_PCT)) / 100.0
        ecr_rows = []
        included_uans = set()
        missing_uan_count = 0

        # 1. All Form XVII workers
        for _, xr in f17_sub.iterrows():
            wid = str(xr.get("Worker_ID", "")).strip()
            w_name_17 = _norm_name(xr.get("Worker_Name", ""))
            appr_days = float(pd.to_numeric(xr.get("Approved_Days", 0.0), errors="coerce") or 0.0)
            f17_net = float(pd.to_numeric(xr.get("Net_Amount_Paid", 0.0), errors="coerce") or 0.0)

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

            denom = max(0.5, 1.0 - (ee_pct / 100.0) - esic_pct_dec)
            gross_w = round(f17_net / denom, 0)
            if epf_cap > 0 and gross_w > epf_cap:
                gross_w = round((f17_net + (epf_cap * (ee_pct / 100.0))) / max(0.5, 1.0 - esic_pct_dec), 0)

            epf_w = min(gross_w, epf_cap) if epf_cap > 0 else gross_w
            eps_w = epf_w
            edli_w = epf_w

            ee_share = round(epf_w * (ee_pct / 100.0), 0)
            eps_contrib = round(eps_w * (DEFAULT_EPS_RATE_PCT / 100.0), 0)
            er_diff = max(0.0, ee_share - eps_contrib)
            ncp_days = max(0, int(round(days_in_month - appr_days)))

            ecr_rows.append({
                "Worker_ID": wid or "UNMAPPED",
                "UAN": uan_val,
                "MEMBER_NAME": _norm_name(w_row.get("Full_Name", w_name_17)) if w_row is not None else w_name_17,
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

        # 2. Append remaining EPFO Active Excel members with 0 wages & full NCP days
        zero_added = 0
        if include_zero_active and active_excel_list:
            for item in active_excel_list:
                u_a = _clean_cell(item["UAN"])
                if u_a and u_a not in included_uans:
                    ecr_rows.append({
                        "Worker_ID": "EPFO-ONLY",
                        "UAN": u_a,
                        "MEMBER_NAME": _norm_name(item["MEMBER_NAME"]),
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

        # Sort alphabetically (A-Z) by MEMBER_NAME so 0-wage rows are integrated cleanly
        ecr_df = pd.DataFrame(ecr_rows)[PF_ECR_COLS]
        ecr_df = ecr_df.sort_values(
            by=["MEMBER_NAME", "UAN"],
            key=lambda col: col.astype(str).str.upper()
        ).reset_index(drop=True)

        if missing_uan_count > 0:
            st.warning(f"⚠️ **{missing_uan_count} Form XVII worker(s)** are missing a `UAN`. Please upload or map the Active Employees Excel in Tab 1.")
        if zero_added > 0:
            st.info(f"ℹ️ Added **{zero_added} remaining Active Excel employee(s)** with `0 Wages` and `{days_in_month} NCP Days`, sorted alphabetically (A–Z).")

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
