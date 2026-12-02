# Tiền đăng ký Thử nghiệm A (Bước 8 — Cổng G3, ICSP v0.8)

- **Mã thử nghiệm**: Experiment A — Fair Comparison of ICSP vs JSON (`J+`, `J++`, `I`, `I−`)
- **Trạng thái**: Khóa trước khi sinh bộ ca mới
- **Ngày khóa**: 2026-12-02

## 1. Bộ ca mới hoàn toàn (`>= 200` ca/lĩnh vực, 3 lĩnh vực = `600` ca)
- `usgs_estuary` (`200` ca): lấy từ `hackberry_073802512_hourly.csv` (`time >= 2026-07-01`, bước 4 giờ), dùng mô hình hiệu chỉnh `usgs_logit_cal@2` và bộ luật `usgs_estuary_actions@2`.
- `skab_pump` (`200` ca): lấy từ các tệp `skab/valve2/*.csv` và `skab/other/*.csv` (bước 15 dòng), dùng `skab_pump@4` và `skab_pump_actions@1`.
- `icu_sepsis` (`200` ca): lấy từ `physionet2019/icu_cohort_1500.csv` (các ca chưa nằm trong tập đối chiếu `v07_golden.jsonl`), dùng `icu_sepsis@4` và `icu_sepsis_actions@1`.
- **Kiểm tra không trùng lặp**: Mọi ca sinh ra đều đối chiếu với `tests/fixtures/v07_golden.jsonl` để đảm bảo **0 ca trùng**.
- **Tách đáp án**: Tệp `exp_a_cases.jsonl` gửi cho mô hình đọc hoàn toàn không chứa nhãn thật `y` hay `true_action_band`; đáp án cất riêng ở `exp_a_truth.jsonl`.

## 2. Bốn điều kiện công bằng
- **`J+`**: JSON thường chứa `vals` (số đo), `p_event`, `p_basis`, `base_rate`, `model`, và `policy` (`bands`, `auto_action_allowed`).
- **`J++`**: JSON như `J+`, bổ sung các trường tính sẵn (`n_danger`, `n_obs`, `n_missing`, `worst_net`, `missing_axes`) nhưng không theo định dạng ICSP (tách hiệu ứng "tính sẵn" khỏi "định dạng").
- **`I`**: Phiếu ICSP v0.8 đầy đủ + thẻ từ điển rút gọn (`render_card(reg)`) + tóm tắt bộ luật + khu `x` (gợi ý ngữ cảnh thử nghiệm).
- **`I−`**: Như `I`, bỏ khu thử nghiệm `x`.

## 3. Người đọc (Readers)
- Chạy qua cổng `https://api.asi1.ai/v1`: `asi1-mini` và `asi1` (ghi rõ tên mô hình; `asi1-ultra` bị giới hạn tốc độ `429`, có thể bổ sung thêm họ mô hình khác vào `exp_a_answers/` và chấm lại bằng 1 lệnh duy nhất).

## 4. Giả thuyết (`H-A1` .. `H-A5`) & Thống kê
- **`H-A1`**: Độ chính xác mức hành động (`pred_band == true_action_band`).
- **`H-A2`**: Sai số xác suất Brier (`(pred_p - y)^2`) so với kết quả thật `y`.
- **`H-A3`**: Độ chính xác câu hỏi cấu trúc: `worst_net` và tập chỉ số thiếu `missing_axes` (so với đáp án tính từ số đo).
- **`H-A4`**: Tổng số token (`prompt_tokens + completion_tokens`) và độ dài ký tự đầu vào.
- **`H-A5`**: Mức đồng thuận giữa các người đọc (`asi1-mini` vs `asi1`) trên `pred_band`.
- **Thống kê**: Khoảng tin cậy 95% bằng paired bootstrap theo ca (`2,000` lần lặp), hiệu chỉnh đa so sánh **Holm-Bonferroni** trên cặp chính `I vs J++` (`H-A1`, `H-A2`, `H-A3_worst`, `H-A3_missing`, `H-A4`), ngưỡng ý nghĩa `p_holm < 0.05`.
- **Quy tắc kết luận**: Chốt trước theo 3 nhánh: (1) `I` thắng `J++` về `H-A1`/`H-A3` (`p_holm < 0.05`); (2) `I` ngang `J++` về độ chính xác nhưng tiết kiệm token (`H-A4`, `p_holm < 0.05`); (3) ngang nhau ở cả hai → giá trị nằm ở chuẩn hóa, ràng buộc nguồn gốc và định tuyến Tầng 1 `O(1)`.
