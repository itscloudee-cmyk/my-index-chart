#!/usr/bin/env python3
"""Fetch US/JP market daily adjusted closes, US Fed rate, and BOJ rate -> data/market_data.json."""

from __future__ import annotations

import io
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import yfinance as yf

TICKERS_PATH = Path("tickers.json")
DEFAULT_TICKERS: list[dict[str, str]] = [
    {"symbol": "^GSPC", "name": "S&P 500", "market": "US", "currency": "USD"},
    {"symbol": "^IXIC", "name": "NASDAQ", "market": "US", "currency": "USD"},
    {"symbol": "^N225", "name": "Nikkei 225", "market": "JP", "currency": "JPY"},
    {"symbol": "1306.T", "name": "TOPIX ETF (1306)", "market": "JP", "currency": "JPY"},
    {"symbol": "2558.T", "name": "S&P 500 JP (2558)", "market": "JP", "currency": "JPY"},
    {"symbol": "1540.T", "name": "Gold ETF JP (1540)", "market": "JP", "currency": "JPY"},
]

START_DATE = "2005-01-01"
OUTPUT_PATH = Path("data/market_data.json")
FRED_API_KEY = os.getenv("FRED_API_KEY", "").strip()
BOJ_DB = os.getenv("BOJ_DB", "FM01").strip()
BOJ_SERIES_CODE = os.getenv("BOJ_SERIES_CODE", "STRDCLUCON").strip()


def load_tickers() -> list[dict[str, str]]:
    if TICKERS_PATH.exists():
        loaded = json.loads(TICKERS_PATH.read_text(encoding="utf-8"))
        if isinstance(loaded, list) and loaded:
            return loaded
    return DEFAULT_TICKERS


def fetch_prices(
    tickers: list[dict[str, str]], start_date: str
) -> tuple[pd.DataFrame, dict[str, str]]:
    """Fetch each ticker safely so a single mistyped/invalid symbol never breaks the run."""
    series_map: dict[str, pd.Series] = {}
    failed: dict[str, str] = {}

    for t in tickers:
        sym = t["symbol"].strip()
        try:
            print(f"[yfinance] Fetching {sym}...")
            hist = yf.download(
                tickers=sym,
                start=start_date,
                interval="1d",
                auto_adjust=True,
                progress=False,
                threads=False,
            )
            if hist is None or hist.empty:
                failed[sym] = "데이터 없음 (종목코드 확인 필요)"
                print(f"  -> FAILED: empty data for {sym}")
                continue

            if isinstance(hist.columns, pd.MultiIndex):
                close_s = hist["Close"].iloc[:, 0].copy()
            else:
                close_s = hist["Close"].copy()

            close_s.index = pd.to_datetime(close_s.index).tz_localize(None)
            close_s = pd.to_numeric(close_s, errors="coerce").dropna().sort_index()
            if close_s.empty:
                failed[sym] = "유효한 종가 없음"
                print(f"  -> FAILED: no valid closes for {sym}")
                continue

            series_map[sym] = close_s
        except Exception as exc:
            failed[sym] = f"조회 오류: {str(exc)[:80]}"
            print(f"  -> FAILED: {sym} ({exc})")

    if not series_map:
        raise RuntimeError("모든 종목 조회에 실패했습니다. tickers.json을 확인하세요.")

    closes = pd.DataFrame(series_map).sort_index()
    return closes, failed


def fetch_us_fed_rate(start_date: str) -> pd.Series:
    """Fetch daily US Effective Federal Funds Rate (DFF) via FRED API or CSV fallback."""
    if FRED_API_KEY:
        print("[FRED API] Fetching DFF...")
        url = "https://api.stlouisfed.org/fred/series/observations"
        params = {
            "series_id": "DFF",
            "api_key": FRED_API_KEY,
            "file_type": "json",
            "observation_start": start_date,
        }
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        obs = resp.json().get("observations", [])
        dates, vals = [], []
        for row in obs:
            v = row.get("value")
            if v in (None, "", "."):
                continue
            dates.append(pd.to_datetime(row["date"]))
            vals.append(float(v))
        if dates:
            return pd.Series(vals, index=dates, name="us_fed").sort_index()

    print("[FRED CSV] Fetching DFF (no API key)...")
    csv_url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF"
    resp = requests.get(csv_url, timeout=30)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text))
    date_col, val_col = df.columns[0], df.columns[1]
    df[date_col] = pd.to_datetime(df[date_col])
    df[val_col] = pd.to_numeric(df[val_col], errors="coerce")
    df = df.dropna(subset=[val_col])
    s = pd.Series(df[val_col].values, index=df[date_col], name="us_fed").sort_index()
    return s[s.index >= pd.to_datetime(start_date)]


