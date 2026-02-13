# src/pipeline.py
from __future__ import annotations

from pathlib import Path
import pandas as pd

from src.sgs import SeriesSpec, fetch_sgs_series

RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")

SERIES = [
    SeriesSpec(432, "selic_meta_aa", "D"),
    SeriesSpec(433, "ipca_var_mensal", "M"),
    SeriesSpec(1,   "usd_brl_venda", "D"),
]


def to_monthly(df: pd.DataFrame, how: str = "last") -> pd.DataFrame:
    df = df.copy()
    df["month"] = df["date"].dt.to_period("M").dt.to_timestamp("M")

    if how == "last":
        out = df.sort_values("date").groupby(["series_id", "month"], as_index=False).tail(1)
        out = out[["series_id", "month", "value"]]
    else:
        out = df.groupby(["series_id", "month"], as_index=False)["value"].mean()
        out = out.rename(columns={"value": "value"})
    return out


def compute_ipca_12m(ipca_m: pd.Series) -> pd.Series:
    # ipca_m: var % mensal
    factor = 1 + (ipca_m / 100.0)
    infl_12m = factor.rolling(12).apply(lambda x: (x.prod() - 1) * 100, raw=False)
    return infl_12m


def run(start: str = "2015-01-01", end: str | None = None) -> None:
    end = end or pd.Timestamp.today().strftime("%Y-%m-%d")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    all_df: list[pd.DataFrame] = []
    for s in SERIES:
        df = fetch_sgs_series(s.code, start, end)
        df.to_parquet(RAW_DIR / f"sgs_{s.code}.parquet", index=False)
        all_df.append(df)

    df_all = pd.concat(all_df, ignore_index=True)
    monthly = to_monthly(df_all, how="last")

    wide = (
        monthly.pivot(index="month", columns="series_id", values="value")
        .rename(
            columns={
                432: "selic_meta_aa",
                433: "ipca_var_mensal",
                1: "usd_brl_venda",
            }
        )
        .sort_index()
    )

    # métricas derivadas
    wide["ipca_12m"] = compute_ipca_12m(wide["ipca_var_mensal"])
    wide["selic_real_aprox"] = wide["selic_meta_aa"] - wide["ipca_12m"]

    wide["usd_mom_pct"] = wide["usd_brl_venda"].pct_change() * 100
    wide["usd_yoy_pct"] = wide["usd_brl_venda"].pct_change(12) * 100

    wide["selic_delta_pp"] = wide["selic_meta_aa"].diff()
    wide["ipca12m_delta_pp"] = wide["ipca_12m"].diff()
    wide["usd_delta"] = wide["usd_brl_venda"].diff()

    out = wide.reset_index()
    out.to_parquet(PROCESSED_DIR / "macro_monthly.parquet", index=False)


if __name__ == "__main__":
    run()
