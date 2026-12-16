# ICSP v0.8 — Payload Profile

**Phiếu giao ca chuẩn cho tác nhân AI**: tóm các chỉ số đo được thành mã 3 trạng thái (`0` an toàn / `1` vượt ngưỡng / `?` thiếu) cùng một lớp quyết định có nguồn gốc rõ ràng. Việc chuyển phiếu (định danh, chữ ký, chống phát lại) giao cho A2A, Sparkplug B hoặc module phong bì tùy chọn.

Thư mục độc lập, tạo ngày 2026-12-01. **Không sửa** v0.7 trong `../Fuzzy_IChing_V5_Recession_EWS/icsp/`.

## Đọc gì trước

| Tệp | Nội dung |
|---|---|
| `SPEC_ICSP_v0.8.md` | Đặc tả: trường nào ổn định, trường nào thử nghiệm, quy tắc bộ lọc |
| `CHANGELOG.md` | v0.7 → v0.8: giữ gì, đổi gì, bỏ gì, đánh đổi độ dài, việc tiếp theo |
| `examples/out/` | Phiếu mẫu của 4 lĩnh vực, kết quả định tuyến, dạng A2A và Sparkplug |

## Cấu trúc

```
icsp_payload/
  core.py         mã hóa mờ 3 trạng thái của một mạng (1–6 chỉ số)
  encode.py       phiếu v0.8: nets + decision (p_event + p_basis + base_rate + model, action_band + policy)
  validator.py    kiểm hợp đồng (bắt phiếu bị sửa, thiếu nguồn gốc, lệch bộ luật)
  router.py       bộ lọc tầng 1 O(1); AUTO_ACTION tắt mặc định → PROPOSE_ACTION
  ops.py          (tùy chọn) cảm biến kẹt, vùng đệm chống nhảy, cầu dao tầng 2
  modes.py        (thử nghiệm) khóa gợi nhớ 'mnemonic'
  card.py         thẻ giải thích cho người/AI đọc
  registry.py     nạp từ điển & bộ luật, mã băm theo byte tệp
  export/a2a.py         gói thành A2A v1.0 Part (application/icsp+json)
  export/sparkplug.py   gói thành chỉ số Sparkplug B
  envelope/             (tùy chọn, chạy độc lập) chữ ký trên byte thô, chống phát lại, bí danh số
registry/   từ điển @4 (ngưỡng giữ nguyên @3 + nguồn gốc ngưỡng + cửa sổ đếm đổi trạng thái)
policies/   bộ luật hành động tách riêng (auto_action_allowed = false)
tests/      kiểm tra phiếu, vận chuyển, và so khớp với v0.7
```

## Chạy

```powershell
cd "E:\Project A\Today - Tram trung chuyen\ICSP_v0.8_Payload_Profile"
python run_tests.py          # 11 + 7 bài kiểm tra + so khớp 6.000 ca với v0.7
python examples\demo.py      # sinh lại examples\out\
```

Chỉ cần Python 3.8+, không cần cài thư viện. Riêng phép so khớp với v0.7 cần `numpy` (vì v0.7 dùng numpy). Phép so khớp chỉ **đọc** mã v0.7, không ghi gì vào thư mục đó.

## Dùng nhanh

```python
from icsp_payload import load_registry, load_policy, encode, validate_message, route_message

reg = load_registry("usgs_estuary@4")
pol = load_policy("usgs_estuary_actions@1")
msg = encode(reg, {"do": 4.8, "temp": 30.6, "cond": 20000, "ph": 7.9, "turb": 12},
             model={"name": "hgb_water@1", "p_event": 0.31, "p_basis": "raw"}, policy=pol)
assert validate_message(msg, reg, pol) == []
print(route_message(msg, reg, pol)["route"])   # LLM_DEEP_INSPECT (vì xác suất chưa hiệu chỉnh)
```

## Giới hạn (nói thẳng)

- Ngưỡng trong từ điển kế thừa nguyên từ v0.5–v0.7, **chưa kiểm định độc lập**.
- Ranh giới bộ luật 0.25/0.60 đặt cho bộ thử cân bằng 50/50, **chưa phù hợp tỷ lệ thật**.
- Chưa có bằng chứng ICSP giúp AI quyết định tốt hơn JSON có **cùng thông tin**; đó là thử nghiệm A.
- Phiếu v0.8 dài hơn v0.7 khoảng 21–32%, do phải ghi nguồn gốc xác suất và bộ luật.

---

## Ghi chú · Notes

- Các định danh `agent-X`, `flash`, `flash_lite`, `antigravity` trong `experiments/` là **nhãn điều kiện thí nghiệm**, không phải tuyên bố tác giả. Xem [NOTICE-AGENTS.md](NOTICE-AGENTS.md).
- Dữ liệu bên thứ ba không đóng gói trong repo. Xem [data/README.md](data/README.md).
- Giấy phép / Licence: mã nguồn Apache-2.0 (`LICENSE`); tài liệu và báo cáo nghiên cứu CC BY 4.0 (`LICENSES/CC-BY-4.0.txt`).

- The identifiers `agent-X`, `flash`, `flash_lite` and `antigravity` under `experiments/` are **experimental condition labels**, not authorship claims. See [NOTICE-AGENTS.md](NOTICE-AGENTS.md).
- Third-party data is not bundled here. See [data/README.md](data/README.md).
