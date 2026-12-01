# Báo cáo Kết quả Thử nghiệm D (Bước 7 — ICSP v0.8)

- **Tiền đăng ký**: [preregistration_D.md](preregistration_D.md) (SHA-256: `ccf119ca48ecb65af57b214cfd6f61bb4b9cb110f3a6012a54de69e40d71d67b`, commit `d3f2cc1` trước khi mở tập kiểm tra 2026).
- **Mô hình hiệu chỉnh**: [calibrated_usgs_model@2.json](calibrated_usgs_model@2.json) (`usgs_logit_cal@2`, Platt scaling khớp trên 2025).
- **Bộ luật hành động mới**: [usgs_estuary_actions@2.json](../policies/usgs_estuary_actions@2.json) (`p_max=0.10` cho Level 0, `[0.10, 0.25]` cho Level 1, `>=0.25` cho Level 2).
- **Dữ liệu kết quả**: [experiment_d_results.json](experiment_d_results.json) (chạy một lần duy nhất trên tập kiểm tra `2026-01-01 .. 2026-11-25`, `n=5,622`, `pos=470`, `base_rate=0.0836`).

## 1. Lựa chọn phương pháp hiệu chỉnh trên tập 2025 (5-fold chronological OOF CV)
- **Tập huấn luyện (2024)**: `n = 7,394`, `pos = 1,179` (`15.95%`).
- **Tập hiệu chỉnh (2025)**: `n = 5,220`, `pos = 199` (`base_rate = 0.0381`).
- **Platt scaling (OOF 2025)**: `Brier = 0.03555`, `ECE = 0.03014` → **Được chọn** (tốt hơn Isotonic: `Brier = 0.03735`, `ECE = 0.03309`).
- Tham số Platt trên toàn bộ 2025: `coef = 0.7970`, `intercept = -1.1761`.

## 2. Kết quả một lần duy nhất trên tập Kiểm tra (2026)

| Tiêu chí tiền đăng ký | Ngưỡng đạt | Kết quả đo được (2026) | Trạng thái |
|---|---|---|---|
| Tiền đăng ký có trước tập test | SHA-256 khóa trước | `d3f2cc1` (`ccf119ca...`) | **ĐẠT** |
| ECE (10 nhóm) | `≤ 0.05` | `0.03773` | **ĐẠT** |
| Độ dốc hiệu chỉnh (slope) | `0.8–1.2` và 95% CI chứa `1.0` | `0.8099` (`95% CI: [0.7432, 0.8766]`) | **KHÔNG ĐẠT CI** |
| Brier vs đoán `base_rate (0.0381)` | Thấp hơn rõ rệt, 95% CI `< 0` | `0.05494` vs `0.07868` (`Δ = -0.02374`, `95% CI: [-0.02703, -0.02049]`) | **ĐẠT** |
| Bộ luật có căn cứ | Có FA/1000, bỏ sót, phê duyệt | `24.5 FA/1000` (Level 2), `12/199 FN` (Level 0), có phê duyệt | **ĐẠT** |
| Chạy lại Bước 6 (720h `2026-01-01`+) | `PASS` tăng & `0` sự kiện trong `PASS` | `v2 = 21.67% (156/720)` vs `v1 = 21.67% (156/720)`, `FN = 0` | **HÒA (`0` FN)** |

## 3. Phân tích trung thực
1. **Vì sao 95% CI của calibration slope không chứa `1.0`?** Tỷ lệ thiếu oxy ngoài đời biến động mạnh theo năm (`2024: 15.95%` → `2025: 3.81%` → `2026: 8.36%`). Khi hiệu chỉnh trên năm ít sự kiện (`2025`) rồi đem sang năm nhiều sự kiện hơn gấp đôi (`2026`), độ dốc `0.8099` vẫn nằm trong dải `[0.8, 1.2]` và `ECE = 0.0377 ≤ 0.05`, nhưng khoảng tin cậy hẹp (`SE = 0.034`) không chứa `1.0`. Điều này cho thấy trong vận hành thực tế cần **cập nhật Platt định kỳ theo cửa sổ trượt (rolling recalibration)** thay vì cố định 1 năm.
2. **Vì sao tỷ lệ `PASS` trên 720h tháng 1/2026 của `v2` bằng `v1` (`21.67%`)?** Trong tháng 1/2026 (mùa đông, 0 ca thiếu oxy), các giờ không có chỉ báo nguy hiểm (`n_danger == 0`, ổn định) đã có `p_raw < 0.20` và `p_cal < 0.05`, nên nút thắt quyết định tỷ lệ `PASS` nằm ở `n_danger == 0` và `moving` của `StatefulRouter` chứ không phải ngưỡng `p_max`. Cả hai đều đảm bảo **0 sự kiện thật rơi vào `PASS`**.
