# Kế hoạch triển khai quản lý tài khoản RinRec

Ngày lập: 13/09/2026. Nguồn: `E:/Requirement_doc.pdf`, 5 trang; đối chiếu mã nguồn hiện tại bằng đọc tĩnh, chưa chạy ứng dụng hoặc kiểm tra dữ liệu MongoDB thực tế.

**Cập nhật triển khai:** Các hạng mục mã nguồn đã được triển khai sau khi người dùng yêu cầu. 23 kiểm thử nghiệp vụ và Streamlit AppTest đã qua trên dữ liệu tạm; chưa chạy migration trên MongoDB thật hoặc thử SMTP thật. Xem [hướng dẫn sử dụng và giới hạn triển khai](account_management.md). Các phần hiện trạng/ước lượng bên dưới là bản kế hoạch gốc trước triển khai.

## 1. Phạm vi và kết luận

Toàn bộ nhóm tính năng nghiệp vụ trong tài liệu đều khả thi trên nền Python + Streamlit + MongoDB hiện có. Gửi email thật cần cấu hình dịch vụ gửi thư; lưu avatar trên cloud cần tài khoản và cấu hình lưu trữ. Bản demo có thể dùng hộp thư thử nghiệm và lưu avatar cục bộ.

Phần “Master Prompt” ở trang 3 là nội dung tham khảo của tài liệu, không phải chỉ thị triển khai ở lượt này. Kết quả hiện tại là kế hoạch, chưa sửa mã ứng dụng hay dữ liệu.

Các đường dẫn `/login`, `/register`, `/forgot-password`, `/settings`, `/admin/users` được xem là tên màn hình trong phương án demo Streamlit. Nếu cần URL đúng như tài liệu hoặc API cho frontend riêng, cần xác nhận thêm phạm vi định tuyến/API; không mặc định chuyển sang React/Node.js.

## 2. Đối chiếu yêu cầu và hiện trạng

| Tính năng | Hiện trạng trong mã nguồn | Công việc cần triển khai | Ưu tiên |
|---|---|---|---|
| Schema users | Có username, password_hash, full_name, user_code, role, branch, status, created_at | ID ổn định; email; avatar_url; reset token; updated_at; chuẩn hóa thời gian và index duy nhất | P0 |
| Đăng ký | Admin đã tạo được nhân viên; chưa có tự đăng ký | Form công khai, kiểm tra trùng username/email, mặc định USER | P1 |
| Đăng nhập | Có username/password và session_state | Cho phép username hoặc email; quản lý hết hạn và thu hồi phiên | P1 |
| Bcrypt | Hiện dùng PBKDF2-HMAC-SHA256 | Hash mới bằng bcrypt, tương thích mật khẩu cũ và chuyển hash khi đăng nhập thành công | P0 |
| Phân quyền | ADMIN/MANAGER/GDV; chủ yếu phân nhánh giao diện | Bổ sung USER, kiểm tra quyền tại service, từ chối role lạ | P0 |
| Cài đặt cá nhân | Chưa có | Sửa username, tên hiển thị, email; chỉ sửa chính mình; cập nhật trạng thái giao diện | P1 |
| Avatar | Có ảnh nhận diện khách hàng, chưa có avatar tài khoản | Upload, preview, kiểm tra file, lưu đường dẫn, thay/xóa ảnh cũ | P1 |
| Đổi mật khẩu | Có admin đặt lại mật khẩu | Người dùng xác thực mật khẩu hiện tại trước khi đổi; thu hồi phiên cũ | P1 |
| Quên mật khẩu | Chưa có | Tạo token, hết hạn, gửi liên kết, màn hình reset, token dùng một lần | P2 |
| Admin Create/Read | Có tạo tài khoản và bảng danh sách | Bổ sung email/avatar; tìm kiếm và phân trang phía truy vấn | P1 |
| Admin Update | Có đổi role, khóa/mở khóa, reset mật khẩu | Sửa thông tin đầy đủ; bảo vệ admin cuối cùng; thu hồi quyền/phiên ngay sau thay đổi | P1 |
| Admin Delete | Chưa có; khóa không phải xóa | Xóa tài khoản, thu hồi phiên, dọn avatar, xác nhận đối tượng trên UI | P1 |

P0 là phần nền cần hoàn thành trước khi mở đăng ký và mở rộng quyền. P2 có thể làm sau bản demo chức năng cơ bản nhưng vẫn thuộc phạm vi hoàn thành tài liệu.

## 3. Các điểm tích hợp bắt buộc xử lý

