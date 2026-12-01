# Báo Cáo Đo Tải Cảnh Báo Thực Tế (`SKAB` & `USGS`) — Bước 4

Chạy phát lại nguyên bản trên hai tập dữ liệu ngoài mẫu bằng `examples/alarm_load_report.py` (`RouterConfig(inspect_on_moving=True, allow_auto_action=False)` + `StatefulRouter(stuck_ticks=6, cooldown_ticks=3)`):

| Miền & Quy mô | Ngưỡng thô theo trục (`alarms/hr`) | Ngưỡng thô theo tick (`alarms/hr`) | Sự kiện thật bỏ sót (ngưỡng thô) | ICSP `PROPOSE_ACTION` (`alarms/hr`) | ICSP `PROPOSE + INSPECT` (`alarms/hr`) | Sự kiện thật lọt vào `PASS` (Router) | Sự kiện thật lọt vào `PASS` (`ops.py`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`usgs_estuary`** (`10.854` giờ, `669` sự kiện) | `0.82` | `0.66` | `60` | **`0.42`** *(-48.8%)* | `0.80` | `17` | **`2`** *(giảm 96.7% bỏ sót vs thô)* |
| **`skab_pump`** (`30.502` giây = `8.5` giờ, `11.854` mốc lỗi) | `6,744.07` | `3,135.10` | `262` | `2,011.62` *(-70.2%)* | `3,292.07` | `155` | `124` |

## Nhận xét trung thực theo chuẩn ISA-18.2 (mốc tham chiếu `<= 6 cảnh báo/giờ/người vận hành`)
1. **Trên `USGS` (chuỗi theo giờ):** Cả ngưỡng thô lẫn ICSP đều dưới mốc `6/giờ`, trong đó ICSP giảm tải `PROPOSE_ACTION` xuống còn `0.42/giờ` (`-48.8%` so với cảnh báo từng trục) và khi bật `StatefulRouter` (`ops.py`), số sự kiện thật bị lọt xuống `PASS` giảm từ `60` xuống còn **`2/669` (`0.3%`)** (chưa đạt mục tiêu tuyệt đối `0` bỏ sót).
2. **Trên `SKAB` (chuỗi tần số cao `1 Hz` với `38.86%` tỷ lệ lỗi liên tục):** ICSP giảm `70.2%` số lần báo từng trục (`6,744 → 2,012/giờ`), nhưng vì đếm từng giây độc lập mà chưa có tầng chốt phiên/chốt đợt cảnh báo (*alarm latching*) ở SCADA bên nhận nên vẫn vượt xa mốc `6/giờ`. Điều này xác nhận lại ranh giới trong `ISA18_MAPPING.md`: việc gộp chuỗi sự kiện liên tiếp thành 1 cảnh báo vận hành thuộc trách nhiệm hệ thống quản lý cảnh báo bên nhận.
