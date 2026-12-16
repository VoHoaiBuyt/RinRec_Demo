# 🏦 RinRec - Financial & Banking Product Recommendation System with UltraGCN

> **Dự án RinRec**: Nền tảng gợi ý sản phẩm tài chính và dịch vụ ngân hàng cá nhân hóa dựa trên học sâu đồ thị (**UltraGCN - Ultra Simplification Graph Convolutional Networks**) kết hợp động cơ luật chuyên gia (**Hybrid Rule-based Re-ranking**) và hệ thống kịch bản tư vấn thời gian thực cho Giao dịch viên (GDV).

> **Quản lý tài khoản:** Hỗ trợ đăng nhập/đăng ký, Settings, avatar, quên mật khẩu, nhật ký tư vấn và Admin CRUD theo chế độ **Hybrid auto** (chạy ngay với SQLite cục bộ không cần `.env`, hoặc tự động kết nối MongoDB Atlas khi cấu hình `.env`). Xem [hướng dẫn cấu hình, migration và kiểm thử](docs/account_management.md). Khi khởi tạo mới, hệ thống tự động seed 4 tài khoản mẫu (`admin`/`Admin@123`, `manager`/`Manager@123`, `gdv`/`Gdv@1234`, `user`/`User@1234`); tài khoản tự đăng ký có quyền `USER` (chỉ xem hồ sơ cá nhân và danh mục sản phẩm công khai).

---

## 👥 Ban Dự Án & Cố Vấn Chuyên Môn

| Vai trò | Họ và Tên | Đơn vị / Nhiệm vụ |
| :--- | :--- | :--- |
| **Cố Vấn Khoa Học** | TS. Trần Anh Tuấn | Giảng viên hướng dẫn & Thẩm định kiến trúc |
| **Trưởng Nhóm & ML/DL** | Nhóm Phát Triển RinRec | Thiết kế mô hình UltraGCN, Data Pipeline & Web Demo |

---

## 📌 1. Tổng Quan Dự Án (Overview)

Dự án tập trung xây dựng quy trình xử lý dữ liệu và huấn luyện hệ thống gợi ý đa mô hình dựa trên hành vi giao dịch thực tế của khách hàng tại quầy và ứng dụng số:

* **Xử lý dữ liệu & Đồ thị Bipartite**: Chuẩn hóa dữ liệu theo chuẩn Data Warehouse 10 bảng của ngân hàng.
* **Huấn luyện & So sánh 5 thuật toán**: Matrix Factorization (MF), Neural Collaborative Filtering (NCF), Deep MLP, LightGCN, và Financial-UltraGCN.
* **Top-K Đề xuất Cá nhân hóa**: Đề xuất Top-5 sản phẩm tài chính kèm điểm số **Match Score (%)** và hạn mức an toàn theo phân khúc (MASS, PRIME, DIAMOND).
* **Tính Khả giải (Explainable AI - XAI)**: Tự động sinh kịch bản tư vấn nghiệp vụ hiển thị trực tiếp lên màn hình giao dịch viên tại quầy.

---

## 📊 2. Nguồn Dữ Liệu Cloud (MongoDB Atlas - RinRec_DB)

Toàn bộ dữ liệu được lưu trữ và truy vấn trực tiếp từ cơ sở dữ liệu đám mây **MongoDB Atlas (RinRec_DB)**:
* **DanhMucDichVu** (78 docs): 78 dịch vụ quầy và số hóa kèm nhãn tín hiệu nghiệp vụ (MATURITY_EVENT, TRAVEL_STUDY_ABROAD, HIGH_CASA_INFLOW...).
* **DanhMucSanPham** (25 docs): 25 sản phẩm tài chính mục tiêu (Tiết kiệm, Thẻ, Vay, Bảo hiểm, Ngoại tệ, Đầu tư).
* **RuleGoiY** (20 docs): 20 luật chuyên gia tài chính với trọng số và câu giải thích lý do nghiệp vụ.
* **dim_customer** (120 docs) & **actTransaction** (3.000 docs): 120 hồ sơ khách hàng 360° và 3.000 giao dịch thực tế.
* **actCustomerProduct** (299 docs): Danh mục sản phẩm khách hàng đang sở hữu.
* **
ecommendations** & **purchase_history**: Kết quả dự đoán Top-5 từ mô hình UltraGCN và lịch sử giao dịch được đồng bộ theo thời gian thực.

