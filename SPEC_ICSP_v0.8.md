# ICSP v0.8 — Payload Profile (hồ sơ "nội dung phiếu")

Ngày: 2026-12-01 · Trạng thái: **bản nháp chờ duyệt** · Kế thừa: ICSP v0.7 (không sửa v0.7)

## 0. Một câu tóm tắt

ICSP v0.8 chỉ quy định **nội dung phiếu trạng thái**: tóm các chỉ số đo được thành một mã 3 trạng thái và một lớp quyết định có ý nghĩa thống nhất. Việc **chuyển phiếu** (định danh, chữ ký, chống phát lại, bí danh để nén) giao cho phong bì bên ngoài: A2A, MQTT/Sparkplug B, hoặc module phong bì tùy chọn đi kèm.

```
┌──────────── Phong bì (A2A · Sparkplug B · icsp-env/1 tùy chọn) ────────────┐
│  ai gửi · chữ ký · số thứ tự · hạn dùng · chống trùng                      │
│  ┌──────────────── ICSP v0.8 payload (đặc tả này) ───────────────────────┐ │
│  │  registry + reg_hash → nets (mã 0/1/?) → decision (p, n_danger, …)    │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────┘
```

Kiểu dữ liệu: `application/vnd.icsp.payload+json`.

## 1. Mức ổn định của từng phần

| Mức | Ý nghĩa | Thuộc về |
|---|---|---|
| **Ổn định** | Có bằng chứng từ các thử nghiệm trước; chỉ đổi khi tăng phiên bản chính | mã `0/1/?`, `moving`, `flips_w`, `trigrams`, `n_danger`, `n_obs`, `n_missing`, `nets_danger`, `worst_net`, `p_event` + cơ sở hiệu chỉnh, `action_band` + `policy`, `reg_hash`, bộ lọc tầng 1 |
| **Thử nghiệm** | Thiết kế sau khi đã thấy lỗi, **chưa có bằng chứng độc lập**; nằm riêng trong `decision.x` hoặc cờ `mode` | `x.danger_leader`, `x.top_drivers`, `mode: "mnemonic"`, `explicit_missing` |
| **Tùy chọn (phong bì)** | Chỉ dùng khi chạy độc lập, không có A2A hoặc Sparkplug | `icsp_payload/envelope/` (chữ ký, chống phát lại, bí danh số) |

Một trường thử nghiệm chỉ được chuyển lên mức ổn định sau khi qua một thử nghiệm có tiền đăng ký, trên bộ ca mới chưa dùng để thiết kế.

## 2. Ba loại tệp

### 2.1 Từ điển (registry): **ý nghĩa** của các chỉ số

Tên tệp: `registry/<tên>@<phiên bản>.json`. Mỗi chỉ số (axis) có:

| Trường | Bắt buộc | Ý nghĩa |
|---|---|---|
| `id` | có | tên ngắn, duy nhất trong từ điển |
| `label`, `unit` | có | tên đầy đủ, đơn vị đo |
| `direction` | có | `high` (cao là xấu), `low` (thấp là xấu), `abs` (lệch xa 0 về hai phía là xấu) |
| `center` | có | ngưỡng nguy hiểm |
| `scale_low`, `scale_high`, `steepness` | có | độ rộng vùng mờ hai bên ngưỡng (> 0) |
| `alias` | không | tên gợi nhớ cho chế độ `mnemonic` |

Cấp từ điển có thêm `flips_window` (`{"n": 12, "unit": "month"}`): độ dài cửa sổ đếm số lần đổi trạng thái, và `provenance`: ngưỡng do ai đặt, ngày cố định, dựa trên cơ sở nào, đã kiểm định độc lập hay chưa.

Mỗi mạng (net) có từ 1 đến 6 chỉ số; thứ tự chỉ số là thứ tự ưu tiên. Từ 7 chỉ số trở lên thì chia thành nhiều mạng.

### 2.2 Bộ luật hành động (policy): **quy tắc** đổi xác suất thành việc cần làm

Tên tệp: `policies/<tên>@<phiên bản>.json`. Gồm các dải `bands` (`level`, `label`, `p_min`, `p_max`), `p_basis_required` (cơ sở xác suất được chấp nhận), `auto_action_allowed` (mặc định `false`) và `provenance`.

