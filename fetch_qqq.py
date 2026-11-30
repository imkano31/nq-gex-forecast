import pandas as pd
import yfinance as yf


def fetch_qqq_options(
    spot_nq_ref: float = 26810.0, spot_qqq_ref: float | None = 651.0
):
  ticker = yf.Ticker("QQQ")

  # Giá RTH/Close từ Yahoo Finance để bám đúng strike chain
  hist = ticker.history(period="5d")
  if hist.empty:
    raise RuntimeError("Không lấy được lịch sử giá QQQ từ Yahoo Finance.")

  rth_spot_qqq = float(hist["Close"].iloc[-1])

  # Nếu có nhập spot_qqq_ref (vd 651.0) thì dùng để tính tỷ lệ quy đổi với spot_nq_ref (26810.0)
  denom_qqq = (
      spot_qqq_ref
      if (spot_qqq_ref is not None and spot_qqq_ref > 0)
      else rth_spot_qqq
  )
  ratio = spot_nq_ref / denom_qqq

  expirations = ticker.options
  if not expirations:
    raise RuntimeError("Không lấy được danh sách ngày đáo hạn QQQ.")

  exp_date = expirations[0]
  chain = ticker.option_chain(exp_date)

  calls = chain.calls.copy()
  puts = chain.puts.copy()
  calls["option_type"] = "call"
  puts["option_type"] = "put"

  df = pd.concat([calls, puts], ignore_index=True)
  df["openInterest"] = df["openInterest"].fillna(0)
  df["volume"] = df["volume"].fillna(0)
  df["impliedVolatility"] = df["impliedVolatility"].fillna(0)

  df["nq_strike"] = df["strike"] * ratio

  return {
      "expiration": exp_date,
      "spot_qqq": rth_spot_qqq,
      "spot_qqq_ref": denom_qqq,
      "spot_nq_ref": spot_nq_ref,
      "ratio": ratio,
      "df": df,
  }


if __name__ == "__main__":
  result = fetch_qqq_options(spot_nq_ref=26810.0, spot_qqq_ref=651.0)
  print(
      f"Exp: {result['expiration']} | RTH Close: {result['spot_qqq']:.2f} | "
      f"QQQ Ref: {result['spot_qqq_ref']:.2f} | Ratio: {result['ratio']:.4f}"
  )