---

## 🔍 3. Quy Trình Xử Lý Dữ Liệu (Data Pipeline)

\text{Data Extraction} \longrightarrow \text{Feature Engineering \& RFM} \longrightarrow \text{Bipartite Graph} \longrightarrow \text{Model Training} \longrightarrow \text{Hybrid Re-ranking} \longrightarrow \text{Streamlit Deployment}

1. **Làm sạch & Gán nhãn**: Chuẩn hóa trường tiền tệ, phân tích RFM theo thời gian.
2. **Xây dựng Bipartite Graph**: Tạo các cạnh tương tác User - Product/Service và tính bậc node $\deg(u), \deg(i)$.
3. **Chuẩn hóa bậc UltraGCN**: Trọng số cạnh chuẩn hóa $\beta_{ui} = \frac{1}{\sqrt{\deg(u) \cdot \deg(i)}}$.

---

## 🧠 4. Các Mô Hình Được Cài Đặt (Models Implemented)

1. **Matrix Factorization (MF)**: Phân rã ma trận tương tác người dùng - sản phẩm thành các vector tiềm ẩn (Latent Factors).
2. **Neural Collaborative Filtering (NCF)**: Kết hợp biểu diễn Embeddings với mạng MLP để học quan hệ phi tuyến phức tạp.
3. **Deep Multi-Layer Perceptron (Deep MLP)**: Mạng neural nhiều tầng kết hợp Dropout và BatchNorm.
4. **LightGCN**: Mô hình GCN chuẩn truyền tin qua đồ thị tương tác người dùng - sản phẩm.
5. **Financial-UltraGCN (Mô hình đề xuất tối ưu)**: Loại bỏ Message Passing đa tầng tốn kém, tối ưu trực tiếp hàm mất mát liên kết và ràng buộc an toàn tài chính.

---

## 📈 5. Bảng So Sánh Hiệu Năng (Evaluation Metrics)

Thực nghiệm đo lường trên tập kiểm thử (Test Set 20%) với 5 chỉ số tiêu chuẩn:

| Thuật toán (Model) | Precision@10 | Recall@10 | NDCG@10 | RMSE ↓ | MAE ↓ |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Matrix Factorization (MF)** | 0.1523 | 0.7696 | 0.3293 | 3.3274 | 3.2639 |
| **Neural Collaborative Filtering (NCF)** | 0.0748 | 0.3558 | 0.1806 | **0.3329** | **0.2622** |
| **Deep Multi-Layer Perceptron (Deep MLP)** | 0.0748 | 0.3651 | 0.2134 | **0.3068** | **0.2468** |
| **LightGCN** | 0.1692 | **0.8483** | **0.5088** | 4.2120 | 4.1921 |
| **Financial-UltraGCN (Đề xuất)** | **0.1692** | 0.8421 | 0.4946 | 4.2407 | 4.2216 |

> **Kết luận:** **UltraGCN** và **LightGCN** vượt trội về khả năng xếp hạng thực thể (**NDCG@10 đạt ~0.50**, **Recall@10 đạt ~84.8%**) so với các mô hình truyền thống nhờ khai thác triệt để cấu trúc đồ thị tương tác. UltraGCN có ưu thế vượt trội về tốc độ huấn luyện do không phải tính toán lan truyền tin đa tầng.

---

## 📋 6. So Sánh Kiến Trúc: LightGCN vs UltraGCN

