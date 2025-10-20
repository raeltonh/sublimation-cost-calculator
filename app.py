# app.py
# Run: python -m streamlit run app.py

import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from io import BytesIO
from datetime import datetime

# ========================
# Page Configuration
# ========================
st.set_page_config(page_title="📊 Sublimation Cost Calculator", layout="wide")
st.title("📊 Sublimation Cost Calculator")

# ========================
# CSS: smaller KPI numbers
# ========================
st.markdown("""
<style>
/* Main value in KPIs */
div[data-testid="stMetricValue"] {
  font-size: 1.35rem;   /* adjust here if you want smaller/bigger */
  line-height: 1.2;
}
/* KPI label */
div[data-testid="stMetricLabel"] {
  font-size: 0.95rem;
  line-height: 1.2;
}
/* Delta text */
div[data-testid="stMetricDelta"] {
  font-size: 0.95rem;
  line-height: 1.2;
}
</style>
""", unsafe_allow_html=True)

# ---------- Formatting helpers ----------
def fmt_num_en(x, decimals=2):
    try:
        return f"{float(x):,.{decimals}f}"
    except Exception:
        return str(x)

def fmt_int_en(x):
    try:
        return f"{int(round(float(x))):,d}"
    except Exception:
        return str(x)

def fmt_usd(x, decimals=2):
    return f"USD {fmt_num_en(x, decimals)}"

def label_usd_per_m(x):
    return f"{fmt_usd(x)} /m"

def fmt_months(x, decimals=1):
    return f"{fmt_num_en(x, decimals)} mo"

# ---------- Display options ----------
options_container = st.container()
with options_container:
    opt_col1, opt_col2 = st.columns([3, 2])
    with opt_col1:
        kpi_cols = st.selectbox("KPI columns per row", [3, 4], index=1)
    with opt_col2:
        dark_charts = st.toggle("Dark charts", value=False)
    st.caption("Ajuste rapidamente a visualização da página sem abrir o menu lateral.")
plotly_template = "plotly_dark" if dark_charts else "plotly"

# =========================
# 1) Production Parameters
# =========================
st.header("1️⃣ Production Parameters & Capacity")
col1, col2, col3 = st.columns(3)
with col1:
    width = st.number_input("Print width (m)", 0.1, 10.0, 1.6, step=0.01, help="Material usable width.")
    speed1 = st.number_input("Speed 1 pass (m/h)", 0.0, 2000.0, 400.0)
    speed2 = st.number_input("Speed 2 passes (m/h)", 0.0, 2000.0, 200.0)
    calender_speed_mpm = st.number_input(
        "Calender speed (m/min)",
        0.1, 60.0, 4.5, step=0.1,
        help="Nominal web speed through the calender. Default 4.5 m/min."
    )
    calender_speed_mph = calender_speed_mpm * 60.0

with col2:
    usage1 = st.slider("Usage 1 pass (%)", 0, 100, 50)
    usage2 = 100 - usage1
    st.write(f"Usage 2 passes: **{usage2}%**")

    shifts_per_day = st.number_input("Shifts per day", 1, 4, 1, step=1)
    hours_per_shift = st.number_input("Hours per shift", 1, 12, 8, step=1)
    hours_day = shifts_per_day * hours_per_shift
    st.write(f"Total hours/day: **{hours_day}**")

    days_month = st.number_input("Operating days/month", 1, 31, 24)
    total_hours_month = float(hours_day) * float(days_month)

    downtime_h = st.number_input(
        "Downtime hours per month",
        min_value=0.0, max_value=total_hours_month, value=0.0, step=0.1,
        help="Total hours/month when the machine is NOT producing."
    )

with col3:
    avg_speed = speed1 * usage1/100 + speed2 * usage2/100
    productive_hours = max(0.0, total_hours_month - downtime_h)

prod_month_printer = avg_speed * productive_hours

machine_kw = 60.0  # will be overwritten by energy inputs later
advanced_prod_note = []
replacement_monthly_cost = 0.0
downtime_extra = 0.0
machines_df = None

