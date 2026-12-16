# Báo cáo chạy bổ sung — Thử nghiệm A (agent-X) và D3 (2 ca lọt PASS)

Ngày 2026-12-04 · Người chạy: agent-X, theo yêu cầu của Tuấn · Không sửa tệp cũ nào; mọi kết quả nằm trong thư mục này.

## 1. Thử nghiệm A với người đọc agent-X

**Thiết lập.** 300 ca (100 mỗi lĩnh vực, cách chọn giống `--limit-cases 100` của script gốc) × 4 điều kiện = 1.200 lượt đọc. Theo quyết định của Tuấn, quy mô là 100 ca/lĩnh vực, **lệch so với tiền đăng ký (200)**. Người đọc: 24 tác nhân phụ agent-X Opus 5.5, mỗi tác nhân 50 câu và **chỉ một điều kiện**, nên không ai thấy cùng một ca dưới hai dạng. Tác nhân được yêu cầu không dùng mã để tính. Không có số token qua API, nên H-A4 đo bằng số ký tự đầu vào.

**Chấm điểm.** `score_experiment_a_v2.py` = bản sao script gốc, chỉ có hai thay đổi: (1) sửa lỗi p > 1, thành `min(1.0, …)`; (2) chỉ số H-A4 trong so sánh Holm dùng số ký tự thay cho token. Kết quả ghi vào `experiment_a_results_agent-X.json`, không ghi đè tệp cũ.

| Chỉ số | J+ | J++ | I (ICSP) | I− | I − J++ (CI 95%, p Holm) |
|---|---|---|---|---|---|
| H-A1 mức hành động đúng | 0,957 | 0,893 | 0,687 | 0,677 | −0,207 [−0,25; −0,16], 0,0025 |
| H-A2 Brier (thấp là tốt) | 0,129 | 0,139 | 0,174 | 0,203 | +0,034 [0,018; 0,049], 0,0025 |
| H-A3 mạng xấu nhất | 0,997 | 0,997 | 0,940 | 0,990 | −0,057, 0,0025 |
| H-A3 chỉ số thiếu | 1,000 | 1,000 | 1,000 | 1,000 | 0, p = 1,0 |
| H-A4 ký tự đầu vào | 1.120 | 1.243 | 2.286 | 2.287 | +1.043, 0,0025 |

**Theo quy tắc đã tiền đăng ký:** ICSP **không** hơn J++ ở bất kỳ chỉ số nào, và kém hơn ở H-A1, H-A2, H-A3 (mạng xấu nhất), H-A4. Kết luận rơi vào **nhánh 3**, giống bản sơ bộ với asi1.

**Ba lỗi thiết kế phát hiện khi chấm (phân tích khám phá, không đổi kết luận theo tiền đăng ký):**

1. **Đáp án SKAB trái với chính bộ luật.** Mô hình SKAB khai `p_basis = raw`, còn `skab_pump_actions@1` chỉ chấp nhận `calibrated`. Phiếu ICSP vì vậy đúng luật khi không ghi `action_band`. Đáp án vẫn tính mức hành động từ xác suất thô. Mức hành động đúng theo lĩnh vực: nước I = J = 1,00; sepsis I 0,95 / I− 0,92 / J 1,00; **SKAB I 0,11 / J+ 0,87 / J++ 0,68**. Có 80/100 ca SKAB, người đọc phiếu ICSP chọn "kiểm tra" (mức 1) khi thấy 6/8 chỉ số vượt ngưỡng mà không có xác suất được phép dùng. Phần lớn khoảng cách H-A1 đến từ lĩnh vực này.
2. **I− vẫn chứa khu `x`.** Độ dài I và I− chỉ lệch 1 ký tự; phiếu I− mẫu vẫn có `x.danger_leader` và `x.top_drivers`. Phép so sánh "giá trị của `x`" **không có hiệu lực**.
3. **Chi phí đầu vào gấp đôi** chủ yếu do thẻ từ điển gửi kèm mỗi lượt. Đây là cái giá thật nếu tác nhân không lưu thẻ theo phiên.

**Diễn giải.** Ngay cả khi loại SKAB, ICSP chỉ ngang JSON ở bài nước và kém nhẹ ở sepsis, lại tốn gần gấp đôi đầu vào. Kết luận vững: **giá trị của ICSP không nằm ở việc giúp AI đọc phiếu giỏi hơn**, mà ở chuẩn hóa, nguồn gốc xác suất, khóa kép và bộ lọc tầng 1.

