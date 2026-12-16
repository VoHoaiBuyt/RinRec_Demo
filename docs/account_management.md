# Quản lý tài khoản & Nhật ký tư vấn RinRec

## Chức năng đã triển khai

- **Hybrid Auto Storage (`AUTH_BACKEND=auto`)**: Tự động dùng MongoDB Atlas (transaction) nếu `.env` có cấu hình MongoDB và kết nối thành công; nếu không có `.env` hoặc không kết nối được, tự động chuyển sang SQLite cục bộ tại `AUTH_SQLITE_PATH` (mặc định `data/auth_demo/accounts.sqlite3`) để chạy thử nghiệm ngay out-of-the-box. Chế độ `AUTH_BACKEND=mongo` giữ hành vi nghiêm ngặt (không fallback âm thầm khi mất kết nối).
- **Auto-seed tài khoản mẫu (`AUTH_AUTO_SEED=1`)**: Khi kho tài khoản còn trống (và chưa từng seed/bootstrap), `auth.ensure_default_accounts()` (và lần đăng nhập đầu tiên) tự động khởi tạo một lần duy nhất 4 tài khoản mẫu:
  - `admin` / `Admin@123` (`ADMIN` · `admin@rinrec.local` · `ADM001` · `Hội Sở Chính - Hà Nội`) — có thể ghi đè qua `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_EMAIL`, `ADMIN_FULLNAME`.
  - `manager` / `Manager@123` (`MANAGER` · `manager@rinrec.local` · `MGR001` · `Chi Nhánh Hoàn Kiếm`)
  - `gdv` / `Gdv@1234` (`GDV` · `gdv@rinrec.local` · `GDV001` · `Chi Nhánh Hoàn Kiếm`)
  - `user` / `User@1234` (`USER` · `user@rinrec.local` · `USR001` · `Khách Hàng Cá Nhân`)
  - Đổi mật khẩu các tài khoản này bằng Settings hoặc Admin CRUD không bị ghi đè khi khởi động lại. Đặt `AUTH_AUTO_SEED=0` để tắt tự động seed.
- **Đăng ký & Đăng nhập**: Đăng ký tự do nhận quyền `USER`; đăng nhập bằng username hoặc email; hash bcrypt. Hash PBKDF2 cũ được xác minh và chuyển sang bcrypt khi đăng nhập thành công (mật khẩu dài hơn 72 byte phải đổi/reset để chuyển).
- **Phiên phía server**: Lưu hash token, hạn 8 giờ, tối đa 10 phiên/tài khoản. Khóa, xóa, đổi quyền, đổi/reset mật khẩu thu hồi phiên; đăng xuất thu hồi phiên hiện tại và xóa trạng thái giao diện.
- **Settings**: Cập nhật username, tên hiển thị, email, đổi mật khẩu bằng mật khẩu cũ, tải avatar JPEG/PNG tối đa 2 MB và 16 triệu pixel. Ảnh được chuẩn hóa PNG tối đa 512×512; có xem trước.
- **Admin CRUD**: Xem thẻ thống kê tổng quan, tạo, tìm kiếm, phân trang 10 tài khoản/trang, sửa hồ sơ/mã NV/chi nhánh, đổi quyền, khóa/mở khóa, đặt lại mật khẩu và xóa tài khoản. Không xóa/khóa/hạ quyền admin hoạt động cuối cùng.
- **Quên mật khẩu & Local Demo Outbox (`EMAIL_BACKEND=auto`)**:
  - Liên kết đặt lại mật khẩu có hiệu lực 15 phút, lưu hash token trong DB, chỉ dùng một lần; token mới vô hiệu token trước.
  - Giới hạn đăng nhập sai 10 lần/15 phút theo identifier; gửi reset 3 lần/email/15 phút và 50 yêu cầu toàn hệ thống/15 phút.
  - Khi `EMAIL_BACKEND=auto` (hoặc `outbox`) ở môi trường non-production (`APP_ENV != production`) và chưa cấu hình SMTP, email được ghi thành file `.eml` trong `EMAIL_OUTBOX_DIR` (`data/mail_outbox`). Màn hình **Đăng nhập** hiển thị thẻ tra cứu nhanh 4 tài khoản dùng thử, và tab **Quên mật khẩu** hiển thị đường dẫn file `.eml` kèm nút **"Mở liên kết đặt lại mật khẩu (Local Demo)"** để kiểm thử luồng reset token trực tiếp.
  - Khi `APP_ENV=production`, chế độ outbox và các tiện ích Local Demo UI bị tắt hoàn toàn; bắt buộc cấu hình SMTP (`SMTP_HOST` và `SMTP_FROM`).
- **Phân quyền dữ liệu & Nhật ký tư vấn**:
  - `USER` chỉ thấy **Cài đặt cá nhân** và **Danh mục sản phẩm** công khai (chỉ đọc); tuyệt đối không tải `purchase_history` hay dữ liệu khách hàng.
  - `GDV`, `MANAGER`, `ADMIN` sử dụng Không gian làm việc 360°, ghi nhận tác nghiệp (`Mở Hồ Sơ`, `Gửi App KH`, `Lưu Ghi Chú`) vào `core/consultation_service.py` (SQLite `data/auth_demo/consultations.sqlite3`, đồng bộ best-effort lên MongoDB `consultation_logs` khi khả dụng) để tính KPI thời gian thực và xuất báo cáo CSV.

## Cài và chạy

Từ thư mục gốc dự án, cài dependency theo `requirements.txt` rồi chạy trực tiếp (không bắt buộc tạo `.env` khi demo cục bộ):

