import streamlit as st
import pandas as pd
import numpy as np
import requests
import plotly.graph_objects as go

st.set_page_config(page_title="Powerful Trading Tools — Free", layout="wide")
st.title("🚀 Powerful Trading Tools (Free Access)")
st.caption("All tools unlocked — Whale detector, Heatmap, Gainers/Losers, Search & 1-min momentum (For learning/demo).")

BINANCE_TICKER_URL = "https://api.binance.com/api/v3/ticker/24hr"
BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"

@st.cache_data(ttl=20)
def fetch_tickers():
    r = requests.get(BINANCE_TICKER_URL, timeout=10)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and data.get("code"):
        raise RuntimeError(f"Binance API error: {data.get('msg')}")
    df = pd.DataFrame(data)
    if "symbol" not in df.columns:
        return pd.DataFrame()
    df = df[df['symbol'].str.endswith('USDT')].copy()
    df = df[["symbol","lastPrice","priceChangePercent","volume"]]
    df["lastPrice"] = pd.to_numeric(df["lastPrice"], errors="coerce")
    df["priceChangePercent"] = pd.to_numeric(df["priceChangePercent"], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce")
    df = df.dropna().reset_index(drop=True)
    return df

@st.cache_data(ttl=15)
def fetch_klines(symbol, interval="1m", limit=60):
    params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}
    r = requests.get(BINANCE_KLINES_URL, params=params, timeout=10)
    r.raise_for_status()
    raw = r.json()
    if isinstance(raw, dict) and raw.get("code"):
        raise RuntimeError(f"Binance Klines error: {raw.get('msg')}")
    cols = ["open_time","open","high","low","close","volume","close_time","qav","trades","taker_base","taker_quote","ignore"]
    df = pd.DataFrame(raw, columns=cols)
    df["open_time"] = pd.to_datetime(df["open_time"], unit='ms')
    df["close_time"] = pd.to_datetime(df["close_time"], unit='ms')
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce")
    return df[["open_time","close_time","close","volume"]].dropna()

def minute_trend_signal(df):
    res = {"direction":"FLAT","confidence":0.0,"last_change_pct":0.0}
    if df is None or df.empty or len(df) < 3:
        return res
    closes = df["close"].values[-6:] if len(df) >= 6 else df["close"].values
    x = np.arange(len(closes))
    slope = float(np.polyfit(x, closes, 1)[0])
    last = closes[-1]
    prev = closes[-2] if len(closes) > 1 else closes[-1]
    last_change_pct = 0.0 if prev == 0 else (last - prev) / prev * 100.0
    if slope > 0 and last >= prev:
        direction = "UP"
    elif slope < 0 and last <= prev:
        direction = "DOWN"
    else:
        direction = "FLAT"
    recent_range = (np.max(closes) - np.min(closes)) or 1e-9
    confidence = min(1.0, abs(slope) / (recent_range / max(3, len(closes))))
    res["direction"]=direction; res["confidence"]=round(confidence,2); res["last_change_pct"]=round(last_change_pct,3)
    return res

st.sidebar.header("Controls")
auto_refresh = st.sidebar.checkbox("Auto-refresh (useful for live data)", value=True)
refresh_sec = st.sidebar.number_input("Refresh interval (sec)", min_value=10, max_value=300, value=30, step=5)

if auto_refresh:
    st.write(f"Auto-refresh enabled — data updates approx every {refresh_sec} seconds.")
    st.autorefresh(interval=refresh_sec*1000, key="refresh_key")

try:
    df = fetch_tickers()
    if df.empty:
        st.warning("No data from Binance or unexpected response.")
    else:
        st.subheader("📊 Top 20 Heatmap (by Volume)")
        top20 = df.sort_values("volume", ascending=False).head(20)
        fig = go.Figure(go.Bar(x=top20["symbol"], y=top20["priceChangePercent"],
                               marker=dict(color=top20["priceChangePercent"], colorscale="RdYlGn")))
        fig.update_layout(height=360, margin=dict(l=10,r=10,t=30,b=10), xaxis_title="Symbol", yaxis_title="% Change (24h)")
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("🐋 Whale Activity (Top 10 by volume)")
        top10 = df.sort_values("volume", ascending=False).head(10)
        st.table(top10[["symbol","lastPrice","priceChangePercent","volume"]])

        c1,c2 = st.columns(2)
        with c1:
            st.subheader("📈 Top 5 Gainers")
            gainers = df.sort_values("priceChangePercent", ascending=False).head(5)
            st.table(gainers[["symbol","lastPrice","priceChangePercent","volume"]])
        with c2:
            st.subheader("📉 Top 5 Losers")
            losers = df.sort_values("priceChangePercent", ascending=True).head(5)
            st.table(losers[["symbol","lastPrice","priceChangePercent","volume"]])

        st.markdown("---")
        st.subheader("🔍 Search Coin & 1-min Momentum")
        coin = st.text_input("Enter coin symbol (e.g. BTCUSDT):").upper().strip()
        if coin:
            result = df[df["symbol"] == coin]
            if not result.empty:
                st.write(result)
                kdf = fetch_klines(coin, limit=60, interval="1m")
                if not kdf.empty:
                    fig2 = go.Figure()
                    fig2.add_trace(go.Scatter(x=kdf["close_time"], y=kdf["close"], mode="lines", name="Close"))
                    fig2.update_layout(title=f"{coin} — last {len(kdf)} mins (1m closes)", height=400)
                    st.plotly_chart(fig2, use_container_width=True)
                    sig = minute_trend_signal(kdf)
                    emoji = "🟢" if sig["direction"]=="UP" else ("🔴" if sig["direction"]=="DOWN" else "🟡")
                    st.markdown(f"**1‑min Momentum:** {emoji} **{sig['direction']}** • Confidence: **{sig['confidence']}** • Last change: **{sig['last_change_pct']}%**")
                else:
                    st.warning("No klines returned for this symbol.")
            else:
                st.error("Coin not found in top tickers. Try full symbol like BTCUSDT.")
except Exception as e:
    st.error(f"Live data error: {e}")

st.markdown("""---
**Note:** This app is for demo/educational purposes only — not financial advice.
""")
