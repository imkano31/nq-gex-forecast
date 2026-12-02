import pandas as pd


def round_to_tick(val: float, tick: float = 0.25) -> float:
  """Làm tròn mức giá NQ về bội gần nhất của 0.25."""
  return round(float(val) / tick) * tick


def _find_next_put_target(
    df: pd.DataFrame,
    current_qqq_level: float,
    ratio: float,
    spot_nq: float,
    max_dist_pct: float = 0.01,
) -> dict:
  lower_bound = current_qqq_level * (1.0 - max_dist_pct)
  puts_all = df[
      (df["option_type"] == "put") & (df["strike"] < current_qqq_level)
  ].copy()
  if puts_all.empty:
    return {
        "qqq_strike": None,
        "nq_level": None,
        "distance_pts": None,
        "reason": "Không còn strike Put nào thấp hơn mốc hiện tại.",
    }

  puts_near = puts_all[puts_all["strike"] >= lower_bound].copy()
  if puts_near.empty:
    nearest_q = float(puts_all["strike"].max())
    nearest_nq = round_to_tick(nearest_q * ratio, 0.25)
    return {
        "qqq_strike": nearest_q,
        "nq_level": nearest_nq,
        "distance_pts": round_to_tick(nearest_nq - spot_nq, 0.25),
        "reason": (
            f"Không có strike Put nào trong vùng {max_dist_pct*100:.1f}% dưới"
            " mốc, lấy Put gần nhất."
        ),
    }

  metric = "openInterest" if puts_near["openInterest"].sum() > 0 else "volume"
  grouped = puts_near.groupby("strike")[metric].sum()
  grouped = grouped[grouped > 0]

  if grouped.empty:
    nearest_q = float(puts_near["strike"].max())
    nearest_nq = round_to_tick(nearest_q * ratio, 0.25)
    return {
        "qqq_strike": nearest_q,
        "nq_level": nearest_nq,
        "distance_pts": round_to_tick(nearest_nq - spot_nq, 0.25),
        "reason": (
            f"Vùng {max_dist_pct*100:.1f}% dưới mốc có OI/Volume = 0, lấy Put"
            " gần nhất."
        ),
    }

  best_q = float(grouped.idxmax())
  best_nq = round_to_tick(best_q * ratio, 0.25)
  return {
      "qqq_strike": best_q,
      "nq_level": best_nq,
      "distance_pts": round_to_tick(best_nq - spot_nq, 0.25),
      "reason": (
          f"Strike Put có {metric} lớn nhất ({grouped.max():.0f}) trong vùng"
          f" {max_dist_pct*100:.1f}% dưới mốc."
      ),
  }


def _find_next_call_target(
    df: pd.DataFrame,
    current_qqq_level: float,
    ratio: float,
    spot_nq: float,
    max_dist_pct: float = 0.01,
) -> dict:
  upper_bound = current_qqq_level * (1.0 + max_dist_pct)
  calls_all = df[
      (df["option_type"] == "call") & (df["strike"] > current_qqq_level)
  ].copy()
  if calls_all.empty:
    return {
        "qqq_strike": None,
        "nq_level": None,
        "distance_pts": None,
        "reason": "Không còn strike Call nào cao hơn mốc hiện tại.",
    }

  calls_near = calls_all[calls_all["strike"] <= upper_bound].copy()
  if calls_near.empty:
    nearest_q = float(calls_all["strike"].min())
    nearest_nq = round_to_tick(nearest_q * ratio, 0.25)
    return {
        "qqq_strike": nearest_q,
        "nq_level": nearest_nq,
        "distance_pts": round_to_tick(nearest_nq - spot_nq, 0.25),
        "reason": (
            f"Không có strike Call nào trong vùng {max_dist_pct*100:.1f}% trên"
            " mốc, lấy Call gần nhất."
        ),
    }

  metric = "openInterest" if calls_near["openInterest"].sum() > 0 else "volume"
  grouped = calls_near.groupby("strike")[metric].sum()
  grouped = grouped[grouped > 0]

  if grouped.empty:
    nearest_q = float(calls_near["strike"].min())
    nearest_nq = round_to_tick(nearest_q * ratio, 0.25)
    return {
        "qqq_strike": nearest_q,
        "nq_level": nearest_nq,
        "distance_pts": round_to_tick(nearest_nq - spot_nq, 0.25),
        "reason": (
            f"Vùng {max_dist_pct*100:.1f}% trên mốc có OI/Volume = 0, lấy Call"
            " gần nhất."
        ),
    }

  best_q = float(grouped.idxmax())
  best_nq = round_to_tick(best_q * ratio, 0.25)
  return {
      "qqq_strike": best_q,
      "nq_level": best_nq,
      "distance_pts": round_to_tick(best_nq - spot_nq, 0.25),
      "reason": (
          f"Strike Call có {metric} lớn nhất ({grouped.max():.0f}) trong vùng"
          f" {max_dist_pct*100:.1f}% trên mốc."
      ),
  }


def _format_target_line(label: str, pct_label: str, target_info: dict) -> str:
  if target_info["nq_level"] is None:
    return f"- **{label} ({pct_label}):** Chưa có mốc phù hợp"
  pts = target_info["distance_pts"]
  pts_str = f" (`{pts:+.2f} pts`)" if pts is not None else ""
  return (
      f"- **{label} ({pct_label}):** `~ {target_info['nq_level']:.2f}`"
      f" (QQQ `{target_info['qqq_strike']:.2f}`){pts_str}"
  )


