# ICSP Water Handoff

Bản thử nghiệm lắp thêm cho một nguồn dữ liệu quan trắc nước. Hệ thống đọc tệp CSV theo giờ, tạo phiếu ICSP, cho người vận hành ghi ý kiến và xuất báo cáo đối chiếu. Mặc định chỉ phục vụ trên máy đang chạy.

## Mở demo

Trong thư mục này, chạy với Python 3.11 trở lên:

```sh
python app.py
```

Mở http://127.0.0.1:8765/. Bản mẫu dùng 24 giờ giả lập. Chọn một phiếu đề xuất, xem số đo và lý do chuyển giao, ghi ý kiến, rồi mở lại phiếu trong nhóm **Đã ghi ý kiến**. Nút **Mở bản tin A2A JSON** xuất bản tin để đối tác kiểm tra định dạng. Nút tải báo cáo xuất số liệu cùng nhật ký duyệt.

## Chạy với bản xuất của một trạm

```sh
python app.py --csv station.csv --station TRAM-01 --start 2026-12-01T00:00:00Z --end 2026-12-02T00:00:00Z
```

Dùng cùng cột và đơn vị với `pilot/synthetic_station.csv`. Mốc giờ cần có múi giờ. `--start` được tính vào kỳ, `--end` kết thúc kỳ. Thêm 12 giờ dữ liệu oxy phía sau kỳ để gắn nhãn thiếu oxy cho các giờ cuối. Điền `baseline_alert` bằng 0 hoặc 1 khi đã biết trạng thái cảnh báo thực tế ở hệ hiện có. Để trống nếu thiếu số đo hoặc chưa có đối chứng. Khi cung cấp xác suất, điền cơ sở xác suất và mã phiên bản mô hình. Với xác suất hiệu chỉnh hoặc cân bằng lại, điền thêm tỷ lệ nền.

Bản nhập thử dùng bộ chỉ số USGS và policy @2 kế thừa. Khi đưa sang trạm khác, đối tác cần xác nhận ánh xạ đơn vị, ý nghĩa mã thiếu dữ liệu, ngưỡng, nguồn điểm xác suất và tiêu chí đánh giá trước khi chạy song song. Lưu số đo và cảnh báo của hệ hiện có trên cùng mốc giờ để đối chiếu. Tuyến PASS được ghi để đo lường. Ý kiến người duyệt chỉ được ghi vào SQLite trên máy này. Tên người duyệt do người dùng nhập.

## Phạm vi tích hợp

- Nguồn dữ liệu đã làm là một bản xuất CSV chỉ đọc, được nạp khi khởi động. Bộ kết nối trực tiếp phụ thuộc API và dữ liệu do trạm cung cấp.
- Bản tin A2A được xuất bằng thư viện ICSP. Đối tác cần chạy tác nhân nhận để kiểm tra trao đổi A2A qua mạng. Máy chủ trong bản này phục vụ trang xem phiếu và dữ liệu, trên loopback.
- Chỉ chạy tại máy thí điểm. Triển khai nhiều người dùng cần xác thực, quyền theo vai trò và chính sách quản lý hồ sơ.
- Hồ sơ được lưu trong `reviews.sqlite3`. Có thể dùng `--db` để chọn tệp khác và `--port` để chọn cổng khác.

Xem [nhật ký thực hiện](PROGRESS.md).