with st.expander("⚙️ Advanced Production Setup", expanded=False):
    use_multi = st.toggle("Use multiple machines", value=False, help="Enable to model more than one production line.")
    if use_multi:
        default_machines = pd.DataFrame([
            {
                "Machine": "Printer A",
                "Width (m)": width,
                "Speed 1 pass (m/h)": speed1,
                "Speed 2 passes (m/h)": speed2,
                "Usage 1 pass (%)": usage1,
                "Usage 2 passes (%)": usage2,
                "Shifts/day": shifts_per_day,
                "Hours/shift": hours_per_shift,
                "Days/month": days_month,
                "Planned downtime (h)": downtime_h,
                "Maintenance (h)": 0.0,
                "Machine kW": 60.0
            }
        ])
        machines_df = st.data_editor(
            default_machines,
            num_rows="dynamic",
            key="machines_editor"
        )
        if not machines_df.empty:
            totals = {
                "prod": 0.0,
                "prod_hours": 0.0,
                "total_hours": 0.0,
                "downtime": 0.0,
                "width_weighted": 0.0,
                "speed1_weighted": 0.0,
                "speed2_weighted": 0.0,
                "usage1_weighted": 0.0,
                "usage2_weighted": 0.0,
                "shifts_weighted": 0.0,
                "hours_shift_weighted": 0.0,
                "days_weighted": 0.0,
                "machine_kw_weighted": 0.0
            }
            for _, row in machines_df.iterrows():
                usage1_i = float(row.get("Usage 1 pass (%)", 0)) / 100
                usage2_i = float(row.get("Usage 2 passes (%)", 0)) / 100
                speed1_i = float(row.get("Speed 1 pass (m/h)", 0))
                speed2_i = float(row.get("Speed 2 passes (m/h)", 0))
                avg_speed_i = speed1_i * usage1_i + speed2_i * usage2_i
                shifts_day_i = float(row.get("Shifts/day", 0))
                hours_shift_i = float(row.get("Hours/shift", 0))
                days_month_i = float(row.get("Days/month", days_month))
                total_hours_i = shifts_day_i * hours_shift_i * days_month_i
                downtime_i = float(row.get("Planned downtime (h)", 0)) + float(row.get("Maintenance (h)", 0))
                productive_hours_i = max(0.0, total_hours_i - downtime_i)
                prod_month_i = avg_speed_i * productive_hours_i

                totals["prod"] += prod_month_i
                totals["prod_hours"] += productive_hours_i
                totals["total_hours"] += total_hours_i
                totals["downtime"] += downtime_i
                totals["width_weighted"] += prod_month_i * float(row.get("Width (m)", width))
                totals["speed1_weighted"] += productive_hours_i * speed1_i
                totals["speed2_weighted"] += productive_hours_i * speed2_i
                totals["usage1_weighted"] += productive_hours_i * usage1_i
                totals["usage2_weighted"] += productive_hours_i * usage2_i
                totals["shifts_weighted"] += productive_hours_i * shifts_day_i
                totals["hours_shift_weighted"] += productive_hours_i * hours_shift_i
                totals["days_weighted"] += productive_hours_i * days_month_i
                totals["machine_kw_weighted"] += productive_hours_i * float(row.get("Machine kW", machine_kw))

            if totals["prod"] > 0:
                width = totals["width_weighted"] / totals["prod"]
            if totals["prod_hours"] > 0:
                avg_speed = totals["prod"] / totals["prod_hours"]
                speed1 = totals["speed1_weighted"] / totals["prod_hours"]
                speed2 = totals["speed2_weighted"] / totals["prod_hours"]
                usage1 = totals["usage1_weighted"] / totals["prod_hours"] * 100
                usage2 = totals["usage2_weighted"] / totals["prod_hours"] * 100
                shifts_per_day = totals["shifts_weighted"] / totals["prod_hours"] if totals["prod_hours"] else shifts_per_day
                hours_per_shift = totals["hours_shift_weighted"] / totals["prod_hours"] if totals["prod_hours"] else hours_per_shift
                days_month = totals["days_weighted"] / totals["prod_hours"] if totals["prod_hours"] else days_month
                machine_kw = totals["machine_kw_weighted"] / totals["prod_hours"]

            productive_hours = totals["prod_hours"]
            total_hours_month = totals["total_hours"]
            downtime_h = totals["downtime"]
            prod_month_printer = totals["prod"]

            summary_df = machines_df.copy()
            summary_df["Avg speed (m/h)"] = (
                summary_df["Speed 1 pass (m/h)"] * summary_df["Usage 1 pass (%)"]/100 +
                summary_df["Speed 2 passes (m/h)"] * summary_df["Usage 2 passes (%)"]/100
            )
            summary_df["Total hours"] = summary_df["Shifts/day"] * summary_df["Hours/shift"] * summary_df["Days/month"]
            summary_df["Downtime (h)"] = summary_df["Planned downtime (h)"] + summary_df["Maintenance (h)"]
            summary_df["Productive hours"] = summary_df["Total hours"] - summary_df["Downtime (h)"]
            summary_df["Production (m)"] = summary_df["Avg speed (m/h)"] * summary_df["Productive hours"]
            summary_df["Machine kW"] = summary_df.get("Machine kW", 0.0)
            st.dataframe(summary_df[[
                "Machine", "Width (m)", "Avg speed (m/h)", "Productive hours", "Production (m)"
            ]], use_container_width=True, hide_index=True)
            st.session_state["machines_summary"] = summary_df[[
                "Machine", "Productive hours", "Production (m)", "Avg speed (m/h)", "Machine kW"
            ]]

    eff_col1, eff_col2 = st.columns(2)
    with eff_col1:
        printer_efficiency = st.slider(
            "Printer operational efficiency (%)",
            0, 110, 100,
            help="Expected uptime or productivity relative to the printer's nominal capacity."
        )
    with eff_col2:
        calender_efficiency = st.slider(
            "Calender operational efficiency (%)",
            0, 110, 100,
            help="Expected uptime or productivity relative to the calender's nominal capacity."
        )

    effective_efficiency = min(printer_efficiency, calender_efficiency)
    scale_factor = effective_efficiency / 100 if effective_efficiency is not None else 1.0

    if effective_efficiency != 100:
        productive_hours *= scale_factor
        downtime_h = max(0.0, total_hours_month - productive_hours)

    if printer_efficiency != 100 or calender_efficiency != 100:
        advanced_prod_note.append(
            "Efficiency inputs ⇒ "
            f"Printer **{printer_efficiency}%**, Calender **{calender_efficiency}%** "
            f"(applied bottleneck **{effective_efficiency}%**)."
        )

    with st.expander("➕ Planned maintenance & replacement cycles", expanded=False):
        default_rep = pd.DataFrame([
            {"Component": "Print head", "Cost (USD)": 2500.0, "Interval (months)": 12, "Downtime (h)": 6.0},
            {"Component": "Heater drum", "Cost (USD)": 1500.0, "Interval (months)": 18, "Downtime (h)": 4.0}
        ])
        rep_df = st.data_editor(default_rep, num_rows="dynamic", key="replacement_editor")
        if not rep_df.empty:
            rep_df = rep_df.replace({np.nan: 0})
            rep_df["Monthly cost (USD)"] = rep_df.apply(
                lambda r: (float(r["Cost (USD)"]) / float(r["Interval (months)"])) if float(r["Interval (months)"] or 0) > 0 else 0,
                axis=1
            )
            rep_df["Monthly downtime (h)"] = rep_df.apply(
                lambda r: (float(r["Downtime (h)"]) / float(r["Interval (months)"])) if float(r["Interval (months)"] or 0) > 0 else 0,
                axis=1
            )
            replacement_monthly_cost = rep_df["Monthly cost (USD)"].sum()
            downtime_extra = rep_df["Monthly downtime (h)"].sum()
            downtime_h += downtime_extra
            productive_hours = max(0.0, total_hours_month - downtime_h)
            st.dataframe(
                rep_df[["Component", "Monthly cost (USD)", "Monthly downtime (h)"]],
                use_container_width=True,
                hide_index=True
            )
            advanced_prod_note.append(
                f"Replacements add **USD {fmt_num_en(replacement_monthly_cost)} /mo** and **{fmt_num_en(downtime_extra,1)} h/mo** downtime."
            )

prod_month_printer = avg_speed * productive_hours
calender_prod_month = calender_speed_mph * productive_hours
prod_month = min(prod_month_printer, calender_prod_month)
prod_year = prod_month * 12

if machines_df is not None and not machines_df.empty:
    advanced_prod_note.append(
        f"Multi-machine setup ⇒ printer capacity **{fmt_int_en(prod_month_printer)} m/mo** "
        f"with weighted width **{fmt_num_en(width,2)} m**."
    )

if productive_hours > 0:
    if calender_prod_month < prod_month_printer:
        advanced_prod_note.append(
            f"Calender speed limits output to **{fmt_int_en(prod_month)} m/mo** "
            f"(printer capacity {fmt_int_en(prod_month_printer)} m/mo)."
        )
    else:
        advanced_prod_note.append(
            f"Calender capacity **{fmt_int_en(calender_prod_month)} m/mo** keeps pace with printing."
        )

with col3:
    st.subheader("📈 Estimated Capacity")
    st.write(f"Printer capacity (after downtime): **{fmt_int_en(prod_month_printer)} m/mo**")
    st.write(f"Calender capacity (after downtime): **{fmt_int_en(calender_prod_month)} m/mo**")
    st.write(f"Monthly production (bottleneck): **{fmt_int_en(prod_month)} m**")
    st.write(f"Annual production: **{fmt_int_en(prod_year)} m**")
    if downtime_h > 0:
        lost_printer = avg_speed * downtime_h
        lost_calender = calender_speed_mph * downtime_h
        st.warning(
            "Downtime **{hours} h/mo** reduces ~**{lost_p} m/mo** (printer) and "
            "**{lost_c} m/mo** (calender).".format(
                hours=fmt_num_en(downtime_h, 1),
                lost_p=fmt_int_en(lost_printer),
                lost_c=fmt_int_en(lost_calender)
            )
        )

utilization = (productive_hours/total_hours_month * 100) if total_hours_month > 0 else 0.0
idle_pct = 100 - utilization
if advanced_prod_note:
    for note in advanced_prod_note:
        st.caption(f"ℹ️ {note}")