def build_nq_scenarios(
    df: pd.DataFrame,
    spot_qqq: float,
    spot_nq: float,
    levels: dict,
    max_dist_pct: float = 0.01,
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

  zg_put_05 = _find_next_put_target(
      df, zg_qqq, ratio, spot_nq_from_qqq, max_dist_pct=0.005
  )
  zg_put_15 = _find_next_put_target(
      df, zg_qqq, ratio, spot_nq_from_qqq, max_dist_pct=0.015
  )
  zg_put_main = _find_next_put_target(
      df, zg_qqq, ratio, spot_nq_from_qqq, max_dist_pct=max_dist_pct
  )

  pw_put_05 = _find_next_put_target(
      df, pw_qqq, ratio, spot_nq_from_qqq, max_dist_pct=0.005
  )
  pw_put_15 = _find_next_put_target(
      df, pw_qqq, ratio, spot_nq_from_qqq, max_dist_pct=0.015
  )
  pw_put_main = _find_next_put_target(
      df, pw_qqq, ratio, spot_nq_from_qqq, max_dist_pct=max_dist_pct
  )

  cw_call_05 = _find_next_call_target(
      df, cw_qqq, ratio, spot_nq_from_qqq, max_dist_pct=0.005
  )
  cw_call_15 = _find_next_call_target(
      df, cw_qqq, ratio, spot_nq_from_qqq, max_dist_pct=0.015
  )
  cw_call_main = _find_next_call_target(
      df, cw_qqq, ratio, spot_nq_from_qqq, max_dist_pct=max_dist_pct
  )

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
        "target_pts": round_to_tick(cw_nq - spot_nq_from_qqq, 0.25),
        "extra_targets": [],
    })
    scenarios.append({
        "name": "Kịch bản 2: Thủng Zero Gamma (chuyển sang áp lực giảm)",
        "trigger": f"QQQ thủng {zg_qqq:.2f} (NQ xuyên xuống dưới {zg_nq:.2f})",
        "expectation": (
            "Mất vùng đệm Zero Gamma, áp lực bán dễ mở rộng. "
            f"Lý do mốc chính ({max_dist_pct*100:.1f}%): {zg_put_main['reason']}"
        ),
        "target_nq": zg_put_main["nq_level"],
        "target_pts": zg_put_main["distance_pts"],
        "extra_targets": [
            _format_target_line("Target gần", "0.5%", zg_put_05),
            _format_target_line("Target mở rộng", "1.5%", zg_put_15),
        ],
    })
  else:
    scenarios.append({
        "name": "Kịch bản 1: Đang ở vùng Negative Gamma (biến động mở rộng)",
        "trigger": f"QQQ nằm dưới Zero Gamma {zg_qqq:.2f} (NQ < {zg_nq:.2f})",
        "expectation": (
            "Biến động mạnh; nhịp hồi gặp cản ở Zero Gamma NQ ~"
            f" {zg_nq:.2f}, nhịp giảm chú ý các mốc Put bên dưới. "
            f"Lý do mốc chính ({max_dist_pct*100:.1f}%): {zg_put_main['reason']}"
        ),
        "target_nq": zg_put_main["nq_level"],
        "target_pts": zg_put_main["distance_pts"],
        "extra_targets": [
            _format_target_line("Target gần", "0.5%", zg_put_05),
            _format_target_line("Target mở rộng", "1.5%", zg_put_15),
        ],
    })
    scenarios.append({
        "name": "Kịch bản 2: Lấy lại Zero Gamma",
        "trigger": f"QQQ vượt lại lên trên {zg_qqq:.2f} (NQ > {zg_nq:.2f})",
        "expectation": (
            "Đảo trạng thái về phía trên Zero Gamma, mở đường hướng lên Call"
            f" Wall NQ ~ {cw_nq:.2f}."
        ),
        "target_nq": cw_nq,
        "target_pts": round_to_tick(cw_nq - spot_nq_from_qqq, 0.25),
        "extra_targets": [],
    })

  scenarios.append({
      "name": "Kịch bản tham chiếu: Thủng Put Wall",
      "trigger": f"QQQ thủng Put Wall {pw_qqq:.2f} (NQ < {pw_nq:.2f})",
      "expectation": (
          f"Xuyên qua Put Wall {pw_nq:.2f}; "
          f"lý do mốc chính ({max_dist_pct*100:.1f}%): {pw_put_main['reason']}"
      ),
      "target_nq": pw_put_main["nq_level"],
      "target_pts": pw_put_main["distance_pts"],
      "extra_targets": [
          _format_target_line("Target gần", "0.5%", pw_put_05),
          _format_target_line("Target mở rộng", "1.5%", pw_put_15),
      ],
  })

  scenarios.append({
      "name": "Kịch bản tham chiếu: Vượt Call Wall",
      "trigger": f"QQQ vượt Call Wall {cw_qqq:.2f} (NQ > {cw_nq:.2f})",
      "expectation": (
          f"Phá cản Call Wall {cw_nq:.2f}; "
          f"lý do mốc chính ({max_dist_pct*100:.1f}%): {cw_call_main['reason']}"
      ),
      "target_nq": cw_call_main["nq_level"],
      "target_pts": cw_call_main["distance_pts"],
      "extra_targets": [
          _format_target_line("Target gần", "0.5%", cw_call_05),
          _format_target_line("Target mở rộng", "1.5%", cw_call_15),
      ],
  })

  return {
      "regime": regime,
      "spot_nq_from_qqq": spot_nq_from_qqq,
      "scenarios": scenarios,
  }
