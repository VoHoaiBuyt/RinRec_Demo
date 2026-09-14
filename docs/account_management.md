# Quản lý tài khoản RinRec

## Chức năng đã triển khai

- Đăng ký USER; đăng nhập bằng username hoặc email; hash bcrypt. Hash PBKDF2 cũ được xác minh và chuyển sang bcrypt khi đăng nhập thành công (mật khẩu dài hơn 72 byte phải đổi/reset để chuyển).
- Phiên lưu phía server bằng hash token, hạn 8 giờ, tối đa 10 phiên/tài khoản. Khóa, xóa, đổi quyền, đổi/reset mật khẩu thu hồi phiên; đăng xuất thu hồi phiên hiện tại và xóa trạng thái giao diện.
- Settings: username, tên, email, đổi mật khẩu bằng mật khẩu cũ, avatar JPEG/PNG tối đa 2 MB và 16 triệu pixel. Ảnh được chuẩn hóa PNG tối đa 512×512; có xem trước.
- Admin: tạo, xem, tìm kiếm, phân trang 10 tài khoản/trang, sửa hồ sơ, đổi quyền, khóa/mở khóa, đặt mật khẩu và xóa tài khoản. Không xóa/khóa/hạ quyền admin hoạt động cuối cùng.
- Quên mật khẩu: liên kết 15 phút, hash token trong DB, chỉ dùng một lần; token mới vô hiệu token trước. Giới hạn đăng nhập sai 10 lần/15 phút theo identifier; gửi reset 3 lần/email/15 phút và 50 yêu cầu toàn hệ thống/15 phút.
- USER chỉ thấy hồ sơ cá nhân. GDV/MANAGER/ADMIN giữ quyền nghiệp vụ và có Settings. Chưa liên kết USER với CIF.

## Cài và chạy

Từ thư mục gốc dự án, cài dependency theo `requirements.txt` rồi chạy:

```powershell
python -m pip install -r requirements.txt
python -m streamlit run Product_Demo/demo_web.py
```

File `.env.example` liệt kê cấu hình mới. Bổ sung các biến cần thiết vào `.env` đang có; không ghi đè cấu hình hiện hữu. Mã không còn chứa mật khẩu MongoDB hoặc mật khẩu admin mặc định.

### Demo offline riêng biệt

Có thể đặt biến cho phiên PowerShell, không cần thay `.env`:

```powershell
$env:AUTH_BACKEND = 'sqlite'
$env:AUTH_SQLITE_PATH = 'data/auth_demo/accounts.sqlite3'
$env:APP_ENV = 'development'
$env:EMAIL_BACKEND = 'outbox'
$env:EMAIL_OUTBOX_DIR = 'data/mail_outbox'
$env:APP_BASE_URL = 'http://localhost:8501'
python scripts/migrate_users.py --bootstrap
python -m streamlit run Product_Demo/demo_web.py
```

Bootstrap dùng `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_FULLNAME`, `ADMIN_EMAIL` nếu đã cấu hình; nếu thiếu username/password sẽ hỏi trong terminal, mật khẩu không hiển thị. Chỉ bootstrap khi chưa có admin và chưa từng bootstrap; không tự tạo lại tài khoản khi đăng nhập. Email admin có thể còn thiếu, sau đó bổ sung ở Settings.

SQLite chỉ là kho tài khoản demo riêng, không nhập dữ liệu từ JSON fallback cũ. Các tab nghiệp vụ vẫn dùng nguồn MongoDB/CSV sẵn có của RinRec.

Trong chế độ outbox, mở file `.eml` mới trong `data/mail_outbox/` bằng trình đọc thư hoặc text editor để lấy liên kết reset. Không cung cấp hộp thư/token qua giao diện công khai. Chế độ này yêu cầu `APP_ENV=development`.

### MongoDB và migration dữ liệu cũ

