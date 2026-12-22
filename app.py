
import streamlit as st
import pandas as pd
import requests
import numpy as np

st.set_page_config(
    page_title="EURUSD Signal Desk",
    page_icon="📈",
    layout="wide"
)

st.title("📈 EURUSD SIGNAL DESK")
st.caption("Automated market analysis | Signals only | No trade execution")

st.sidebar.header("Bot settings")
api_key = st.sidebar.text_input(
    "Twelve Data API key",
    type="password",
    help="Enter your own API key. Never paste it into GitHub code."
)

st.sidebar.info("Instrument: EUR/USD")
st.sidebar.info("Signal mode: BUY / SELL / WAIT")

TIMEFRAMES = {
    "D1": ("1day", 2),
    "H4": ("4h", 2),
    "H1": ("1h", 2),
    "M15": ("15min", 1)
}


@st.cache_data(ttl=60)
def get_candles(api_key, interval):
    url = "https://api.twelvedata.com/time_series"

    params = {
        "symbol": "EUR/USD",
        "interval": interval,
        "outputsize": 100,
        "apikey": api_key,
        "format": "JSON"
    }

    response = requests.get(url, params=params, timeout=20)
    response.raise_for_status()
    data = response.json()

    if "values" not in data:
        raise ValueError(data.get("message", "Market data unavailable"))

    df = pd.DataFrame(data["values"])

    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["datetime"] = pd.to_datetime(df["datetime"])
    df = df.dropna().sort_values("datetime").reset_index(drop=True)

    # Exclude the newest candle because it may still be forming.
    if len(df) > 1:
        df = df.iloc[:-1].copy()

    if len(df) < 55:
        raise ValueError("Not enough completed candles for analysis.")

    return df


def analyse(df):
    df = df.copy()

    df["ema20"] = df["close"].ewm(
        span=20, adjust=False
    ).mean()

    df["ema50"] = df["close"].ewm(
        span=50, adjust=False
    ).mean()

    change = df["close"].diff()
    gain = change.clip(lower=0)
    loss = -change.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1/14, adjust=False, min_periods=14
    ).mean()

    avg_loss = loss.ewm(
        alpha=1/14, adjust=False, min_periods=14
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))

    previous_close = df["close"].shift(1)

    true_range = pd.concat([
        df["high"] - df["low"],
        (df["high"] - previous_close).abs(),
        (df["low"] - previous_close).abs()
    ], axis=1).max(axis=1)

    df["atr"] = true_range.rolling(14).mean()

    last = df.iloc[-1]

    if pd.isna(last["rsi"]) or pd.isna(last["atr"]):
        raise ValueError("Indicators are not ready.")

    if (
        last["close"] > last["ema20"]
        and last["ema20"] > last["ema50"]
        and last["rsi"] > 50
    ):
        direction = 1

    elif (
        last["close"] < last["ema20"]
        and last["ema20"] < last["ema50"]
        and last["rsi"] < 50
    ):
        direction = -1

    else:
        direction = 0

    return {
        "direction": direction,
        "price": float(last["close"]),
        "rsi": float(last["rsi"]),
        "atr": float(last["atr"]),
        "time": str(last["datetime"])
    }


def direction_name(value):
    if value == 1:
        return "BULLISH"
    if value == -1:
        return "BEARISH"
    return "NEUTRAL"


if st.button("🔄 ANALYSE EURUSD", type="primary"):

    if not api_key:
        st.error("Enter your Twelve Data API key first.")

    else:
        try:
            results = {}
            score = 0

            with st.spinner("Fetching and analysing EURUSD candles..."):
                for name, (interval, weight) in TIMEFRAMES.items():
                    candles = get_candles(api_key, interval)
                    result = analyse(candles)
                    results[name] = result
                    score += result["direction"] * weight

            m15_direction = results["M15"]["direction"]

            if score >= 5 and m15_direction == 1:
                signal = "BUY"
            elif score <= -5 and m15_direction == -1:
                signal = "SELL"
            else:
                signal = "WAIT"

            price = results["M15"]["price"]
            atr = results["M15"]["atr"]

            st.divider()
            st.subheader("Current signal")

            if signal == "BUY":
                st.success("🟢 BUY")
            elif signal == "SELL":
                st.error("🔴 SELL")
            else:
                st.warning("🟡 WAIT")

            st.metric("EURUSD reference price", f"{price:.5f}")
            st.metric("Directional alignment score", f"{score}/7")

            st.caption(
                "Alignment score is not a probability of winning."
            )

            st.subheader("Multi-timeframe analysis")

            for name in ["D1", "H4", "H1", "M15"]:
                item = results[name]
                st.write(
                    f"**{name}:** {direction_name(item['direction'])} "
                    f"| RSI: {item['rsi']:.1f}"
                )

            st.subheader("Trade planning reference")

            if signal != "WAIT":
                stop_distance = 1.5 * atr
                target_distance = 2 * stop_distance

                if signal == "BUY":
                    stop = price - stop_distance
                    target = price + target_distance
                else:
                    stop = price + stop_distance
                    target = price - target_distance

                st.write(f"Entry reference: `{price:.5f}`")
                st.write(f"Stop loss reference: `{stop:.5f}`")
                st.write(f"Take profit reference: `{target:.5f}`")
                st.write("Estimated risk/reward: 1:2")

            else:
                st.info(
                    "No trade plan generated. Wait for stronger "
                    "timeframe alignment."
                )

            st.caption(
                "Analysis uses completed candles. Prices and levels "
                "are estimates, not guaranteed execution prices."
            )

            st.subheader("Data timestamps")

            for name, item in results.items():
                st.write(f"{name}: {item['time']}")

            st.success("Analysis completed.")

        except Exception as error:
            st.error(f"Analysis failed: {error}")
            st.info(
                "Check your API key, internet connection and "
                "Twelve Data API limits."
            )

st.divider()
st.caption(
    "EURUSD Signal Desk | Educational tool | "
    "No automatic trading | No guaranteed profits"
)
