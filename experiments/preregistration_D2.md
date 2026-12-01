# Tiền đăng ký Thử nghiệm D2 (Rolling Platt + Router Margin — Vermilion 07386880)

- **Mã thử nghiệm**: Experiment D2 — Causal Rolling-Window Platt Calibration & Proportional Router Margin
- **Trạng thái**: Khóa trước khi mở tập dữ liệu `vermilion_07386880_hourly.csv` (2024–2026)
- **Ngày khóa**: 2026-12-01

## 1. Dữ liệu và biến mục tiêu
- **Nguồn dữ liệu**: `usgs_water/vermilion_07386880_hourly.csv` (trạm thủy văn USGS `07386880`, hoàn toàn chưa từng mở nhãn trong các bước trước).
- **Biến mục tiêu (`y`)**: `min(do_mgl[t+1 .. t+12]) < 5.0 mg/L` (chỉ tính khi cả 12 giờ kế tiếp hữu hạn).
- **Đặc trưng (13 biến)**: Giống hệt Thử nghiệm D (`H78B.WATER_COLS` với `ffill(limit=6)` + `do_chg6`, `do_chg24`, `do_range24`, `hod_sin`, `hod_cos`, `doy_sin`, `doy_cos`).

## 2. Cách chia theo thời gian (không xáo trộn, giữ tỷ lệ thật)
1. **Tập huấn luyện nền (Train)**: `time < 2025-01-01` (năm 2024).
2. **Tập hiệu chỉnh khởi tạo (Initial Cal)**: `2025-01-01 <= time < 2026-01-01` (năm 2025).
3. **Tập kiểm tra (Test — KHÓA)**: `time >= 2026-01-01` (năm 2026).

## 3. Phương pháp cải tiến: Causal Rolling 180-day Platt Calibration
- Mô hình nền `StandardScaler + LogisticRegression(C=0.2, max_iter=3000)` chỉ huấn luyện **một lần** trên Train (2024).
- Đầu mỗi tháng `m` trong năm 2026 (`2026-01`, `2026-02`, ...):
  - Lấy cửa sổ lịch sử **180 ngày ngay trước tháng `m`** đã có nhãn đầy đủ: `[t_month_start - 180 ngày, t_month_start - 12 giờ]` (nhân quả 100%, không dùng bất kỳ thông tin nào của tháng `m` hay tương lai).
  - Khớp lại Platt scaling 2 tham số (`LogisticRegression(C=1e6)`) trên `logit(p_raw)` của cửa sổ 180 ngày này và ghi nhận `base_rate` của cửa sổ đó (truyền qua `ctx` của ICSP v0.9).
  - Nếu cửa sổ có `< 5` ca dương tính hoặc `< 5` ca âm tính thì giữ bộ Platt hợp lệ gần nhất trước đó.

## 4. Bộ luật & Bộ định tuyến cải tiến
- Bộ luật: `policies/usgs_estuary_actions@2.json` (`p_max = 0.10` cho Level 0, `[0.10, 0.25]` cho Level 1, `>= 0.25` cho Level 2).
- Bộ định tuyến: `RouterConfig(borderline_margin=0.02)` (tỷ lệ với ngưỡng `p_max = 0.10`, thay cho `0.05` cố định).

## 5. Chỉ số đánh giá & Ngưỡng đạt (chạy 1 lần duy nhất trên 2026)
1. **Khóa tiền đăng ký**: SHA-256 của tệp này được commit trước khi đọc nhãn `vermilion_07386880_hourly.csv`.
2. **ECE (10 nhóm chia đều)**: `≤ 0.05`.
3. **Độ dốc hiệu chỉnh (Calibration slope)**: Ước lượng điểm nằm trong `[0.8, 1.2]` và **95% CI chứa `1.0`**.
4. **Brier score vs đoán theo `base_rate` trượt của cửa sổ trước đó**: Thấp hơn rõ rệt, 95% bootstrap CI (2.000 lần) của `Brier(model) - Brier(baseline)` nằm hoàn toàn `< 0`.
5. **Chạy lại Bước 6 (cửa sổ 720h mùa hè cố định `2026-07-01` trở đi)**: Tỷ lệ `PASS` của `(Rolling Platt + actions@2 + borderline_margin=0.02)` cao hơn `(Uncalibrated + actions@1 + borderline_margin=0.05)` và có **0 sự kiện thật** rơi vào nhóm `PASS`.