| Đặc điểm | LightGCN | UltraGCN |
| :--- | :--- | :--- |
| **Cơ chế lan truyền (Message Passing)** | Lan truyền đa tầng qua các lớp (Tốn kém tài nguyên) | **Bỏ qua lan truyền** (Tối ưu hóa trực tiếp trên bậc node) |
| **Tương đồng toàn cục (Global Similarity)** | Không xét trực tiếp | **Tích hợp ma trận tương đồng Constraint** |
| **Tốc độ huấn luyện** | Chậm hơn khi số nút đồ thị tăng lớn | **Nhanh hơn gấp 10-15 lần** |

---

## 📁 7. Cấu Trúc Thư Mục Dự Án (Project Structure)

`	ext
RinRec_Demo/
├── core/                                # Module Lõi Xử Lý Dữ Liệu, Mô Hình AI & Phân Quyền
│   ├── __init__.py
│   ├── auth.py                          # Module Xác thực & Phân quyền (RBAC) MongoDB Atlas
│   ├── mongo_connector.py               # Kết nối & truy vấn MongoDB Atlas
│   ├── fintech_data_pipeline.py         # Pipeline tiền xử lý & tạo đồ thị Bipartite
│   └── fintech_models_comparison.py     # Huấn luyện & Đánh giá 5 mô hình ML/GCN
│
├── notebooks/                           # Toàn bộ Jupyter Notebooks nghiên cứu
│   ├── 01_Financial_Data_Processing.ipynb
│   ├── 02_Financial_Recommendation_System.ipynb
│   └── 03_Recommend_Using_UltraGCN.ipynb
│
├── face_engine/                         # Module eKYC & Nhận diện khuôn mặt
│   ├── customer_faces/                  # Ảnh chân dung mẫu chuẩn hóa
│   ├── face_recognizer.py               # Động cơ nhận diện khuôn mặt
│   ├── session_manager.py               # Quản lý phiên quét QR & kết nối Mobile
│   ├── setup_sample_faces.py            # Khởi tạo dữ liệu khuôn mặt mẫu
│   └── test_pipeline.py                 # Kiểm thử nhận diện eKYC
│
├── mobile_client/                       # Web App Mobile quét khuôn mặt khách hàng
│   └── index.html
│
├── Product_Demo/                        # Giao diện Web Demo Streamlit (SmartAdvisor)
│   ├── demo_web.py                      # Ứng dụng Streamlit chính (RBAC Login & Dynamic Tabs)
│   ├── purchase_history.csv             # Fallback dataset lịch sử GD
│   └── recommendations.csv              # Fallback dataset kết quả UltraGCN
│
├── docs/                                # Tài liệu hướng dẫn & hình ảnh
│   └── images/
│       └── model_comparison.png
│
├── .devcontainer/                       # Cấu hình môi trường Codespaces / Dev Container
├── .streamlit/                          # Cấu hình giao diện Streamlit chuẩn
├── .env                                 # Cấu hình kết nối CSDL & Tài khoản mặc định
├── .gitignore                           # Bộ lọc Git chuẩn hóa
├── requirements.txt                     # Danh sách thư viện phụ thuộc
└── README.md                            # Tài liệu tổng quan dự án
`

---

## 🏗️ 9. Tech Stack

* **Ngôn ngữ & Thư viện lõi**: Python 3.10+, PyTorch, Pandas, NumPy, Scikit-learn
* **Cơ sở dữ liệu đám mây**: MongoDB Atlas (PyMongo, Dnspython)
* **Xác thực, Phân quyền & Nhật ký tư vấn**: Chế độ Hybrid auto (`AUTH_BACKEND=auto`: tự dùng MongoDB Atlas transactions khi khả dụng, hoặc SQLite cục bộ `data/auth_demo/accounts.sqlite3` & `data/auth_demo/consultations.sqlite3`), bcrypt (tương thích hash PBKDF2 cũ), phiên phía server.
* **Trực quan hóa**: Matplotlib, Seaborn
* **Giao diện người dùng & Demo**: Streamlit, HTML5/CSS3 Glassmorphism UI
* **Kiến trúc mô hình**: Graph Neural Networks (Financial-UltraGCN, LightGCN), NCF, Deep MLP, MF

