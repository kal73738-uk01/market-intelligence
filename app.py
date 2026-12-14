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
# 1. PAGE CONFIG & DARK UI STYLING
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
    .block-container { padding-top: 1rem; padding-bottom: 2rem; max-width: 99%; }
    .banner-wait { background: linear-gradient(135deg, #1e293b, #0f172a); border-left: 6px solid #f59e0b; padding: 14px; border-radius: 8px; color: #f8fafc; margin-bottom: 12px; }
    .banner-buy { background: linear-gradient(135deg, #064e3b, #022c22); border-left: 6px solid #10b981; padding: 14px; border-radius: 8px; color: #ecfdf5; margin-bottom: 12px; }
    .banner-sell { background: linear-gradient(135deg, #7f1d1d, #450a0a); border-left: 6px solid #ef4444; padding: 14px; border-radius: 8px; color: #fef2f2; margin-bottom: 12px; }
    .time-badge { background: #0f172a; border: 1px solid #38bdf8; color: #38bdf8; padding: 5px 12px; border-radius: 6px; font-weight: bold; }
    .level-box { background: #111827; border: 1px solid #1f2937; border-radius: 8px; padding: 12px; margin-bottom: 10px; font-size: 0.9rem; line-height: 1.6; }
    .check-pass { color: #34d399; font-weight: bold; }
    .check-wait { color: #fbbf24; font-weight: normal; }
</style>
""", unsafe_allow_html=True)

MCX_SPECS = {
    "Natural Gas": {"name": "Natural Gas Mini", "yf_ticker": "NG=F", "lot": 250, "step": 5},
    "Crude Oil": {"name": "Crude Oil Mini", "yf_ticker": "CL=F", "lot": 10, "step": 50}
}


# ==========================================
# 2. LIVE USD/INR & FAIL-SAFE DATA ENGINE
# ==========================================
@st.cache_data(ttl=600, show_spinner=False)
def get_usd_inr():
    try:
        hist = yf.Ticker("INR=X").history(period="1d")
        if hist is not None and not hist.empty:
            return round(float(hist["Close"].iloc[-1]), 2)
    except Exception:
        pass
    return 84.50

def generate_backup_data(yf_ticker: str, yf_tf: str):
    periods = 80
    mins = 15 if "15" in yf_tf else 5
    now = datetime.now(IST)
    dates = [now - timedelta(minutes=mins * (periods - i)) for i in range(periods)]
    base = 250.0 if "NG" in yf_ticker else 6000.0
    np.random.seed(42 if "NG" in yf_ticker else 99)
    returns = np.random.randn(periods) * (base * 0.0015)
    close = base + np.cumsum(returns)
    return pd.DataFrame({
        "timestamp": dates,
        "Open": (close - returns * 0.5).round(2),
        "High": (close + np.abs(returns * 1.4)).round(2),
        "Low": (close - np.abs(returns * 1.4)).round(2),
        "Close": close.round(2),
        "Volume": np.random.randint(1000, 15000, size=periods)
    })

@st.cache_data(ttl=45, show_spinner=False)
def fetch_market_data(yf_ticker: str, yf_tf: str, usd_inr: float, price_offset: float):
    is_live = False
    df = None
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

            df = hist[["timestamp", "Open", "High", "Low", "Close", "Volume"]].copy()
            for col in ["Open", "High", "Low", "Close"]:
                df[col] = (pd.to_numeric(df[col], errors="coerce") * usd_inr + price_offset).round(2)
            df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce").fillna(1)
            df = df.dropna(subset=["Open", "High", "Low", "Close"])
            if len(df) >= 30:
                is_live = True
    except Exception:
        pass

    if df is None or len(df) < 30:
        df = generate_backup_data(yf_ticker, yf_tf)

    return df.tail(140).reset_index(drop=True), is_live


# ==========================================
# 3. INSTITUTIONAL TECHNICAL ENGINE
# ==========================================
def compute_supertrend(df, multiplier=3.0):
    hl2 = (df["High"] + df["Low"]) / 2.0
    upperband = hl2 + (multiplier * df["ATR"])
    lowerband = hl2 - (multiplier * df["ATR"])

    u_arr = upperband.to_numpy(dtype=float, copy=True)
    l_arr = lowerband.to_numpy(dtype=float, copy=True)
    f_up = u_arr.copy()
    f_low = l_arr.copy()
    st_dir = np.ones(len(df), dtype=int)
    st_line = np.zeros(len(df), dtype=float)
    c_arr = df["Close"].to_numpy(dtype=float, copy=True)

    for i in range(1, len(df)):
        f_up[i] = u_arr[i] if (u_arr[i] < f_up[i - 1] or c_arr[i - 1] > f_up[i - 1]) else f_up[i - 1]
        f_low[i] = l_arr[i] if (l_arr[i] > f_low[i - 1] or c_arr[i - 1] < f_low[i - 1]) else f_low[i - 1]

        if st_dir[i - 1] == -1 and c_arr[i] > f_up[i - 1]:
            st_dir[i] = 1
        elif st_dir[i - 1] == 1 and c_arr[i] < f_low[i - 1]:
            st_dir[i] = -1
        else:
            st_dir[i] = st_dir[i - 1]

        st_line[i] = f_low[i] if st_dir[i] == 1 else f_up[i]

    df["Supertrend"] = st_line
    df["ST_Dir"] = st_dir
    return df

def compute_cpr(df):
    dates = sorted(df["timestamp"].dt.date.unique())
    prev_df = df[df["timestamp"].dt.date == dates[-2]] if len(dates) >= 2 else df.iloc[:max(5, len(df) // 2)]
    h, l, c = float(prev_df["High"].max()), float(prev_df["Low"].min()), float(prev_df["Close"].iloc[-1])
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
    df = df.copy()

    df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
    df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()

    df["date"] = df["timestamp"].dt.date
    df["typ"] = (df["High"] + df["Low"] + df["Close"]) / 3.0
    df["vol_cl"] = df["Volume"].replace(0, 1)
    df["VWAP"] = (df["typ"] * df["vol_cl"]).groupby(df["date"]).cumsum() / df["vol_cl"].groupby(df["date"]).cumsum()

    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - df["Close"].shift()).abs(),
        (df["Low"] - df["Close"].shift()).abs()
    ], axis=1).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1 / 14, adjust=False).mean().bfill()
    df = compute_supertrend(df)

    delta = df["Close"].diff()
    gain = delta.where(delta > 0, 0.0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0.0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["RSI"] = (100.0 - (100.0 / (1.0 + (gain / loss.replace(0, np.nan))))).fillna(50.0)

    up, dn = df["High"].diff(), -df["Low"].diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    trs = tr.ewm(alpha=1 / 14, adjust=False).mean().replace(0, np.nan)
    pdi = 100 * (pd.Series(pdm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / trs)
    mdi = 100 * (pd.Series(mdm, index=df.index).ewm(alpha=1 / 14, adjust=False).mean() / trs)
    df["ADX"] = (100 * ((pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan))).ewm(alpha=1 / 14, adjust=False).mean().fillna(15.0)

    df["P3_High"] = df["High"].shift(1).rolling(3).max()
    df["P3_Low"] = df["Low"].shift(1).rolling(3).min()

    adx_min = 20.0 if "Strict" in sensitivity else 17.5
    rsi_b, rsi_s = (56.0, 44.0) if "Strict" in sensitivity else (54.0, 46.0)

    bull = (df["ST_Dir"] == 1) & (df["EMA9"] > df["EMA21"]) & (df["Close"] > df["VWAP"]) & (df["RSI"] >= rsi_b) & (df["ADX"] >= adx_min) & (df["Close"] > df["P3_High"])
    bear = (df["ST_Dir"] == -1) & (df["EMA9"] < df["EMA21"]) & (df["Close"] < df["VWAP"]) & (df["RSI"] <= rsi_s) & (df["ADX"] >= adx_min) & (df["Close"] < df["P3_Low"])

    df["Trigger"] = "NONE"
    df.loc[bull & (~bull.shift(1, fill_value=False)), "Trigger"] = "BUY"
    df.loc[bear & (~bear.shift(1, fill_value=False)), "Trigger"] = "SELL"

    signal_log = []
    for idx, row in df[df["Trigger"].isin(["BUY", "SELL"])].iterrows():
        sig = row["Trigger"]
        entry = round(float(row["Close"]), 2)
        risk = round(1.5 * max(float(row["ATR"]), entry * 0.003), 2)

        sl = round(entry - risk, 2) if sig == "BUY" else round(entry + risk, 2)
        t1 = round(entry + (risk * 1.8), 2) if sig == "BUY" else round(entry - (risk * 1.8), 2)
        t2 = round(entry + (risk * 2.8), 2) if sig == "BUY" else round(entry - (risk * 2.8), 2)

        status = "ACTIVE"
        for _, f_row in df.iloc[idx + 1:idx + 5].iterrows():
            if sig == "BUY" and (f_row["Low"] <= sl or f_row["High"] >= t1):
                status = "CLOSED"
                break
            if sig == "SELL" and (f_row["High"] >= sl or f_row["Low"] <= t1):
                status = "CLOSED"
                break

        signal_log.append({
            "idx": idx,
            "Time": row["timestamp"].strftime("%d %b %I:%M %p"),
            "Signal": sig,
            "Entry": entry,
            "SL": sl,
            "T1": t1,
            "T2": t2,
            "Status": status,
            "Risk": risk
        })

    last = df.iloc[-1]
    ltp = round(float(last["Close"]), 2)

    active_setup = None
    if signal_log:
        ls = signal_log[-1]
        if ((len(df) - 1) - ls["idx"]) <= 1 and ls["Status"] == "ACTIVE" and abs(ltp - ls["Entry"]) <= float(last["ATR"]):
            active_setup = ls

    chk = [
        ("PASS" if last["ST_Dir"] == 1 else "WAIT", f"Supertrend: ₹{round(last['Supertrend'], 2)}"),
        ("PASS" if last["EMA9"] > last["EMA21"] else "WAIT", f"EMA 9 / 21: ₹{round(last['EMA9'], 2)} / ₹{round(last['EMA21'], 2)}"),
        ("PASS" if last["Close"] > last["VWAP"] else "WAIT", f"VWAP: ₹{round(last['VWAP'], 2)}"),
        ("PASS" if (last["RSI"] >= rsi_b or last["RSI"] <= rsi_s) else "WAIT", f"RSI: {round(last['RSI'], 1)}"),
        ("PASS" if last["ADX"] >= adx_min else "WAIT", f"ADX Trend: {round(last['ADX'], 1)}")
    ]

    return {
        "df": df,
        "ltp": ltp,
        "vwap": round(float(last["VWAP"]), 2),
        "rsi": round(float(last["RSI"]), 1),
        "adx": round(float(last["ADX"]), 1),
        "cpr": compute_cpr(df),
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
    tf_choice = st.selectbox("⏱️ Timeframe", ["15 Minute", "5 Minute"], index=0)
    sens_choice = st.radio("🎯 Sensitivity", ["Strict Institutional", "Standard"], index=0)
    risk_cap = st.number_input("💰 Max Risk Per Trade (₹)", value=1500, step=250)
    st.divider()
    st.markdown("### 🔧 MCX Price Adjust (Optional)")
    ng_offset = st.number_input("Natural Gas Adjust (₹)", value=0.0, step=1.0)
    cr_offset = st.number_input("Crude Oil Adjust (₹)", value=0.0, step=5.0)
    st.divider()
    auto_ref = st.toggle("🔄 Auto-Refresh (30s)", value=False)
    st.caption(f"Live USD/INR Rate: ₹{usd_inr}")

yf_tf = "15m" if "15" in tf_choice else "5m"
now_ist_str = datetime.now(IST).strftime("%d %b %Y | %I:%M:%S %p IST")

c1, c2, c3 = st.columns([2.6, 1.4, 0.8])
c1.markdown("## ⚡ MCX Live Terminal (No-Login Mode)")
c2.markdown(f"<div style='padding-top:10px;'><span class='time-badge'>🕒 {now_ist_str}</span></div>", unsafe_allow_html=True)
if c3.button("🔄 Refresh Now", use_container_width=True):
    st.cache_data.clear()
    st.rerun()


# ==========================================
# 5. FETCH & PANEL RENDERING
# ==========================================
def process_commodity(key, offset):
    spec = MCX_SPECS[key]
    df, is_live = fetch_market_data(spec["yf_ticker"], yf_tf, usd_inr, offset)
    an = analyze_market(df, sens_choice)
    return {
        "name": spec["name"],
        "lot": spec["lot"],
        "step": spec["step"],
        "is_live": is_live,
        "an": an
    }

ng_data = process_commodity("Natural Gas", ng_offset)
cr_data = process_commodity("Crude Oil", cr_offset)

if ng_data["is_live"] or cr_data["is_live"]:
    st.success(f"🟢 **Connected Automatically** — Live Global NYMEX Feed (USD/INR: ₹{usd_inr})")
else:
    st.warning("⚠️ **Market Closed / Offline Fallback** — Showing Safe Backup Chart.")

def draw_panel(data):
    name, an = data["name"], data["an"]
    act, chk, cpr = an["active_setup"], an["check"], an["cpr"]

    st.markdown(f"## 🔥 {name}")

    if act is None:
        st.markdown(
            "<div class='banner-wait'><h4 style='margin:0; color:#fbbf24;'>🚫 NO NEW SETUP NOW — WAIT FOR CONFIRMATION</h4>"
            "<p style='margin:4px 0 0 0; font-size:0.9rem;'>Current candle par koi fresh institutional breakout nahi hai.</p></div>",
            unsafe_allow_html=True
        )
    elif act["Signal"] == "BUY":
        st.markdown(
            f"<div class='banner-buy'><h4 style='margin:0; color:#34d399;'>🟢 BUY SETUP CONFIRMED ({act['Time']})</h4>"
            f"<p style='margin:4px 0 0 0; font-size:0.95rem;'><b>Entry:</b> ₹{act['Entry']} | <b>SL:</b> ₹{act['SL']} | <b>T1:</b> ₹{act['T1']} | <b>T2:</b> ₹{act['T2']}</p></div>",
            unsafe_allow_html=True
        )
    else:
        st.markdown(
            f"<div class='banner-sell'><h4 style='margin:0; color:#f87171;'>🔴 SELL SETUP CONFIRMED ({act['Time']})</h4>"
            f"<p style='margin:4px 0 0 0; font-size:0.95rem;'><b>Entry:</b> ₹{act['Entry']} | <b>SL:</b> ₹{act['SL']} | <b>T1:</b> ₹{act['T1']} | <b>T2:</b> ₹{act['T2']}</p></div>",
            unsafe_allow_html=True
        )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Live LTP", f"₹ {an['ltp']}")
    m2.metric("VWAP", f"₹ {an['vwap']}")
    m3.metric("RSI / ADX", f"{an['rsi']} / {an['adx']}")
    m4.metric("CPR Pivot", f"₹ {cpr['P']}")

    df = an["df"].tail(60)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25], vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=df["timestamp"], open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name="Price"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["EMA9"], line=dict(color="#38bdf8", width=1.5), name="EMA9"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["VWAP"], line=dict(color="#c084fc", width=1.5, dash="dot"), name="VWAP"), row=1, col=1)

    buys = df[df["Trigger"] == "BUY"]
    sells = df[df["Trigger"] == "SELL"]
    if not buys.empty:
        fig.add_trace(go.Scatter(x=buys["timestamp"], y=buys["Low"] * 0.998, mode="markers+text", text="BUY", textposition="bottom center", marker=dict(symbol="triangle-up", size=12, color="#10b981"), name="BUY"), row=1, col=1)
    if not sells.empty:
        fig.add_trace(go.Scatter(x=sells["timestamp"], y=sells["High"] * 1.002, mode="markers+text", text="SELL", textposition="top center", marker=dict(symbol="triangle-down", size=12, color="#ef4444"), name="SELL"), row=1, col=1)

    fig.add_trace(go.Scatter(x=df["timestamp"], y=df["RSI"], line=dict(color="#a78bfa"), name="RSI"), row=2, col=1)
    fig.add_hline(y=56, line_dash="dot", line_color="#10b981", row=2, col=1)
    fig.add_hline(y=44, line_dash="dot", line_color="#ef4444", row=2, col=1)

    fig.update_layout(template="plotly_dark", height=440, margin=dict(l=10, r=10, t=10, b=10), xaxis_rangeslider_visible=False, showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

    t1, t2, t3 = st.tabs(["🔍 Checklist", "🎯 Option Strike & Lots", "📜 Recent Signals"])
    with t1:
        for status, desc in chk:
            if status == "PASS":
                st.markdown(f"✅ <span class='check-pass'>{desc}</span>", unsafe_allow_html=True)
            else:
                st.markdown(f"⏳ <span class='check-wait'>{desc}</span>", unsafe_allow_html=True)
        st.caption(f"CPR Levels — R1: ₹{cpr['R1']} | TC: ₹{cpr['TC']} | Pivot: ₹{cpr['P']} | BC: ₹{cpr['BC']} | S1: ₹{cpr['S1']}")

    with t2:
        atm = int(round(an["ltp"] / data["step"]) * data["step"])
        if act is None:
            st.markdown(
                f"<div class='level-box'>🚫 <b>Wait Mode:</b> Abhi koi trade setup nahi hai.<br>📍 <b>Nearest ATM Strike:</b> {atm} CE / PE</div>",
                unsafe_allow_html=True
            )
        else:
            opt = "CE" if act["Signal"] == "BUY" else "PE"
            risk_per_lot = act["Risk"] * data["lot"]
            rec_lots = max(1, int(risk_cap // max(1, risk_per_lot)))
            st.markdown(
                f"<div class='level-box'>✅ <b>Direction:</b> {opt} Option<br>🎯 <b>Best Strike:</b> {atm} {opt}<br>📦 <b>Suggested Lots:</b> {rec_lots} Mini Lot(s)</div>",
                unsafe_allow_html=True
            )

    with t3:
        if an["log"]:
            log_df = pd.DataFrame(an["log"][-5:])[["Time", "Signal", "Entry", "SL", "T1", "Status"]]
            st.dataframe(log_df, use_container_width=True, hide_index=True)
        else:
            st.info("Recent candles me koi strict breakout signal nahi bana.")

col_L, col_R = st.columns(2)
with col_L:
    draw_panel(ng_data)
with col_R:
    draw_panel(cr_data)

if auto_ref:
    time.sleep(30)
    st.rerun()