**Cần làm:** sửa đáp án SKAB (theo luật: không có xác suất được chấp nhận thì không có mức hành động đúng duy nhất, hoặc chấm theo quy tắc "chuyển người"); sửa bộ sinh ca để I− thật sự bỏ `x`; thêm ít nhất một họ mô hình nữa (GPT hoặc Gemini).

## 2. D3 — xử lý 2 ca lọt PASS

**Chẩn đoán (khám phá, trên dữ liệu đã thấy).** Đã tái lập: 2 ca lọt là Hackberry 2026-10-15, 22:00 và 23:00. Oxy hiện tại 7,85 và 7,25 mg/L (an toàn), xác suất mô hình 2–5%, nhưng biên độ 24 giờ 1,8–1,9 mg/L; 12 giờ sau oxy xuống 4,95 mg/L, dưới ngưỡng sự kiện 5,0. Bộ lọc v0.8 chỉ xét khoảng cách hiện tại tới ngưỡng, không xét dao động ngày–đêm.

**Ghi chú phụ:** trong `run_experiment_d2.py`, đường "v1" gửi xác suất thô nhưng gắn `p_basis = calibrated` với `base_rate = 0.06`. Đây đúng là kiểu gắn nhãn sai mà ICSP muốn ngăn; nên sửa ở lần chạy sau.

**Thử nghiệm.** Tiền đăng ký `preregistration_D3.md` (SHA-256 `a9fcabc2…a394`, khóa lúc 2026-12-04 01:08 UTC, trước khi chạy). Quy tắc duy nhất: chỉ PASS khi mọi chỉ số có `|khoảng cách tới ngưỡng| > 1,0 × biên độ 24 giờ`. Đánh giá trên toàn bộ năm 2025 của hai trạm, chạy một lần.

| Trạm, năm 2025 | Số giờ / sự kiện | PASS v0.8 | Sự kiện lọt (v0.8) | PASS v0.9 | Sự kiện lọt (v0.9) | Giữ lại % PASS |
|---|---|---|---|---|---|---|
| Hackberry | 5.232 / 199 | 1.594 | **12** | 152 | **0** | 9,5% |
| Vermilion | 2.799 / 812 | 10 | **6** | 0 | **0** | 0% |

**Kết luận theo quy tắc đã khóa:** đạt chỉ số an toàn (0 sự kiện lọt ở cả hai trạm), **không đạt** chỉ số chi phí (giữ 9,5% < 50%). Vì vậy: *quy tắc an toàn nhưng quá chặt; ghi nhận, không đề xuất làm mặc định*.

**Phát hiện quan trọng hơn:** vấn đề không chỉ là "2 ca". Bộ lọc v0.8 để lọt **12 sự kiện ở Hackberry 2025** và **6/10 PASS ở Vermilion 2025**. Tiêu chí "0 sự kiện thật trong PASS" của v0.8 chưa an toàn trên dữ liệu rộng hơn.

**Hạn chế:** dữ liệu 2025 từng dùng để hiệu chỉnh ở D/D2, nên đây là bằng chứng sơ bộ. Platt khớp trên chính năm huấn luyện 2024.

**Hướng tiếp theo (cần tiền đăng ký mới, kiểm trên trạm hoặc giai đoạn chưa dùng):**
- Thay hệ số cố định bằng dự báo tối thiểu 12 giờ tới (ví dụ dùng nhịp ngày–đêm), hoặc chọn k theo ngân sách bỏ sót do người vận hành đặt, dò trên dữ liệu hiệu chỉnh, không phải dữ liệu kiểm tra.
- Thêm `rng_w` (biên độ gần đây) thành trường tùy chọn chính thức trong đặc tả v0.9, vì bộ lọc cần nó để biết khoảng an toàn có đủ hay không.
- Lấy dữ liệu một trạm USGS mới để kiểm định thật.

## Tệp trong thư mục này
- `exp_a/`: câu trả lời agent-X (1.200 dòng), danh sách 300 ca, script chấm v2, kết quả.
- `d3/`: tiền đăng ký + mã băm, script chạy, kết quả.