Bộ luật **tách khỏi từ điển**, vì cùng một trạng thái có thể được hai đơn vị xử lý theo hai luật khác nhau. Bên gửi được phép tính sẵn `action_band`, nhưng phải ghi rõ theo luật nào (`policy`, `policy_hash`), để bên nhận tự tính lại hoặc áp luật của mình.

### 2.3 Mã băm

`reg_hash` và `policy_hash` = 16 ký tự hex đầu của SHA-256 trên **byte của tệp** sau hai bước chuẩn hóa tối thiểu: bỏ ký hiệu BOM đầu tệp và đổi `\r\n` thành `\n`. **Không chuẩn hóa số.** Mọi ngôn ngữ lập trình cho cùng kết quả nếu đọc cùng tệp, nên tránh được lỗi định dạng số của `canonical.py` (v0.7).

## 3. Phiếu trạng thái (payload)

```json
{
  "icsp": "0.8",
  "registry": "usgs_estuary@4",
  "reg_hash": "1a2b3c4d5e6f7081",
  "as_of": "2024-07-14T06:00Z",
  "decision": {
    "p_event": 0.31, "p_basis": "raw", "model": "hgb_water@1",
    "action_band": 1, "policy": "usgs_estuary_actions@1", "policy_hash": "…",
    "n_danger": 2, "n_obs": 5, "nets_danger": {"water": 2}, "worst_net": "water",
    "x": {"top_drivers": ["do", "temp"]}
  },
  "nets": [
    {"id": "water", "code": "11000", "trigrams": [3, 0], "moving": [2],
     "flips_w": 3,
     "body": {"do": [4.8, 1.2, 0.97, 1], "temp": [30.6, 0.6, 0.71, 1], "...": "..."}}
  ]
}
```

### 3.1 Mạng (`nets[]`)

| Trường | Quy tắc |
|---|---|
| `code` | chuỗi dài k ký tự; ký tự i là trạng thái chỉ số i: `1` vượt ngưỡng, `0` an toàn, `?` thiếu số liệu |
| `trigrams` | `[hạ quái, thượng quái]`: số 0..7 của 3 chỉ số đầu và 3 chỉ số sau (bit chỉ số đầu là bit thấp); `null` nếu nhóm đó có `?` hoặc chưa đủ 3 chỉ số (mạng 4–5 chỉ số luôn có thượng quái `null`). Mạng ≤ 3 chỉ số chỉ có một phần tử |
| `moving` | các vị trí (đếm từ 1) có độ thuộc mờ `0.3 < μ < 0.7`, tức đang sát ngưỡng |
| `flips_w` | số lần đổi `0↔1` trong cửa sổ `flips_window` của từ điển; bỏ qua các lần chuyển có `?` |
| `body` | không bắt buộc; khóa là `id` chỉ số, giá trị `[giá trị, khoảng cách tới ngưỡng, μ, trạng thái]`. Chỉ số thiếu thì bỏ khóa, hoặc ghi `null` nếu `explicit_missing: true` |

Bất biến: giá trị hiển thị trong `body` luôn khớp trạng thái (làm tròn sao cho không bao giờ hiện số "an toàn" mà trạng thái lại là 1).

### 3.2 Lớp quyết định (`decision`)

| Trường | Quy tắc |
|---|---|
| `n_danger`, `n_obs` | số chỉ số vượt ngưỡng, số chỉ số có số liệu |
| `n_missing`, `nets_obs` | chỉ có khi thiếu số liệu |
| `nets_danger` | số chỉ số vượt ngưỡng theo từng mạng |
| `worst_net` | mạng có tỷ lệ `vượt ngưỡng / có số liệu` cao nhất (hòa thì lấy mạng có số vượt nhiều hơn, rồi theo thứ tự trong từ điển); `null` nếu không có |
| `p_event` | xác suất sự kiện từ mô hình bên gửi (không bắt buộc) |
| `p_basis` | **bắt buộc khi có `p_event`**: `calibrated` (đã hiệu chỉnh theo tỷ lệ nền thật), `reweighted` (huấn luyện cân bằng lớp, KHÔNG phản ánh tỷ lệ thật), `raw` (chưa hiệu chỉnh) |
| `base_rate` | **bắt buộc khi `p_basis` là `calibrated` hoặc `reweighted`**: tỷ lệ nền dùng khi hiệu chỉnh hoặc huấn luyện |
| `model` | **bắt buộc khi có `p_event`**: `tên@phiên bản` của mô hình |
| `action_band`, `policy`, `policy_hash` | ba trường đi cùng nhau; `action_band` phải khớp `p_event` theo bộ luật đã nêu |
| `x` | khu vực **thử nghiệm**: `danger_leader` (mạng có số chỉ số vượt ngưỡng nhiều nhất, hòa thì `"tie"`), `top_drivers` (tối đa 3 chỉ số đang vượt ngưỡng có μ cao nhất) |

