"""
mongo_connector.py
Quản lý kết nối và truy xuất dữ liệu từ MongoDB Atlas (Database: RinRec_DB) cho hệ thống RinRec Fintech Recommendation System.
"""
import os
import sys
import time
import urllib.parse
import pandas as pd
try:
    from pymongo import MongoClient
except ImportError:
    MongoClient = None

if sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Tự động nạp cấu hình từ file .env nếu có (tìm ở thư mục hiện tại hoặc thư mục cha)
for env_path in [
    os.path.join(os.path.dirname(__file__), ".env"),
    os.path.join(os.path.dirname(__file__), "..", ".env")
]:
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        os.environ.setdefault(k.strip(), v.strip())
            break
        except Exception:
            pass

# Cấu hình kết nối MongoDB Atlas
MONGO_USER = os.getenv("MONGO_USER", "")
MONGO_PASS = os.getenv("MONGO_PASS", "")
MONGO_HOST = os.getenv("MONGO_HOST", "")
DB_NAME = os.getenv("MONGO_DB_NAME", "RinRec_DB")

# URL Encode mật khẩu để xử lý ký tự đặc biệt như '@'
encoded_pass = urllib.parse.quote_plus(MONGO_PASS)
DEFAULT_URI = f"mongodb+srv://{MONGO_USER}:{encoded_pass}@{MONGO_HOST}/?retryWrites=true&w=majority"
MONGO_URI = os.getenv("MONGO_URI", DEFAULT_URI)

_client = None
_AVAILABILITY_TTL_SECONDS = 30.0
_availability_cache = {}


def is_mongo_configured() -> bool:
    """Return True iff MONGO_URI is non-empty or all of MONGO_USER, MONGO_PASS, MONGO_HOST are non-empty."""
    if os.getenv("MONGO_URI", "").strip():
        return True
    user = os.getenv("MONGO_USER", "").strip()
    pwd = os.getenv("MONGO_PASS", "").strip()
    host = os.getenv("MONGO_HOST", "").strip()
    return bool(user and pwd and host)


def _resolve_mongo_uri() -> str:
    uri = os.getenv("MONGO_URI", "").strip()
    if uri:
        return uri
    user = os.getenv("MONGO_USER", "").strip()
    pwd = os.getenv("MONGO_PASS", "").strip()
    host = os.getenv("MONGO_HOST", "").strip()
    if user and pwd and host:
        encoded = urllib.parse.quote_plus(pwd)
        return f"mongodb+srv://{user}:{encoded}@{host}/?retryWrites=true&w=majority"
    return ""


def is_mongo_available(timeout_ms: int = 2000) -> bool:
    """Return True iff MongoDB is configured and ping succeeds within timeout_ms (cached 30s). Never raises."""
    try:
        if MongoClient is None or not is_mongo_configured():
            return False
        uri = _resolve_mongo_uri()
        if not uri:
            return False
        now = time.monotonic()
        cached = _availability_cache.get(uri)
        if cached is not None and (now - cached[0]) < _AVAILABILITY_TTL_SECONDS:
            return cached[1]

        client = None
        available = False
        try:
            client = MongoClient(uri, serverSelectionTimeoutMS=timeout_ms, connectTimeoutMS=timeout_ms)
            client.admin.command("ping")
            available = True
        except Exception:
            available = False
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass
        _availability_cache[uri] = (now, available)
        return available
    except Exception:
        return False


def get_mongo_client():
    """Khởi tạo hoặc tái sử dụng MongoClient singleton"""
    global _client
    if _client is None:
        if MongoClient is None:
            raise ImportError("pymongo is not installed.")
        if not is_mongo_configured():
            raise ValueError("MongoDB connection is not configured.")
        _client = MongoClient(_resolve_mongo_uri(), serverSelectionTimeoutMS=8000)
    return _client


def get_database():
    """Lấy database RinRec_DB từ MongoDB Atlas"""
    client = get_mongo_client()
    return client[os.getenv("MONGO_DB_NAME", DB_NAME) or "RinRec_DB"]


def get_collection_df(collection_name: str, query: dict = None, projection: dict = None) -> pd.DataFrame:
    """
    Truy vấn dữ liệu từ MongoDB collection và trả về Pandas DataFrame.
    Tự động loại bỏ trường '_id' của MongoDB.
    """
    if not is_mongo_configured():
        return pd.DataFrame()
    try:
        db = get_database()
        if projection is None:
            projection = {"_id": 0}
        else:
            projection = dict(projection)
            projection["_id"] = 0

        cursor = db[collection_name].find(query or {}, projection)
        data = list(cursor)
        if not data:
            return pd.DataFrame()
        return pd.DataFrame(data)
    except Exception as e:
        print(f"⚠️ Lỗi khi tải collection '{collection_name}' từ MongoDB: {e}")
        return pd.DataFrame()