# =========================
# 2) Consumables & Variable Costs
# =========================
st.header("2️⃣ Consumables & Variable Costs")
colv, colc = st.columns(2)
with colv:
    ink_ml = st.number_input("Ink (ml/m)", 0.0, 1000.0, 5.0)
    ink_price_l = st.number_input("Ink price (USD/L)", 0.0, 500.0, 56.7)

    paper_imp_waste = st.number_input("Printing paper waste (%)", 0.0, 20.0, 5.0, step=0.1,
                                      help="Example: 5% ⇒ consumption 1.05 units/m")
    paper_imp_u = 1.0 + paper_imp_waste/100
    st.number_input(
        f"Printing paper (units/m) (consumption = 1 + {paper_imp_waste/100:.2f})",
        value=paper_imp_u, key="paper_imp_display", disabled=True
    )
    paper_imp_price = st.number_input("Printing paper price (USD/unit)", 0.0, 10.0, 0.85)

    paper_prot_waste = st.number_input("Protective paper waste (%)", 0.0, 20.0, 3.0, step=0.1,
                                       help="Example: 3% ⇒ consumption 1.03 units/m")
    paper_prot_u = 1.0 + paper_prot_waste/100
    st.number_input(
        f"Protective paper (units/m) (consumption = 1 + {paper_prot_waste/100:.2f})",
        value=paper_prot_u, key="paper_prot_display", disabled=True
    )
    paper_prot_price = st.number_input("Protective paper price (USD/unit)", 0.0, 10.0, 0.20)

    machine_kw = st.number_input("Machine consumption (kW/h)", 0.0, 1000.0, float(machine_kw))
    elec_price = st.number_input("Electricity price (USD/kWh)", 0.0, 10.0, 1.6)

    # Consumption summaries
    ink_l_month = ink_ml * prod_month / 1000
    ink_l_year = ink_l_month * 12
    paper_imp_month = paper_imp_u * prod_month * width
    paper_imp_year = paper_imp_month * 12
    paper_prot_month = paper_prot_u * prod_month * width
    paper_prot_year = paper_prot_month * 12
    baseline_kwh = machine_kw * productive_hours
    energy_kwh = baseline_kwh
    energy_cost = energy_kwh * elec_price

    with st.expander("Advanced: Energy & Utilities", expanded=False):
        if "machines_summary" in st.session_state:
            ms = st.session_state["machines_summary"].copy()
            ms.rename(columns={
                "Machine": "Component",
                "Machine kW": "kW",
                "Productive hours": "Hours/month"
            }, inplace=True)
            ms["USD/kWh"] = elec_price
            default_energy = ms[["Component", "kW", "Hours/month", "USD/kWh"]]
        else:
            default_energy = pd.DataFrame([
                {"Component": "Printer line", "kW": machine_kw, "Hours/month": productive_hours, "USD/kWh": elec_price},
                {"Component": "Calender heater", "kW": 35.0, "Hours/month": productive_hours, "USD/kWh": elec_price}
            ])

        energy_df = st.data_editor(default_energy, num_rows="dynamic", key="energy_editor")
        if not energy_df.empty:
            energy_df = energy_df.replace({np.nan: 0})
            energy_df["Monthly kWh"] = energy_df["kW"] * energy_df["Hours/month"]
            energy_df["Cost (USD)"] = energy_df["Monthly kWh"] * energy_df["USD/kWh"]
            energy_kwh = energy_df["Monthly kWh"].sum()
            energy_cost = energy_df["Cost (USD)"].sum()
            st.dataframe(
                energy_df[["Component", "Monthly kWh", "Cost (USD)"]],
                hide_index=True,
                use_container_width=True
            )

    monthly_kwh = energy_kwh
    annual_kwh = monthly_kwh * 12

    st.markdown("**Monthly/Annual Consumption**")
    st.write(f"- Ink: **{fmt_num_en(ink_l_month)} L/mo** | **{fmt_num_en(ink_l_year)} L/yr**")
    st.write(f"- Printing paper: **{fmt_int_en(paper_imp_month)} units/mo** | **{fmt_int_en(paper_imp_year)} units/yr**")
    st.write(f"- Protective paper: **{fmt_int_en(paper_prot_month)} units/mo** | **{fmt_int_en(paper_prot_year)} units/yr**")
    st.write(f"- Electricity: **{fmt_int_en(monthly_kwh)} kWh/mo** | **{fmt_int_en(annual_kwh)} kWh/yr**")

with colc:
    cv_ink = ink_ml/1000 * ink_price_l
    cv_paper_imp = paper_imp_u * paper_imp_price
    cv_paper_prot = paper_prot_u * paper_prot_price
    cv_elec = (energy_cost / prod_month) if prod_month else 0.0

    aux_df = pd.DataFrame()
    aux_var_cost = 0.0
    with st.expander("Advanced: Auxiliary consumables", expanded=False):
        default_aux = pd.DataFrame([
            {"Item": "Cleaning chemicals", "USD/m": 0.05},
            {"Item": "Packaging", "USD/m": 0.08}
        ])
        aux_df = st.data_editor(default_aux, num_rows="dynamic", key="aux_materials_editor")
        if not aux_df.empty:
            aux_df = aux_df.replace({np.nan: 0})
            aux_var_cost = aux_df["USD/m"].sum()
            st.dataframe(
                aux_df,
                hide_index=True,
                use_container_width=True
            )

    scrap_pct = st.slider("Quality losses / scrap (%)", 0, 50, 5,
                          help="Impacts variable cost per sellable meter. 5% ⇒ only 95% of production is sellable.")
    yield_factor = max(0.01, 1 - scrap_pct/100)
    prod_sellable_month = prod_month * yield_factor
    scrap_m = prod_month - prod_sellable_month

    cost_var_per_m_raw = cv_ink + cv_paper_imp + cv_paper_prot + cv_elec + aux_var_cost
    cost_var_per_m = cost_var_per_m_raw / yield_factor if yield_factor > 0 else np.nan

    df_items = [
        ("Ink", cv_ink),
        ("Printing paper", cv_paper_imp),
        ("Protective paper", cv_paper_prot),
        ("Electricity & utilities", cv_elec)
    ]
    if aux_var_cost > 0:
        df_items.append(("Aux consumables", aux_var_cost))
    df_items.append(("Total variable (pre-scrap)", cost_var_per_m_raw))
    df_items.append((f"Scrap uplift ({scrap_pct}%)", cost_var_per_m - cost_var_per_m_raw))
    df_items.append(("Total variable (sellable)", cost_var_per_m))

    df_var = pd.DataFrame(df_items, columns=["Item", "USD/m"])
    df_var_view = df_var.copy()
    df_var_view["USD/m"] = df_var_view["USD/m"].map(fmt_usd)
    st.table(df_var_view)

# =========================
# 3) Monthly Fixed Costs
# =========================
st.header("3️⃣ Monthly Fixed Costs")
colf1, colf2 = st.columns(2)
with colf1:
    invest_printer = st.number_input("Printer investment (USD)", 0.0, 1e7, 450000.0)
    years_printer = st.number_input("Printer depreciation (years)", 1, 50, 4)

