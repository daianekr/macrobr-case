# src/sgs.py
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Tuple

import time
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"


@dataclass(frozen=True)
class SeriesSpec:
    code: int
    name: str
    freq: str  # "D" ou "M" (referência)


def _fmt_br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _chunks_years(
    start: pd.Timestamp, end: pd.Timestamp, years: int = 5
) -> Iterable[Tuple[pd.Timestamp, pd.Timestamp]]:
    """
    Divide [start, end] em janelas de N anos para reduzir timeout e
    respeitar limitações de período.
    """
    cur = start
    while cur <= end:
        chunk_end = min(end, cur + pd.DateOffset(years=years) - pd.Timedelta(days=1))
        yield cur, chunk_end
        cur = chunk_end + pd.Timedelta(days=1)


def _make_session() -> requests.Session:
    """
    Session com retry/backoff (lida com oscilação, 429, 5xx e timeouts).
    """
    s = requests.Session()

    retry = Retry(
        total=6,
        connect=3,
        read=3,
        status=3,
        backoff_factor=1.2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        raise_on_status=False,
        respect_retry_after_header=True,
    )

    adapter = HTTPAdapter(max_retries=retry, pool_connections=10, pool_maxsize=10)
    s.mount("https://", adapter)
    s.mount("http://", adapter)

    s.headers.update(
        {
            "User-Agent": "macrobr-case/1.0 (requests)",
            "Accept": "application/json",
        }
    )
    return s


_SESSION = _make_session()


def _parse_number_ptbr(x: object) -> float | None:
    """
    Converte string numérica do SGS para float sem destruir decimais.

    Regras:
    - Se tiver '.' e ',' -> assume '.' milhar e ',' decimal => remove '.' e troca ',' por '.'
    - Se tiver só ',' -> assume decimal pt-br => troca ',' por '.'
    - Se tiver só '.' -> assume decimal en => mantém
    """
    if x is None:
        return None

    s = str(x).strip().replace("\u00a0", "").replace(" ", "")
    if s == "" or s.lower() == "nan":
        return None

    if "." in s and "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")

    try:
        return float(s)
    except ValueError:
        return None


def fetch_sgs_series(
    code: int,
    start: str,
    end: str,
    *,
    chunk_years: int = 5,
    timeout: Tuple[int, int] = (10, 120),  # (connect_timeout, read_timeout)
    sleep_between_chunks_s: float = 0.2,
) -> pd.DataFrame:
    """
    Baixa uma série do SGS/BCB em JSON e devolve um DataFrame normalizado.

    Args:
        code: código SGS (ex.: 432, 433, 1)
        start/end: 'YYYY-MM-DD'
        chunk_years: tamanho do chunk em anos
        timeout: (connect_timeout, read_timeout)
        sleep_between_chunks_s: pausa leve entre chunks

    Returns:
        DataFrame com colunas: date, value, series_id
    """
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)

    frames: list[pd.DataFrame] = []

    for a, b in _chunks_years(start_ts, end_ts, years=chunk_years):
        params = {
            "formato": "json",
            "dataInicial": _fmt_br(a.date()),
            "dataFinal": _fmt_br(b.date()),
        }
        url = BASE_URL.format(code=code)

        resp = _SESSION.get(url, params=params, timeout=timeout)

        if resp.status_code >= 400:
            snippet = (resp.text or "")[:300]
            raise RuntimeError(
                f"Erro ao baixar série {code} [{params['dataInicial']}..{params['dataFinal']}]: "
                f"HTTP {resp.status_code} - {snippet}"
            )

        try:
            data = resp.json()
        except Exception as e:
            snippet = (resp.text or "")[:300]
            raise RuntimeError(
                f"Resposta inválida (não-JSON) para série {code} "
                f"[{params['dataInicial']}..{params['dataFinal']}]. Trecho: {snippet}"
            ) from e

        df = pd.DataFrame(data)
        if df.empty:
            if sleep_between_chunks_s:
                time.sleep(sleep_between_chunks_s)
            continue

        df["date"] = pd.to_datetime(df["data"], format="%d/%m/%Y", errors="coerce")
        df["value"] = df["valor"].apply(_parse_number_ptbr)
        df["series_id"] = code

        frames.append(df[["date", "value", "series_id"]].dropna(subset=["date"]))

        if sleep_between_chunks_s:
            time.sleep(sleep_between_chunks_s)

    if not frames:
        return pd.DataFrame(columns=["date", "value", "series_id"])

    out = pd.concat(frames, ignore_index=True).sort_values("date").reset_index(drop=True)
    return out
