import streamlit as st
import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest
import plotly.express as px
from io import BytesIO

# Set page configuration
st.set_page_config(page_title="Water Audit – AI-lite", page_icon="💧", layout="wide")

# -------------------------------
# Utilities
# -------------------------------
DEFAULT_RULES = pd.DataFrame({
    "Anomaly": ["High","High","Medium","Medium","Normal","Normal"],
    "Direction": ["Up","Down","Up","Down","Up","Down"],
    "Action": [
        "تسرّب محتمل أو خلل عدّاد؛ أوقف المصدر الرئيس مؤقتًا، نفّذ قراءة ليلية، وافحص خطوط الطابق والمراحيض.",
        "ترشيد حاد/إغلاق مؤقت؛ وثّق السبب واستمر بمراقبة أسبوعية.",
        "نشاط موسمي/تنظيف خزانات/تشغيل أجهزة جديدة؛ راقب 7 أيام.",
        "تحسّن استهلاك؛ ثبّت الممارسات الحالية وتحقّق من دقة العداد.",
        "ضمن النطاق؛ متابعة شهرية.",
        "أداء جيد؛ لا إجراء سوى المراقبة."
    ]
})


def normalize_cols(df: pd.DataFrame) -> pd.DataFrame:
    """
    Strip whitespace from column names.
    """
    df = df.copy()
    df.columns = [c.strip() for c in df.columns]
    return df


def auto_map_columns(df: pd.DataFrame):
    """
    Automatically map potential column names for month, baseline, and actual consumption.
    """
    cols = {c.lower(): c for c in df.columns}

    def pick(*cands):
        for c in cands:
            if c in cols:
                return cols[c]
        return None

    month = pick("month", "الشهر")
    base = pick("baseline (m³)", "baseline", "baseline m3", "baseline m^3", "الاساسي", "الأساسي")
    actual = pick("actual (m³)", "actual", "actual m3", "actual m^3", "الفعلي")
    return month, base, actual


def build_rule_action(anomaly: str, direction: str, rules_tbl: pd.DataFrame) -> str:
    """
    Given an anomaly classification and direction, return the appropriate action from rules.
    """
    key = (anomaly or "").strip().lower(), (direction or "").strip().lower()
    for _, r in rules_tbl.iterrows():
        if r["Anomaly"].strip().lower() == key[0] and r["Direction"].strip().lower() == key[1]:
            return r["Action"]
    return "Monitor"


def to_excel_bytes(**dfs) -> bytes:
    """
    Export multiple DataFrames to an Excel file in-memory and return bytes.
    """
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for name, d in dfs.items():
            d.to_excel(writer, index=False, sheet_name=name[:31])
    return output.getvalue()


# -------------------------------
# Sidebar / Inputs
# -------------------------------
st.sidebar.title("إعدادات")
st.sidebar.markdown("**بدون API / مجاني** – محرك قواعد + كشف شذوذ محلي.")

st.sidebar.subheader("حدود الشذوذ (نسبة الانحراف من baseline)")
thr_medium = st.sidebar.slider("Medium threshold", 0.01, 0.20, 0.07, 0.01)
thr_high = st.sidebar.slider("High threshold", 0.05, 0.40, 0.15, 0.01)

st.sidebar.subheader("Isolation Forest (اختياري)")
use_iforest = st.sidebar.checkbox("تشغيل كاشف الشذوذ IsolationForest", value=True)
contam = st.sidebar.slider("نسبة الشذوذ المتوقعة", 0.01, 0.30, 0.10, 0.01)

st.sidebar.subheader("قواعد التوصيات")
rules_file = st.sidebar.file_uploader("تحميل جدول قواعد (اختياري) بصيغة Excel", type=["xlsx"])

# Additional settings for water pricing and interface language
st.sidebar.subheader("تسعير المياه")
water_price = st.sidebar.number_input(
    "سعر المتر المكعب (دينار/م³)", min_value=0.0, value=1.20, step=0.05
)

st.sidebar.subheader("لغة الواجهة")
ui_lang = st.sidebar.selectbox("Interface Language", ["العربية", "English"])

# Main title
st.title("💧 لوحة التدقيق المائي – واجهة مجانية (AI-lite)")

# Offer a downloadable Excel template for users to start with
template_data = to_excel_bytes(
    DATA=pd.DataFrame({
        "Month": ["Jan", "Feb"],
        "Baseline (m³)": [100, 100],
        "Actual (m³)": [100, 100],
    }),
    Standards=pd.DataFrame({
        "Fixture": ["صنبور", "دش", "مرحاض"],
        "Max Recommended Flow (L/min)": [6.0, 9.5, 6.0],
    }),
    Fixtures_Inputs=pd.DataFrame({
        "Fixture": ["صنبور", "دش", "مرحاض"],
        "Measured Flow (L/min)": [9.0, 12.0, 8.0],
        "Users": [45, 25, 60],
        "Uses per User / Day": [6, 1, 2],
        "Minutes per Use": [0.5, 8.0, 0.5],
        "Days per Year": [300, 300, 300],
        "Upgrade Cost (JOD)": [80, 250, 300],
    }),
)

