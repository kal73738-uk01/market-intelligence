import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import pytz
import time
import yfinance as yf

# ==========================================
# 1. PAGE CONFIG & PREMIUM DARK TERMINAL UI
# ==========================================
st.set_page_config(
    page_title="MCX Institutional Pro Terminal",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

IST = pytz.timezone("Asia/Kolkata")

st.markdown("""
<style>
    .block-container { padding-top: 0.9rem; padding-bottom: 2rem; max-width: 99%; }
    .banner-wait {
        background: linear-gradient(135deg, #1e293b, #0f172a);
        border-left: 6px solid #f59e0b;
        padding: 14px 16px; border-radius: 10px; color: #f8fafc; margin-bottom: 12px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.25);
    }
    .banner-buy {
        background: linear-gradient(135deg, #064e3b, #022c22);
        border-left: 6px solid #10b981;
        padding: 14px 16px; border-radius: 10px; color: #ecfdf5; margin-bottom: 12px;
        box-shadow: 0 4px 14px rgba(16,185,129,0.2);
    }
    .banner-sell {
        background: linear-gradient(135deg, #7f1d1d, #450a0a);
        border-left: 6px solid #ef4444;
        padding: 14px 16px; border-radius: 10px; color: #fef2f2; margin-bottom: 12px;
        box-shadow: 0 4px 14px rgba(239,68,68,0.2);
    }
    .time-badge {
        background: #0f172a; border: 1px solid #38bdf8; color: #38bdf8;
        padding: 6px 12px; border-radius: 8px; font-weight: 700; font-size: 0.88rem;
        display: inline-block;
    }
    .bias-bar {
        display: flex; justify-content: space-between; align-items: center;
        background: #111827; border: 1px solid #1f2937; border-radius: 8px;
        padding: 10px 14px; margin-bottom: 10px; font-size: 0.9rem;
    }
    .pill-bull { background: #064e3b; color: #34d399; border: 1px solid #10b981; padding: 3px 10px; border-radius: 20px; font-weight: 700; }
    .pill-bear { background: #7f1d1d; color: #f87171; border: 1px solid #ef4444; padding: 3px 10px; border-radius: 20px; font-weight: 700; }
    .pill-side { background: #334155; color: #fbbf24; border: 1px solid #f59e0b; padding: 3px 10px; border-radius: 20px; font-weight: 700; }
    .level-box {
        background: #111827; border: 1px solid #1f2937; border-radius: 10px;
        padding: 14px; margin-bottom: 10px; font-size: 0.9rem; line-height: 1.7;
    }
    .cpr-grid {
        display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin-top: 8px;
    }
    .cpr-card {
        background: #0f172a; border: 1px solid #1e293b; border-radius: 6px;
        padding: 8px 4px; text-align: center; font-size: 0.8rem;
    }
    .check-pass { color: #34d399; font-weight: 600; }
    .check-fail { color: #f87171; font-weight: 600; }
    .check-wait { color: #fbbf24; font-weight: 500; }
</style>
""", unsafe_allow_html=True)

MCX_SPECS = {
    "Natural Gas": {
        "mini_name": "Natural Gas Mini (NATGASMINI)",
        "mega_name": "Natural Gas Mega (NATURALGAS)",
        "yf_ticker": "NG=F",
        "mini_lot": 250,
        "mega_lot": 1250,
        "step": 5
    },
    "Crude Oil": {
        "mini_name": "Crude Oil Mini (CRUDEOILM)",
        "mega_name": "Crude Oil Mega (CRUDEOIL)",
        "yf_ticker": "CL=F",
        "mini_lot": 10,
        "mega_lot": 100,
        "step": 50
    }
}


# ==========================================
# 2. LIVE USD/INR & SAFE DATA ENGINE
# ==========================================
@st.cache_data(ttl=600, show_spinner=False)
def get_usd_inr():
    try:
        hist = yf.Ticker("INR=X").history(period="2d")
        if hist is not None and not hist.empty:
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)
            val = pd.to_numeric(hist["Close"], errors="coerce").dropna()
            if not val.empty:
                return round(float(val.iloc[-1]), 2)
    except Exception:
        pass
    return 84.50

