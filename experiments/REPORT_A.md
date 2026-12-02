# Báo cáo Sơ bộ Thử nghiệm A (Bước 8 — Cổng G3, ICSP v0.8)

- **Tiền đăng ký**: [preregistration_A.md](preregistration_A.md) (SHA-256: `9a89f6b32327966cf3412e8cf9f1e4ef722f48bef2c7ad6bbcb60ba78a959b4d`, commit `de7860e` trước khi sinh bộ ca).
- **Bộ ca mới hoàn toàn**: `600` ca (`200` `usgs_estuary`, `200` `skab_pump`, `200` `icu_sepsis`), `2,400` lượt kiểm tra 4 điều kiện (`J+`, `J++`, `I`, `I−`), **`0` ca trùng** với `tests/fixtures/v07_golden.jsonl`.
- **Trạng thái thu thập câu trả lời hiện tại (tạm dừng theo giới hạn quota `asi1.ai`)**:
  - `asi1-mini`: `415` lượt hợp lệ (`102` ca đủ cả 4 điều kiện).
  - `asi1`: `90` lượt hợp lệ (`20` ca đủ cả 4 điều kiện chung giữa cả 2 mô hình: `16` `usgs_estuary`, `2` `skab_pump`, `2` `icu_sepsis`).
  - *Giới hạn hiện tại*: Chưa đạt ngưỡng đầy đủ `200` ca/lĩnh vực × `≥ 3` họ mô hình độc lập vì `asi1.ai` giới hạn `200` lượt/cửa sổ và `asi1-ultra` trả `429`.

## 1. Kết quả đối chiếu ghép cặp (`n = 20` ca hoàn chỉnh trên `asi1` + `asi1-mini`)

| Chỉ số | `J+` | `J++` | `I` (ICSP) | `I−` (không `x`) | `I - J++` (`p_holm`) |
|---|---|---|---|---|---|
| **`H-A1` (Action band acc)** | `0.9500` | `0.9500` | `0.8250` | `0.8500` | `-0.1250` (`p_holm = 0.015`) |
| **`H-A2` (Brier vs `y`)** | `0.1533` | `0.1356` | `0.2135` | `0.2024` | `+0.0779` (`p_holm = 0.008`) |
| **`H-A3` (`worst_net`)** | `1.0000` | `0.9500` | `1.0000` | `1.0000` | `+0.0500` (`p_holm = 0.728`) |
| **`H-A3` (`missing_axes`)** | `1.0000` | `1.0000` | `0.8750` | `0.9500` | `-0.1250` (`p_holm = 0.015`) |
| **`H-A4` (Tokens / lượt)** | `1210.85` | `1239.60` | `1681.35` | `1667.78` | `+441.75` (`p_holm = 0.0025`) |
| **`H-A5` (Đồng thuận 2 model)** | `0.9000` | `0.9000` | `0.8000` | `0.9000` | — |

Trên tập lớn hơn của riêng `asi1-mini` (`n = 102` ca hoàn chỉnh):
- `H-A1`: `J+ = 0.9804`, `J++ = 0.9804`, `I = 0.9020`, `I− = 0.8922`.
- Tokens trung bình: `J+ = 759.1`, `J++ = 784.9`, `I = 1230.3`, `I− = 1230.0`.

## 2. Kết luận trung thực theo quy tắc đã tiền đăng ký (Nhánh 3)
1. **Phiếu ICSP (`I`) KHÔNG giúp LLM đọc từng phiếu chính xác hơn hay tốn ít token hơn JSON phẳng (`J+`, `J++`)** khi đính kèm thẻ từ điển trong mỗi lượt gọi (`I` tốn thêm `~442` token và thấp hơn `J++` về `H-A1` / `H-A2` / `H-A3_missing` ở mẫu sơ bộ `n=20`).
2. **Ý nghĩa định vị cho ICSP (khớp Nhánh 3 trong tiền đăng ký A)**: Giá trị thực sự của ICSP nằm ở **lớp chuẩn hóa giao thức** — buộc khai báo `p_basis` + `base_rate`, hai khóa chống tự hành động (`AUTO_ACTION`), kiểm hợp lệ `[E_*]`, và **bộ định tuyến `O(1)` Tầng 1 (`StatefulRouter`)** lọc ca trước khi gọi LLM — chứ không nằm ở việc "LLM đọc định dạng ICSP thông minh hơn đọc JSON".
3. **Khả năng tái lập & mở rộng**: Chạy lại `python experiments/score_experiment_a.py` sẽ tái tạo y hệt các con số trong [experiment_a_results.json](experiment_a_results.json). Khi có thêm quota hoặc API key của các họ mô hình khác, chỉ cần chạy nối tiếp `run_experiment_a_readers.py` và chạy lại `score_experiment_a.py`.
