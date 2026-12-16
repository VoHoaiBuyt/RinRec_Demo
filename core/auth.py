"""Account services with opaque stored sessions and atomic authorization checks."""
import hashlib
import hmac
import logging
import os
import re
import secrets
import time
from datetime import datetime, timezone
from functools import wraps
from uuid import uuid4
import bcrypt
from core.user_repository import get_store
from core.permissions import (ROLE_USER, ROLE_ADMIN, ROLE_MANAGER, ROLE_TELLER,
                              ROLE_LABELS, ROLE_BADGE_CLASSES, require_admin, protect_last_admin)

log = logging.getLogger(__name__)
SESSION_SECONDS = 8 * 3600
RESET_SECONDS = 15 * 60

DEFAULT_DEMO_ACCOUNTS = (
    {
        'username': 'admin',
        'password': 'Admin@123',
        'role': ROLE_ADMIN,
        'email': 'admin@rinrec.local',
        'full_name': 'Quản Trị Viên Hệ Thống',
        'user_code': 'ADM001',
        'branch': 'Hội Sở Chính - Hà Nội',
    },
    {
        'username': 'manager',
        'password': 'Manager@123',
        'role': ROLE_MANAGER,
        'email': 'manager@rinrec.local',
        'full_name': 'Nguyễn Minh Tuấn',
        'user_code': 'MGR001',
        'branch': 'Chi Nhánh Hoàn Kiếm',
    },
    {
        'username': 'gdv',
        'password': 'Gdv@1234',
        'role': ROLE_TELLER,
        'email': 'gdv@rinrec.local',
        'full_name': 'Trần Thu Hà',
        'user_code': 'GDV001',
        'branch': 'Chi Nhánh Hoàn Kiếm',
    },
    {
        'username': 'user',
        'password': 'User@1234',
        'role': ROLE_USER,
        'email': 'user@rinrec.local',
        'full_name': 'Lê Hoàng Nam',
        'user_code': 'USR001',
        'branch': 'Khách Hàng Cá Nhân',
    },
)


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def result_api(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            return {'success': False, 'message': str(exc)}
        except Exception:
            log.warning('Account operation failed: %s', fn.__name__)
            return {'success': False, 'message': 'Không thể xử lý tài khoản lúc này. Vui lòng thử lại hoặc liên hệ quản trị viên.'}
    return call


def password_policy(password):
    if not isinstance(password, str) or len(password) < 8 or len(password.encode()) > 72:
        raise ValueError('Mật khẩu cần ít nhất 8 ký tự và tối đa 72 byte UTF-8.')


def hash_password(password):
    password_policy(password)
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password, stored_password_hash):
    try:
        if stored_password_hash.startswith('pbkdf2_sha256$'):
            _, salt, expected = stored_password_hash.split('$')
            actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 100000).hex()
            return hmac.compare_digest(actual, expected)
        return bcrypt.checkpw(password.encode(), stored_password_hash.encode())
    except (ValueError, TypeError, AttributeError):
        return False


def profile_fields(username, email, full_name, allow_missing_email=False):
    username, email, full_name = username.strip().lower(), email.strip().lower(), full_name.strip()
    if not re.fullmatch(r'[a-z0-9_.-]{3,50}', username):
        raise ValueError('Tên đăng nhập gồm 3–50 chữ cái không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang.')
    if not email and allow_missing_email:
        email = None
    elif len(email) > 100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise ValueError('Email không hợp lệ.')
    if not 1 <= len(full_name) <= 100:
        raise ValueError('Tên hiển thị cần từ 1 đến 100 ký tự.')
    return {'username': username, 'username_key': username, 'email': email,
            'email_key': email, 'full_name': full_name}


def unique(users, fields, exclude=None):
    for user in users:
        if str(user['_id']) == str(exclude):
            continue
        if user.get('username_key', user.get('username', '').lower()) == fields['username_key']:
            raise ValueError('Tên đăng nhập đã được sử dụng.')
        if fields.get('email_key') and user.get('email_key', (user.get('email') or '').lower()) == fields['email_key']:
            raise ValueError('Email đã được sử dụng.')


def public(user):
    allowed = ('username', 'email', 'full_name', 'user_code', 'branch', 'role', 'status',
               'avatar_url', 'created_at', 'updated_at')
    return {**{key: user.get(key, '') for key in allowed}, 'id': str(user['_id'])}


