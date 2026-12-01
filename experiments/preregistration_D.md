# Tiền đăng ký Thử nghiệm D (Bước 7 — ICSP v0.8)

- **Mã thử nghiệm**: Experiment D — Probability Calibration & Policy Recalibration (`usgs_estuary`)
- **Trạng thái**: Khóa trước khi mở tập kiểm tra (`time >= 2026-01-01`)
- **Ngày khóa**: 2026-12-01

## 1. Dữ liệu và biến mục tiêu
- **Nguồn dữ liệu**: `usgs_water/hackberry_073802512_hourly.csv` (trạm thủy văn USGS `073802512`, quan trắc theo giờ).
- **Biến mục tiêu (`y`)**: Sự kiện thiếu oxy hòa tan trong 12 giờ tới: `min(do_mgl[t+1 .. t+12]) < 5.0 mg/L` (chỉ tính khi cả 12 giờ kế tiếp đều hữu hạn).
- **Đặc trưng đầu vào (13 biến)**: Các cột cảm biến nước `H78B.WATER_COLS` (`ffill(limit=6)` nhân quả) cùng `do_chg6`, `do_chg24`, `do_range24`, `hod_sin`, `hod_cos`, `doy_sin`, `doy_cos`.

## 2. Cách chia theo thời gian (không xáo trộn)
1. **Tập huấn luyện (Train)**: `time < 2025-01-01` (năm 2024: `7,394` mẫu hợp lệ, `1,179` sự kiện, tỷ lệ `0.1595`).
2. **Tập hiệu chỉnh (Calibration)**: `2025-01-01 <= time < 2026-01-01` (năm 2025: `5,220` mẫu hợp lệ, `199` sự kiện, `base_rate = 0.0381`).
3. **Tập kiểm tra (Test — KHÓA)**: `time >= 2026-01-01` (năm 2026, chưa từng mở hoặc tính nhãn trước thời điểm lưu mã băm tiền đăng ký).
- **Nguyên tắc tỷ lệ thật**: Tập hiệu chỉnh và tập kiểm tra giữ nguyên tỷ lệ sự kiện tự nhiên ngoài đời, không cân bằng lại `50/50`.

## 3. Mô hình nền & Phương pháp hiệu chỉnh
- **Mô hình nền**: `StandardScaler` + `LogisticRegression(C=0.2, max_iter=3000)` huấn luyện duy nhất trên tập Train (2024), xuất xác suất thô `p_raw`.
- **Hai ứng viên hiệu chỉnh** (chỉ dùng tập Calibration 2025):
  1. **Platt scaling**: Hồi quy logistic 2 tham số trên `logit(clip(p_raw, 1e-6, 1 - 1e-6))`.
  2. **Isotonic regression**: `IsotonicRegression(out_of_bounds="clip")` trên `p_raw`.
- **Tiêu chí chọn phương pháp trên Calibration (2025)**: Kiểm chứng chéo 5 khối nối tiếp theo thời gian (5-fold chronological block CV) trên tập Calibration 2025; chọn phương pháp có **Brier score ngoài khối (OOF) thấp hơn** (phụ: ECE 10 nhóm thấp hơn). Sau khi chọn xong, khớp lại bộ hiệu chỉnh thắng cuộc trên toàn bộ tập Calibration 2025 và lưu thành phiên bản `usgs_logit_cal@2`.

## 4. Đặt lại ranh giới bộ luật (`policies/usgs_estuary_actions@2.json`)
- **Nhu cầu vận hành tham chiếu**:
  - Nhóm `level 0` (`PASS` / theo dõi thường lệ): ưu tiên an toàn, **0 sự kiện thật bị bỏ sót vào `PASS`** trên tập Calibration 2025 (chấp nhận ngưỡng `p_max` tối đa hóa tỷ lệ `PASS` nhưng giữ `FN_pass == 0` trên tập hiệu chỉnh).
  - Nhóm `level 2` (`urgent hypoxia alert`): giới hạn báo động giả ở mức thấp (≤ 30 báo động giả trên 1.000 giờ không có sự kiện trên tập Calibration 2025).
- `p_basis_accepted = ["calibrated"]`, `auto_action_allowed = false`.

## 5. Chỉ số đánh giá & Ngưỡng đạt trên Tập Kiểm Tra (2026 — chạy 1 lần duy nhất)
1. **Tính toàn vẹn tiền đăng ký**: Mã băm SHA-256 của tệp này được ghi nhận và commit trước khi đọc tập Test 2026.
2. **ECE (10 nhóm chia đều trên `[0, 1]`)**: `≤ 0.05`.
3. **Độ dốc hiệu chỉnh (Calibration slope)**: Hồi quy logistic `y_test ~ logit(p_cal_test)` có ước lượng điểm nằm trong `[0.8, 1.2]` và khoảng tin cậy 95% chứa `1.0`.
4. **So sánh Brier với mô hình đoán theo `base_rate` (0.0381)**: `Brier(p_cal_test) < Brier(base_rate_cal)`, và khoảng tin cậy bootstrap 95% (2.000 lần lặp) của hiệu `Brier(model) - Brier(baseline)` nằm hoàn toàn dưới `0`.
5. **Bộ luật có căn cứ**: `policies/usgs_estuary_actions@2.json` ghi rõ số báo động giả / 1.000 phiếu và số ca bỏ sót trên tập Calibration 2025, kèm trường phê duyệt của người vận hành.
6. **Chạy lại Bước 6 (720 giờ ngoài mẫu từ `2026-01-01`)**: Tỷ lệ `PASS` của `(usgs_logit_cal@2 + actions@2)` cao hơn rõ rệt so với `(mô hình chưa hiệu chỉnh + actions@1)` và có **0 sự kiện thật** nằm trong nhóm `PASS`.
