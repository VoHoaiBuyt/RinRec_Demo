"""Consultation logging and KPI aggregation service backed by SQLite (with optional MongoDB mirror)."""
from contextlib import contextmanager
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, List, Optional
from uuid import uuid4

from core.auth import validate_session
from core.permissions import ROLE_ADMIN, ROLE_MANAGER, ROLE_TELLER

log = logging.getLogger(__name__)

ACTION_OPEN_APP = 'OPEN_APPLICATION'
ACTION_SEND_APP = 'SEND_TO_APP'
ACTION_SAVE_NOTE = 'SAVE_NOTE'

ACTION_LABELS: Dict[str, str] = {
    ACTION_OPEN_APP: 'Mở Hồ Sơ',
    ACTION_SEND_APP: 'Gửi App KH',
    ACTION_SAVE_NOTE: 'Lưu Ghi Chú',
}

ALLOWED_ROLES = (ROLE_TELLER, ROLE_MANAGER, ROLE_ADMIN)
_DEFAULT_DB_PATH = str(Path(__file__).resolve().parents[1] / 'data/auth_demo/consultations.sqlite3')

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS consultation_logs (
    id TEXT PRIMARY KEY,
    cif_number TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    segment TEXT NOT NULL,
    product_title TEXT NOT NULL,
    product_category TEXT NOT NULL,
    match_score TEXT NOT NULL,
    action_type TEXT NOT NULL,
    action_label TEXT NOT NULL,
    note TEXT NOT NULL,
    staff_id TEXT NOT NULL,
    staff_username TEXT NOT NULL,
    staff_name TEXT NOT NULL,
    staff_role TEXT NOT NULL,
    branch TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""


def _get_db_path() -> Path:
    """Resolve SQLite database path dynamically from CONSULTATION_DB_PATH or default."""
    env_path = os.getenv('CONSULTATION_DB_PATH', '').strip()
    return Path(env_path if env_path else _DEFAULT_DB_PATH)


@contextmanager
def _sqlite():
    """Open SQLite connection and ensure the consultation_logs schema exists."""
    path = _get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(_CREATE_TABLE_SQL)
        conn.execute(
            'CREATE INDEX IF NOT EXISTS idx_consultation_cif_created '
            'ON consultation_logs (cif_number, created_at DESC)'
        )
        conn.commit()
        yield conn
    finally:
        conn.close()


def _mirror_to_mongo(record: Dict[str, Any]) -> None:
    """Best-effort mirror to MongoDB consultation_logs collection when Mongo is available."""
    try:
        from core import mongo_connector

        is_avail = getattr(mongo_connector, 'is_mongo_available', None)
        if not callable(is_avail) or not is_avail():
            return
        get_db = getattr(mongo_connector, 'get_database', None)
        if not callable(get_db):
            return
        db = get_db()
        db['consultation_logs'].insert_one(dict(record))
    except Exception as exc:
        log.debug('Skipped MongoDB mirror for consultation log: %s', exc)


def log_consultation(
    actor: Any,
    cif_number: str,
    customer_name: str,
    segment: str,
    product_title: str,
    product_category: str,
    match_score: str,
    action_type: str,
    note: str = '',
) -> Dict[str, Any]:
    """Validate actor/role and persist a consultation action record."""
    auth_res = validate_session(actor)
    if not auth_res.get('success') or not isinstance(auth_res.get('user'), dict):
        return {
            'success': False,
            'message': auth_res.get('message', 'Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.'),
        }

    user = auth_res['user']
    if user.get('role') not in ALLOWED_ROLES:
        return {'success': False, 'message': 'Bạn không có quyền ghi nhận tác nghiệp tư vấn.'}

    if action_type not in ACTION_LABELS:
        return {'success': False, 'message': 'Loại tác nghiệp không hợp lệ.'}

    cif_clean = str(cif_number or '').strip().upper()
    if not cif_clean:
        return {'success': False, 'message': 'Thiếu mã khách hàng (CIF).'}

    title_clean = str(product_title or '').strip()
    if not title_clean:
        return {'success': False, 'message': 'Thiếu tên sản phẩm tư vấn.'}

    note_clean = str(note or '').strip()
    if action_type == ACTION_SAVE_NOTE and not note_clean:
        return {'success': False, 'message': 'Vui lòng nhập nội dung ghi chú.'}

    record = {
        'id': str(uuid4()),
        'cif_number': cif_clean,
        'customer_name': str(customer_name or '').strip(),
        'segment': str(segment or 'MASS').strip() or 'MASS',
        'product_title': title_clean,
        'product_category': str(product_category or '').strip(),
        'match_score': str(match_score or '').strip(),
        'action_type': action_type,
        'action_label': ACTION_LABELS[action_type],
        'note': note_clean,
        'staff_id': str(user.get('id', '')),
        'staff_username': str(user.get('username', '')),
        'staff_name': str(user.get('full_name', '')),
        'staff_role': str(user.get('role', '')),
        'branch': str(user.get('branch', '')),
        'created_at': datetime.now(timezone.utc).isoformat(),
    }

    with _sqlite() as conn:
        conn.execute(
            """
            INSERT INTO consultation_logs (
                id, cif_number, customer_name, segment, product_title,
                product_category, match_score, action_type, action_label, note,
                staff_id, staff_username, staff_name, staff_role, branch, created_at
            ) VALUES (
                :id, :cif_number, :customer_name, :segment, :product_title,
                :product_category, :match_score, :action_type, :action_label, :note,
                :staff_id, :staff_username, :staff_name, :staff_role, :branch, :created_at
            )
            """,
            record,
        )
        conn.commit()

    _mirror_to_mongo(record)
    return {
        'success': True,
        'message': f"Đã ghi nhận tác nghiệp '{record['action_label']}' cho khách hàng {cif_clean}.",
        'record': record,
    }


def get_customer_consultations(cif_number: str, limit: int = 50) -> List[Dict[str, Any]]:
    """Return consultation logs for a customer CIF, ordered newest first."""
    cif_clean = str(cif_number or '').strip().upper()
    if not cif_clean or int(limit) <= 0:
        return []
    with _sqlite() as conn:
        rows = conn.execute(
            """
            SELECT * FROM consultation_logs
            WHERE cif_number = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            (cif_clean, int(limit)),
        ).fetchall()
    return [dict(row) for row in rows]


def get_recent_consultations(
    limit: int = 100,
    cif_number: Optional[str] = None,
    action_type: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return recent consultation logs optionally filtered by CIF and action_type, newest first."""
    if int(limit) <= 0:
        return []

    clauses: List[str] = []
    params: List[Any] = []

    if cif_number is not None and str(cif_number).strip():
        clauses.append('cif_number = ?')
        params.append(str(cif_number).strip().upper())

    if action_type is not None and str(action_type).strip():
        clauses.append('action_type = ?')
        params.append(str(action_type).strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    params.append(int(limit))

    with _sqlite() as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM consultation_logs
            {where_sql}
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    return [dict(row) for row in rows]


def get_kpi_summary(
    purchase_history_df: Any,
    recommendations_df: Any,
    enrolled_faces_count: int = 0,
) -> Dict[str, Any]:
    """Compute dashboard KPI metrics combining customer/recommendation data with consultation logs."""
    total_customers = 0
    if purchase_history_df is not None and not getattr(purchase_history_df, 'empty', True):
        if 'reviewerID' in purchase_history_df.columns:
            total_customers = int(purchase_history_df['reviewerID'].dropna().nunique())

    total_opportunities = int(len(recommendations_df)) if recommendations_df is not None else 0

    avg_match_score = 0.0
    if recommendations_df is not None and not getattr(recommendations_df, 'empty', True):
        if 'match_score' in recommendations_df.columns:
            scores: List[float] = []
            for raw_val in recommendations_df['match_score'].dropna():
                match = re.search(r'[-+]?\d*\.?\d+', str(raw_val))
                if match:
                    scores.append(float(match.group(0)))
            if scores:
                avg_match_score = round(sum(scores) / len(scores), 1)

    with _sqlite() as conn:
        rows = conn.execute(
            'SELECT action_type, COUNT(*) AS cnt FROM consultation_logs GROUP BY action_type'
        ).fetchall()
    counts = {row['action_type']: int(row['cnt']) for row in rows}

    opened_applications = counts.get(ACTION_OPEN_APP, 0)
    sent_to_app = counts.get(ACTION_SEND_APP, 0)
    saved_notes = counts.get(ACTION_SAVE_NOTE, 0)
    total_consultations = opened_applications + sent_to_app + saved_notes
    conversion_rate = round((opened_applications / total_consultations) * 100, 1) if total_consultations > 0 else 0.0

    return {
        'total_customers': total_customers,
        'enrolled_ekyc_count': max(0, int(enrolled_faces_count or 0)),
        'total_opportunities': total_opportunities,
        'avg_match_score': avg_match_score,
        'total_consultations': total_consultations,
        'opened_applications': opened_applications,
        'sent_to_app': sent_to_app,
        'saved_notes': saved_notes,
        'conversion_rate': conversion_rate,
    }