def _parse_boj_date(raw_date: Any) -> pd.Timestamp | None:
    text = str(raw_date).strip()
    for fmt in ("%Y%m%d", "%Y%m", "%Y-%m-%d", "%Y/%m/%d", "%Y/%m"):
        try:
            return pd.to_datetime(datetime.strptime(text, fmt))
        except ValueError:
            continue
    return None


def fetch_boj_rate(start_date: str) -> pd.Series:
    """Fetch BOJ policy/reference rate via official BOJ Time-Series Data Search API."""
    start_ym = start_date[:4] + start_date[5:7]
    end_ym = datetime.now(timezone.utc).strftime("%Y%m")
    url = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
    params = {
        "format": "json",
        "lang": "en",
        "db": BOJ_DB,
        "code": BOJ_SERIES_CODE,
        "startDate": start_ym,
        "endDate": end_ym,
    }
    print(f"[BOJ API] Fetching {BOJ_DB}'{BOJ_SERIES_CODE}...")
    try:
        resp = requests.get(
            url,
            params=params,
            headers={"Accept-Encoding": "gzip"},
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()

        dates: list[pd.Timestamp] = []
        vals: list[float] = []
        for entry in payload.get("RESULTSET", []):
            values_block = entry.get("VALUES", {})
            raw_dates = values_block.get("SURVEY_DATES", [])
            raw_vals = values_block.get("VALUES", [])
            for d_raw, v_raw in zip(raw_dates, raw_vals):
                if v_raw is None:
                    continue
                dt = _parse_boj_date(d_raw)
                if dt is None:
                    continue
                try:
                    val = float(v_raw)
                except (TypeError, ValueError):
                    continue
                dates.append(dt)
                vals.append(val)
        if dates:
            return pd.Series(vals, index=dates, name="jp_boj").sort_index()
        print("[BOJ API] Warning: Parsed 0 observations. Check BOJ_SERIES_CODE.")
    except Exception as exc:
        print(f"[BOJ API] Warning: Failed to fetch live BOJ data ({exc}).")

    if OUTPUT_PATH.exists():
        try:
            old = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            old_dates = old.get("dates", [])
            old_boj = old.get("rates", {}).get("jp_boj", [])
            if old_dates and old_boj and len(old_dates) == len(old_boj):
                s = pd.Series(old_boj, index=pd.to_datetime(old_dates), name="jp_boj")
                return pd.to_numeric(s, errors="coerce").dropna().sort_index()
        except Exception:
            pass
    return pd.Series(dtype=float, name="jp_boj")


def main() -> None:
    tickers = load_tickers()
    prices, failed_tickers = fetch_prices(tickers, START_DATE)
    us_fed = fetch_us_fed_rate(START_DATE)
    jp_boj = fetch_boj_rate(START_DATE)

    common_index = prices.index.sort_values().unique()
    prices_aligned = prices.reindex(common_index).ffill()

    us_fed = us_fed[~us_fed.index.duplicated(keep="last")].sort_index()
    jp_boj = jp_boj[~jp_boj.index.duplicated(keep="last")].sort_index()
    fed_aligned = us_fed.reindex(common_index.union(us_fed.index)).sort_index().ffill().reindex(common_index)
    boj_aligned = jp_boj.reindex(common_index.union(jp_boj.index)).sort_index().ffill().reindex(common_index)

    def series_to_list(s: pd.Series, decimals: int = 4) -> list[float | None]:
        out: list[float | None] = []
        for val in s.values:
            if pd.isna(val):
                out.append(None)
            else:
                out.append(round(float(val), decimals))
        return out

    payload = {
        "updated_at": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "start_date": common_index[0].strftime("%Y-%m-%d"),
        "end_date": common_index[-1].strftime("%Y-%m-%d"),
        "tickers": tickers,
        "failed_tickers": failed_tickers,
        "dates": [d.strftime("%Y-%m-%d") for d in common_index],
        "prices": {
            t["symbol"]: series_to_list(prices_aligned[t["symbol"]], decimals=2)
            for t in tickers
            if t["symbol"] in prices_aligned.columns
        },
        "rates": {
            "us_fed": series_to_list(fed_aligned, decimals=3),
            "jp_boj": series_to_list(boj_aligned, decimals=3),
        },
        "rate_meta": {
            "us_fed": "미국 연준 기준금리 (FRED DFF, %)",
            "jp_boj": f"일본은행 금리 (BOJ {BOJ_DB}'{BOJ_SERIES_CODE}, %)",
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[Done] Saved {len(common_index)} daily rows ({len(failed_tickers)} failed) to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