def find(users, user_id):
    user = next((u for u in users if str(u['_id']) == str(user_id)), None)
    if user is None:
        raise ValueError('Không tìm thấy tài khoản.')
    return user


def actor_user(users, actor):
    token = actor.get('session_token', '') if isinstance(actor, dict) else ''
    if not token:
        raise ValueError('Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.')
    token_hash = digest(token)
    for user in users:
        if user.get('status') != 'ACTIVE' or user.get('role') not in ROLE_LABELS:
            continue
        for session in user.get('sessions', []):
            if (hmac.compare_digest(session['hash'], token_hash) and session['expires'] > time.time()
                    and session['version'] == user.get('session_version', 0)):
                return user
    raise ValueError('Phiên đã hết hạn hoặc bị thu hồi. Vui lòng đăng nhập lại.')


def revoke(user):
    user['sessions'] = []
    user['session_version'] = user.get('session_version', 0) + 1
    user.pop('reset_token_hash', None)
    user.pop('reset_expires', None)
    user['updated_at'] = now_iso()


def throttle(state, category, identifier, limit, window=900):
    now = time.time()
    buckets = state.setdefault('attempts', {})
    for key in list(buckets):
        if buckets[key]['expires'] <= now:
            del buckets[key]
    key = category + ':' + digest(identifier)
    bucket = buckets.setdefault(key, {'count': 0, 'expires': now + window})
    if bucket['count'] >= limit:
        return False
    bucket['count'] += 1
    return True


def new_user(fields, password_hash, role, user_code='', branch=''):
    return {**fields, '_id': str(uuid4()), 'password_hash': password_hash, 'role': role,
            'user_code': user_code.strip()[:50], 'branch': branch.strip()[:150], 'status': 'ACTIVE',
            'avatar_url': '', 'created_at': now_iso(), 'updated_at': now_iso(),
            'session_version': 0, 'sessions': []}


def _resolve_default_accounts():
    accounts = []
    for entry in DEFAULT_DEMO_ACCOUNTS:
        item = dict(entry)
        if item['role'] == ROLE_ADMIN:
            env_username = os.getenv('ADMIN_USERNAME', '').strip()
            env_password = os.getenv('ADMIN_PASSWORD', '')
            env_email = os.getenv('ADMIN_EMAIL', '').strip()
            env_fullname = os.getenv('ADMIN_FULLNAME', '').strip()
            if env_username:
                item['username'] = env_username
            if env_password.strip():
                item['password'] = env_password
            if env_email:
                item['email'] = env_email
            if env_fullname:
                item['full_name'] = env_fullname
        accounts.append(item)
    return accounts


def _seed_default_accounts(users, state) -> bool:
    if (
        users
        or state.get('seeded')
        or state.get('bootstrapped')
        or os.getenv('AUTH_AUTO_SEED', '1') == '0'
    ):
        return False
    for entry in _resolve_default_accounts():
        fields = profile_fields(entry['username'], entry['email'], entry['full_name'])
        unique(users, fields)
        hashed = hash_password(entry['password'])
        users.append(new_user(fields, hashed, entry['role'], entry['user_code'], entry['branch']))
    state['seeded'] = True
    return True


@result_api
def ensure_default_accounts() -> dict:
    """Seed the default demo accounts once when the store is empty and auto-seeding is enabled."""
    def operation(users, state):
        seeded = _seed_default_accounts(users, state)
        return {'success': True, 'seeded': seeded, 'count': len(users)}
    return get_store().run(operation)


@result_api
def register_user(username, email, password, full_name):
    fields = profile_fields(username, email, full_name)
    hashed = hash_password(password)
    def operation(users, state):
        if not throttle(state, 'register', 'global', 30):
            return {'success': False, 'message': 'Có quá nhiều yêu cầu đăng ký. Vui lòng thử lại sau.'}
        unique(users, fields)
        users.append(new_user(fields, hashed, ROLE_USER))
        return {'success': True, 'message': 'Đăng ký thành công. Bạn có thể đăng nhập.'}
    return get_store().run(operation)


