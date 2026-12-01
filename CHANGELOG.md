# CHANGELOG — ICSP v0.7 → v0.8 (Payload Profile)

Ngày 2026-12-01. v0.7 trong `Fuzzy_IChing_V5_Recession_EWS/icsp/` **được giữ nguyên, không sửa**. v0.8 là thư mục độc lập.

## Vì sao có v0.8

Kiểm toán ngày 2026-12-01 cho thấy hai điều:
1. Phần "phong bì" của v0.7 (chữ ký, chống phát lại, bí danh, bắt tay đầu phiên) trùng với những thứ A2A và Sparkplug B đã làm, và có lỗi riêng (`canonical.py` định dạng sai số rất nhỏ hoặc rất lớn).
2. Phần độc đáo nằm ở **nội dung phiếu**: mã 3 trạng thái và lớp quyết định. v0.8 giữ phần này, tách phần phong bì ra thành tùy chọn, và vá các lỗi kiểm toán đã chỉ ra.

## GIỮ (không đổi ngữ nghĩa)

| Thành phần | Bằng chứng giữ nguyên |
|---|---|
| Mã `0/1/?`, `trigrams`, `moving` (0.3 < μ < 0.7), sigmoid bất đối xứng, làm tròn nhất quán | So khớp 6.000 ca ngẫu nhiên (4 lĩnh vực, có cố ý đặt giá trị sát ngưỡng): **0 sai khác** |
| `n_danger`, `n_obs`, `n_missing`, `nets_danger`, `worst_net` | như trên |
| `danger_leader` (chuyển sang `decision.x`) | như trên |
| `action_band` (nay tính theo bộ luật riêng) | như trên |
| Số lần đổi trạng thái (`flips12` → `flips_w`) | như trên, với cửa sổ 12 |
| Bộ lọc tầng 1 tất định, bàn giao 2 pha (`pull_body`) | cùng logic; xem mục ĐỔI về AUTO_ACTION |
| Phát hiện cảm biến kẹt, vùng đệm chống nhảy, cầu dao tầng 2 | chuyển sang `ops.py` (tùy chọn) |
| Chế độ `mnemonic` + `explicit_missing` | giữ, gắn nhãn **thử nghiệm** |

## ĐỔI

| Trước (v0.7) | Sau (v0.8) | Lý do |
|---|---|---|
| `p_calibrated: true/false`, có thể gắn sai (mô hình sepsis cân bằng lớp được ghi là "đã hiệu chỉnh") | `p_basis` ∈ {`calibrated`, `reweighted`, `raw`} + `base_rate` + `model: tên@phiên bản`, **bắt buộc** khi có `p_event`. Thiếu thông tin thì tự hạ về `raw`, không bao giờ tự nâng | Phát hiện kiểm toán số 4 |
| Bảng hành động nằm trong từ điển; bên gửi tự tính mức hành động | Bảng hành động tách thành `policies/*.json`; phiếu ghi `policy` + `policy_hash`; chỉ tính mức hành động khi bộ luật chấp nhận `p_basis` đó | Phát hiện số 1 (so sánh không công bằng) và số 4 |
| AUTO_ACTION khi tín hiệu rõ | Mặc định là **PROPOSE_ACTION** (chờ người duyệt). AUTO_ACTION chỉ khi cả cấu hình (`allow_auto_action`) **và** bộ luật (`auto_action_allowed`) đều cho phép; cả hai mặc định tắt | Phát hiện số 5 (9/13 và 3/3 báo nhầm) |
| `danger_leader` ở cấp `decision` | `decision.x.danger_leader` + mới `decision.x.top_drivers`; bên nhận bỏ qua khóa lạ trong `x` và không dùng `x` để tự động hành động | Phát hiện số 3 (thiết kế sau khi thấy lỗi) |
| `reg_hash` = SHA-256 của JSON đã chuẩn hóa (phụ thuộc `canonical.py`) | `reg_hash` = SHA-256 của **byte tệp** (bỏ BOM, CRLF → LF). Không chuẩn hóa số | Phát hiện số 6 |
| Từ điển chỉ có ngưỡng | Từ điển @4 có thêm `flips_window` và `provenance` (cơ sở ngưỡng, ngày cố định, `independently_validated: false`) | Thống nhất ý nghĩa |
| Khóa `body` mặc định là bí danh số (v1, o1…) | Khóa `body` mặc định là `id` chỉ số trong từ điển; không cần tra cứu | Đo được: với tên chỉ số vốn đã ngắn, bí danh số không làm phiếu ngắn đi (bài nước còn dài thêm) |
| Phụ thuộc numpy và lõi V3 (lấy tên quẻ) | Chỉ dùng thư viện chuẩn Python; nhãn chỉ còn số quẻ và tên quái, ghi rõ "chỉ để tham khảo" | Nhẹ, dễ cài |

## SỬA LỖI

**Lỗi hiển thị sát ngưỡng (có từ v0.6/v0.7).** Khi giá trị cách ngưỡng chưa tới khoảng 5×10⁻⁷, v0.7 làm tròn hiển thị thành đúng giá trị ngưỡng (ví dụ `2.0` kèm trạng thái 1), nên phiếu bị **chính bộ kiểm hợp lệ của v0.7 từ chối**. Đã kiểm: 1.275/6.000 phiếu v0.7 trong bộ thử bị từ chối. Tỷ lệ này cao vì bộ thử cố ý đặt 10% giá trị sát ngưỡng; dữ liệu thật sẽ hiếm hơn. v0.8 cho phép làm tròn tới 10 chữ số khi cần, nên mã và quyết định không đổi, chỉ số hiển thị chính xác hơn ở 2.188/6.000 ca.