labor_df_summary = None
area_totals = pd.Series(dtype=float)
area_totals_display = pd.Series(dtype=float)
default_labor = pd.DataFrame([
    {"Area": "Printing", "Role": "Printer operator", "Headcount": 3, "Monthly wage (USD)": 1800.0, "Bonus (%)": 10, "Idle (%)": 15},
    {"Area": "Calender", "Role": "Calender operator", "Headcount": 2, "Monthly wage (USD)": 1700.0, "Bonus (%)": 8, "Idle (%)": 10},
    {"Area": "Printing", "Role": "Supervisor", "Headcount": 1, "Monthly wage (USD)": 3200.0, "Bonus (%)": 15, "Idle (%)": 5}
])
with st.expander("Advanced: Labor breakdown", expanded=False):
    labor_df = st.data_editor(default_labor, num_rows="dynamic", key="labor_editor")
    if not labor_df.empty:
        labor_df = labor_df.replace({np.nan: 0})
        if "Area" not in labor_df.columns:
            labor_df["Area"] = "Printing"
        labor_df_processed = labor_df.copy()
        labor_df_processed["Area"] = labor_df_processed["Area"].astype(str).str.strip()
        labor_df_processed["Monthly cost (USD)"] = labor_df_processed.apply(
            lambda r: r["Headcount"] * r["Monthly wage (USD)"] * (1 + r["Bonus (%)"]/100),
            axis=1
        )
        labor_df_processed["Area_norm"] = labor_df_processed["Area"].str.lower()
        area_totals_display = labor_df_processed.groupby("Area")["Monthly cost (USD)"].sum()
        area_totals = labor_df_processed.groupby("Area_norm")["Monthly cost (USD)"].sum()
        labor_df_summary = labor_df_processed[["Area", "Role", "Headcount", "Monthly cost (USD)", "Idle (%)"]]
        st.dataframe(labor_df_summary, use_container_width=True, hide_index=True)
        area_summary = area_totals_display.reset_index().rename(columns={"Monthly cost (USD)": "Cost (USD/month)"})
        st.dataframe(area_summary, use_container_width=True, hide_index=True)

labor_printing = float(area_totals.get("printing", 0.0))
labor_calender = float(area_totals.get("calender", 0.0))
labor_total = labor_printing + labor_calender
with colf1:
    st.caption(
        f"Printing labor: {fmt_usd(labor_printing)} /month | "
        f"Calender labor: {fmt_usd(labor_calender)} /month | "
        f"Total labor: {fmt_usd(labor_total)} /month"
    )
with colf2:
    invest_cal = st.number_input("Calender investment (USD)", 0.0, 1e7, 150000.0)
    years_cal = st.number_input("Calender depreciation (years)", 1, 50, 5)
    rent = st.number_input("Rent (USD/month)", 0.0, 50000.0, 8000.0)
other_fixed = st.number_input("Other fixed costs (USD/month)", 0.0, 100000.0, 0.0)
maintenance = st.number_input("Maintenance (USD/month)", 0.0, 100000.0, 0.0)

depr_printer_m = invest_printer / years_printer / 12
depr_cal_m = invest_cal / years_cal / 12
fixed_cost_components = [
    ("Printing labor", labor_printing),
    ("Calender labor", labor_calender),
    ("Printer depreciation", depr_printer_m),
    ("Calender depreciation", depr_cal_m),
    ("Rent", rent),
    ("Other", other_fixed),
    ("Maintenance", maintenance)
]
if replacement_monthly_cost > 0:
    fixed_cost_components.append(("Replacement cycles", replacement_monthly_cost))

fixed_cost_month = sum(value for _, value in fixed_cost_components)
df_fix = pd.DataFrame({
    "Item": [name for name, _ in fixed_cost_components] + ["Total"],
    "USD/month": [value for _, value in fixed_cost_components] + [fixed_cost_month]
})
df_fix_view = df_fix[df_fix["Item"] != "Total"].copy()
df_fix_view["USD/month"] = df_fix_view["USD/month"].map(fmt_usd)
st.table(df_fix_view)

# =========================
# 3.1) Quick KPIs (native)
# =========================
st.header("📌 Quick Summary (KPIs)")
sell_price_input = st.number_input("Selling price (USD/m)", 0.0, 100.0, 4.5)
sell_price = sell_price_input
product_mix_df = None

with st.expander("Advanced: Product mix & pricing", expanded=False):
    default_mix = pd.DataFrame([
        {"Product": "Standard roll", "Share (%)": 70.0, "Price USD/m": sell_price_input},
        {"Product": "Premium roll", "Share (%)": 30.0, "Price USD/m": sell_price_input * 1.3}
    ])
    mix_df = st.data_editor(default_mix, num_rows="dynamic", key="product_mix_editor")
    if not mix_df.empty:
        mix_df = mix_df.replace({np.nan: 0})
        mix_df["Share"] = mix_df["Share (%)"] / 100
        total_share = mix_df["Share"].sum()
        if total_share > 0:
            mix_df["Share norm"] = mix_df["Share"] / total_share
            sell_price = (mix_df["Share norm"] * mix_df["Price USD/m"]).sum()
            mix_df["Sellable m"] = mix_df["Share norm"] * prod_sellable_month
            mix_df["Revenue (USD)"] = mix_df["Sellable m"] * mix_df["Price USD/m"]
            product_mix_df = mix_df[["Product", "Share norm", "Price USD/m", "Sellable m", "Revenue (USD)"]]
            st.dataframe(
                product_mix_df.rename(columns={"Share norm": "Share"}),
                use_container_width=True,
                hide_index=True
            )
            st.info(f"Weighted average price: **{fmt_usd(sell_price)}**")

sell_price_gross = sell_price

finance_cost_month = 0.0
sales_tax_pct = 0.0
commission_pct = 0.0
discount_pct = 0.0
financial_deduction_per_m = 0.0

with st.expander("Advanced: Financial adjustments", expanded=False):
    sales_tax_pct = st.number_input("Sales taxes (% of revenue)", 0.0, 50.0, 0.0, step=0.1)
    commission_pct = st.number_input("Commissions / agents (%)", 0.0, 30.0, 0.0, step=0.1)
    discount_pct = st.number_input("Average discounts (%)", 0.0, 50.0, 0.0, step=0.1)
    finance_cost_month = st.number_input("Financing cost (USD/month)", 0.0, 100000.0, 0.0)

d_perc = min(0.95, (sales_tax_pct + commission_pct + discount_pct) / 100)
sell_price_net = sell_price_gross * (1 - d_perc)
financial_deduction_per_m = sell_price_gross - sell_price_net
sell_price = sell_price_net

if finance_cost_month > 0:
    fixed_cost_components.append(("Financing cost", finance_cost_month))

fixed_cost_month = sum(value for _, value in fixed_cost_components)

df_fix = pd.DataFrame({
    "Item": [name for name, _ in fixed_cost_components] + ["Total"],
    "USD/month": [value for _, value in fixed_cost_components] + [fixed_cost_month]
})
df_fix_view = df_fix[df_fix["Item"] != "Total"].copy()
df_fix_view["USD/month"] = df_fix_view["USD/month"].map(fmt_usd)
st.subheader("Fixed cost breakdown")
st.table(df_fix_view)

