"""SMTP or explicit development .eml outbox; reset tokens never returned to UI."""
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlencode, urlparse, parse_qsl, urlunparse
from uuid import uuid4


def validate_email_config():
    mode = os.getenv('EMAIL_BACKEND', 'disabled')
    if mode == 'outbox' and os.getenv('APP_ENV') != 'development':
        raise ValueError('Hộp thư thử nghiệm chỉ được bật trong môi trường development.')
    if mode not in ('smtp', 'outbox'):
        raise ValueError('Chức năng gửi email chưa được cấu hình. Vui lòng liên hệ quản trị viên.')
    url = urlparse(os.getenv('APP_BASE_URL', 'http://localhost:8501'))
    if url.scheme not in ('http', 'https') or not url.netloc or url.username or url.password:
        raise ValueError('APP_BASE_URL không hợp lệ.')
    if mode == 'smtp' and (not os.getenv('SMTP_HOST') or not os.getenv('SMTP_FROM')):
        raise ValueError('Chưa cấu hình máy chủ và địa chỉ gửi email.')


def send_reset_email(destination, token):
    validate_email_config()
    url = urlparse(os.getenv('APP_BASE_URL', 'http://localhost:8501'))
    query = dict(parse_qsl(url.query))
    query['reset_token'] = token
    link = urlunparse(url._replace(query=urlencode(query), fragment=''))
    message = EmailMessage()
    message['Subject'] = 'RinRec - Đặt lại mật khẩu'
    message['From'] = os.getenv('SMTP_FROM', 'rinrec@localhost')
    message['To'] = destination
    message.set_content(f'Liên kết đặt lại mật khẩu có hiệu lực 15 phút và chỉ dùng một lần:\n{link}\n\nNếu bạn không yêu cầu, hãy bỏ qua email này.')
    if os.getenv('EMAIL_BACKEND') == 'outbox':
        root = Path(os.getenv('EMAIL_OUTBOX_DIR', str(Path(__file__).resolve().parents[1] / 'data/mail_outbox')))
        root.mkdir(parents=True, exist_ok=True)
        (root / (uuid4().hex + '.eml')).write_bytes(message.as_bytes())
        return
    with smtplib.SMTP(os.environ['SMTP_HOST'], int(os.getenv('SMTP_PORT', '587')), timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if os.getenv('SMTP_USERNAME'):
            smtp.login(os.environ['SMTP_USERNAME'], os.environ['SMTP_PASSWORD'])
        smtp.send_message(message)
