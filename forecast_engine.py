import pandas as pd


def round_to_tick(val: float, tick: float = 0.25) -> float:
  """Làm tròn mức giá NQ về bội gần nhất của 0.25."""
  return round(float(val) / tick) * tick


def _find_next_put_target(
    df: pd.DataFrame, current_qqq_level: float, ratio: float, spot_nq: float
) -> dict:
  puts = df[(df["option_type"] == "put") & (df["strike"] < current_qqq_level)].copy()
  if puts.empty:
    return {
        "qqq_strike": None,
        "nq_level": None,
        "distance_pts": None,
        "reason": "Không còn strike Put nào thấp hơn mốc hiện tại.",
    }

  metric = "openInterest" if puts["openInterest"].sum() > 0 else "volume"
  grouped = puts.groupby("strike")[metric].sum()
  grouped = grouped[grouped > 0]

  if grouped.empty:
    nearest_q = float(puts["strike"].max())
    nearest_nq = round_to_tick(nearest_q * ratio, 0.25)
    return {
        "qqq_strike": nearest_q,
        "nq_level": nearest_nq,
        "distance_pts": round_to_tick(spot_nq - nearest_nq, 0.25),
        "reason": "Các strike Put bên dưới có OI/Volume = 0, lấy mốc Put gần nhất.",
    }

  best_q = float(grouped.idxmax())
  best_nq = round_to_tick(best_q * ratio, 0.25)
  return {
      "qqq_strike": best_q,
      "nq_level": best_nq,
      "distance_pts": round_to_tick(spot_nq - best_nq, 0.25),
      "reason": f"Strike Put có {metric} lớn nhất ({grouped.max():.0f}) nằm dưới mốc.",
  }


def _find_next_call_target(
    df: pd.DataFrame, current_qqq_level: float, ratio: float, spot_nq: float
) -> dict:
  calls = df[(df["option_type"] == "call") & (df["strike"] > current_qqq_level)].copy()
  if calls.empty:
    return {
        "qqq_strike": None,
        "nq_level": None,
        "distance_pts": None,
        "reason": "Không còn strike Call nào cao hơn mốc hiện tại.",
    }

  metric = "openInterest" if calls["openInterest"].sum() > 0 else "volume"
  grouped = calls.groupby("strike")[metric].sum()
  grouped = grouped[grouped > 0]

  if grouped.empty:
    nearest_q = float(calls["strike"].min())
    nearest_nq = round_to_tick(nearest_q * ratio, 0.25)
    return {
        "qqq_strike": nearest_q,
        "nq_level": nearest_nq,
        "distance_pts": round_to_tick(nearest_nq - spot_nq, 0.25),
        "reason": "Các strike Call bên trên có OI/Volume = 0, lấy mốc Call gần nhất.",
    }

  best_q = float(grouped.idxmax())
  best_nq = round_to_tick(best_q * ratio, 0.25)
  return {
      "qqq_strike": best_q,
      "nq_level": best_nq,
      "distance_pts": round_to_tick(best_nq - spot_nq, 0.25),
      "reason": f"Strike Call có {metric} lớn nhất ({grouped.max():.0f}) nằm trên mốc.",
  }