prod_sellable_year = prod_sellable_month * 12
revenue_gross_m = sell_price_gross * prod_sellable_month
revenue_net_m = sell_price_net * prod_sellable_month
financial_deductions_usd = financial_deduction_per_m * prod_sellable_month
var_total_m = cost_var_per_m * prod_sellable_month
profit_m = revenue_net_m - var_total_m - fixed_cost_month
roi_pct = (profit_m * 12) / (invest_printer + invest_cal) * 100 if (invest_printer + invest_cal) > 0 else 0
BE_m = fixed_cost_month / (sell_price_net - cost_var_per_m) if sell_price_net > cost_var_per_m else None
fixed_per_m = (fixed_cost_month / prod_sellable_month) if prod_sellable_month > 0 else np.nan
total_cost_per_m = cost_var_per_m + (fixed_per_m if pd.notna(fixed_per_m) else 0)
gross_margin_per_m = sell_price_net - cost_var_per_m
net_margin_per_m = (profit_m / prod_sellable_month) if prod_sellable_month > 0 else np.nan
payback_months = ((invest_printer + invest_cal) / profit_m) if profit_m > 0 else None
payback_years = (payback_months / 12) if payback_months is not None else None

# Row 1 of KPIs
row1 = st.columns(kpi_cols)
with row1[0]:
    st.metric("Production (gross)", f"{fmt_int_en(prod_month)} m")
with row1[1]:
    if BE_m is not None:
        gap = prod_sellable_month - BE_m
        st.metric("Break-even (month)", f"{fmt_int_en(BE_m)} m",
                  delta=f"{'+' if gap >= 0 else ''}{fmt_int_en(gap)} m vs BE")
    else:
        st.metric("Break-even (month)", "—")
with row1[2]:
    st.metric("Profit (month)", fmt_usd(profit_m),
              delta=f"{'+' if profit_m >= 0 else ''}{fmt_usd(profit_m)}")
if kpi_cols == 4:
    with row1[3]:
        st.metric("ROI (annual)", f"{fmt_num_en(roi_pct,1)}%",
                  delta=f"{'+' if roi_pct >= 0 else ''}{fmt_num_en(roi_pct,1)}%")

# Row 2 of KPIs
row2 = st.columns(kpi_cols)
with row2[0]:
    st.metric("Total cost per meter", label_usd_per_m(total_cost_per_m))
with row2[1]:
    st.metric("Gross margin per meter", label_usd_per_m(gross_margin_per_m),
              delta=f"{'+' if gross_margin_per_m>=0 else ''}{label_usd_per_m(gross_margin_per_m)}")
with row2[2]:
    st.metric("Net margin per meter",
              (label_usd_per_m(net_margin_per_m) if pd.notna(net_margin_per_m) else "—"))

# Row 3 of KPIs
row3 = st.columns(kpi_cols)
with row3[0]:
    st.metric("Utilization", f"{fmt_num_en(utilization,1)}% (Idle {fmt_num_en(100-utilization,1)}%)")
with row3[1]:
    st.metric("Sellable output (month)", f"{fmt_int_en(prod_sellable_month)} m",
              delta=f"-{fmt_int_en(scrap_m)} m scrap")
with row3[2]:
    if payback_months is not None:
        st.metric("Payback (months)", fmt_months(payback_months),
                  delta=f"{fmt_num_en(payback_years,2)} yr")
    else:
        st.metric("Payback (months)", "—")
if kpi_cols == 4:
    with row3[3]:
        st.metric("Financial deductions", label_usd_per_m(financial_deduction_per_m))

# =========================
# 4) Charts (2 per row)
# =========================
st.header("4️⃣ Cost Charts")
if prod_sellable_month > 0:
    fixed_per_m_series = df_fix[df_fix["Item"] != "Total"].set_index("Item")["USD/month"] / prod_sellable_month
    var_dict = {
        "Ink": cv_ink,
        "Printing paper": cv_paper_imp,
        "Protective paper": cv_paper_prot,
        "Electricity & utilities": cv_elec
    }
    if aux_var_cost > 0:
        var_dict["Aux consumables"] = aux_var_cost
    scrap_uplift_value = cost_var_per_m - cost_var_per_m_raw
    if abs(scrap_uplift_value) > 1e-6:
        var_dict[f"Scrap uplift ({scrap_pct}%)"] = scrap_uplift_value
    var_series = pd.Series(var_dict)

    # Direct vs Indirect (per meter)
    direct_cost = float(cost_var_per_m)
    indirect_cost = float(fixed_per_m_series.sum())
    fig_ci = go.Figure(data=[
        go.Bar(
            x=["Direct", "Indirect"],
            y=[direct_cost, indirect_cost],
            marker_color=["#66c2a5", "#fc8d62"],
            text=[label_usd_per_m(direct_cost), label_usd_per_m(indirect_cost)],
            textposition="outside",
            textfont=dict(size=13),
            cliponaxis=False,
            width=0.5
        )
    ])
    fig_ci.update_layout(
        template=plotly_template,
        title=dict(text="Direct vs Indirect<br>Costs per Meter", x=0.5, y=0.9, font=dict(size=17)),
        yaxis_title="USD/meter",
        height=300, width=460,
        margin=dict(t=46, b=28, l=36, r=18),
        uniformtext_minsize=12, uniformtext_mode='hide'
    )

    # Fixed per meter
    def fix_label(v):
        pct = (v/fixed_per_m_series.sum()*100) if fixed_per_m_series.sum() else 0
        return f"{label_usd_per_m(v)}<br>({fmt_num_en(pct,1)}%)"

    fig_fix = go.Figure(data=[
        go.Bar(
            y=list(fixed_per_m_series.index),
            x=list(fixed_per_m_series.values),
            orientation="h",
            marker_color="#1f77b4",
            text=[fix_label(v) for v in fixed_per_m_series.values],
            textposition="auto",
            cliponaxis=False
        )
    ])
    fig_fix.update_layout(
        template=plotly_template,
        title=dict(text="Fixed Costs<br>per Meter", x=0.5, y=0.9, font=dict(size=17)),
        xaxis_title="USD/meter",
        height=330, width=500,
        margin=dict(t=46, b=28, l=36, r=18)
    )

    # Variable per meter
    def var_label(v):
        pct = (v/var_series.sum()*100) if var_series.sum() else 0
        return f"{label_usd_per_m(v)}<br>({fmt_num_en(pct,1)}%)"

    fig_var = go.Figure(data=[
        go.Bar(
            y=list(var_series.index),
            x=list(var_series.values),
            orientation="h",
            marker_color="#ff7f0e",
            text=[var_label(v) for v in var_series.values],
            textposition="auto",
            cliponaxis=False
        )
    ])
    fig_var.update_layout(
        template=plotly_template,
        title=dict(text="Variable Costs<br>per Meter", x=0.5, y=0.9, font=dict(size=17)),
        xaxis_title="USD/meter",
        height=330, width=500,
        margin=dict(t=46, b=28, l=36, r=18)
    )

    cA, cB = st.columns(2)
    with cA:
        st.plotly_chart(fig_ci, use_container_width=False)
        st.plotly_chart(fig_fix, use_container_width=False)
    with cB:
        st.plotly_chart(fig_var, use_container_width=False)
