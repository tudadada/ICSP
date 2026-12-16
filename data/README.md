# Dữ liệu bên thứ ba · Third-party data

Repo này **không phát hành lại** dữ liệu của bên thứ ba.
This repository does **not** redistribute third-party data.

Giấy phép dưới đây đã được **xác minh tại nguồn ngày 16/12/2026**.
The licences below were **verified at source on 16 December 2026**.

| Bộ / Dataset | Thư mục mong đợi / Expected path | Nguồn / Source | Giấy phép / Licence |
|---|---|---|---|
| USGS Water Services | `benchmarks/data/usgs_water/` | https://waterservices.usgs.gov | Public domain (US Gov) |
| SKAB | `benchmarks/data/skab/` | https://github.com/waico/SKAB | **GPL-3.0** ✓ (kho / repository) |
| PhysioNet Sepsis Challenge 2019 | `benchmarks/data/physionet2019/` | https://physionet.org/content/challenge-2019/ | **CC BY 4.0** ✓ |

> **PhysioNet 2019: giấy phép CC BY 4.0 cho phép phát hành lại, nhưng đây là dữ liệu lâm sàng
> của bệnh nhân thật.** Cohort dẫn xuất vẫn được giữ ngoài repo một cách có chủ ý. Giấy phép
> cho phép không có nghĩa là nên làm: dữ liệu đã khử danh tính vẫn có thể bị tái định danh
> khi ghép với nguồn khác.
>
> **PhysioNet 2019 is CC BY 4.0 and redistribution is permitted, but this is clinical data from
> real patients.** The derived cohort is kept out of this repository on purpose. Permitted is
> not the same as advisable: de-identified data can still be re-identified when joined with
> other sources.

> **SKAB là GPL-3.0 (copyleft).** Không được đưa mã của SKAB vào dự án Apache-2.0 này. Repo chỉ
> đọc dữ liệu qua đường dẫn bên ngoài, không nhúng mã của họ.
> **SKAB is GPL-3.0 (copyleft).** SKAB code must not be vendored into this Apache-2.0 project.
> This repository only reads the data from an external path and includes none of their code.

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
