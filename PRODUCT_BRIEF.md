# PRODUCT BRIEF — ICSP v0.8/0.9: Phiếu giao ca chuẩn cho tác nhân AI

*Phiên bản: 1.0 · Ngày: 2026-12-03 · Trạng thái: tìm đối tác thí điểm*

---

## Vấn đề

Khi các AI tác nhân trao đổi về sự kiện rủi ro (bệnh nhân nguy kịch, nước thiếu oxy, máy móc sắp hỏng), chúng gửi nhau JSON tự do mà không thống nhất ba điều sống còn:

1. **Con số nghĩa là gì** — dựa trên ngưỡng nào, do ai đặt?
2. **Xác suất đáng tin không** — đã hiệu chỉnh theo tỷ lệ thật, hay chỉ là số thô?
3. **AI có tự ý hành động không** — hay chờ người duyệt?

Kiểm toán nội bộ (01/12/2026) xác nhận cả ba lỗi đều có thật trong thực hành phổ biến: một mô hình y tế tự xưng "đã hiệu chỉnh" trong khi chưa; hệ thống tự hành động sai 9/13 lần.

## Giải pháp

**ICSP = "phiếu giao ca" giữa các AI.** Một định dạng phiếu trạng thái nhỏ, chuẩn, có nguồn gốc:

- Chỉ số được chấm **mã 3 trạng thái** (`0` an toàn / `1` vượt ngưỡng / `?` thiếu dữ liệu) + lớp quyết định.
- **Bắt buộc khai báo nguồn gốc xác suất** (`calibrated` / `reweighted` / `raw`) — thiếu thông tin thì tự hạ, không bao giờ tự nâng.
- **Hành động tự động khóa kép**: phải bật ở cả cấu hình lẫn bộ luật, mặc định tắt cả hai — AI mặc định chỉ *đề xuất* và chờ người duyệt.
- **Không tự chế bảo mật**: định danh, chữ ký, chống phát lại giao cho A2A hoặc Sparkplug B có sẵn.
- **Bộ lọc tầng 1 O(1)** lọc các ca rõ ràng an toàn/quá rõ nguy hiểm trước khi tốn tiền gọi LLM.

Đã cài mẫu ở 4 lĩnh vực: **ICU sepsis, quan trắc nước (USGS), bơm công nghiệp (SKAB), cảnh báo kinh tế vĩ mô**.

## Bằng chứng (đã kiểm chứng, chạy lại được)

| Bằng chứng | Kết quả |
|---|---|
| So khớp ngược với phiên bản cũ | 0 sai lệch / 6.000 ca |
| Tương thích chéo ngôn ngữ (Python ↔ TypeScript) | 2.750 vector khớp tuyệt đối, ký chéo 2.000 phong bì |
| An toàn vận hành (720 giờ giả lập) | 0 lần tự hành động; 5/5 kịch bản phá hoại bị bắt đúng |
| Thử nghiệm A (tiền đăng ký, đối chứng) | **Kết quả bất lợi, công khai**: ICSP không giúp LLM đọc chính xác hơn JSON phẳng (tốn thêm ~440 token) → giá trị nằm ở lớp giao thức, không phải định dạng |
| Thử nghiệm D (hiệu chỉnh mô hình nước) | ECE = 0.038 (chuẩn ≤ 0.05); Brier tốt hơn rõ; mọi ngưỡng khóa SHA-256 trước khi mở dữ liệu |

*Điểm khác biệt về phương pháp: mọi thí nghiệm đều tiền đăng ký (khóa cam kết trước khi nhìn dữ liệu) và báo cáo cả kết quả bất lợi — chuẩn nghiên cứu, không phải marketing.*

## Giá trị cho khách hàng

- **Tin được và kiểm toán được**: hai tổ chức, hai hệ thống AI đọc cùng một phiếu, hiểu cùng một nghĩa, truy được nguồn gốc mọi con số.
- **Rẻ hơn**: lọc 30% ca trước khi gọi mô hình lớn (đo trên 720 giờ).
- **An toàn theo mặc định**: không có kịch bản nào AI tự hành động khi chưa được người duyệt.
- **Nhẹ để tích hợp**: lõi ~1.100 dòng, không phụ thuộc thư viện ngoài, có bộ kiểm tra hợp quy đi kèm.

## Lộ trình

1. **MVP thí điểm (0–4 tháng)** — lĩnh vực nước/công nghiệp (ít ràng buộc pháp lý, tránh y tế làm nơi đầu tiên): thư viện + relay có TLS/xác thực + hàng đợi "chờ người duyệt". Chạy song song hệ thống cũ, chỉ cảnh báo, không điều khiển.
2. **Chứng minh vận hành (4–12 tháng)** — Thử nghiệm B với người vận hành thật: ICSP so với số thô. Đây là bằng chứng bán hàng then chốt.
3. **Chuẩn hóa & mở rộng (12+ tháng)** — profile mở cho A2A, bản cài độc lập của bên thứ ba; y tế sau khi có kiểm định y khoa.

## Rủi ro & việc phải làm

| Rủi ro | Xử lý |
|---|---|
| Ngưỡng chưa kiểm định độc lập | Bắt buộc chuyên ngành duyệt trước khi chạy thật (nợ lớn nhất) |
| Bằng chứng người dùng chưa có | Thử nghiệm B với đối tác thí điểm |
| Ranh giới bộ luật chưa theo tỷ lệ thật (trừ nước) | Đặt lại theo dữ liệu thật của từng khách hàng (đã có quy trình ở Thử nghiệm D) |
| Hệ sinh thái A2A còn non trẻ | ICSP chạy được cả trên Sparkplug B/MQTT — không phụ thuộc một hệ sinh thái |

## Đề nghị

Tìm **một đối tác thí điểm** (trạm quan trắc, nhà máy, hoặc đơn vị giám sát môi trường) sẵn sàng chạy ICSP song song hệ thống hiện có trong 1 quý. Đề tài cung cấp: thư viện, tích hợp, đào tạo và báo cáo đánh giá.

*Liên hệ kèm repo: thư mục `ICSP_v0.8_A2A` (spec, code, test, báo cáo thí nghiệm đầy đủ).*