1. **Phân quyền hiện tại có nhánh mặc định mở giao diện admin.** `Product_Demo/demo_web.py` dùng `else` sau GDV/MANAGER để tạo các tab admin. Phải chuyển sang kiểm tra ADMIN tường minh, từ chối role không hợp lệ và tách luồng USER trước phần chọn khách hàng/eKYC. Một số đoạn đang dùng `with tab1` vô điều kiện nên không thể chỉ bổ sung nhánh role.
2. **Hàm quản trị chưa nhận người thực hiện thao tác để kiểm tra quyền.** Các hàm tạo, đổi role, khóa và reset mật khẩu cần kiểm tra người thực hiện tại tầng service, không chỉ ẩn nút trên giao diện.
3. **MongoDB và JSON fallback có thể lệch trạng thái.** Các thao tác ghi đang cập nhật hai nguồn riêng biệt; cơ chế đọc có thể quay về tài khoản cũ khi MongoDB rỗng/lỗi. Đề xuất MongoDB là nguồn xác thực chính; khi không khả dụng thì báo lỗi và từ chối thao tác xác thực/quản trị. Chế độ demo offline, nếu cần, phải được bật rõ ràng và dùng dữ liệu riêng.
4. **Không tự tạo lại admin ở mỗi lần đăng nhập.** Hiện `authenticate_user()` gọi khởi tạo tài khoản mặc định; cần chuyển sang bước bootstrap riêng, tránh tái tạo tài khoản đã xóa hoặc đổi username. Bỏ mật khẩu/credential mặc định ghi trong mã khi chuẩn bị môi trường vận hành.
5. **Phiên đang lưu bản sao thông tin tài khoản.** Cần kiểm tra lại tài khoản, status và phiên bản phiên khi thực hiện thao tác nhạy cảm, để khóa/xóa/đổi role có hiệu lực với cả người đã đăng nhập.

## 4. Phương án kiến trúc đề xuất

- Giữ Streamlit và MongoDB, tách giao diện tài khoản khỏi `demo_web.py` để dễ kiểm thử.
- `core/user_repository.py`: truy vấn users, index, phân trang, cập nhật có điều kiện.
- `core/auth.py`: đăng ký, đăng nhập, xác minh mật khẩu, đổi/reset mật khẩu và quản lý phiên.
- `core/permissions.py`: kiểm tra quyền admin, quyền tự chỉnh sửa và trạng thái tài khoản.
- `core/avatar_service.py`: kiểm tra, lưu và xóa avatar trong thư mục chuyên dụng.
- `core/email_service.py`: gửi liên kết reset qua cấu hình môi trường; adapter hộp thư thử nghiệm cho demo.
- `Product_Demo/views/auth_views.py`, `settings_view.py`, `admin_users_view.py`: các màn hình mới; tên file là đề xuất.
- `scripts/migrate_users.py`: kiểm tra dữ liệu, báo cáo xung đột, migration có thể chạy lại và bootstrap admin riêng.
- `tests/`: kiểm thử nghiệp vụ xác thực, phân quyền, dữ liệu và upload; dùng DB thử nghiệm/tạm, không ghi DB thật.

**Quyền mặc định đề xuất:** USER chỉ truy cập và sửa hồ sơ của chính mình; GDV/MANAGER giữ quyền nghiệp vụ cũ và có Settings; ADMIN quản trị tài khoản và giữ quyền hiện tại. Không ánh xạ người tự đăng ký thành GDV. Đây là quyết định tích hợp đề xuất vì tài liệu chỉ nêu admin/user.

**Schema:** Giữ `_id` MongoDB làm ID bất biến, không dùng username làm định danh liên kết. Bổ sung email, username/email chuẩn hóa để tra cứu, avatar_url, reset_token_hash, reset_expires, updated_at và session_version. Giữ full_name, user_code, branch, status để tương thích hệ thống cũ. Tên `reset_token_hash` là điều chỉnh so với tài liệu: lưu hash của token thay vì token gốc. Các timestamp dùng UTC.

**Migration:** Kiểm tra trùng trước khi tạo unique index; không tự điền email giả cho tài khoản cũ. Cho phép email còn thiếu trong giai đoạn chuyển tiếp và dùng partial unique index cho email hợp lệ đã có. Tài khoản thiếu email vẫn đăng nhập bằng username nhưng chưa dùng quên mật khẩu qua email. Không chuyển đổi được hash PBKDF2 thành bcrypt nếu không có mật khẩu gốc; chuyển sau lần đăng nhập hợp lệ hoặc sau reset. Không ghi đè role nghiệp vụ cũ.

## 5. Các giai đoạn thực hiện

Ước lượng sơ bộ cho một lập trình viên quen Python/Streamlit, làm toàn thời gian, có môi trường và dữ liệu thử nghiệm. Đây là công thực hiện, chưa tính thời gian chờ email/cloud hoặc phản hồi nghiệm thu.

