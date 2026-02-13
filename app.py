# app.py
import pandas as pd
import streamlit as st
import plotly.express as px
from pathlib import Path

st.set_page_config(page_title="MacroBR — Selic x IPCA x Dólar", layout="wide")


@st.cache_data
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_parquet(path)
    df["month"] = pd.to_datetime(df["month"])
    df = df.sort_values("month")
    return df


def last_and_prev(series: pd.Series):
    s = series.dropna()
    if len(s) == 0:
        return None, None
    if len(s) == 1:
        return float(s.iloc[-1]), None
    return float(s.iloc[-1]), float(s.iloc[-2])


def fmt(v, nd=2, suffix=""):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    return f"{v:.{nd}f}{suffix}"


data_path = Path("data/processed/macro_monthly.parquet")
if not data_path.exists():
    st.warning("Dataset processado não encontrado. Rode: python -m src.pipeline")
    st.stop()

df = load_data(str(data_path))

st.title("MacroBR — Selic x IPCA x Dólar (BCB/SGS)")

# -------- sidebar --------
st.sidebar.header("Filtros")
min_d = df["month"].min().date()
max_d = df["month"].max().date()

picked = st.sidebar.date_input(
    "Período",
    value=(min_d, max_d),
    min_value=min_d,
    max_value=max_d,
)

if isinstance(picked, tuple) and len(picked) == 2:
    d_ini, d_fim = picked
else:
    d_ini, d_fim = min_d, max_d

mask = (df["month"].dt.date >= d_ini) & (df["month"].dt.date <= d_fim)
dff = df.loc[mask].copy()

st.sidebar.markdown("---")
mode = st.sidebar.selectbox(
    "Modo de visualização",
    ["Nível", "Indexado (base=100 no início do período)"],
)

show_scatter = st.sidebar.checkbox("Mostrar dispersão (scatter)", value=True)
show_rolling = st.sidebar.checkbox("Mostrar correlação móvel (12m)", value=True)

# -------- KPIs --------
selic_last, selic_prev = last_and_prev(dff["selic_meta_aa"])
ipca_last, ipca_prev = last_and_prev(dff["ipca_12m"])
usd_last, usd_prev = last_and_prev(dff["usd_brl_venda"])
real_last, real_prev = last_and_prev(dff["selic_real_aprox"])
usd_yoy_last, usd_yoy_prev = last_and_prev(dff["usd_yoy_pct"])

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Selic meta (% a.a.)", fmt(selic_last), fmt(dff["selic_delta_pp"].dropna().iloc[-1] if dff["selic_delta_pp"].dropna().shape[0] else None, 2, " pp"))
c2.metric("IPCA 12m (%)", fmt(ipca_last), fmt(dff["ipca12m_delta_pp"].dropna().iloc[-1] if dff["ipca12m_delta_pp"].dropna().shape[0] else None, 2, " pp"))
c3.metric("USD/BRL (R$)", fmt(usd_last), fmt(dff["usd_delta"].dropna().iloc[-1] if dff["usd_delta"].dropna().shape[0] else None, 2, ""))
c4.metric("Selic real (aprox.)", fmt(real_last), fmt((real_last - real_prev) if real_prev is not None else None, 2, " pp"))
c5.metric("USD YoY (%)", fmt(usd_yoy_last, 1, "%"), fmt((usd_yoy_last - usd_yoy_prev) if usd_yoy_prev is not None else None, 1, " pp"))

st.markdown("---")

# -------- resumo do período --------
st.subheader("Resumo do período filtrado")
start_row = dff.dropna(subset=["usd_brl_venda", "selic_meta_aa", "ipca_12m"]).head(1)
end_row = dff.dropna(subset=["usd_brl_venda", "selic_meta_aa", "ipca_12m"]).tail(1)

if len(start_row) and len(end_row):
    usd_start = float(start_row["usd_brl_venda"].iloc[0])
    usd_end = float(end_row["usd_brl_venda"].iloc[0])
    usd_total = (usd_end / usd_start - 1) * 100 if usd_start else None

    selic_start = float(start_row["selic_meta_aa"].iloc[0])
    selic_end = float(end_row["selic_meta_aa"].iloc[0])
    selic_total = selic_end - selic_start

    ipca_start = float(start_row["ipca_12m"].iloc[0])
    ipca_end = float(end_row["ipca_12m"].iloc[0])
    ipca_total = ipca_end - ipca_start

    st.write(
        f"- **USD/BRL**: {fmt(usd_start)} → {fmt(usd_end)} (**{fmt(usd_total, 1, '%')}** no período)\n"
        f"- **Selic**: {fmt(selic_start)} → {fmt(selic_end)} (**{fmt(selic_total, 2, ' pp')}**)\n"
        f"- **IPCA 12m**: {fmt(ipca_start)} → {fmt(ipca_end)} (**{fmt(ipca_total, 2, ' pp')}**)"
    )