Bên nhận **phải bỏ qua** các trường lạ trong `x`, và **không được** dùng `x` cho hành động tự động.

### 3.3 Các trường khác

- `levels`: số tuyệt đối tham khảo (ví dụ lãi suất hiện tại), không dùng để tính mã.
- `mode: "mnemonic"`: khóa `body` dùng tên gợi nhớ (thử nghiệm).
- `label`: nhãn tham khảo (số quẻ, tên quái), **không dùng để quyết định**.

## 4. Bộ lọc tầng 1 (O(1), tất định)

Thứ tự kiểm tra:

1. Phiếu sai hợp đồng thì **REJECT_INVALID**.
2. Tỷ lệ có số liệu < 50% thì **ESCALATE_MISSING** (báo người).
3. Có bất kỳ lý do nghi ngờ nào thì **LLM_DEEP_INSPECT** (gửi tầng 2, kèm `body`). Các lý do gồm:
   - xác suất không ở cơ sở `calibrated`;
   - có chỉ số sát ngưỡng;
   - xác suất sát ranh giới dải hành động;
   - mô hình và mã mâu thuẫn nhau;
   - chập chờn cao (`flips_w` ≥ 4).
4. Không vượt ngưỡng, dải 0, xác suất thấp thì **PASS**.
5. Còn lại thì **PROPOSE_ACTION**: đề xuất hành động, **chờ người duyệt**.

**AUTO_ACTION chỉ xảy ra khi đồng thời:** cấu hình bộ lọc bật `allow_auto_action`, **và** bộ luật ghi `auto_action_allowed: true`. Cả hai mặc định là tắt. Lý do: trong v0.7, tuyến này báo nhầm 9/13 ca ở bài nước và 3/3 ca ở sepsis.

Lớp vận hành có trạng thái (`ops.py`, tùy chọn) bổ sung: phát hiện cảm biến kẹt, vùng đệm chống nhảy tuyến, cầu dao khi tầng 2 lỗi.

## 5. Gói vào phong bì

| Phong bì | Cách gói (`icsp_payload/export/`) |
|---|---|
| **A2A v1.0** | một Part `{"data": <phiếu>, "mediaType": "application/vnd.icsp.payload+json", "metadata": {...}}`. Thẻ tác nhân khai báo phần mở rộng `{"uri": "https://tuantrong.github.io/icsp/ext/payload/v0.8", "params": {từ điển, bộ luật, mã băm}}` |
| **Sparkplug B** | phiếu đặt trong **một** chỉ số kiểu String `icsp/payload`, kèm vài chỉ số số học (`icsp/n_danger`, `icsp/p_event`, `icsp/action_band`) để hệ SCADA đọc mà không cần phân tích JSON. **Không** dùng bí danh ICSP chồng lên bí danh của Sparkplug. Mã hóa protobuf do thư viện Sparkplug của hệ thống đảm nhiệm |
| **icsp-env/1** (tùy chọn) | `{"env", "sender", "seq", "ts", "ttl", "payload": "<chuỗi JSON đúng như đã gửi>", "sig"}`. HMAC-SHA256 ký trên `sender\nseq\nts\nttl\npayload`: **ký trên byte thô, không chuẩn hóa lại**. Bí danh số (v1, o1…) nằm trong module này |

## 6. Những điều v0.8 KHÔNG hứa

- Không làm dự báo chính xác hơn: chất lượng phụ thuộc mô hình bên gửi.
- Chưa có bằng chứng rằng ICSP giúp AI ra quyết định tốt hơn JSON **có cùng thông tin**. Đây là việc của thử nghiệm A (xem `CHANGELOG.md`, mục "Việc tiếp theo").
- Các ngưỡng trong từ điển được kế thừa nguyên từ v0.5–v0.7, **chưa được kiểm định độc lập** (xem `provenance`).
