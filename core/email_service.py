"""SMTP or automatic/explicit development .eml outbox; reset tokens never returned by auth API."""
import os
import re
import smtplib
import ssl
import time
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, parse_qsl, urlencode, urlparse, urlunparse
from uuid import uuid4

_RESET_LINK_RE = re.compile(r'https?://[^\s<>"\']+reset_token=[^\s<>"\']+')
_OUTBOX_MAX_AGE_SECONDS = 15 * 60


def _app_env() -> str:
    return (os.getenv('APP_ENV') or 'development').strip().lower()


def _outbox_dir() -> Path:
    return Path(os.getenv('EMAIL_OUTBOX_DIR') or str(Path(__file__).resolve().parents[1] / 'data/mail_outbox'))


def _resolve_email_mode() -> str:
    raw_mode = (os.getenv('EMAIL_BACKEND') or 'auto').strip().lower()
    app_env = _app_env()
    has_smtp = bool(os.getenv('SMTP_HOST', '').strip() and os.getenv('SMTP_FROM', '').strip())

    if raw_mode == 'auto':
        if has_smtp:
            return 'smtp'
        if app_env == 'production':
            raise ValueError('Chức năng gửi email chưa được cấu hình. Vui lòng liên hệ quản trị viên.')
        return 'outbox'
    if raw_mode == 'outbox':
        if app_env == 'production':
            raise ValueError('Hộp thư thử nghiệm chỉ được bật trong môi trường development.')
        return 'outbox'
    if raw_mode == 'smtp':
        if not has_smtp:
            raise ValueError('Chưa cấu hình máy chủ và địa chỉ gửi email.')
        return 'smtp'
    raise ValueError('Chức năng gửi email chưa được cấu hình. Vui lòng liên hệ quản trị viên.')


def validate_email_config():
    mode = _resolve_email_mode()
    url = urlparse(os.getenv('APP_BASE_URL', 'http://localhost:8501'))
    if url.scheme not in ('http', 'https') or not url.netloc or url.username or url.password:
        raise ValueError('APP_BASE_URL không hợp lệ.')
    return mode


def is_local_demo_outbox() -> bool:
    """Return True when effective email mode is 'outbox' and APP_ENV is not 'production'."""
    if _app_env() == 'production':
        return False
    try:
        return _resolve_email_mode() == 'outbox'
    except ValueError:
        return False


def _extract_email_text(message) -> str:
    if message.is_multipart():
        parts = []
        for part in message.walk():
            if part.get_content_maintype() == 'text':
                try:
                    parts.append(part.get_content())
                except Exception:
                    payload = part.get_payload(decode=True)
                    if payload:
                        parts.append(payload.decode('utf-8', errors='replace'))
        return '\n'.join(str(p) for p in parts if p)
    try:
        content = message.get_content()
        if isinstance(content, str):
            return content
    except Exception:
        pass
    payload = message.get_payload(decode=True)
    if payload:
        return payload.decode('utf-8', errors='replace')
    return str(message.get_payload() or '')


def get_latest_demo_reset_link(email: str) -> Optional[dict]:
    """Return the newest local .eml reset link addressed to email within the last 15 minutes, or None."""
    if not email or not isinstance(email, str) or not is_local_demo_outbox():
        return None
    target_email = email.strip().lower()
    if not target_email:
        return None
    root = _outbox_dir()
    if not root.is_dir():
        return None

    cutoff = time.time() - _OUTBOX_MAX_AGE_SECONDS
    candidates = []
    for path in root.glob('*.eml'):
        try:
            if not path.is_file():
                continue
            mtime = path.stat().st_mtime
            if mtime >= cutoff:
                candidates.append((mtime, path))
        except OSError:
            continue
    candidates.sort(key=lambda item: item[0], reverse=True)

    parser = BytesParser(policy=policy.default)
    for _, path in candidates:
        try:
            message = parser.parsebytes(path.read_bytes())
            to_header = message.get('To', '')
            recipients = {addr.strip().lower() for _, addr in getaddresses([to_header]) if addr}
            if to_header.strip():
                recipients.add(to_header.strip().lower())
            if target_email not in recipients:
                continue
            body = _extract_email_text(message)
            match = _RESET_LINK_RE.search(body)
            if not match:
                continue
            link = match.group(0)
            token_values = parse_qs(urlparse(link).query).get('reset_token')
            if not token_values or not token_values[0]:
                continue
            return {'link': link, 'token': token_values[0], 'eml_path': str(path)}
        except Exception:
            continue
    return None


def send_reset_email(destination, token):
    mode = validate_email_config()
    url = urlparse(os.getenv('APP_BASE_URL', 'http://localhost:8501'))
    query = dict(parse_qsl(url.query))
    query['reset_token'] = token
    link = urlunparse(url._replace(query=urlencode(query), fragment=''))
    message = EmailMessage()
    message['Subject'] = 'RinRec - Đặt lại mật khẩu'
    message['From'] = os.getenv('SMTP_FROM', 'rinrec@localhost')
    message['To'] = destination
    message.set_content(f'Liên kết đặt lại mật khẩu có hiệu lực 15 phút và chỉ dùng một lần:\n{link}\n\nNếu bạn không yêu cầu, hãy bỏ qua email này.')
    if mode == 'outbox':
        root = _outbox_dir()
        root.mkdir(parents=True, exist_ok=True)
        (root / (uuid4().hex + '.eml')).write_bytes(message.as_bytes())
        return
    with smtplib.SMTP(os.environ['SMTP_HOST'], int(os.getenv('SMTP_PORT', '587')), timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if os.getenv('SMTP_USERNAME'):
            smtp.login(os.environ['SMTP_USERNAME'], os.environ['SMTP_PASSWORD'])
        smtp.send_message(message)