else:
    st.warning("Set monthly production > 0 to display charts.")

# =========================
# 5) Summary & ROI (table)
# =========================
st.header("5️⃣ Summary & ROI")
df_sum = pd.DataFrame({
    "Metric": [
        "Production gross (m)",
        "Sellable output (m)",
        "Scrap (m)",
        "Revenue gross (USD)",
        "Revenue net (USD)",
        "Financial deductions (USD)",
        "Variable cost (USD)",
        "Fixed cost (USD)",
        "Profit (USD)",
        "Total cost per m",
        "ROI (%)",
        "Payback (months)",
        "Payback (years)"
    ],
    "Value": [
        prod_month,
        prod_sellable_month,
        scrap_m,
        revenue_gross_m,
        revenue_net_m,
        financial_deductions_usd,
        var_total_m,
        fixed_cost_month,
        profit_m,
        total_cost_per_m,
        roi_pct,
        payback_months if payback_months is not None else np.nan,
        payback_years if payback_years is not None else np.nan
    ]
}).round(2)
df_sum_view = df_sum.copy()
df_sum_view["Value"] = df_sum_view["Value"].astype(object)
for metric in ["Production gross (m)", "Sellable output (m)", "Scrap (m)"]:
    df_sum_view.loc[df_sum_view["Metric"] == metric, "Value"] = df_sum_view.loc[df_sum_view["Metric"] == metric, "Value"].map(lambda v: f"{fmt_int_en(v)} m")
for m in ["Revenue gross (USD)", "Revenue net (USD)", "Financial deductions (USD)", "Variable cost (USD)", "Fixed cost (USD)", "Profit (USD)"]:
    df_sum_view.loc[df_sum_view["Metric"] == m, "Value"] = df_sum_view.loc[df_sum_view["Metric"] == m, "Value"].map(fmt_usd)
df_sum_view.loc[df_sum_view["Metric"] == "Total cost per m", "Value"] = df_sum_view.loc[df_sum_view["Metric"] == "Total cost per m", "Value"].map(
    lambda v: label_usd_per_m(v) if pd.notna(v) else "—"
)
df_sum_view.loc[df_sum_view["Metric"] == "ROI (%)", "Value"] = df_sum_view.loc[df_sum_view["Metric"] == "ROI (%)", "Value"].map(lambda v: f"{fmt_num_en(v,1)}%")
if df_sum_view.loc[df_sum_view["Metric"] == "Payback (months)", "Value"].notna().any():
    df_sum_view.loc[df_sum_view["Metric"] == "Payback (months)", "Value"] = df_sum_view.loc[df_sum_view["Metric"] == "Payback (months)", "Value"].map(lambda v: fmt_months(v))
else:
    df_sum_view.loc[df_sum_view["Metric"] == "Payback (months)", "Value"] = "—"
if df_sum_view.loc[df_sum_view["Metric"] == "Payback (years)", "Value"].notna().any():
    df_sum_view.loc[df_sum_view["Metric"] == "Payback (years)", "Value"] = df_sum_view.loc[df_sum_view["Metric"] == "Payback (years)", "Value"].map(lambda v: f"{fmt_num_en(v,2)} yr")
else:
    df_sum_view.loc[df_sum_view["Metric"] == "Payback (years)", "Value"] = "—"
st.table(df_sum_view)

# =========================
# 6) Export (CSV + Excel)
# =========================
st.header("6️⃣ Export Reports")
c1, c2, c3, c4 = st.columns(4)
csv_var = df_var.to_csv(index=False).encode("utf-8")
csv_fix = df_fix[df_fix["Item"] != "Total"].to_csv(index=False).encode("utf-8")
csv_sum = df_sum.to_csv(index=False).encode("utf-8")
with c1:
    st.download_button("Variables CSV (USD)", csv_var, file_name="variables.csv")
with c2:
    st.download_button("Fixed CSV (USD)", csv_fix, file_name="fixed.csv")
with c3:
    st.download_button("Summary CSV (USD)", csv_sum, file_name="summary.csv")

