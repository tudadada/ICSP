# Demo A2A v1.0 (Bước 6 — Cổng G2)

Hai tác nhân chạy thật qua HTTP JSON-RPC theo đặc tả A2A v1.0 (`a2a-sdk==1.0.3`):
- **Tác nhân A** ([agent_a.py](agent_a.py)): phát lại 30 ngày liên tục (`720` giờ) dữ liệu `USGS 073802512`, đóng gói `ICSP v0.9` (`ctx`) trong `A2A Message` kèm header `A2A-Extensions`.
- **Tác nhân B** ([agent_b.py](agent_b.py)): phục vụ `/.well-known/agent-card.json` và `/a2a`, kiểm hợp lệ qua `a2a.types.Message`, định tuyến bằng `StatefulRouter`, ghi `audit_log.jsonl`.

## Cách chạy lại
```bash
python demo_a2a/run_demo.py
# Hoặc duyệt từng ca bằng tay:
python demo_a2a/run_demo.py --interactive
```
