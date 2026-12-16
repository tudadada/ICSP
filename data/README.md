# Dữ liệu bên thứ ba · Third-party data

Repo này **không phát hành lại** dữ liệu của bên thứ ba.
This repository does **not** redistribute third-party data.

| Bộ / Dataset | Thư mục mong đợi / Expected path | Nguồn / Source | Giấy phép / Licence |
|---|---|---|---|
| USGS Water Services | `benchmarks/data/usgs_water/` | https://waterservices.usgs.gov | Public domain (US Gov) |
| SKAB | `benchmarks/data/skab/` | https://github.com/waico/SKAB | **Chưa xác minh / not verified** |
| PhysioNet Sepsis Challenge 2019 | `benchmarks/data/physionet2019/` | https://physionet.org/content/challenge-2019/ | Theo điều khoản PhysioNet / per PhysioNet terms |

> **PhysioNet 2019 là dữ liệu lâm sàng của bệnh nhân thật.** Đọc điều khoản sử dụng trước khi
> tải, và không phát hành lại cohort dẫn xuất qua repo công khai.
>
> **PhysioNet 2019 is clinical data from real patients.** Read the data use terms before
> downloading, and do not redistribute a derived cohort through a public repository.

> **SKAB:** ghi chú nội bộ nêu dữ liệu này **có vấn đề về nhãn đáp án so với policy**. Đừng coi
> điểm số trên SKAB là kết luận.
> Internal notes record that SKAB **has answer-label issues relative to the policy**. Do not
> treat SKAB scores as conclusive.

## Biến môi trường · Environment variables

```
BENCH_DATA   trỏ tới thư mục dữ liệu benchmark / path to the benchmark data directory
```

Các kiểm thử đọc `BENCH_DATA`; nếu không đặt, chúng tìm `benchmarks/data/`.
The tests read `BENCH_DATA`; if unset they look in `benchmarks/data/`.