with c4:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df_var.to_excel(writer, index=False, sheet_name="Variables")
        df_fix.to_excel(writer, index=False, sheet_name="Fixed")
        df_sum.to_excel(writer, index=False, sheet_name="Summary")
        params = {
            "width_m": [width],
            "speed1_mph": [speed1],
            "speed2_mph": [speed2],
            "calender_speed_mpm": [calender_speed_mpm],
            "calender_speed_mph": [calender_speed_mph],
            "usage1_%": [usage1],
            "usage2_%": [usage2],
            "shifts_per_day": [shifts_per_day],
            "hours_per_shift": [hours_per_shift],
            "days_month": [days_month],
            "downtime_h": [downtime_h],
            "labor_printing_usd_month": [labor_printing],
            "labor_calender_usd_month": [labor_calender],
            "printer_efficiency_%": [printer_efficiency],
            "calender_efficiency_%": [calender_efficiency],
            "effective_efficiency_%": [effective_efficiency],
            "sell_price_gross_usd_m": [sell_price_gross],
            "sell_price_net_usd_m": [sell_price],
            "financial_deduction_usd_m": [financial_deduction_per_m],
            "prod_gross_m": [prod_month],
            "prod_sellable_m": [prod_sellable_month],
            "scrap_pct": [scrap_pct],
            "utilization_%": [utilization],
            "variable_cost_per_m": [cost_var_per_m],
            "fixed_cost_per_m": [fixed_per_m],
            "total_cost_per_m": [total_cost_per_m],
            "roi_%": [roi_pct],
            "payback_months": [payback_months if payback_months is not None else np.nan]
        }
        pd.DataFrame(params).to_excel(writer, index=False, sheet_name="Parameters")
    st.download_button("Download Excel (all tabs)",
                       output.getvalue(),
                       file_name="sublimation_report.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# =========================
# 7) Break-even
# =========================
st.header("7️⃣ Break-even Point")
current_output = prod_sellable_month
if sell_price > cost_var_per_m and current_output > 0:
    be = fixed_cost_month / (sell_price - cost_var_per_m)
    st.success(
        f"🎯 With net selling price **{fmt_usd(sell_price)} /m** "
        f"(gross {fmt_usd(sell_price_gross)} /m), "
        f"you must sell **{fmt_int_en(be)} m/month** to avoid losses."
    )
    if current_output < be:
        st.warning(f"🚩 Current sellable output (**{fmt_int_en(current_output)} m/month**) is **below BE**.")
    else:
        st.info(f"✅ Current sellable output (**{fmt_int_en(current_output)} m/month**) is **above BE**.")
    if payback_months is not None:
        st.success(f"⌛ Estimated payback: **{fmt_months(payback_months)}** (~{fmt_num_en(payback_years,2)} yr).")
    else:
        st.warning("Payback not reached while monthly profit is zero or negative.")

    x = np.linspace(0, max(current_output, be*1.2), 100)
    rev_curve = sell_price * x
    cost_curve = fixed_cost_month + cost_var_per_m * x
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.plot(x, rev_curve, label="Revenue")
    ax.plot(x, cost_curve, label="Total cost")
    ax.axvline(be, ls="--", label=f"BE: {fmt_int_en(be)} m", color="red")
    ax.set_xlabel("Meters"); ax.set_ylabel("USD"); ax.legend()
    st.pyplot(fig, use_container_width=True)
else:
    if current_output > 0:
        min_price = (fixed_cost_month / current_output) + cost_var_per_m
        st.error(
            f"❌ With current sellable output **{fmt_int_en(current_output)} m/month**, "
            f"minimum price to avoid loss is **{fmt_usd(min_price)} /m**."
        )
    else:
        st.error("❌ Monthly production is zero. Enter positive values.")

# =========================
# 8) Sensitivity Analysis
# =========================
st.header("8️⃣ Sensitivity Analysis")
perc = st.slider("Variation (%)", -50, 50, 10)
be_base = fixed_cost_month / (sell_price - cost_var_per_m) if sell_price > cost_var_per_m else None
cost_var_per_m_raw = cv_ink + cv_paper_imp + cv_paper_prot + cv_elec + aux_var_cost

def calc_sensitivity(param, base):
    adj = base * (1 + perc/100)
    labor_components = {
        "labor_printing": labor_printing,
        "labor_calender": labor_calender
    }
    if param == "ink":
        cv_new = adj/1000 * ink_price_l
        cost_var_raw = cv_new + cv_paper_imp + cv_paper_prot + cv_elec + aux_var_cost
    elif param == "energy":
        kwh_new = adj * productive_hours
        cv_new = kwh_new * elec_price / prod_month if prod_month else 0
        cost_var_raw = cv_ink + cv_paper_imp + cv_paper_prot + cv_new + aux_var_cost
    elif param in labor_components:
        cost_var_raw = cost_var_per_m_raw
    else:
        cost_var_raw = cost_var_per_m_raw

    cost_var_new = cost_var_raw / yield_factor

    if param in labor_components:
        fixed_new = fixed_cost_month - labor_components[param] + adj
    else:
        fixed_new = fixed_cost_month

    profit_new = (sell_price * prod_sellable_month) - cost_var_new * prod_sellable_month - fixed_new
    roi_new = (profit_new * 12) / (invest_printer + invest_cal) * 100 if (invest_printer + invest_cal) > 0 else 0
    be_new = fixed_new / (sell_price - cost_var_new) if sell_price > cost_var_new else None
    return round(roi_new, 2), (round(be_new, 0) if be_new is not None else None)

params = [
    ("Ink (ml/m)", "ink", ink_ml),
    ("Energy (kW/h)", "energy", machine_kw),
    ("Printing labor (USD/month)", "labor_printing", labor_printing),
    ("Calender labor (USD/month)", "labor_calender", labor_calender)
]
rows = []
for label, key, base in params:
    roi_adj, be_adj = calc_sensitivity(key, base)
    rows.append({
        "Parameter": label,
        "ROI Base (%)": round(roi_pct, 2),
        f"ROI {perc}% (%)": roi_adj,
        "BE Base (m)": round(be_base, 0) if be_base is not None else None,
        f"BE {perc}% (m)": be_adj
    })
df_sens = pd.DataFrame(rows)
df_sens_view = df_sens.copy()
df_sens_view["ROI Base (%)"] = df_sens_view["ROI Base (%)"].map(lambda v: f"{fmt_num_en(v,1)}%")
df_sens_view[f"ROI {perc}% (%)"] = df_sens_view[f"ROI {perc}% (%)"].map(lambda v: f"{fmt_num_en(v,1)}%")
if df_sens_view["BE Base (m)"].notna().any():
    df_sens_view["BE Base (m)"] = df_sens_view["BE Base (m)"].map(lambda v: fmt_int_en(v) if pd.notna(v) else "—")
df_sens_view[f"BE {perc}% (m)"] = df_sens_view[f"BE {perc}% (m)"].map(lambda v: fmt_int_en(v) if v is not None else "—")
st.table(df_sens_view)

# =========================
# 9) What-if Scenarios
# =========================
st.header("9️⃣ What-if Scenarios")
with st.expander("Define alternative scenario"):
    ink_ml_s = st.number_input("Scenario ink (ml/m)", 0.0, 1000.0, ink_ml)
    ink_price_l_s = st.number_input("Scenario ink price (USD/L)", 0.0, 500.0, ink_price_l)

    paper_imp_waste_s = st.number_input("Scenario printing paper waste (%)", 0.0, 20.0, paper_imp_waste, step=0.1)
    paper_imp_u_s = 1.0 + paper_imp_waste_s/100
    st.number_input(
        f"Scenario printing paper (units/m) (consumption = 1 + {paper_imp_waste_s/100:.2f})",
        value=paper_imp_u_s, key="paper_imp_display_s", disabled=True
    )
    paper_imp_price_s = st.number_input("Scenario printing paper price (USD/unit)", 0.0, 10.0, paper_imp_price)

    paper_prot_waste_s = st.number_input("Scenario protective paper waste (%)", 0.0, 20.0, paper_prot_waste, step=0.1)
    paper_prot_u_s = 1.0 + paper_prot_waste_s/100
    st.number_input(
        f"Scenario protective paper (units/m) (consumption = 1 + {paper_prot_waste_s/100:.2f})",
        value=paper_prot_u_s, key="paper_prot_display_s", disabled=True
    )
    paper_prot_price_s = st.number_input("Scenario protective paper price (USD/unit)", 0.0, 10.0, paper_prot_price)

    hours_day_s = st.number_input("Scenario hours/day", 1, 24, int(hours_day))
    days_month_s = st.number_input("Scenario days/month", 1, 31, int(days_month))

    avg_speed_s = speed1 * usage1/100 + speed2 * usage2/100
    productive_hours_s = hours_day_s * days_month_s
    prod_month_printer_s = avg_speed_s * productive_hours_s
    calender_prod_month_s = calender_speed_mph * productive_hours_s
    prod_month_s = min(prod_month_printer_s, calender_prod_month_s)
    prod_sellable_s = prod_month_s * yield_factor

    cv_ink_s = ink_ml_s/1000 * ink_price_l_s
    cv_paper_imp_s = paper_imp_u_s * paper_imp_price_s
    cv_paper_prot_s = paper_prot_u_s * paper_prot_price_s
    monthly_kwh_s = machine_kw * hours_day_s * days_month_s
    cv_elec_s = monthly_kwh_s * elec_price / prod_month_s if prod_month_s else 0
    cost_var_raw_s = cv_ink_s + cv_paper_imp_s + cv_paper_prot_s + cv_elec_s + aux_var_cost
    cost_var_s = cost_var_raw_s / yield_factor if yield_factor > 0 else cost_var_per_m

    revenue_s = sell_price * prod_sellable_s
    profit_s = revenue_s - cost_var_s * prod_sellable_s - fixed_cost_month
    roi_s = (profit_s * 12) / (invest_printer + invest_cal) * 100 if (invest_printer + invest_cal) > 0 else 0

    df_scen = pd.DataFrame({
        "Metric": ["Sellable output (m)", "Revenue (USD)", "Variable cost (USD)", "Fixed cost (USD)", "Profit (USD)", "ROI (%)"],
        "Base": [prod_sellable_month, revenue_net_m, var_total_m, fixed_cost_month, profit_m, roi_pct],
        "Scenario": [prod_sellable_s, revenue_s, cost_var_s*prod_sellable_s, fixed_cost_month, profit_s, roi_s]
    }).round(2)

    df_scen_view = df_scen.copy()
    for col in ["Base", "Scenario"]:
        df_scen_view[col] = df_scen_view[col].astype(object)
    df_scen_view.loc[df_scen_view["Metric"]=="Sellable output (m)","Base"] = df_scen_view.loc[df_scen_view["Metric"]=="Sellable output (m)","Base"].map(lambda v: f"{fmt_int_en(v)} m")
    df_scen_view.loc[df_scen_view["Metric"]=="Sellable output (m)","Scenario"] = df_scen_view.loc[df_scen_view["Metric"]=="Sellable output (m)","Scenario"].map(lambda v: f"{fmt_int_en(v)} m")
    for m in ["Revenue (USD)","Variable cost (USD)","Fixed cost (USD)","Profit (USD)"]:
        df_scen_view.loc[df_scen_view["Metric"]==m,"Base"] = df_scen_view.loc[df_scen_view["Metric"]==m,"Base"].map(fmt_usd)
        df_scen_view.loc[df_scen_view["Metric"]==m,"Scenario"] = df_scen_view.loc[df_scen_view["Metric"]==m,"Scenario"].map(fmt_usd)
    df_scen_view.loc[df_scen_view["Metric"]=="ROI (%)","Base"] = df_scen_view.loc[df_scen_view["Metric"]=="ROI (%)","Base"].map(lambda v: f"{fmt_num_en(v,1)}%")
    df_scen_view.loc[df_scen_view["Metric"]=="ROI (%)","Scenario"] = df_scen_view.loc[df_scen_view["Metric"]=="ROI (%)","Scenario"].map(lambda v: f"{fmt_num_en(v,1)}%")
    st.table(df_scen_view)

# =========================
# 10) Benchmarks & Targets
# =========================
st.header("🔭 Benchmarks & Targets")
default_cost_target = float(total_cost_per_m) if pd.notna(total_cost_per_m) else 0.0
default_payback = float(payback_months) if payback_months is not None else 24.0
with st.expander("Set targets", expanded=False):
    target_output = st.number_input("Target sellable output (m/month)", 0.0, 1e6, float(prod_sellable_month) if prod_sellable_month > 0 else 50000.0, step=100.0)
    target_cost = st.number_input("Target total cost per m (USD)", 0.0, 100.0, default_cost_target, step=0.01)
    target_roi = st.number_input("Target ROI (%)", -100.0, 500.0, 20.0, step=0.5)
    target_payback = st.number_input("Target payback (months)", 1.0, 120.0, default_payback, step=1.0)

benchmarks = pd.DataFrame([
    {
        "Metric": "Sellable output (m/month)",
        "Actual": prod_sellable_month,
        "Target": target_output,
        "Gap": prod_sellable_month - target_output
    },
    {
        "Metric": "Total cost per m (USD)",
        "Actual": total_cost_per_m,
        "Target": target_cost,
        "Gap": total_cost_per_m - target_cost
    },
    {
        "Metric": "ROI (%)",
        "Actual": roi_pct,
        "Target": target_roi,
        "Gap": roi_pct - target_roi
    },
    {
        "Metric": "Payback (months)",
        "Actual": payback_months if payback_months is not None else np.nan,
        "Target": target_payback,
        "Gap": (payback_months - target_payback) if payback_months is not None else np.nan
    }
])

bench_view = benchmarks.copy()
for col in ["Actual", "Target", "Gap"]:
    bench_view[col] = bench_view[col].astype(object)

mask_output = bench_view["Metric"] == "Sellable output (m/month)"
if mask_output.any():
    for col in ["Actual", "Target", "Gap"]:
        bench_view.loc[mask_output, col] = bench_view.loc[mask_output, col].map(lambda v: f"{fmt_int_en(v)} m" if pd.notna(v) else "—")

mask_cost = bench_view["Metric"] == "Total cost per m (USD)"
if mask_cost.any():
    for col in ["Actual", "Target", "Gap"]:
        bench_view.loc[mask_cost, col] = bench_view.loc[mask_cost, col].map(lambda v: label_usd_per_m(v) if pd.notna(v) else "—")

mask_roi = bench_view["Metric"] == "ROI (%)"
if mask_roi.any():
    for col in ["Actual", "Target", "Gap"]:
        bench_view.loc[mask_roi, col] = bench_view.loc[mask_roi, col].map(lambda v: f"{fmt_num_en(v,1)}%" if pd.notna(v) else "—")

mask_payback = bench_view["Metric"] == "Payback (months)"
if bench_view.loc[mask_payback, "Actual"].notna().any():
    for col in ["Actual", "Target", "Gap"]:
        bench_view.loc[mask_payback, col] = bench_view.loc[mask_payback, col].map(lambda v: fmt_months(v) if pd.notna(v) else "—")
else:
    bench_view.loc[mask_payback, "Actual"] = "—"
    bench_view.loc[mask_payback, "Target"] = fmt_months(target_payback)
    bench_view.loc[mask_payback, "Gap"] = "—"

st.table(bench_view)

# =========================
# 11) Scenario History
# =========================
st.header("🗂 Scenario History")
if "scenario_history" not in st.session_state:
    st.session_state["scenario_history"] = []

if st.button("Save current scenario snapshot"):
    st.session_state["scenario_history"].append({
        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "Sellable m": prod_sellable_month,
        "Net price USD/m": sell_price,
        "Total cost USD/m": total_cost_per_m,
        "Profit USD": profit_m,
        "ROI (%)": roi_pct,
        "Payback (mo)": payback_months if payback_months is not None else np.nan
    })
    st.success("Scenario saved.")

if st.session_state["scenario_history"]:
    hist_df = pd.DataFrame(st.session_state["scenario_history"])
    hist_view = hist_df.copy()
    for col in ["Sellable m", "Net price USD/m", "Total cost USD/m", "Profit USD", "ROI (%)", "Payback (mo)"]:
        hist_view[col] = hist_view[col].astype(object)
    hist_view["Sellable m"] = hist_view["Sellable m"].map(lambda v: fmt_int_en(v))
    hist_view["Net price USD/m"] = hist_view["Net price USD/m"].map(label_usd_per_m)
    hist_view["Total cost USD/m"] = hist_view["Total cost USD/m"].map(label_usd_per_m)
    hist_view["Profit USD"] = hist_view["Profit USD"].map(fmt_usd)
    hist_view["ROI (%)"] = hist_view["ROI (%)"].map(lambda v: f"{fmt_num_en(v,1)}%")
    hist_view["Payback (mo)"] = hist_view["Payback (mo)"].map(lambda v: fmt_months(v) if pd.notna(v) else "—")
    st.dataframe(hist_view, use_container_width=True, hide_index=True)
else:
    st.caption("No history saved yet.")