MongoDB là chế độ mặc định (`AUTH_BACKEND=mongo`); cần `MONGO_URI` hoặc bộ biến `MONGO_USER`, `MONGO_PASS`, `MONGO_HOST`. Dùng replica set/Atlas hỗ trợ transaction, tài khoản DB có quyền đọc/ghi `users`, `account_state` và tạo index. Standalone MongoDB không đáp ứng giao dịch của module này. Mất kết nối sẽ từ chối xử lý, không dùng credential JSON cũ.

Thực hiện trên DB thử nghiệm trước. Công cụ không tự chạy khi mở ứng dụng:

```powershell
python scripts/migrate_users.py
# Sau khi kiểm tra báo cáo và sao lưu kho dữ liệu mục tiêu:
python scripts/migrate_users.py --apply
```

Lệnh đầu chỉ đọc và báo số tài khoản, email thiếu, username/email trùng, role/status/hash không hợp lệ. Lệnh `--apply` chuẩn hóa dữ liệu trong transaction rồi tạo unique index username và partial unique index email. ID MongoDB và quyền nhân viên được giữ nguyên; không tạo email giả, không thay mật khẩu. Có thể chạy lại. Timestamp cũ thiếu timezone được giả định UTC; cần kiểm tra giả định này với nguồn dữ liệu thực tế trước khi chạy.

Nếu DB hoàn toàn mới, chạy `--bootstrap` riêng để tạo admin. Trong lần triển khai đầu, nên tạm ngừng ứng dụng ghi users trong lúc migration/index để tránh trộn bản ứng dụng cũ và mới. Không chạy song song bản cũ vốn ghi ngoài transaction.

### Gửi email thật

Đặt `EMAIL_BACKEND=smtp`, `SMTP_HOST`, `SMTP_PORT` (mặc định 587), `SMTP_FROM`, `SMTP_USERNAME`, `SMTP_PASSWORD` và `APP_BASE_URL` là địa chỉ ứng dụng thật. SMTP bắt buộc STARTTLS với xác minh certificate. Dùng HTTPS cho URL ứng dụng khi vận hành.

Email đổi trong Settings được dùng ngay cho reset, theo phạm vi demo đã chốt. Xác minh quyền sở hữu email mới là hạng mục mở rộng chưa nằm trong bản này. Không có hàng đợi retry email; nếu gửi thất bại, log thông báo chung và người dùng có thể yêu cầu lại sau thời gian giới hạn.

## Kiểm thử và giới hạn đã biết

```powershell
python -m unittest discover -s tests -v
```

Tests dùng SQLite và thư mục tạm, bcrypt thật với cost thấp riêng trong tests, và Streamlit AppTest. Không kết nối MongoDB thật hay gửi SMTP thật. Các kiểm thử bao phủ phân quyền trực tiếp tại service, giả mạo role/phiên, cập nhật ID người khác, đăng ký trùng đồng thời, admin cuối cùng, thu hồi phiên, reset đồng thời/hết hạn/replay, avatar, lỗi DB và luồng giao diện.

Các thao tác tài khoản được tuần tự hóa trong transaction bằng một state document trên MongoDB hoặc `BEGIN IMMEDIATE` trên SQLite. Bản demo đọc tập users trong giao dịch để kiểm tra quyền và tính nhất quán; chưa tối ưu cho số lượng tài khoản lớn. Bảng admin được tìm kiếm/phân trang tại repository. Cần kiểm thử MongoDB replica set và SMTP ở môi trường tích hợp trước khi vận hành thật.

Avatar và DB demo cần ổ đĩa lưu bền vững. Dọn ảnh cũ được ghi vào queue trong state và thử lại sau thay/xóa tài khoản. Có thể chạy bảo trì:

```powershell
python scripts/migrate_users.py --cleanup-avatars
```

Lệnh dọn queue và file avatar không còn được tham chiếu, cũ hơn 24 giờ, chỉ trong `AVATAR_DIR`. Không đụng đến ảnh eKYC. Sao lưu DB và avatar cùng nhau trước khi vận hành/migration. Các dữ liệu runtime, thư thử nghiệm và secrets đã được loại khỏi Git.