def generate_backup_data(yf_ticker: str, yf_tf: str, usd_inr: float):
    periods = 100
    mins = 15 if "15" in yf_tf else 5
    now = datetime.now(IST)
    dates = [now - timedelta(minutes=mins * (periods - i)) for i in range(periods)]
    base_usd = 3.10 if "NG" in yf_ticker else 70.0
    np.random.seed(42 if "NG" in yf_ticker else 99)
    returns = np.random.randn(periods) * (base_usd * 0.002)
    close_usd = base_usd + np.cumsum(returns)
    df = pd.DataFrame({
        "timestamp": dates,
        "Open": ((close_usd - returns * 0.5) * usd_inr).round(2),
        "High": ((close_usd + np.abs(returns * 1.4)) * usd_inr).round(2),
        "Low": ((close_usd - np.abs(returns * 1.4)) * usd_inr).round(2),
        "Close": (close_usd * usd_inr).round(2),
        "Volume": np.random.randint(1500, 18000, size=periods).astype(float)
    })
    return df, round(float(close_usd[-1]), 3), 0.0

@st.cache_data(ttl=45, show_spinner=False)
def fetch_market_data(yf_ticker: str, yf_tf: str, usd_inr: float, price_offset: float):
    is_live = False
    df = None
    usd_ltp = 0.0
    pct_chg = 0.0

    try:
        hist = yf.Ticker(yf_ticker).history(period="5d", interval=yf_tf)
        if hist is not None and not hist.empty and len(hist) >= 30:
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)
            hist = hist.reset_index()
            t_col = "Datetime" if "Datetime" in hist.columns else "Date"
            hist["timestamp"] = pd.to_datetime(hist[t_col])
            if hist["timestamp"].dt.tz is None:
                hist["timestamp"] = hist["timestamp"].dt.tz_localize("UTC").dt.tz_convert(IST)
            else:
                hist["timestamp"] = hist["timestamp"].dt.tz_convert(IST)

            df_raw = hist[["timestamp", "Open", "High", "Low", "Close", "Volume"]].copy()
            for col in ["Open", "High", "Low", "Close"]:
                df_raw[col] = pd.to_numeric(df_raw[col], errors="coerce")
            df_raw["Volume"] = pd.to_numeric(df_raw["Volume"], errors="coerce").fillna(1.0)
            df_raw = df_raw.dropna(subset=["Open", "High", "Low", "Close"]).reset_index(drop=True)

            if len(df_raw) >= 30:
                usd_ltp = round(float(df_raw["Close"].iloc[-1]), 3)
                first_close = float(df_raw["Close"].iloc[max(0, len(df_raw) - 25)])
                pct_chg = round(((usd_ltp - first_close) / max(0.0001, first_close)) * 100.0, 2)

                df = df_raw.copy()
                for col in ["Open", "High", "Low", "Close"]:
                    df[col] = (df[col] * usd_inr + price_offset).round(2)
                is_live = True
    except Exception:
        pass

    if df is None or len(df) < 30:
        df, usd_ltp, pct_chg = generate_backup_data(yf_ticker, yf_tf, usd_inr)

    return df.tail(150).reset_index(drop=True), is_live, usd_ltp, pct_chg


# ==========================================
# 3. INSTITUTIONAL TECHNICAL & ACCURACY ENGINE
# ==========================================
def compute_supertrend(df, multiplier=3.0):
    hl2 = (df["High"] + df["Low"]) / 2.0
    upperband = hl2 + (multiplier * df["ATR"])
    lowerband = hl2 - (multiplier * df["ATR"])

    u_arr = np.asarray(upperband, dtype=float).copy()
    l_arr = np.asarray(lowerband, dtype=float).copy()
    c_arr = np.asarray(df["Close"], dtype=float).copy()

    n = len(df)
    f_up = u_arr.copy()
    f_low = l_arr.copy()
    st_dir = np.ones(n, dtype=int)
    st_line = np.zeros(n, dtype=float)
    st_line[0] = f_low[0]

    for i in range(1, n):
        if (u_arr[i] < f_up[i - 1]) or (c_arr[i - 1] > f_up[i - 1]):
            f_up[i] = u_arr[i]
        else:
            f_up[i] = f_up[i - 1]

        if (l_arr[i] > f_low[i - 1]) or (c_arr[i - 1] < f_low[i - 1]):
            f_low[i] = l_arr[i]
        else:
            f_low[i] = f_low[i - 1]

        if st_dir[i - 1] == -1 and c_arr[i] > f_up[i - 1]:
            st_dir[i] = 1
        elif st_dir[i - 1] == 1 and c_arr[i] < f_low[i - 1]:
            st_dir[i] = -1
        else:
            st_dir[i] = st_dir[i - 1]

        st_line[i] = f_low[i] if st_dir[i] == 1 else f_up[i]

    df["Supertrend"] = np.round(st_line, 2)
    df["ST_Dir"] = st_dir
    return df