| Giai đoạn | Công việc và đầu ra | Nghiệm thu chính | Ước lượng |
|---|---|---|---|
| 1. Nền dữ liệu và quyền | Migration, index, bcrypt tương thích hash cũ, bootstrap riêng, service guard, chính sách DB offline | User cũ đăng nhập được; role lạ không có quyền; dữ liệu trùng được báo rõ; lỗi DB không trả thành công giả | 2–3 ngày |
| 2. Xác thực và Settings | Đăng ký USER; đăng nhập username/email; đăng xuất; sửa hồ sơ; đổi mật khẩu; quản lý phiên | Đăng ký không tự nâng quyền; chỉ sửa chính mình; password cũ cần đúng; phiên cũ bị thu hồi theo chính sách | 2–3 ngày |
| 3. Avatar và Admin CRUD | Preview/upload; sửa hồ sơ bằng ID; tìm kiếm/phân trang; xóa tài khoản và ảnh | File sai bị từ chối; danh sách phân trang đúng; không xóa/hạ quyền admin cuối cùng; khóa/xóa có hiệu lực với phiên đang mở | 2–3 ngày |
| 4. Quên mật khẩu | Yêu cầu reset, token 15 phút dùng một lần, liên kết và form reset, hộp thư thử nghiệm hoặc SMTP | Token sai/hết hạn/dùng lại thất bại; token mới vô hiệu token trước; không lộ email có tồn tại qua thông báo | 1–2 ngày |
| 5. Tích hợp và nghiệm thu | Kiểm thử hồi quy, kiểm tra migration, hướng dẫn cấu hình, kịch bản demo | Đủ các luồng PDF; GDV/MANAGER/ADMIN vẫn dùng đúng chức năng cũ; không tác động dữ liệu mô hình/eKYC | 1–2 ngày |

Tổng dự kiến: **7–11 ngày công cho giai đoạn 1–4; 8–13 ngày công gồm nghiệm thu**. Có thể trình diễn bản xác thực và Settings sau giai đoạn 2. Thứ tự phụ thuộc: nền dữ liệu/quyền → xác thực/Settings → avatar/Admin → quên mật khẩu → nghiệm thu tổng thể.

## 6. Quy tắc xử lý và kiểm thử trọng tâm

- Username/email kiểm tra cả ở form và service; DB unique index xử lý cả trường hợp đăng ký đồng thời. Quy định rõ identifier có dạng email để tránh trùng nghĩa giữa username và email.
- Giới hạn thử đăng nhập/yêu cầu reset; lỗi reset trả thông báo chung. Liên kết reset dùng địa chỉ ứng dụng được cấu hình. Chỉ mở hộp thư thử nghiệm trong môi trường dev; không đưa token vào phản hồi công khai.
- Token được tạo ngẫu nhiên, lưu hash, xác nhận hết hạn và tiêu thụ nguyên tử cùng cập nhật mật khẩu; hai request đồng thời chỉ một request thành công.
- Avatar mặc định đề xuất JPEG/PNG, tối đa 2 MB, kiểm tra nội dung ảnh và giới hạn kích thước giải mã; tên file ngẫu nhiên. Chỉ xóa file nằm trong thư mục avatar do hệ thống quản lý. Lưu ảnh mới/cập nhật DB thành công rồi mới dọn ảnh cũ; có xử lý file dư khi thao tác lỗi.
- Khi xóa tài khoản: kiểm tra quyền admin tại service, bảo vệ admin cuối cùng kể cả thao tác đồng thời, thu hồi phiên và reset token, xóa tài khoản rồi dọn file có cơ chế thử lại. Không xóa ảnh nhận diện hoặc dữ liệu khách hàng vì avatar tài khoản là tài nguyên riêng.
- Đổi role, khóa, xóa, đổi/reset mật khẩu làm mất hiệu lực phiên liên quan. Kiểm thử cả tài khoản đang đăng nhập, không chỉ lần đăng nhập mới.
- Kiểm thử gọi trực tiếp hàm nghiệp vụ bằng USER/GDV/MANAGER để bảo đảm quyền không phụ thuộc vào việc ẩn giao diện. Kiểm thử thay ID mục tiêu để ngăn sửa hồ sơ người khác.
- Hồi quy các tab khách hàng, đề xuất, báo cáo và eKYC theo quyền hiện có; kiểm tra đăng xuất không giữ dữ liệu cá nhân của phiên trước.

## 7. Điều kiện cần chốt khi bắt đầu triển khai

Các giả định sau đủ để lập kế hoạch, nhưng cần thống nhất khi triển khai phần liên quan:

1. **Phạm vi USER:** mặc định chỉ hồ sơ cá nhân theo PDF; chưa tự liên kết tài khoản mới với CIF hoặc mở dữ liệu khách hàng.
2. **Màn hình hay URL bắt buộc:** mặc định demo Streamlit; yêu cầu URL/API độc lập cần ước lượng bổ sung.
3. **Email:** demo dùng hộp thư thử nghiệm; gửi thật cần SMTP/dịch vụ email, địa chỉ người gửi và URL ứng dụng. Nếu cho đổi email trong môi trường dùng thật, nên thêm xác minh email mới trước khi dùng để khôi phục mật khẩu; đây là mở rộng ngoài PDF.
4. **Avatar:** mặc định lưu local cho demo. Nơi triển khai phải có ổ lưu bền vững hoặc chuyển sang object storage.
5. **Dữ liệu cũ:** cần báo cáo email thiếu/trùng và quyền hiện hữu từ môi trường thử nghiệm trước migration. Chưa kiểm tra DB thực tế trong lượt lập kế hoạch này.

Không đưa xây lại ML, thay pipeline đề xuất hoặc thêm đăng nhập khuôn mặt vào kế hoạch vì tài liệu yêu cầu quản lý tài khoản, không yêu cầu những hạng mục đó.
