from datetime import datetime
import numpy as np
import pandas as pd


def round_to_tick(val: float, tick: float = 0.25) -> float:
  """Làm tròn mức giá NQ về bội gần nhất của 0.25."""
  return round(float(val) / tick) * tick


def estimate_gamma(spot: float, strike: float, iv: float, exp_str: str) -> float:
  if spot <= 0 or strike <= 0 or iv <= 0:
    return 0.0
  try:
    exp_dt = datetime.strptime(exp_str, "%Y-%m-%d")
    dte_days = max((exp_dt - datetime.now()).days, 1)
  except ValueError:
    dte_days = 1
  t = dte_days / 365.0
  sqrt_t = np.sqrt(t)
  d1 = (np.log(spot / strike) + 0.5 * (iv**2) * t) / (iv * sqrt_t)
  pdf_d1 = np.exp(-0.5 * (d1**2)) / np.sqrt(2 * np.pi)
  return float(pdf_d1 / (spot * iv * sqrt_t))


def calculate_gex_levels(
    df: pd.DataFrame,
    spot_qqq: float,
    spot_nq: float,
    exp_str: str,
    window_pct: float = 0.12,
) -> dict:
  ratio = spot_nq / spot_qqq

  low_bound = spot_qqq * (1.0 - window_pct)
  high_bound = spot_qqq * (1.0 + window_pct)
  sub = df[(df["strike"] >= low_bound) & (df["strike"] <= high_bound)].copy()

  if sub.empty:
    sub = df.copy()

  metric_col = "openInterest" if sub["openInterest"].sum() > 0 else "volume"
  sub["weight_val"] = sub[metric_col].fillna(0.0)

  if "gamma" in sub.columns and sub["gamma"].notna().any():
    sub["gamma_used"] = sub["gamma"].fillna(0.0)
  else:
    sub["gamma_used"] = sub.apply(
        lambda r: estimate_gamma(
            spot_qqq, r["strike"], float(r["impliedVolatility"]), exp_str
        ),
        axis=1,
    )

  sign = np.where(sub["option_type"] == "call", 1.0, -1.0)
  sub["gex_dollar"] = (
      sign * sub["gamma_used"] * sub["weight_val"] * 100.0 * (spot_qqq**2) * 0.01
  )

  pivot_w = sub.pivot_table(
      index="strike",
      columns="option_type",
      values="weight_val",
      aggfunc="sum",
      fill_value=0.0,
  )
  call_w = pivot_w["call"] if "call" in pivot_w.columns else pd.Series(dtype=float)
  put_w = pivot_w["put"] if "put" in pivot_w.columns else pd.Series(dtype=float)

  call_above = call_w[call_w.index >= spot_qqq]
  if not call_above.empty and call_above.max() > 0:
    call_wall_qqq = float(call_above.idxmax())
  elif not call_w.empty and call_w.max() > 0:
    call_wall_qqq = float(call_w.idxmax())
  else:
    call_wall_qqq = spot_qqq

  put_below = put_w[put_w.index <= spot_qqq]
  if not put_below.empty and put_below.max() > 0:
    put_wall_qqq = float(put_below.idxmax())
  elif not put_w.empty and put_w.max() > 0:
    put_wall_qqq = float(put_w.idxmax())
  else:
    put_wall_qqq = spot_qqq

  gex_by_strike = sub.groupby("strike")["gex_dollar"].sum().sort_index()
  cum_gex = gex_by_strike.cumsum()

  zero_gamma_qqq = spot_qqq
  strikes_arr = gex_by_strike.index.values
  vals_arr = gex_by_strike.values

  found_flip = False
  for i in range(len(vals_arr) - 1):
    if vals_arr[i] == 0:
      zero_gamma_qqq = float(strikes_arr[i])
      found_flip = True
      break
    if (vals_arr[i] < 0 and vals_arr[i + 1] > 0) or (
        vals_arr[i] > 0 and vals_arr[i + 1] < 0
    ):
      denom = abs(vals_arr[i]) + abs(vals_arr[i + 1])
      weight = abs(vals_arr[i]) / denom if denom > 0 else 0.5
      zero_gamma_qqq = float(
          strikes_arr[i] + weight * (strikes_arr[i + 1] - strikes_arr[i])
      )
      found_flip = True
      break

  if not found_flip and len(gex_by_strike) > 0:
    zero_gamma_qqq = float(
        gex_by_strike.index[np.abs(gex_by_strike.values).argmin()]
    )

  def to_nq(qqq_level: float) -> float:
    return round_to_tick(qqq_level * ratio, 0.25)

  return {
      "ratio": ratio,
      "metric_used": metric_col,
      "call_wall_qqq": call_wall_qqq,
      "put_wall_qqq": put_wall_qqq,
      "zero_gamma_qqq": zero_gamma_qqq,
      "call_wall_nq": to_nq(call_wall_qqq),
      "put_wall_nq": to_nq(put_wall_qqq),
      "zero_gamma_nq": to_nq(zero_gamma_qqq),
      "gex_by_strike": gex_by_strike,
      "cum_gex": cum_gex,
  }


if __name__ == "__main__":
  from fetch_qqq import fetch_qqq_options

  snap = fetch_qqq_options(spot_nq_ref=26810.0, spot_qqq_ref=651.0)
  levels = calculate_gex_levels(
      df=snap["df"],
      spot_qqq=snap["spot_qqq_ref"],
      spot_nq=snap["spot_nq_ref"],
      exp_str=snap["expiration"],
  )

  print(
      f"Exp: {snap['expiration']} | Spot QQQ: {snap['spot_qqq_ref']:.2f} | Ratio:"
      f" {levels['ratio']:.4f} | Metric: {levels['metric_used']}"
  )
  print(
      f"Call Wall : QQQ {levels['call_wall_qqq']:.2f}  ->  NQ"
      f" {levels['call_wall_nq']:.2f}"
  )
  print(
      f"Put Wall  : QQQ {levels['put_wall_qqq']:.2f}  ->  NQ"
      f" {levels['put_wall_nq']:.2f}"
  )
  print(
      f"Zero Gamma: QQQ {levels['zero_gamma_qqq']:.2f}  ->  NQ"
      f" {levels['zero_gamma_nq']:.2f}"
  )