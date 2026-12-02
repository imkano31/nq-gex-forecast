import pandas as pd
import streamlit as st
from calc_gex import calculate_gex_levels
from fetch_qqq import fetch_qqq_options
from forecast_engine import build_nq_scenarios

st.set_page_config(
    page_title="NQ GEX Scenario Forecast Engine",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🎯 NQ Option GEX & Scenario Forecast Engine")
st.caption(
    "Hệ thống quy đổi mốc Gamma Exposure (QQQ RTH) sang NQ Futures Realtime &"
    " Dự báo Kịch bản Giá"
)

# Sidebar: Nhập dữ liệu Realtime
st.sidebar.header("⚙️ Nhập Số Liệu Realtime (24H)")
spot_nq_input = st.sidebar.number_input(
    "Spot NQ Realtime hiện tại:",
    value=26810.0,
    step=10.0,
    help="Nhập giá NQ 24H đang nhảy trên chart của bro",
)
spot_qqq_input = st.sidebar.number_input(
    "Spot QQQ Realtime hiện tại (24H/Post-mkt):",
    value=651.0,
    step=0.5,
    help="Nhập giá QQQ 24H hiện tại",
)

use_custom_spot = st.sidebar.checkbox(
    "Sử dụng QQQ Realtime tự nhập để tính Tỷ lệ Quy đổi", value=True
)

st.sidebar.markdown("---")
window_pct_input = st.sidebar.slider(
    "Vùng lọc Strike QQQ (±% quanh mốc)",
    min_value=0.005,
    max_value=0.20,
    value=0.01,
    step=0.001,
    help="0.005–0.008 hợp phiên Á; 0.010–0.015 hợp phiên Âu",
)

# Fetch dữ liệu
try:
  custom_q = spot_qqq_input if use_custom_spot else None
  snap = fetch_qqq_options(
      spot_nq_ref=spot_nq_input, spot_qqq_ref=custom_q
  )
  df_chain = snap["df"]

  spot_qqq_used = snap["spot_qqq"]
  spot_nq_used = snap["spot_nq_ref"]

  levels = calculate_gex_levels(
      df=df_chain,
      spot_qqq=spot_qqq_used,
      spot_nq=spot_nq_used,
      exp_str=snap["expiration"],
      window_pct=window_pct_input,
  )

  forecast = build_nq_scenarios(
      df=df_chain,
      spot_qqq=spot_qqq_used,
      spot_nq=spot_nq_used,
      levels=levels,
      max_dist_pct=window_pct_input,
  )

  ratio = levels["ratio"]

  # Metric Cards
  col1, col2, col3, col4 = st.columns(4)
  col1.metric("Spot QQQ Sử Dụng", f"{spot_qqq_used:.2f}")
  col2.metric("Spot NQ Realtime", f"{spot_nq_used:.2f}")
  col3.metric("Live Ratio (NQ/QQQ)", f"{ratio:.4f}")
  col4.metric("Ngày Đáo Hạn QQQ", snap["expiration"])

  st.markdown("---")

  # Bảng Mốc GEX Chuyển Đổi
  st.subheader("📌 Bảng Mốc Level GEX Quy Đổi Sang NQ")
  gex_data = {
      "Mốc Level": [
          "Call Wall (Trần Kháng Cự)",
          "Zero Gamma (Gamma Flip)",
          "Put Wall (Sàn Hỗ Trợ)",
      ],
      "QQQ Strike (RTH/Close)": [
          f"{levels['call_wall_qqq']:.2f}",
          f"{levels['zero_gamma_qqq']:.2f}",
          f"{levels['put_wall_qqq']:.2f}",
      ],
      "NQ Level Quy Đổi Tương Ứng": [
          f"{levels['call_wall_nq']:.2f}",
          f"{levels['zero_gamma_nq']:.2f}",
          f"{levels['put_wall_nq']:.2f}",
      ],
      "Cách Spot NQ (pts)": [
          f"{levels['call_wall_nq'] - spot_nq_used:+.2f}",
          f"{levels['zero_gamma_nq'] - spot_nq_used:+.2f}",
          f"{levels['put_wall_nq'] - spot_nq_used:+.2f}",
      ],
  }
  st.table(pd.DataFrame(gex_data))

  st.markdown("---")

  # Engine Dự Báo Kịch Bản
  st.subheader("🔮 Engine Dự Báo Kịch Bản Giá NQ (Scenario Engine)")
  st.info(f"**Trạng Thái Hiện Tại (Regime):** {forecast['regime']}")

  for sc in forecast["scenarios"]:
    with st.expander(f"➔ {sc['name']}", expanded=True):
      st.markdown(f"**Trigger Kích Hoạt:** `{sc['trigger']}`")
      st.markdown(f"**Kỳ Vọng Diễn Biến:** {sc['expectation']}")
      if sc["target_nq"] is not None:
        pts_txt = (
            f" (`{sc['target_pts']:+.2f} pts`)"
            if sc.get("target_pts") is not None
            else ""
        )
        st.markdown(
            f"**Target Mức Giá NQ Kỳ Vọng (Chính):** `~ {sc['target_nq']:.2f}`"
            f"{pts_txt}"
        )
      for extra in sc.get("extra_targets", []):
        st.markdown(extra)

except Exception as e:
  st.error(f"Lỗi khi xử lý dữ liệu: {e}")