def build_nq_scenarios(
    df: pd.DataFrame, spot_qqq: float, spot_nq: float, levels: dict
) -> dict:
  ratio = levels["ratio"]
  spot_nq_from_qqq = round_to_tick(spot_qqq * ratio, 0.25)

  cw_qqq = levels["call_wall_qqq"]
  pw_qqq = levels["put_wall_qqq"]
  zg_qqq = levels["zero_gamma_qqq"]

  cw_nq = round_to_tick(levels["call_wall_nq"], 0.25)
  pw_nq = round_to_tick(levels["put_wall_nq"], 0.25)
  zg_nq = round_to_tick(levels["zero_gamma_nq"], 0.25)

  is_positive_gamma = spot_qqq >= zg_qqq
  regime = (
      "POSITIVE GAMMA (Thiên hướng nén / Mean Reversion)"
      if is_positive_gamma
      else "NEGATIVE GAMMA (Thiên hướng mở biên độ / Đuổi theo đà)"
  )

  drop_below_zg = _find_next_put_target(df, zg_qqq, ratio, spot_nq_from_qqq)
  drop_below_pw = _find_next_put_target(df, pw_qqq, ratio, spot_nq_from_qqq)
  push_above_cw = _find_next_call_target(df, cw_qqq, ratio, spot_nq_from_qqq)

  scenarios = []

  if is_positive_gamma:
    scenarios.append({
        "name": "Kịch bản 1: Giữ trên Zero Gamma & đánh trong biên độ",
        "trigger": f"QQQ giữ trên {zg_qqq:.2f} (NQ ~ {zg_nq:.2f})",
        "expectation": (
            "Lực hedging làm dịu biên độ; giá dễ phản ứng quanh Call Wall NQ ~"
            f" {cw_nq:.2f} hoặc hỗ trợ ở Zero Gamma ~ {zg_nq:.2f}."
        ),
        "target_nq": cw_nq,
    })
    scenarios.append({
        "name": "Kịch bản 2: Thủng Zero Gamma (chuyển sang áp lực giảm)",
        "trigger": f"QQQ thủng {zg_qqq:.2f} (NQ xuyên xuống dưới {zg_nq:.2f})",
        "expectation": (
            "Mất vùng đệm Zero Gamma, áp lực bán dễ mở rộng. "
            + (
                f"Vùng hỗ trợ Put kế tiếp quanh NQ {drop_below_zg['nq_level']:.2f} "
                f"(QQQ {drop_below_zg['qqq_strike']:.2f})."
                if drop_below_zg["nq_level"] is not None
                else "Chưa tìm thấy mốc Put tiếp theo."
            )
        ),
        "target_nq": drop_below_zg["nq_level"],
    })
  else:
    scenarios.append({
        "name": "Kịch bản 1: Đang ở vùng Negative Gamma (biến động mở rộng)",
        "trigger": f"QQQ nằm dưới Zero Gamma {zg_qqq:.2f} (NQ < {zg_nq:.2f})",
        "expectation": (
            "Biến động mạnh; nhịp hồi gặp cản ở Zero Gamma NQ ~"
            f" {zg_nq:.2f}, nhịp giảm hướng về Put kế tiếp"
            + (
                f" NQ ~ {drop_below_zg['nq_level']:.2f}."
                if drop_below_zg["nq_level"] is not None
                else "."
            )
        ),
        "target_nq": drop_below_zg["nq_level"],
    })
    scenarios.append({
        "name": "Kịch bản 2: Lấy lại Zero Gamma",
        "trigger": f"QQQ vượt lại lên trên {zg_qqq:.2f} (NQ > {zg_nq:.2f})",
        "expectation": (
            "Đảo trạng thái về phía trên Zero Gamma, mở đường hướng lên Call"
            f" Wall NQ ~ {cw_nq:.2f}."
        ),
        "target_nq": cw_nq,
    })

  scenarios.append({
      "name": "Kịch bản tham chiếu: Thủng Put Wall",
      "trigger": f"QQQ thủng Put Wall {pw_qqq:.2f} (NQ < {pw_nq:.2f})",
      "expectation": (
          f"Xuyên qua Put Wall {pw_nq:.2f}; "
          + (
              f"vùng Put lớn tiếp theo là QQQ {drop_below_pw['qqq_strike']:.2f} "
              f"-> NQ ~ {drop_below_pw['nq_level']:.2f} ({drop_below_pw['reason']})."
              if drop_below_pw["nq_level"] is not None
              else drop_below_pw["reason"]
          )
      ),
      "target_nq": drop_below_pw["nq_level"],
  })

  scenarios.append({
      "name": "Kịch bản tham chiếu: Vượt Call Wall",
      "trigger": f"QQQ vượt Call Wall {cw_qqq:.2f} (NQ > {cw_nq:.2f})",
      "expectation": (
          f"Phá cản Call Wall {cw_nq:.2f}; "
          + (
              f"mốc Call lớn tiếp theo là QQQ {push_above_cw['qqq_strike']:.2f} "
              f"-> NQ ~ {push_above_cw['nq_level']:.2f} ({push_above_cw['reason']})."
              if push_above_cw["nq_level"] is not None
              else push_above_cw["reason"]
          )
      ),
      "target_nq": push_above_cw["nq_level"],
  })

  return {
      "regime": regime,
      "spot_nq_from_qqq": spot_nq_from_qqq,
      "scenarios": scenarios,
  }