---

## ▶️ 10. Hướng Dẫn Khởi Chạy (Usage)

### 1. Khởi chạy Streamlit Web App
Chạy ứng dụng Streamlit trực tiếp từ thư mục gốc:
`ash
streamlit run Product_Demo/demo_web.py
`
Hoặc chuyển vào thư mục Product_Demo:
`ash
cd Product_Demo
streamlit run demo_web.py
`
Truy cập trình duyệt tại: **http://localhost:8501**

### 2. Cấu Hình Tài Khoản Đăng Nhập (RBAC Login Credentials & Hybrid Mode)

Hệ thống tích hợp màn hình đăng nhập phân quyền RBAC hỗ trợ **Hybrid Auto Mode** (`AUTH_BACKEND=auto`, `EMAIL_BACKEND=auto`):

* **Chạy ngay không cần cấu hình `.env` (Local Demo):** Khi chưa cấu hình MongoDB Atlas, hệ thống tự động sử dụng SQLite cục bộ (`data/auth_demo/accounts.sqlite3` và `data/auth_demo/consultations.sqlite3`), tự động tạo 4 tài khoản mẫu một lần duy nhất (khi `AUTH_AUTO_SEED=1`):
  * **Quản Trị Viên (`ADMIN`):** `admin` / `Admin@123` (Toàn quyền hệ thống, cấp tài khoản và phân quyền ở Tab 4)
  * **Giám Đốc Chi Nhánh (`MANAGER`):** `manager` / `Manager@123` (Báo cáo chi nhánh, Hồ sơ 360° & Danh mục)
  * **Giao Dịch Viên (`GDV`):** `gdv` / `Gdv@1234` (Hồ sơ 360°, eKYC, ghi nhận tác nghiệp tư vấn & Danh mục)
  * **Người Dùng (`USER`):** `user` / `User@1234` (Chỉ xem Cài đặt cá nhân & Danh mục sản phẩm công khai)
* **Chế độ Local Demo Outbox:** Khi chưa cấu hình SMTP (`EMAIL_BACKEND=auto` trong môi trường non-production), email đặt lại mật khẩu được ghi thành file `.eml` trong `data/mail_outbox/` và tab **Quên mật khẩu** cung cấp nút **"Mở liên kết đặt lại mật khẩu (Local Demo)"** để kiểm thử ngay trên trình duyệt.
* **Kết nối MongoDB Atlas (Tùy chọn):** Sao chép `.env.example` thành `.env`, điền `MONGO_URI` (hoặc `MONGO_USER`, `MONGO_PASS`, `MONGO_HOST`) để đồng bộ tài khoản, dữ liệu kinh doanh, eKYC và nhật ký tư vấn lên MongoDB Atlas. Có thể tùy biến tài khoản admin khởi tạo qua `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `ADMIN_EMAIL`, `ADMIN_FULLNAME` hoặc dùng `python scripts/migrate_users.py --bootstrap`.

Tài khoản Giao dịch viên (GDV) hoặc Giám đốc chi nhánh (Manager) mới có thể được Admin tạo trực tiếp qua giao diện **Quản lý người dùng & Phân quyền** (Tab 4). Đọc thêm chi tiết tại [docs/account_management.md](docs/account_management.md).

### 3. Huấn luyện lại mô hình và tái tạo file kết quả
`ash
python -m core.fintech_models_comparison
`
Hai file purchase_history.csv và 
ecommendations.csv trong Product_Demo/ cùng biểu đồ docs/images/model_comparison.png sẽ tự động được cập nhật.