@result_api
def authenticate_user(username, password):
    identifier = username.strip().lower()
    if not identifier or len(identifier) > 100 or not password or len(password) > 1024:
        raise ValueError('Thông tin đăng nhập không hợp lệ.')
    token = secrets.token_urlsafe(32)
    def operation(users, state):
        _seed_default_accounts(users, state)
        if not throttle(state, 'login', identifier, 10):
            return {'success': False, 'message': 'Quá nhiều lần đăng nhập. Vui lòng thử lại sau 15 phút.'}
        key = 'email' if '@' in identifier else 'username'
        user = next((u for u in users if (u.get(key) or '').strip().lower() == identifier), None)
        if (not user or user.get('status') != 'ACTIVE' or user.get('role') not in ROLE_LABELS
                or not verify_password(password, user.get('password_hash', ''))):
            return {'success': False, 'message': 'Thông tin đăng nhập không hợp lệ hoặc tài khoản đã bị khóa.'}
        if user['password_hash'].startswith('pbkdf2_sha256$') and len(password.encode()) <= 72:
            user['password_hash'] = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()
        state['attempts'].pop('login:' + digest(identifier), None)
        user['sessions'] = [s for s in user.get('sessions', []) if s['expires'] > time.time()][-9:]
        user['sessions'].append({'hash': digest(token), 'expires': time.time() + SESSION_SECONDS,
                                 'version': user.get('session_version', 0)})
        return {'success': True, 'message': 'Đăng nhập thành công.',
                'user': {**public(user), 'session_token': token}}
    return get_store().run(operation)


@result_api
def validate_session(actor):
    user = actor_user(get_store().snapshot(), actor)
    return {'success': True, 'user': {**public(user), 'session_token': actor['session_token']}}


@result_api
def logout_user(actor):
    def operation(users, state):
        token_hash = digest(actor.get('session_token', ''))
        for user in users:
            user['sessions'] = [s for s in user.get('sessions', []) if s['hash'] != token_hash]
        return {'success': True, 'message': 'Đã đăng xuất.'}
    return get_store().run(operation)


@result_api
def update_profile(actor, username, email, full_name, target_id=None, branch=None, user_code=None):
    fields = profile_fields(username, email, full_name)
    def operation(users, state):
        current = actor_user(users, actor)
        target = find(users, target_id) if target_id else current
        if target is not current:
            require_admin(current)
        unique(users, fields, target['_id'])
        if branch is not None or user_code is not None:
            require_admin(current)
            target.update(branch=(branch or '').strip()[:150], user_code=(user_code or '').strip()[:50])
        if target.get('email') != fields['email']:
            target.pop('reset_token_hash', None)
            target.pop('reset_expires', None)
        target.update(fields, updated_at=now_iso())
        return {'success': True, 'message': 'Đã lưu thông tin.'}
    return get_store().run(operation)


@result_api
def change_password(actor, old_password, new_password):
    hashed = hash_password(new_password)
    def operation(users, state):
        user = actor_user(users, actor)
        if not throttle(state, 'change-password', str(user['_id']), 10):
            return {'success': False, 'message': 'Quá nhiều lần thử. Vui lòng thử lại sau.'}
        if not verify_password(old_password, user['password_hash']):
            return {'success': False, 'message': 'Mật khẩu hiện tại không đúng.'}
        user['password_hash'] = hashed
        revoke(user)
        return {'success': True, 'message': 'Đã đổi mật khẩu. Vui lòng đăng nhập lại.'}
    return get_store().run(operation)


@result_api
def create_user(actor, username, email, password, full_name, role=ROLE_USER, user_code='', branch=''):
    fields = profile_fields(username, email, full_name)
    hashed = hash_password(password)
    def operation(users, state):
        require_admin(actor_user(users, actor))
        if role not in ROLE_LABELS:
            raise ValueError('Vai trò không hợp lệ.')
        unique(users, fields)
        users.append(new_user(fields, hashed, role, user_code, branch))
        return {'success': True, 'message': 'Đã tạo tài khoản.'}
    return get_store().run(operation)


@result_api
def list_users(actor, search='', page=1, size=10):
    store = get_store()
    require_admin(actor_user(store.snapshot(), actor))
    page, size = max(1, int(page)), min(50, max(1, int(size)))
    users, total = store.page(search.strip()[:100], page, size)
    return {'success': True, 'users': [public(u) for u in users], 'total': total}


@result_api
def update_user_access(actor, target_id, role, status):
    def operation(users, state):
        require_admin(actor_user(users, actor))
        if role not in ROLE_LABELS or status not in ('ACTIVE', 'LOCKED'):
            raise ValueError('Vai trò hoặc trạng thái không hợp lệ.')
        target = find(users, target_id)
        protect_last_admin(users, target, role, status)
        target.update(role=role, status=status)
        revoke(target)
        return {'success': True, 'message': 'Đã cập nhật quyền/trạng thái và thu hồi phiên.'}
    return get_store().run(operation)


