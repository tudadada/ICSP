# Tiền đăng ký Thử nghiệm D3 — Quy tắc PASS có xét dao động (ICSP v0.9)

- **Ngày khóa**: 2026-12-04, trước khi chạy bộ lọc mới trên bất kỳ dữ liệu đánh giá nào.
- **Người thực hiện**: agent-X (theo yêu cầu của Tuấn).
- **Bối cảnh**: Thử nghiệm D2 phát hiện 2 sự kiện thật lọt vào PASS tại Hackberry, 2026-10-15 lúc 22:00 và 23:00. Phân tích (đã xem dữ liệu 2026, nên đây là phân tích khám phá): oxy hòa tan 7,85 và 7,25 mg/L, biên độ 24 giờ 1,9 và 1,8 mg/L; 12 giờ sau oxy xuống 4,95 mg/L. Bộ lọc chỉ xét khoảng cách hiện tại tới ngưỡng, không xét dao động.

## 1. Thay đổi được kiểm (v0.9, chỉ một quy tắc)
- Phiếu có thể mang trường tùy chọn `rng_w` cho mỗi chỉ số: biên độ (max − min) trong 24 giờ gần nhất.
- **Quy tắc PASS mới**: ngoài các điều kiện PASS của v0.8, mọi chỉ số có `rng_w` phải thỏa `|margin| > k × rng_w`, với **k = 1,0**. Nếu không thỏa → `LLM_DEEP_INSPECT`, lý do `volatile_headroom`.
- `k = 1,0` được chọn theo nguyên tắc ("khoảng an toàn phải lớn hơn một chu kỳ dao động gần nhất"), không dò tìm trên dữ liệu.
- Mọi thứ khác giữ nguyên: mô hình, bộ luật `usgs_estuary_actions@1`, `RouterConfig(borderline_margin=0.05)`.

## 2. Dữ liệu đánh giá
- Hackberry 073802512 và Vermilion 07386880, **toàn bộ giờ hợp lệ năm 2025**.
- Chưa từng dùng để đếm số ca lọt PASS trong các bước trước.
- Mô hình mỗi trạm: `StandardScaler + LogisticRegression(C=0.2)` huấn luyện trên 2024, đặc trưng như D2; Platt khớp trên 2024; `base_rate` = tỷ lệ 2024.
- **Hạn chế đã biết**: dữ liệu 2025 từng dùng để hiệu chỉnh ở D/D2, nên đây không phải dữ liệu hoàn toàn mới. Kết quả là bằng chứng sơ bộ; kiểm định thật cần một trạm hoặc giai đoạn mới.

## 3. Chỉ số và ngưỡng đạt
1. **Chính — an toàn**: số sự kiện thật (y = 1) nằm trong PASS. Đạt nếu v0.9 = **0** trên cả hai trạm.
2. **Phụ — chi phí**: tỷ lệ PASS. Báo cáo v0.8 và v0.9; chấp nhận nếu v0.9 giữ được ≥ 50% số PASS của v0.8 (bộ lọc vẫn còn ích).
3. Báo cáo thêm: số giờ chuyển từ PASS sang LLM_DEEP_INSPECT.

## 4. Quy tắc kết luận
- Đạt cả (1) và (2) → đề xuất đưa quy tắc vào v0.9, kèm điều kiện kiểm lại trên trạm mới.
- Đạt (1), không đạt (2) → quy tắc an toàn nhưng quá chặt; ghi nhận, không đề xuất mặc định.
- Không đạt (1) → bác bỏ quy tắc.
- Chạy một lần duy nhất; không đổi k sau khi xem kết quả.