```powershell
python -m pip install -r requirements.txt
python -m streamlit run Product_Demo/demo_web.py
```

File `.env.example` liệt kê đầy đủ các biến cấu hình (`AUTH_BACKEND=auto`, `EMAIL_BACKEND=auto`, `AUTH_AUTO_SEED=1`, cấu hình MongoDB Atlas và SMTP tùy chọn).

### Chế độ SQLite cục bộ tường minh (ép offline)

Có thể đặt biến cho phiên PowerShell nếu muốn ép dùng SQLite và outbox kể cả khi máy có `.env` MongoDB:

```powershell
$env:AUTH_BACKEND = 'sqlite'
$env:AUTH_SQLITE_PATH = 'data/auth_demo/accounts.sqlite3'
$env:APP_ENV = 'development'
$env:EMAIL_BACKEND = 'outbox'
$env:EMAIL_OUTBOX_DIR = 'data/mail_outbox'
$env:APP_BASE_URL = 'http://localhost:8501'
python -m streamlit run Product_Demo/demo_web.py
```

Nếu muốn tự khởi tạo admin bằng CLI (tắt auto-seed hoặc bootstrap DB trống trước khi chạy app), dùng `python scripts/migrate_users.py --bootstrap`. Bootstrap dùng `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_FULLNAME`, `ADMIN_EMAIL` nếu đã cấu hình; nếu thiếu username/password sẽ hỏi trong terminal.

### MongoDB và migration dữ liệu cũ

Để dùng MongoDB Atlas làm kho chính, cấu hình `MONGO_URI` hoặc bộ biến `MONGO_USER`, `MONGO_PASS`, `MONGO_HOST` trong `.env` (với `AUTH_BACKEND=auto` hoặc `AUTH_BACKEND=mongo`). Dùng replica set/Atlas hỗ trợ transaction, tài khoản DB có quyền đọc/ghi `users`, `account_state`, `consultation_logs` và tạo index. Standalone MongoDB không đáp ứng giao dịch của module này. Khi đặt `AUTH_BACKEND=mongo`, mất kết nối sẽ từ chối xử lý (fail closed), không tự fallback về SQLite.

Thực hiện kiểm tra migration trên DB thử nghiệm trước khi chạy ứng dụng:

```powershell
python scripts/migrate_users.py
# Sau khi kiểm tra báo cáo và sao lưu kho dữ liệu mục tiêu:
python scripts/migrate_users.py --apply
```

Lệnh đầu chỉ đọc và báo số tài khoản, email thiếu, username/email trùng, role/status/hash không hợp lệ. Lệnh `--apply` chuẩn hóa dữ liệu trong transaction rồi tạo unique index username và partial unique index email. ID MongoDB và quyền nhân viên được giữ nguyên; không tạo email giả, không thay mật khẩu. Có thể chạy lại. Timestamp cũ thiếu timezone được giả định UTC; cần kiểm tra giả định này với nguồn dữ liệu thực tế trước khi chạy.

### Gửi email thật (SMTP)

Đặt `SMTP_HOST`, `SMTP_FROM`, `SMTP_PORT` (mặc định 587), `SMTP_USERNAME`, `SMTP_PASSWORD` và `APP_BASE_URL` là địa chỉ ứng dụng thật (với `EMAIL_BACKEND=auto` hoặc `EMAIL_BACKEND=smtp`). SMTP bắt buộc STARTTLS với xác minh certificate. Dùng HTTPS cho URL ứng dụng khi vận hành.

Email đổi trong Settings được dùng ngay cho reset, theo phạm vi demo đã chốt. Xác minh quyền sở hữu email mới là hạng mục mở rộng chưa nằm trong bản này. Không có hàng đợi retry email; nếu gửi thất bại, log thông báo chung và người dùng có thể yêu cầu lại sau thời gian giới hạn.

## Kiểm thử và giới hạn đã biết

```powershell
python -m unittest discover -s tests -v
```

Tests dùng SQLite và thư mục tạm, bcrypt thật với cost thấp riêng trong tests, và Streamlit AppTest. Không kết nối MongoDB thật hay gửi SMTP thật. Các kiểm thử bao phủ phân quyền trực tiếp tại service, giả mạo role/phiên, cập nhật ID người khác, đăng ký trùng đồng thời, admin cuối cùng, thu hồi phiên, reset đồng thời/hết hạn/replay, avatar, lỗi DB, tự động seed tài khoản, nhật ký tư vấn và luồng giao diện.

Các thao tác tài khoản được tuần tự hóa trong transaction bằng một state document trên MongoDB hoặc `BEGIN IMMEDIATE` trên SQLite. Bản demo đọc tập users trong giao dịch để kiểm tra quyền và tính nhất quán; chưa tối ưu cho số lượng tài khoản lớn. Bảng admin được tìm kiếm/phân trang tại repository. Cần kiểm thử MongoDB replica set và SMTP ở môi trường tích hợp trước khi vận hành thật.

Avatar và DB demo cần ổ đĩa lưu bền vững. Dọn ảnh cũ được ghi vào queue trong state và thử lại sau thay/xóa tài khoản. Có thể chạy bảo trì:

```powershell
python scripts/migrate_users.py --cleanup-avatars
```

Lệnh dọn queue và file avatar không còn được tham chiếu, cũ hơn 24 giờ, chỉ trong `AVATAR_DIR`. Không đụng đến ảnh eKYC. Sao lưu DB và avatar cùng nhau trước khi vận hành/migration. Các dữ liệu runtime, thư thử nghiệm và secrets đã được loại khỏi Git.