else:
    st.write("Sem dados suficientes no período filtrado para gerar o resumo.")

tab1, tab2, tab3 = st.tabs(["Séries", "Relações", "Dados"])

# -------- helper: indexar --------
def index_base_100(series: pd.Series) -> pd.Series:
    s = series.copy()
    first = s.dropna().iloc[0] if s.dropna().shape[0] else None
    if first is None or first == 0:
        return s
    return (s / first) * 100


# -------- Tab Séries --------
with tab1:
    left, right = st.columns(2)

    plot_df = dff.copy()
    if mode.startswith("Indexado"):
        plot_df["selic_meta_aa"] = index_base_100(plot_df["selic_meta_aa"])
        plot_df["ipca_12m"] = index_base_100(plot_df["ipca_12m"])
        plot_df["usd_brl_venda"] = index_base_100(plot_df["usd_brl_venda"])
        ylab = "Índice (base=100)"
    else:
        ylab = "% / R$"

    with left:
        fig = px.line(
            plot_df,
            x="month",
            y=["selic_meta_aa", "ipca_12m", "selic_real_aprox"],
            labels={"value": ylab, "month": "Mês", "variable": "Série"},
            title="Selic meta, IPCA 12m e Selic real (aprox.)",
        )
        fig.update_layout(legend_title_text="")
        st.plotly_chart(fig, use_container_width=True)

    with right:
        fig2 = px.line(
            plot_df,
            x="month",
            y="usd_brl_venda",
            labels={"usd_brl_venda": ("Índice (base=100)" if mode.startswith("Indexado") else "R$ por US$"), "month": "Mês"},
            title="Dólar (USD/BRL)",
        )
        st.plotly_chart(fig2, use_container_width=True)

    st.caption("Selic real (aprox.) = Selic meta − IPCA 12m. (Aproximação para fins exploratórios.)")

# -------- Tab Relações --------
with tab2:
    corr = dff[["selic_meta_aa", "ipca_12m", "usd_brl_venda", "selic_real_aprox"]].corr()
    st.subheader("Correlação (mensal) — período filtrado")
    st.dataframe(corr, use_container_width=True)

    if show_scatter:
        st.markdown("### Dispersões")
        a, b = st.columns(2)

        with a:
            fig3 = px.scatter(
                dff,
                x="selic_real_aprox",
                y="ipca_12m",
                labels={"selic_real_aprox": "Selic real (aprox.)", "ipca_12m": "IPCA 12m (%)"},
                title="Selic real (aprox.) vs IPCA 12m",
            )
            st.plotly_chart(fig3, use_container_width=True)

        with b:
            fig4 = px.scatter(
                dff,
                x="usd_brl_venda",
                y="ipca_12m",
                labels={"usd_brl_venda": "USD/BRL (R$)", "ipca_12m": "IPCA 12m (%)"},
                title="USD/BRL vs IPCA 12m",
            )
            st.plotly_chart(fig4, use_container_width=True)

    if show_rolling:
        st.markdown("### Correlação móvel (12 meses)")
        roll = (
            dff.set_index("month")[["selic_meta_aa", "ipca_12m", "usd_brl_venda", "selic_real_aprox"]]
            .rolling(12)
            .corr()
        )

        out = (
            roll.xs("ipca_12m", level=1)
            .rename(columns=lambda c: f"corr({c}, ipca_12m)")
            .reset_index()
        )

        y_cols = [c for c in out.columns if c.startswith("corr(")]
        fig5 = px.line(
            out,
            x="month",
            y=y_cols,
            labels={"value": "Correlação", "month": "Mês", "variable": "Série"},
            title="Correlação móvel (12m) com IPCA 12m",
        )
        st.plotly_chart(fig5, use_container_width=True)

# -------- Tab Dados --------
with tab3:
    st.subheader("Dataset (mensal)")
    st.dataframe(dff, use_container_width=True)

    st.download_button(
        "Baixar CSV (período filtrado)",
        data=dff.to_csv(index=False).encode("utf-8"),
        file_name="macrobr_filtrado.csv",
        mime="text/csv",
    )

last_update = df["month"].max().date()
st.caption(f"Fonte: Banco Central do Brasil (SGS). Última atualização do dataset: {last_update}.")
