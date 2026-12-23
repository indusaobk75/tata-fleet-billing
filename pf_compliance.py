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

DEFAULT_EPF_WAGE_CEILING = 15000.0
DEFAULT_EPF_RATE_PCT = 12.0
DEFAULT_EPS_RATE_PCT = 8.33
DEFAULT_EPS_CAP = 15000.0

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


def _norm_name(val):
    return re.sub(r"\s+", " ", _clean_cell(val).upper())


def _collapse_name(val):
    return re.sub(r"[^A-Z0-9]", "", _norm_name(val))


def _get_epf_config(load_fn):
    cfg = {
        "EPF_WAGE_CEILING": DEFAULT_EPF_WAGE_CEILING,
        "EPF_RATE_PCT": DEFAULT_EPF_RATE_PCT,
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
    """uan_updates_dict: {Worker_ID: UAN_No}"""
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
        ws.cell(row=tot_row, column=1).fill = tot_fill
        ws.cell(row=tot_row, column=2).fill = tot_fill
        ws.cell(row=tot_row, column=3).fill = tot_fill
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
    st.caption("Active Employees Excel se UAN Auto-Map karein aur Form XVII se direct EPFO ECR `.txt` + Verification Excel `.xlsx` generate karein.")

    w_master = load_fn("worker_master")
    tata_df = load_fn("tata_form_xvii")
    epf_cfg = _get_epf_config(load_fn)

    if w_master is None or w_master.empty or "Worker_ID" not in w_master.columns:
        st.warning("Worker Master Register khali hai. Pehle employees enroll karein.")
        return

    if "UAN_No" not in w_master.columns:
        w_master["UAN_No"] = ""

    tab_uan, tab_ecr = st.tabs([
        "1. 📤 Active Employees Excel (UAN Auto-Map)",
        "2. 📄 Form XVII → ECR (.txt) & Verification Excel (.xlsx)"
    ])

    # ---------------- TAB 1: ACTIVE EMPLOYEES EXCEL UAN AUTO-MAP ----------------
    with tab_uan:
        st.markdown("###### Active Employees Excel / CSV Upload karein (UAN Auto-Map)")
        st.caption("Jab bhi naya active employee Excel aaye, yahan upload karein. System `UAN`, `Name`, aur `Father/Husband Name` ko auto-detect karke `worker_master` mein update kar dega.")

        up_uan = st.file_uploader("Upload Active Employees Excel / CSV", type=["xlsx", "xls", "csv"], key="pf_uan_excel_up")
        if up_uan:
            try:
                raw_df = pd.read_csv(up_uan, dtype=str) if up_uan.name.lower().endswith(".csv") else pd.ExcelFile(up_uan).parse(0, dtype=str)
                mapped_df = _auto_map_uan_columns(raw_df)
            except Exception as e:
                st.error(f"File read karne mein error: {e}")
                return

            if "UAN_No" not in mapped_df.columns or "Full_Name" not in mapped_df.columns:
                st.error("File mein **UAN** aur **Name / Member Name** column nahi mila. Kripya headers check karein.")
                st.dataframe(mapped_df.head(5), use_container_width=True)
                return

            matched_updates = {}
            preview_rows = []
            unmatched_rows = []

            for _, rr in mapped_df.iterrows():
                u_val = re.sub(r"[\s\-]", "", _clean_cell(rr.get("UAN_No", "")))
                n_val = _norm_name(rr.get("Full_Name", ""))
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

                if len(hit) == 1:
                    m_wid = str(hit.iloc[0]["Worker_ID"]).strip()
                    old_uan = _clean_cell(hit.iloc[0].get("UAN_No", ""))
                    matched_updates[m_wid] = u_val
                    preview_rows.append({
                        "Worker_ID": m_wid,
                        "Full_Name": str(hit.iloc[0]["Full_Name"]),
                        "Old_UAN": old_uan or "Blank",
                        "New_UAN": u_val,
                        "Status": "🔄 Update" if old_uan != u_val else "✅ Same"
                    })
                else:
                    unmatched_rows.append({
                        "Name_in_Excel": n_val,
                        "Father_Name": f_val,
                        "UAN_No": u_val
                    })

            m1, m2, m3 = st.columns(3)
            m1.metric("Auto-Matched", len(matched_updates))
            m2.metric("To Update (New/Changed)", len([x for x in preview_rows if x["Status"].startswith("🔄")]))
            m3.metric("Unmatched Rows", len(unmatched_rows))

            if preview_rows:
                st.dataframe(pd.DataFrame(preview_rows), use_container_width=True, hide_index=True)
                if st.button(f"💾 Save {len(matched_updates)} UANs to Master Register", type="primary", use_container_width=True):
                    upd_w = _safe_update_uan_in_master(w_master, matched_updates)
                    if save_fn("worker_master", upd_w):
                        st.success(f"Done! {len(matched_updates)} employees ke UAN auto-map aur save ho gaye.")
                        st.rerun()

            if unmatched_rows:
                with st.expander(f"⚠️ {len(unmatched_rows)} Unmatched Employees Dekhein", expanded=True):
                    st.dataframe(pd.DataFrame(unmatched_rows), use_container_width=True, hide_index=True)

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

        mo_num = list(calendar.month_name).index(sel_mo)
        target_ym = f"{sel_yr}-{mo_num:02d}"
        period_label = f"{sel_mo[:3].upper()}-{sel_yr}"
        days_in_month = calendar.monthrange(sel_yr, mo_num)[1]

        def _p_match(v):
            s = str(v).strip().lower()
            return (target_ym in s) or (period_label.lower() in s) or (f"{sel_mo[:3].lower()}-{str(sel_yr)[-2:]}" in s)

        if tata_df is None or tata_df.empty or "Wages_Period" not in tata_df.columns:
            st.info(f"Form XVII data `{period_label}` ke liye nahi mila. Pehle Payroll tab mein Form XVII upload karein.")
            return

        f17_sub = tata_df[tata_df["Wages_Period"].apply(_p_match)].copy()
        if f17_sub.empty:
            st.warning(f"`{period_label}` ke liye Form XVII data saved nahi hai.")
            return

        w_by_id = {str(r["Worker_ID"]).strip(): r for _, r in w_master.iterrows()}
        w_by_name = {}
        for _, r in w_master.iterrows():
            k = _collapse_name(r.get("Full_Name", ""))
            if k:
                w_by_name.setdefault(k, []).append(r)

        ecr_rows = []
        missing_uan_count = 0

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
            if not uan_val:
                missing_uan_count += 1

            # Estimate gross from Form XVII Net (standard ~12.75% EE deduction)
            denom = max(0.5, 1.0 - (ee_pct / 100.0) - 0.0075)
            gross_w = round(f17_net / denom, 0)
            if epf_cap > 0 and gross_w > epf_cap:
                gross_w = round((f17_net + (epf_cap * (ee_pct / 100.0))) / max(0.5, 1.0 - 0.0075), 0)

            epf_w = min(gross_w, epf_cap) if epf_cap > 0 else gross_w
            eps_w = min(epf_w, DEFAULT_EPS_CAP)
            edli_w = eps_w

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

        ecr_df = pd.DataFrame(ecr_rows)[PF_ECR_COLS]

        if missing_uan_count > 0:
            st.warning(f"⚠️ **{missing_uan_count} workers** ka `UAN` missing hai — Tab 1 mein Active Employees Excel upload karein ya neeche table mein check karein.")

        st.dataframe(ecr_df, use_container_width=True, hide_index=True)

        dl1, dl2 = st.columns(2)
        with dl1:
            txt_bytes = _build_ecr_txt_bytes(ecr_df)
            st.download_button(
                label=f"📥 Download EPFO ECR Text File ({period_label} • .txt)",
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