def save_df_to_collection(collection_name: str, df: pd.DataFrame, drop_existing: bool = True):
    """
    Lưu DataFrame vào MongoDB collection.
    """
    if df.empty:
        print(f"⚠️ DataFrame rỗng, bỏ qua lưu vào '{collection_name}'.")
        return
    try:
        db = get_database()
        col = db[collection_name]
        if drop_existing:
            col.delete_many({})
        records = df.to_dict(orient="records")
        col.insert_many(records)
        print(f"✅ Đã lưu {len(records)} bản ghi vào collection '{collection_name}' trên MongoDB.")
    except Exception as e:
        print(f"⚠️ Lỗi khi ghi vào collection '{collection_name}': {e}")

def upsert_customer_face(cif_number: str, data: dict) -> bool:
    """
    Lưu hoặc cập nhật thông tin và vector khuôn mặt khách hàng vào MongoDB (collection 'customer_faces').
    """
    try:
        db = get_database()
        col = db["customer_faces"]
        cif_clean = str(cif_number).strip().upper()
        data["cif_number"] = cif_clean
        col.update_one({"cif_number": cif_clean}, {"$set": data}, upsert=True)
        print(f"✅ Đã lưu dữ liệu khuôn mặt của CIF '{cif_clean}' vào MongoDB collection 'customer_faces'.")
        return True
    except Exception as e:
        print(f"⚠️ Lỗi khi lưu dữ liệu khuôn mặt vào MongoDB: {e}")
        return False

def get_customer_faces(query: dict = None) -> list:
    """
    Lấy danh sách thông tin khuôn mặt khách hàng từ MongoDB collection 'customer_faces'.
    """
    try:
        db = get_database()
        col = db["customer_faces"]
        cursor = col.find(query or {}, {"_id": 0})
        return list(cursor)
    except Exception as e:
        print(f"⚠️ Lỗi khi truy vấn danh sách khuôn mặt từ MongoDB: {e}")
        return []

def get_customer_face(cif_number: str) -> dict:
    """
    Lấy thông tin khuôn mặt của một khách hàng theo CIF từ MongoDB.
    """
    try:
        db = get_database()
        col = db["customer_faces"]
        cif_clean = str(cif_number).strip().upper()
        res = col.find_one({"cif_number": cif_clean}, {"_id": 0})
        return res or {}
    except Exception as e:
        print(f"⚠️ Lỗi khi truy vấn khuôn mặt CIF '{cif_number}' từ MongoDB: {e}")
        return {}

def delete_customer_face(cif_number: str) -> bool:
    """
    Xóa dữ liệu khuôn mặt của một khách hàng khỏi MongoDB.
    """
    try:
        db = get_database()
        col = db["customer_faces"]
        cif_clean = str(cif_number).strip().upper()
        col.delete_one({"cif_number": cif_clean})
        print(f"✅ Đã xóa dữ liệu khuôn mặt CIF '{cif_clean}' khỏi MongoDB.")
        return True
    except Exception as e:
        print(f"⚠️ Lỗi khi xóa dữ liệu khuôn mặt từ MongoDB: {e}")
        return False

def update_customer_ekyc_status(cif_number: str, status: str = "ENROLLED", full_name: str = None, segment: str = None) -> bool:
    """
    Cập nhật trạng thái sinh trắc học eKYC trong bảng dim_customer trên MongoDB.
    """
    try:
        db = get_database()
        col = db["dim_customer"]
        cif_clean = str(cif_number).strip().upper()
        
        # Trích xuất số nguyên ID nếu có định dạng CUST_0093 -> 93
        num_id = None
        digits = "".join(filter(str.isdigit, cif_clean))
        if digits:
            num_id = int(digits)
            
        filters = [{"cif_number": cif_clean}]
        if num_id is not None:
            filters.append({"customer_id": num_id})
            filters.append({"cif_number": f"CIF{num_id:07d}"})
            
        update_fields = {"kyc_biometric_status": status}
        if full_name:
            update_fields["full_name"] = full_name
        if segment:
            update_fields["segment"] = segment
            
        col.update_many({"$or": filters}, {"$set": update_fields})
        return True
    except Exception as e:
        print(f"⚠️ Lỗi khi cập nhật trạng thái eKYC vào dim_customer: {e}")
        return False

def test_connection():
    """Kiểm tra kết nối và in danh sách collection hiện có"""
    try:
        db = get_database()
        cols = db.list_collection_names()
        print(f"✅ Kết nối MongoDB Atlas thành công! Danh sách collections trong '{DB_NAME}':")
        for c in cols:
            cnt = db[c].count_documents({})
            print(f"  - {c}: {cnt} documents")
        return True
    except Exception as e:
        print(f"❌ Kết nối MongoDB Atlas thất bại: {e}")
        return False

if __name__ == "__main__":
    test_connection()