@result_api
def reset_user_password(actor, target_id, new_password):
    hashed = hash_password(new_password)
    def operation(users, state):
        require_admin(actor_user(users, actor))
        target = find(users, target_id)
        target['password_hash'] = hashed
        revoke(target)
        return {'success': True, 'message': 'Đã đặt lại mật khẩu và thu hồi phiên.'}
    return get_store().run(operation)


@result_api
def delete_user(actor, target_id):
    def operation(users, state):
        require_admin(actor_user(users, actor))
        target = find(users, target_id)
        protect_last_admin(users, target, deleting=True)
        if target.get('avatar_url'):
            state.setdefault('avatar_cleanup', []).append(target['avatar_url'])
        users.remove(target)
        return {'success': True, 'message': 'Đã xóa tài khoản và thu hồi phiên.'}
    result = get_store().run(operation)
    cleanup_avatars()
    return result


@result_api
def set_avatar(actor, content):
    from core.avatar_service import save_avatar, delete_avatar
    actor_user(get_store().snapshot(), actor)
    path = save_avatar(content)
    def operation(users, state):
        user = actor_user(users, actor)
        if user.get('avatar_url'):
            state.setdefault('avatar_cleanup', []).append(user['avatar_url'])
        user.update(avatar_url=path, updated_at=now_iso())
        return {'success': True, 'message': 'Đã cập nhật ảnh đại diện.'}
    try:
        result = get_store().run(operation)
    except ValueError:
        delete_avatar(path)
        raise
    except Exception:
        # Commit outcome may be uncertain: retain for orphan reconciliation.
        log.warning('Avatar save requires reconciliation: %s', path)
        raise
    cleanup_avatars()
    return result


@result_api
def cleanup_avatars():
    from core.avatar_service import delete_avatar, avatar_root
    def operation(users, state):
        live = {u.get('avatar_url') for u in users}
        remaining = []
        for path in state.get('avatar_cleanup', []):
            if path in live:
                continue
            try:
                delete_avatar(path)
            except OSError:
                remaining.append(path)
        state['avatar_cleanup'] = remaining
        # Reconcile old orphan uploads after failed/uncertain saves. A full day
        # grace period excludes files still being attached by an active request.
        for path in avatar_root().glob('*.png'):
            if path.name not in live and path.stat().st_mtime < time.time() - 86400:
                try:
                    delete_avatar(path.name)
                except OSError:
                    if path.name not in remaining:
                        remaining.append(path.name)
        return {'success': True, 'pending': len(remaining)}
    return get_store().run(operation)


@result_api
def forgot_password(email):
    from core.email_service import send_reset_email, validate_email_config
    validate_email_config()
    email = email.strip().lower()
    response = {'success': True, 'message': 'Nếu email hợp lệ, bạn sẽ nhận được liên kết đặt lại mật khẩu trong ít phút.'}
    if len(email) > 100 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        return response
    token = secrets.token_urlsafe(32)
    def operation(users, state):
        if not throttle(state, 'reset', email, 3) or not throttle(state, 'reset-global', 'global', 50):
            return None
        user = next((u for u in users if (u.get('email') or '').lower() == email and u.get('status') == 'ACTIVE'), None)
        if user:
            user.update(reset_token_hash=digest(token), reset_expires=time.time() + RESET_SECONDS)
            return user['email']
    destination = get_store().run(operation)
    if destination:
        try:
            send_reset_email(destination, token)
        except Exception:
            log.warning('Password reset email delivery failed')
    return response


@result_api
def reset_password(token, new_password):
    if not token or len(token) > 200:
        raise ValueError('Liên kết không hợp lệ hoặc đã hết hạn.')
    hashed = hash_password(new_password)
    def operation(users, state):
        token_hash = digest(token)
        user = next((u for u in users if u.get('reset_token_hash') == token_hash
                     and u.get('reset_expires', 0) > time.time() and u.get('status') == 'ACTIVE'), None)
        if not user:
            raise ValueError('Liên kết không hợp lệ, đã dùng hoặc đã hết hạn.')
        user['password_hash'] = hashed
        revoke(user)
        return {'success': True, 'message': 'Đã đặt lại mật khẩu. Vui lòng đăng nhập.'}
    return get_store().run(operation)