st.download_button(
    "📦 تنزيل قالب Excel الجاهز",
    data=template_data,
    file_name="water_audit_template.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)


# -------------------------------
# Data Upload
# -------------------------------
st.header("1) تحميل البيانات")
data_file = st.file_uploader("ملف Excel يحتوي على ورقة DATA (أو اختر الورقة لاحقًا)", type=["xlsx"])
sheet_name = st.text_input("اسم الورقة (إن لم تكن DATA)", value="DATA")

if rules_file:
    try:
        rules_df = pd.read_excel(rules_file)
        rules_df = normalize_cols(rules_df)
        if not {"Anomaly", "Direction", "Action"}.issubset(set(rules_df.columns)):
            st.warning("ملف القواعد لا يحتوي الأعمدة المطلوبة: Anomaly, Direction, Action. سيتم استخدام القواعد الافتراضية.")
            rules_df = DEFAULT_RULES.copy()
    except Exception as e:
        st.warning(f"تعذّر قراءة القواعد ({e}) – سيتم استخدام القواعد الافتراضية.")
        rules_df = DEFAULT_RULES.copy()
else:
    rules_df = DEFAULT_RULES.copy()

if data_file:
    try:
        raw = pd.read_excel(data_file, sheet_name=sheet_name)
    except Exception as e:
        st.error(f"تعذّر قراءة الورقة '{sheet_name}': {e}")
        st.stop()

    df = normalize_cols(raw)

    # Attempt to read additional sheets (Standards, Fixtures_Inputs) from the same Excel file
    standards_df, fixtures_df = None, None
    try:
        # Use pandas ExcelFile to inspect available sheets
        xls = pd.ExcelFile(data_file)
        sheet_names_lower = [s.lower() for s in xls.sheet_names]

        # Read Standards sheet if present; otherwise, use default
        if "standards" in sheet_names_lower:
            std_sheet_name = [sn for sn in xls.sheet_names if sn.lower() == "standards"][0]
            tmp_std = pd.read_excel(data_file, sheet_name=std_sheet_name)
            tmp_std = normalize_cols(tmp_std)
            # Expect columns Fixture and Max Recommended Flow (L/min)
            if {"fixture", "max recommended flow (l/min)"}.issubset(
                {c.strip().lower() for c in tmp_std.columns}
            ):
                standards_df = tmp_std
            else:
                st.warning(
                    "ورقة Standards لا تحتوي الأعمدة المتوقعة. سيتم استخدام قيم افتراضية للمقياس."
                )
        # If not found or invalid, fallback to default standards
        if standards_df is None:
            standards_df = pd.DataFrame({
                "Fixture": ["صنبور", "دش", "مرحاض"],
                "Max Recommended Flow (L/min)": [6.0, 9.5, 6.0],
            })

        # Read Fixtures_Inputs sheet if present
        if "fixtures_inputs" in sheet_names_lower:
            fix_sheet_name = [sn for sn in xls.sheet_names if sn.lower() == "fixtures_inputs"][0]
            tmp_fix = pd.read_excel(data_file, sheet_name=fix_sheet_name)
            tmp_fix = normalize_cols(tmp_fix)
            # Required columns
            required_cols = {
                "fixture",
                "measured flow (l/min)",
                "users",
                "uses per user / day",
                "minutes per use",
                "days per year",
            }
            if required_cols.issubset({c.strip().lower() for c in tmp_fix.columns}):
                fixtures_df = tmp_fix
            else:
                st.warning(
                    "ورقة Fixtures_Inputs لا تحتوي جميع الأعمدة المتوقعة. سيتم تجاهل تحليل المخارج."
                )
        else:
            fixtures_df = None
    except Exception as e:
        standards_df = pd.DataFrame({
            "Fixture": ["صنبور", "دش", "مرحاض"],
            "Max Recommended Flow (L/min)": [6.0, 9.5, 6.0],
        })
        fixtures_df = None
    st.write("معاينة أول 10 صفوف:")
    st.dataframe(df.head(10), use_container_width=True)

    st.header("2) تعيين الأعمدة")
    auto_m, auto_b, auto_a = auto_map_columns(df)
    col_month = st.selectbox("عمود الشهر", options=df.columns, index=(list(df.columns).index(auto_m) if auto_m in df.columns else 0))
    col_base = st.selectbox("عمود الاستهلاك الأساسي (m³)", options=df.columns, index=(list(df.columns).index(auto_b) if auto_b in df.columns else 0))
    col_actual = st.selectbox("عمود الاستهلاك الفعلي (m³)", options=df.columns, index=(list(df.columns).index(auto_a) if auto_a in df.columns else 1))

    st.header("3) معالجة وحساب المؤشرات")
    data = pd.DataFrame({
        "Month": df[col_month],
        "Baseline (m³)": pd.to_numeric(df[col_base], errors="coerce"),
        "Actual (m³)": pd.to_numeric(df[col_actual], errors="coerce")
    })
    data = data.dropna(subset=["Baseline (m³)", "Actual (m³)"]).reset_index(drop=True)
    data["Variance (m³)"] = data["Actual (m³)"] - data["Baseline (m³)"]
    data["Savings %"] = np.where(data["Baseline (m³)"] == 0, 0,
                                 (data["Baseline (m³)"] - data["Actual (m³)"]) / data["Baseline (m³)"])
    ratio = np.where(data["Baseline (m³)"] == 0, 0, np.abs(data["Variance (m³)"]) / data["Baseline (m³)"])
    data["Anomaly"] = np.where(ratio >= thr_high, "High",
                           np.where(ratio >= thr_medium, "Medium", "Normal"))
    data["Direction"] = np.where(data["Variance (m³)"] > 0, "Up", "Down")

    # IsolationForest anomaly detection
    if use_iforest and len(data) >= 5:
        model = IsolationForest(n_estimators=200, contamination=contam, random_state=42)
        feats = data[["Baseline (m³)", "Actual (m³)", "Variance (m³)", "Savings %"]].fillna(0.0)
        pred = model.fit_predict(feats)  # -1 indicates anomaly
        data["IForest_Flag"] = np.where(pred == -1, "Outlier", "Inlier")
        data.loc[data["IForest_Flag"] == "Outlier", "Anomaly"] = "High"

    # Suggested action based on anomaly and direction
    data["Suggested Action"] = [
        build_rule_action(an, dr, rules_df) for an, dr in zip(data["Anomaly"], data["Direction"])
    ]

    st.success("تم الحساب. يمكنك تعديل العتبات من الشريط الجانبي لتحديث النتائج.")

    st.header("4) الرسوم التفاعلية")
    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(data, x="Month", y=["Baseline (m³)", "Actual (m³)"], barmode="group",
                     title="Baseline vs Actual")
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        fig2 = px.line(data, x="Month", y="Savings %", markers=True, title="Savings % Trend")
        st.plotly_chart(fig2, use_container_width=True)

    st.header("5) النتائج")
    st.dataframe(data, use_container_width=True)

    st.subheader("ملخص إداري تلقائي (قائم على القواعد)")
    high_rows = data[data["Anomaly"] == "High"]["Month"].tolist()
    medium_rows = data[data["Anomaly"] == "Medium"]["Month"].tolist()
    st.markdown(f"- أشهر الشذوذ العالي: **{', '.join(map(str, high_rows)) if high_rows else 'لا يوجد'}**")
    st.markdown(f"- أشهر الشذوذ المتوسط: **{', '.join(map(str, medium_rows)) if medium_rows else 'لا يوجد'}**")
    st.markdown(f"- أعلى ادخار: **{data['Savings %'].max() * 100:.1f}%** | أقل ادخار: **{data['Savings %'].min() * 100:.1f}%**")

    # ---------------------------------------
    # Fixtures audit and analysis section
    # ---------------------------------------
    if fixtures_df is not None:
        st.header("تحليل المخارج المائية (Fixtures Audit)")
        # Ensure normalized columns
        fixtures_df = normalize_cols(fixtures_df)

        # Helper to get column names case-insensitively
        def col(df_, name):
            for c in df_.columns:
                if c.strip().lower() == name.strip().lower():
                    return c
            return name

        # Merge standards
        std_df_norm = normalize_cols(standards_df)
        f_fixture = col(fixtures_df, "Fixture")
        f_flow = col(fixtures_df, "Measured Flow (L/min)")
        f_users = col(fixtures_df, "Users")
        f_uses = col(fixtures_df, "Uses per User / Day")
        f_minper = col(fixtures_df, "Minutes per Use")
        f_days = col(fixtures_df, "Days per Year")
        f_cost = col(fixtures_df, "Upgrade Cost (JOD)")
        # Standard flow
        s_fixture = col(std_df_norm, "Fixture")
        s_maxrec = col(std_df_norm, "Max Recommended Flow (L/min)")
        fixtures_df = fixtures_df.merge(
            std_df_norm.rename(columns={s_fixture: "Fixture", s_maxrec: "Max Recommended Flow (L/min)"}),
            on="Fixture",
            how="left",
        )

        # Convert numeric fields
        fixtures_df["Annual Actual (m³)"] = (
            pd.to_numeric(fixtures_df[f_flow], errors="coerce")
            * pd.to_numeric(fixtures_df[f_minper], errors="coerce")
            * pd.to_numeric(fixtures_df[f_uses], errors="coerce")
            * pd.to_numeric(fixtures_df[f_users], errors="coerce")
            * pd.to_numeric(fixtures_df[f_days], errors="coerce")
        ) / 1000.0

        fixtures_df["Annual Standard (m³)"] = (
            pd.to_numeric(fixtures_df["Max Recommended Flow (L/min)"], errors="coerce")
            * pd.to_numeric(fixtures_df[f_minper], errors="coerce")
            * pd.to_numeric(fixtures_df[f_uses], errors="coerce")
            * pd.to_numeric(fixtures_df[f_users], errors="coerce")
            * pd.to_numeric(fixtures_df[f_days], errors="coerce")
        ) / 1000.0

        fixtures_df["Saving (m³)"] = (fixtures_df["Annual Actual (m³)"] - fixtures_df["Annual Standard (m³)"]).clip(lower=0)
        fixtures_df["Saving Value (JOD)"] = fixtures_df["Saving (m³)"] * float(water_price)

        # Payback period if cost exists
        if f_cost in fixtures_df.columns:
            cost_series = pd.to_numeric(fixtures_df[f_cost], errors="coerce").fillna(0.0)
        else:
            cost_series = pd.Series(0.0, index=fixtures_df.index)
        fixtures_df["Payback (years)"] = np.where(
            fixtures_df["Saving Value (JOD)"] > 0,
            cost_series / fixtures_df["Saving Value (JOD)"],
            np.nan,
        )

        # Display DataFrame
        st.dataframe(fixtures_df, use_container_width=True)

        st.subheader("رسوم توضيحية")
        try:
            fig_fx1 = px.bar(
                fixtures_df,
                x=f_fixture,
                y=["Annual Actual (m³)", "Annual Standard (m³)"],
                barmode="group",
                title="Actual vs Standard by Fixture",
            )
            st.plotly_chart(fig_fx1, use_container_width=True)

            fig_fx2 = px.pie(
                fixtures_df,
                names=f_fixture,
                values="Annual Actual (m³)",
                title="Share of Annual Actual Consumption",
            )
            st.plotly_chart(fig_fx2, use_container_width=True)

            fig_fx3 = px.bar(
                fixtures_df,
                x=f_fixture,
                y="Saving Value (JOD)",
                title="Potential Annual Saving (JOD)",
            )
            st.plotly_chart(fig_fx3, use_container_width=True)
        except Exception as e:
            st.warning(f"تعذّر رسم بعض المخططات: {e}")

        # Automatic recommendations
        st.subheader("توصيات آلية للمخارج المائية")
        recommendations = []
        for _, row in fixtures_df.iterrows():
            try:
                ftype = str(row[f_fixture])
                flow = float(row[f_flow]) if not pd.isna(row[f_flow]) else None
                maxrec = float(row["Max Recommended Flow (L/min)"]) if not pd.isna(row["Max Recommended Flow (L/min)"]) else None
                sav_m3 = float(row["Saving (m³)"])
                sav_jd = float(row["Saving Value (JOD)"])
                pby = row["Payback (years)"]
                if maxrec is not None and flow is not None and flow > maxrec + 0.1:
                    msg = f"المخرج [{ftype}] تدفقه {flow:.1f} ل/د أعلى من المعيار ({maxrec:.1f} ل/د). "
                    if sav_m3 > 0:
                        msg += f"توفير متوقع ≈ {sav_m3:.1f} م³/سنة ({sav_jd:.0f} د.أ). "
                    if pd.notna(pby) and pby > 0:
                        msg += f"فترة الاسترداد ≈ {pby:.2f} سنة."
                    else:
                        msg += "ينصح بتركيب قطعة موفّرة أو استبدال المخرج."
                    recommendations.append(msg)
            except Exception:
                continue
        if recommendations:
            for rec in recommendations:
                st.markdown(f"- {rec}")
        else:
            st.info("لا توجد توصيات جوهرية بناءً على البيانات الحالية.")
    else:
        fixtures_df = None  # Ensure variable exists for export section

    # ---------------------------------------
    # Export section
    # ---------------------------------------
    st.header("6) تصدير")
    export_dict = {"Monthly_Results": data, "Rules": rules_df}
    if fixtures_df is not None:
        export_dict["Fixtures_Results"] = fixtures_df
    xls_all = to_excel_bytes(**export_dict)
    st.download_button(
        "⬇️ تنزيل النتائج Excel (شامل)",
        data=xls_all,
        file_name="water_audit_full_results.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
else:
    st.info("حمّل ملف Excel لبدء التحليل. يفضّل أن تحتوي ورقة باسم DATA على الأعمدة: Month, Baseline, Actual.")