def compute_cpr(df):
    dates = sorted(df["timestamp"].dt.date.unique())
    prev_df = df[df["timestamp"].dt.date == dates[-2]] if len(dates) >= 2 else df.iloc[:max(5, len(df) // 2)]
    if prev_df.empty:
        prev_df = df
    h = float(prev_df["High"].max())
    l = float(prev_df["Low"].min())
    c = float(prev_df["Close"].iloc[-1])
    p = (h + l + c) / 3.0
    bc = (h + l) / 2.0
    tc = (p - bc) + p
    return {
        "P": round(p, 2),
        "TC": round(max(tc, bc), 2),
        "BC": round(min(tc, bc), 2),
        "R1": round((2 * p) - l, 2),
        "S1": round((2 * p) - h, 2)
    }

def analyze_market(df, sensitivity="Strict Institutional"):
    df = df.reset_index(drop=True).copy()

    # Moving Averages
    df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
    df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()

    # Session VWAP
    df["date"] = df["timestamp"].dt.date
    df["typ"] = (df["High"] + df["Low"] + df["Close"]) / 3.0
    df["vol_cl"] = df["Volume"].replace(0, 1.0)
    df["VWAP"] = (df["typ"] * df["vol_cl"]).groupby(df["date"]).cumsum() / df["vol_cl"].groupby(df["date"]).cumsum()

    # ATR & Supertrend
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - df["Close"].shift(1)).abs(),
        (df["Low"] - df["Close"].shift(1)).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1 / 14, adjust=False).mean().bfill()
    df = compute_supertrend(df)

    # RSI
    delta = df["Close"].diff()
    gain = delta.where(delta > 0, 0.0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0.0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df["RSI"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    # ADX
    up = df["High"].diff()
    dn = -df["Low"].diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    trs = tr.ewm(alpha=1 / 14, adjust=False).mean().replace(0, np.nan)
    pdi = 100.0 * (pd.Series(pdm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / trs)
    mdi = 100.0 * (pd.Series(mdm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / trs)
    dx = 100.0 * ((pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan))
    df["ADX"] = dx.ewm(alpha=1 / 14, adjust=False).mean().fillna(15.0)

    # Institutional Volume Ratio
    df["Vol_Avg"] = df["vol_cl"].rolling(20, min_periods=1).mean().replace(0, 1.0)
    df["Vol_Ratio"] = (df["vol_cl"] / df["Vol_Avg"]).fillna(1.0)

    # 3-Candle Breakout Levels
    df["P3_High"] = df["High"].shift(1).rolling(3).max()
    df["P3_Low"] = df["Low"].shift(1).rolling(3).min()

    adx_min = 20.0 if "Strict" in sensitivity else 17.0
    rsi_b, rsi_s = (56.0, 44.0) if "Strict" in sensitivity else (53.0, 47.0)

    # Weighted Institutional Accuracy Score (0 to 100%)
    bull_score = (
        (df["ST_Dir"] == 1).astype(int) * 20
        + (df["EMA9"] > df["EMA21"]).astype(int) * 15
        + (df["Close"] > df["VWAP"]).astype(int) * 15
        + (df["RSI"] >= rsi_b).astype(int) * 15
        + (df["ADX"] >= adx_min).astype(int) * 15
        + (df["Vol_Ratio"] >= 1.1).astype(int) * 10
        + (df["Close"] > df["P3_High"]).fillna(False).astype(int) * 10
    )
    bear_score = (
        (df["ST_Dir"] == -1).astype(int) * 20
        + (df["EMA9"] < df["EMA21"]).astype(int) * 15
        + (df["Close"] < df["VWAP"]).astype(int) * 15
        + (df["RSI"] <= rsi_s).astype(int) * 15
        + (df["ADX"] >= adx_min).astype(int) * 15
        + (df["Vol_Ratio"] >= 1.1).astype(int) * 10
        + (df["Close"] < df["P3_Low"]).fillna(False).astype(int) * 10
    )
    df["Bull_Acc"] = bull_score
    df["Bear_Acc"] = bear_score

    # Strict Breakout Triggers
    bull = (
        (df["ST_Dir"] == 1)
        & (df["EMA9"] > df["EMA21"])
        & (df["Close"] > df["VWAP"])
        & (df["RSI"] >= rsi_b)
        & (df["ADX"] >= adx_min)
        & (df["Close"] > df["P3_High"])
    ).fillna(False)

    bear = (
        (df["ST_Dir"] == -1)
        & (df["EMA9"] < df["EMA21"])
        & (df["Close"] < df["VWAP"])
        & (df["RSI"] <= rsi_s)
        & (df["ADX"] >= adx_min)
        & (df["Close"] < df["P3_Low"])
    ).fillna(False)

    prev_bull = bull.shift(1).fillna(False).astype(bool)
    prev_bear = bear.shift(1).fillna(False).astype(bool)

    df["Trigger"] = "NONE"
    df.loc[bull & (~prev_bull), "Trigger"] = "BUY"
    df.loc[bear & (~prev_bear), "Trigger"] = "SELL"

    # Signal Backtest & Win Rate Engine
    signal_log = []
    wins = 0
    losses = 0

    for idx_val, row in df[df["Trigger"].isin(["BUY", "SELL"])].iterrows():
        i = int(idx_val)
        sig = row["Trigger"]
        entry = round(float(row["Close"]), 2)
        risk = round(1.5 * max(float(row["ATR"]), entry * 0.003), 2)
        acc_val = int(row["Bull_Acc"] if sig == "BUY" else row["Bear_Acc"])

        if sig == "BUY":
            sl = round(entry - risk, 2)
            t1 = round(entry + (risk * 1.8), 2)
            t2 = round(entry + (risk * 2.8), 2)
        else:
            sl = round(entry + risk, 2)
            t1 = round(entry - (risk * 1.8), 2)
            t2 = round(entry - (risk * 2.8), 2)

        outcome = "ACTIVE"
        for _, f_row in df.iloc[i + 1:].iterrows():
            if sig == "BUY":
                if f_row["Low"] <= sl:
                    outcome = "SL HIT"
                    losses += 1
                    break
                if f_row["High"] >= t2:
                    outcome = "T2 HIT"
                    wins += 1
                    break
                if f_row["High"] >= t1:
                    outcome = "T1 HIT"
                    wins += 1
                    break
            else:
                if f_row["High"] >= sl:
                    outcome = "SL HIT"
                    losses += 1
                    break
                if f_row["Low"] <= t2:
                    outcome = "T2 HIT"
                    wins += 1
                    break
                if f_row["Low"] <= t1:
                    outcome = "T1 HIT"
                    wins += 1
                    break

        signal_log.append({
            "idx": i,
            "Time": row["timestamp"].strftime("%d %b %I:%M %p"),
            "Signal": sig,
            "Accuracy": f"{acc_val}%",
            "Acc_Num": acc_val,
            "Entry": entry,
            "SL": sl,
            "T1": t1,
            "T2": t2,
            "Outcome": outcome,
            "Risk": risk
        })

    closed_trades = wins + losses
    win_rate = round((wins / closed_trades) * 100.0, 1) if closed_trades > 0 else 0.0

    last = df.iloc[-1]
    ltp = round(float(last["Close"]), 2)
    b_acc = int(last["Bull_Acc"])
    s_acc = int(last["Bear_Acc"])

    # Determine Overall Market Bias & Current Accuracy Score
    if b_acc >= 75:
        bias_label, bias_class, live_acc = "STRONG BULLISH", "pill-bull", b_acc
    elif b_acc >= 55 and b_acc > s_acc:
        bias_label, bias_class, live_acc = "BULLISH BIAS", "pill-bull", b_acc
    elif s_acc >= 75:
        bias_label, bias_class, live_acc = "STRONG BEARISH", "pill-bear", s_acc
    elif s_acc >= 55 and s_acc > b_acc:
        bias_label, bias_class, live_acc = "BEARISH BIAS", "pill-bear", s_acc
    else:
        bias_label, bias_class, live_acc = "SIDEWAYS / CHOPPY", "pill-side", max(b_acc, s_acc)

    # Fresh Active Setup Check (within last 2 candles)
    active_setup = None
    if signal_log:
        ls = signal_log[-1]
        candles_ago = (len(df) - 1) - ls["idx"]
        if candles_ago <= 2 and ls["Outcome"] == "ACTIVE" and abs(ltp - ls["Entry"]) <= (1.2 * float(last["ATR"])):
            active_setup = ls

    # 7-Point Institutional Checklist
    is_bull_dom = b_acc >= s_acc
    chk = [
        ("PASS" if (last["ST_Dir"] == (1 if is_bull_dom else -1)) else "WAIT",
         f"Supertrend ({'UP' if last['ST_Dir'] == 1 else 'DOWN'}): ₹{round(float(last['Supertrend']), 2)}"),
        ("PASS" if ((last["EMA9"] > last["EMA21"]) if is_bull_dom else (last["EMA9"] < last["EMA21"])) else "WAIT",
         f"EMA 9 / 21: ₹{round(float(last['EMA9']), 2)} / ₹{round(float(last['EMA21']), 2)}"),
        ("PASS" if ((last["Close"] > last["VWAP"]) if is_bull_dom else (last["Close"] < last["VWAP"])) else "WAIT",
         f"Price vs VWAP: ₹{ltp} vs ₹{round(float(last['VWAP']), 2)}"),
        ("PASS" if ((last["RSI"] >= rsi_b) if is_bull_dom else (last["RSI"] <= rsi_s)) else "WAIT",
         f"RSI Momentum: {round(float(last['RSI']), 1)} (Target: {'≥'+str(int(rsi_b)) if is_bull_dom else '≤'+str(int(rsi_s))})"),
        ("PASS" if last["ADX"] >= adx_min else "WAIT",
         f"ADX Trend Strength: {round(float(last['ADX']), 1)} (Min: {adx_min})"),
        ("PASS" if last["Vol_Ratio"] >= 1.1 else "WAIT",
         f"Volume Spike: {round(float(last['Vol_Ratio']), 2)}x of 20-Candle Avg"),
        ("PASS" if (bool(last["Close"] > last["P3_High"]) if is_bull_dom else bool(last["Close"] < last["P3_Low"])) else "WAIT",
         f"3-Candle Breakout Level: ₹{round(float(last['P3_High'] if is_bull_dom else last['P3_Low']), 2)}")
    ]

    return {
        "df": df,
        "ltp": ltp,
        "vwap": round(float(last["VWAP"]), 2),
        "rsi": round(float(last["RSI"]), 1),
        "adx": round(float(last["ADX"]), 1),
        "cpr": compute_cpr(df),
        "bias_label": bias_label,
        "bias_class": bias_class,
        "live_acc": live_acc,
        "win_rate": win_rate,
        "wins": wins,
        "losses": losses,
        "total_sigs": len(signal_log),
        "active_setup": active_setup,
        "log": signal_log,
        "check": chk
    }


# ==========================================
# 4. SIDEBAR & HEADER
# ==========================================
usd_inr = get_usd_inr()

with st.sidebar:
    st.markdown("## ⚙️ Terminal Settings")
    contract_type = st.radio("📦 Contract Type", ["Mini", "Mega"], index=0, horizontal=True)
    tf_choice = st.selectbox("⏱️ Timeframe", ["15 Minute", "5 Minute"], index=0)
    sens_choice = st.radio("🎯 Signal Sensitivity", ["Strict Institutional", "Standard"], index=0)
    risk_cap = st.number_input("💰 Max Risk Per Trade (₹)", value=1500, step=250)
    show_cpr_lines = st.toggle("📏 Show CPR Pivot on Chart", value=True)
    st.divider()
    st.markdown("### 🔧 MCX Price Adjust (Optional)")
    st.caption("US aur MCX rate me farq match karne ke liye:")
    ng_offset = st.number_input("Natural Gas Offset (₹)", value=0.0, step=1.0)
    cr_offset = st.number_input("Crude Oil Offset (₹)", value=0.0, step=5.0)
    st.divider()
    auto_ref = st.toggle("🔄 Auto-Refresh (30s)", value=False)
    st.caption(f"Live USD/INR: ₹{usd_inr}")

yf_tf = "15m" if "15" in tf_choice else "5m"
now_ist_str = datetime.now(IST).strftime("%d %b %Y | %I:%M:%S %p IST")

c1, c2, c3 = st.columns([2.5, 1.5, 0.8])
c1.markdown("## ⚡ MCX Institutional Pro Terminal")
c2.markdown(f"<div style='padding-top:8px;'><span class='time-badge'>🕒 {now_ist_str}</span></div>", unsafe_allow_html=True)
if c3.button("🔄 Refresh Now", use_container_width=True):
    st.cache_data.clear()
    st.rerun()


# ==========================================
# 5. DATA FETCH & PANEL RENDERER
# ==========================================
def process_commodity(key, offset):
    spec = MCX_SPECS[key]
    df, is_live, usd_ltp, pct_chg = fetch_market_data(spec["yf_ticker"], yf_tf, usd_inr, offset)
    an = analyze_market(df, sens_choice)
    is_mini = contract_type == "Mini"
    return {
        "name": spec["mini_name"] if is_mini else spec["mega_name"],
        "lot": spec["mini_lot"] if is_mini else spec["mega_lot"],
        "step": spec["step"],
        "is_live": is_live,
        "usd_ltp": usd_ltp,
        "pct_chg": pct_chg,
        "an": an
    }

ng_data = process_commodity("Natural Gas", ng_offset)
cr_data = process_commodity("Crude Oil", cr_offset)

if ng_data["is_live"] or cr_data["is_live"]:
    st.success(f"🟢 **Connected (No-Login Mode)** — Live Global NYMEX Feed Scaled at USD/INR ₹{usd_inr} | Contract: **{contract_type}**")
else:
    st.warning("⚠️ **Market Closed / Offline Fallback** — Showing Safe Backup Chart.")

def draw_panel(data):
    name, an = data["name"], data["an"]
    act, chk, cpr = an["active_setup"], an["check"], an["cpr"]

    st.markdown(f"### 🔥 {name}")

    # Bias + Live Trade Accuracy + Win Rate Strip
    wr_txt = f"{an['win_rate']}% ({an['wins']}W/{an['losses']}L)" if (an["wins"] + an["losses"]) > 0 else "No Closed Trades"
    st.markdown(
        f"<div class='bias-bar'>"
        f"<span><b>Market Bias:</b> <span class='{an['bias_class']}'>{an['bias_label']}</span></span>"
        f"<span>🎯 <b>Setup Accuracy:</b> <b style='color:#38bdf8;'>{an['live_acc']}%</b></span>"
        f"<span>🏆 <b>Backtest Win Rate:</b> <b style='color:#34d399;'>{wr_txt}</b></span>"
        f"</div>",
        unsafe_allow_html=True
    )

    # Signal Banner
    if act is None:
        st.markdown(
            f"<div class='banner-wait'>"
            f"<h4 style='margin:0; color:#fbbf24;'>🚫 NO FRESH SETUP — WAIT FOR CONFIRMATION (Accuracy: {an['live_acc']}%)</h4>"
            f"<p style='margin:4px 0 0 0; font-size:0.88rem;'>Strict institutional breakout ka wait karein. Checklist tab me missing conditions dekhein.</p>"
            f"</div>",
            unsafe_allow_html=True
        )
    elif act["Signal"] == "BUY":
        st.markdown(
            f"<div class='banner-buy'>"
            f"<h4 style='margin:0; color:#34d399;'>🟢 BUY SETUP CONFIRMED ({act['Time']}) — Accuracy: {act['Accuracy']}</h4>"
            f"<p style='margin:5px 0 0 0; font-size:0.93rem;'><b>Entry:</b> ₹{act['Entry']} &nbsp;|&nbsp; <b>SL:</b> ₹{act['SL']} &nbsp;|&nbsp; <b>T1:</b> ₹{act['T1']} &nbsp;|&nbsp; <b>T2:</b> ₹{act['T2']}</p>"
            f"</div>",
            unsafe_allow_html=True
        )
    else:
        st.markdown(
            f"<div class='banner-sell'>"
            f"<h4 style='margin:0; color:#f87171;'>🔴 SELL SETUP CONFIRMED ({act['Time']}) — Accuracy: {act['Accuracy']}</h4>"
            f"<p style='margin:5px 0 0 0; font-size:0.93rem;'><b>Entry:</b> ₹{act['Entry']} &nbsp;|&nbsp; <b>SL:</b> ₹{act['SL']} &nbsp;|&nbsp; <b>T1:</b> ₹{act['T1']} &nbsp;|&nbsp; <b>T2:</b> ₹{act['T2']}</p>"
            f"</div>",
            unsafe_allow_html=True
        )

    # Key Metric Row (Includes Both MCX ₹ & NYMEX $)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("MCX Scaled LTP", f"₹ {an['ltp']}", f"{data['pct_chg']}%")
    m2.metric("NYMEX Global ($)", f"$ {data['usd_ltp']}")
    m3.metric("VWAP", f"₹ {an['vwap']}")
    m4.metric("RSI / ADX", f"{an['rsi']} / {an['adx']}")

    # 3-Row Institutional Chart (Price + EMA9/21 + VWAP + Supertrend | Volume | RSI)
    df = an["df"].tail(65).copy()
    st_up = np.where(df["ST_Dir"] == 1, df["Supertrend"], np.nan)
    st_dn = np.where(df["ST_Dir"] == -1, df["Supertrend"], np.nan)
    vol_colors = np.where(df["Close"] >= df["Open"], "rgba(16,185,129,0.55)", "rgba(239,68,68,0.55)")

    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        row_heights=[0.62, 0.16, 0.22], vertical_spacing=0.03
    )

    fig.add_trace(go.Candlestick(
        x=df["timestamp"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name="Price"
    ), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["EMA9"], line=dict(color="#38bdf8", width=1.4), name="EMA 9"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["EMA21"], line=dict(color="#f59e0b", width=1.4), name="EMA 21"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["VWAP"], line=dict(color="#c084fc", width=1.5, dash="dot"), name="VWAP"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=st_up, line=dict(color="#10b981", width=2), name="ST Up"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=st_dn, line=dict(color="#ef4444", width=2), name="ST Down"), row=1, col=1)

    if show_cpr_lines:
        fig.add_hline(y=cpr["P"], line_dash="dash", line_color="#64748b", line_width=1, row=1, col=1)

    buys = df[df["Trigger"] == "BUY"]
    sells = df[df["Trigger"] == "SELL"]
    if not buys.empty:
        fig.add_trace(go.Scatter(
            x=buys["timestamp"], y=buys["Low"] * 0.997, mode="markers+text", text="BUY",
            textposition="bottom center", marker=dict(symbol="triangle-up", size=12, color="#10b981"), name="BUY"
        ), row=1, col=1)
    if not sells.empty:
        fig.add_trace(go.Scatter(
            x=sells["timestamp"], y=sells["High"] * 1.003, mode="markers+text", text="SELL",
            textposition="top center", marker=dict(symbol="triangle-down", size=12, color="#ef4444"), name="SELL"
        ), row=1, col=1)

    # Volume Subplot
    fig.add_trace(go.Bar(x=df["timestamp"], y=df["Volume"], marker_color=vol_colors, name="Volume"), row=2, col=1)

    # RSI Subplot
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["RSI"], line=dict(color="#a78bfa", width=1.6), name="RSI"), row=3, col=1)
    fig.add_hline(y=56, line_dash="dot", line_color="#10b981", row=3, col=1)
    fig.add_hline(y=44, line_dash="dot", line_color="#ef4444", row=3, col=1)

    fig.update_layout(
        template="plotly_dark", height=520,
        margin=dict(l=8, r=8, t=10, b=8),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, font=dict(size=10))
    )
    st.plotly_chart(fig, use_container_width=True)

    # Bottom Pro Tabs
    t1, t2, t3 = st.tabs(["🔍 Checklist & CPR", "🎯 Option Strike & P/L", "📜 Signal History & Win Rate"])

    with t1:
        for status, desc in chk:
            if status == "PASS":
                st.markdown(f"✅ <span class='check-pass'>{desc}</span>", unsafe_allow_html=True)
            else:
                st.markdown(f"⏳ <span class='check-wait'>{desc}</span>", unsafe_allow_html=True)

        cpr_pos = "Above TC (Bullish Zone)" if an["ltp"] > cpr["TC"] else ("Below BC (Bearish Zone)" if an["ltp"] < cpr["BC"] else "Inside CPR (Sideways Zone)")
        st.markdown(
            f"<div class='level-box' style='margin-top:10px;'>"
            f"<b>📐 CPR Institutional Levels</b> — <span style='color:#38bdf8;'>{cpr_pos}</span>"
            f"<div class='cpr-grid'>"
            f"<div class='cpr-card'><span style='color:#f87171;'>R1</span><br><b>₹{cpr['R1']}</b></div>"
            f"<div class='cpr-card'><span style='color:#fbbf24;'>TC</span><br><b>₹{cpr['TC']}</b></div>"
            f"<div class='cpr-card'><span style='color:#38bdf8;'>Pivot</span><br><b>₹{cpr['P']}</b></div>"
            f"<div class='cpr-card'><span style='color:#fbbf24;'>BC</span><br><b>₹{cpr['BC']}</b></div>"
            f"<div class='cpr-card'><span style='color:#34d399;'>S1</span><br><b>₹{cpr['S1']}</b></div>"
            f"</div></div>",
            unsafe_allow_html=True
        )

    with t2:
        step = data["step"]
        lot = data["lot"]
        atm = int(round(an["ltp"] / step) * step)
        if act is None:
            st.markdown(
                f"<div class='level-box'>"
                f"🚫 <b>Wait Mode:</b> Abhi koi active breakout trade nahi hai.<br>"
                f"📦 <b>Selected Contract:</b> {contract_type} (1 Lot = {lot} Qty)<br>"
                f"📍 <b>Nearest ATM Strike:</b> {atm} CE / PE<br>"
                f"📊 <b>Current Setup Strength:</b> {an['live_acc']}%"
                f"</div>",
                unsafe_allow_html=True
            )
        else:
            opt = "CE" if act["Signal"] == "BUY" else "PE"
            itm = (atm - step) if opt == "CE" else (atm + step)
            risk_pts = act["Risk"]
            t1_pts = round(risk_pts * 1.8, 2)
            t2_pts = round(risk_pts * 2.8, 2)

            risk_per_lot = round(risk_pts * lot, 0)
            t1_profit_lot = round(t1_pts * lot, 0)
            t2_profit_lot = round(t2_pts * lot, 0)
            rec_lots = max(1, int(risk_cap // max(1, risk_per_lot)))

            st.markdown(
                f"<div class='level-box'>"
                f"✅ <b>Trade Direction:</b> {act['Signal']} ({opt} Option) &nbsp;|&nbsp; 🎯 <b>Accuracy:</b> {act['Accuracy']}<br>"
                f"🎯 <b>Best Strikes:</b> ATM <b>{atm} {opt}</b> &nbsp;|&nbsp; Safe ITM <b>{itm} {opt}</b><br>"
                f"📦 <b>Contract & Qty:</b> {contract_type} ({lot} Qty/Lot) → Suggested: <b>{rec_lots} Lot(s)</b><br>"
                f"🔴 <b>Risk / Lot (at SL):</b> ₹{int(risk_per_lot):,} &nbsp;|&nbsp; Total Risk: <b>₹{int(risk_per_lot * rec_lots):,}</b><br>"
                f"🟢 <b>T1 Profit (1:1.8):</b> ₹{int(t1_profit_lot):,}/lot &nbsp;|&nbsp; Total: <b>₹{int(t1_profit_lot * rec_lots):,}</b><br>"
                f"🚀 <b>T2 Profit (1:2.8):</b> ₹{int(t2_profit_lot):,}/lot &nbsp;|&nbsp; Total: <b>₹{int(t2_profit_lot * rec_lots):,}</b>"
                f"</div>",
                unsafe_allow_html=True
            )

    with t3:
        st.caption(f"Total Signals: {an['total_sigs']} | Wins (T1/T2): {an['wins']} | SL Hit: {an['losses']} | Win Rate: {an['win_rate']}%")
        if an["log"]:
            log_df = pd.DataFrame(an["log"][-8:][::-1])[["Time", "Signal", "Accuracy", "Entry", "SL", "T1", "T2", "Outcome"]]
            st.dataframe(log_df, use_container_width=True, hide_index=True)
        else:
            st.info("Recent candles me koi strict institutional breakout signal nahi bana.")

col_L, col_R = st.columns(2)
with col_L:
    draw_panel(ng_data)
with col_R:
    draw_panel(cr_data)

if auto_ref:
    time.sleep(30)
    st.rerun()