## BỎ KHỎI LÕI → module tùy chọn `icsp_payload/envelope/`

| Thành phần v0.7 | Thay bằng |
|---|---|
| `canonical.py` (RFC 8785 tự viết, có lỗi) | **Bỏ hẳn.** `envelope/sign.py` ký trên chính chuỗi byte đã gửi: `sender\nseq\nts\nttl\npayload` |
| HMAC trong phiếu, `seq`, `ts`, `ttl`, `idem`, `sender` | `envelope/sign.py` + `envelope/replay.py`; hoặc dùng định danh và bảo mật của A2A / MQTT-TLS |
| Bí danh số, bắt tay đầu phiên | `envelope/alias.py` (tùy chọn); trong Sparkplug thì dùng bí danh của Sparkplug; trong A2A thì công bố từ điển trong thẻ tác nhân |
| Giới hạn tần suất phiếu lỗi theo người gửi | thuộc tầng vận chuyển |

## MỚI

- `export/a2a.py`: phiếu thành A2A v1.0 Part (`data` + `mediaType: application/icsp+json`); khai báo phần mở rộng `urn:icsp:ext:payload:0.8` trong thẻ tác nhân.
- `export/sparkplug.py`: phiếu nằm trong một chỉ số String `icsp/payload`, kèm các chỉ số số học cho SCADA; không dùng bí danh chồng lên Sparkplug.
- `card.py`: thẻ giải thích từ điển và bộ luật cho người hoặc AI đọc.

## ĐÁNH ĐỔI CẦN BIẾT (đo trên 500 ca/lĩnh vực)

| Lĩnh vực | v0.7 gọn | v0.8 | Trong đó: nguồn gốc xác suất/bộ luật | Khu thử nghiệm `x` |
|---|---|---|---|---|
| Sepsis (18 chỉ số) | 920 | 1.117 | ~123 | ~66 |

---

# CHANGELOG — ICSP v0.8 → v0.9 (Session Provenance Context)

- **Mới (`icsp_payload/context.py`):** `build_context()`, `compact_payload()`, `expand_payload()` gom `registry`, `reg_hash`, `model`, `p_basis`, `base_rate`, `policy`, `policy_hash` vào đối tượng ngữ cảnh `ctx` (16 hex SHA-256) khai báo 1 lần đầu phiên (`agent_card_extension` ở A2A, `DBIRTH` ở Sparkplug B, hoặc `icsp_context`).
- **Độ dài đo trên 500 ca/lĩnh vực:** `icu_sepsis = 899.5` (ngân sách `<= 966`), `usgs_estuary = 405.3` (`<= 461`), `skab_pump = 556.9` (`<= 628`), `us_macro = 405.4` (`<= 456`).
- **Tương thích & an toàn:** Phiếu `v0.8` đầy đủ vẫn hợp lệ; `expand_payload` khôi phục giống hệt `6.000/6.000` ca; `ctx` lạ/sai bị từ chối `100%`; thiếu `base_rate` với `calibrated` tự hạ về `raw`.
| Nước (5 chỉ số) | 439 | 579 | ~125 | ~31 |
| Bơm SKAB (8 chỉ số) | 598 | 769 | ~122 | ~65 |
| Vĩ mô (6 chỉ số, không bộ luật) | 434 | 549 | ~60 | ~45 |

v0.8 **dài hơn v0.7 khoảng 21–32%**. Gần như toàn bộ phần tăng là để ghi nguồn gốc xác suất và bộ luật (cái giá của việc sửa nhãn hiệu chỉnh) cùng khu thử nghiệm. Bỏ `x` (`experimental=False`) thì giảm được 30–65 ký tự. Hướng giảm tiếp, chưa làm: khai báo `model`, `base_rate`, `policy_hash` một lần mỗi phiên (trong thẻ tác nhân A2A hoặc giấy khai sinh Sparkplug) thay vì lặp lại trong mỗi phiếu.

Hệ quả vận hành: vì bộ lọc yêu cầu `p_basis = calibrated` mới cho đi nhanh, nên các phiếu có xác suất `raw` hoặc `reweighted` (như mô hình sepsis H9/H10) sẽ **luôn được gửi tầng 2 hoặc chờ người**, không còn PASS hay tự động hành động. Đây là chủ ý: muốn đi nhanh thì phải hiệu chỉnh mô hình thật.

## Việc tiếp theo (chưa làm trong bản này)

1. **Thử nghiệm A (công bằng):** ICSP v0.8 so với JSON có **cùng thông tin và cùng bộ luật**, trên bộ ca mới (≥ 200 ca), có tiền đăng ký.
2. **Thử nghiệm D (hiệu chỉnh):** hiệu chỉnh mô hình nước và sepsis theo tỷ lệ nền thật, rồi đặt lại ranh giới trong `policies/`.
3. **Kiểm tra thử nghiệm cho `x` và `mnemonic`** trên bộ ca mới, trước khi nâng lên mức ổn định.
4. **Bản cài đặt thứ hai** (JavaScript) để kiểm tra tương thích chéo `reg_hash` và chữ ký.
5. **Thử nghiệm B:** ICSP gói trong Sparkplug so với Sparkplug số thô, với người vận hành hoặc tác nhân thật.
