# Báo cáo Kết quả Thử nghiệm D2 (Rolling Platt + Router Margin)

- **Tiền đăng ký**: [preregistration_D2.md](preregistration_D2.md) (SHA-256: `f58c12726e7db9b3d465c7245d0f704ef23ad5ea0e717b3c73bb74a2ac05b820`, commit `604adad` trước khi mở dữ liệu Vermilion `07386880`).
- **Dữ liệu kết quả**: [experiment_d2_results.json](experiment_d2_results.json).

## 1. Kết quả trên trạm mới chưa mở: `vermilion_07386880` (chạy 1 lần duy nhất)
- Cỡ mẫu hợp lệ: Train 2024 `n = 3,544` (`79.09%`), Cal 2025 `n = 2,799` (`29.01%`), Test 2026 `n = 835` (`pos = 776`, `92.93%`).
- **ECE (10 nhóm)**: `0.02863` (`≤ 0.05`) — **ĐẠT**.
- **Calibration slope (Rolling Platt)**: `1.1288` (trong `[0.8, 1.2]`), **95% CI: `[0.7981, 1.4595]` → CHỨA `1.0`** — **ĐẠT**.
- **Brier score vs đoán theo `base_rate` trượt**: `0.02051` vs `0.42542` (`Δ = -0.40491`, `95% CI: [-0.41863, -0.39142] < 0`) — **ĐẠT**.
- **Cửa sổ mùa hè `2026-07-01` 720h**: **Không có mẫu hợp lệ (`n = 0`)** do cảm biến trạm Vermilion bị gián đoạn dữ liệu từ giữa năm 2026.

## 2. Đối chứng hậu kiểm trên `hackberry_073802512` (Ablation)
- **Rolling Platt 180 ngày** cải thiện `intercept` về gần `0` (`0.558 → -0.0041`) và giảm nhẹ `ECE` (`0.03773 → 0.03747`), nhưng **làm độ dốc tụt xuống `0.5605`** (`95% CI [0.5143, 0.6066]`) do cửa sổ 180 ngày qua mùa đông có quá ít ca dương tính để ước lượng ổn định cả 2 tham số Platt.
- **Bài học kỹ thuật**: Với sự kiện hiếm theo mùa (`~4–8%`), **hiệu chỉnh chỉ cập nhật dịch chuyển tỷ lệ nền (1 tham số intercept / prior-shift)** kết hợp với độ dốc cố định từ cả năm sẽ ổn định hơn hẳn Rolling 2-tham số Platt.
- Trên cửa sổ mùa hè `2026-07-01` 720h của Hackberry (`232/720` sự kiện), cả `v1` và `v2` đều chỉ cho `PASS = 1.11% (8/720)` (có `2` ca dương tính lọt `PASS`), chứng tỏ nút thắt `PASS` trong mùa cao điểm nằm ở `n_danger == 0` của `StatefulRouter`.
