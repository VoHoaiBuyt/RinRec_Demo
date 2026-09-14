"""Inspect by default. --apply migrates; --bootstrap creates an admin explicitly."""
import argparse
import copy
import getpass
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import auth
from core.user_repository import get_store


def normalized(users):
    output = copy.deepcopy(users)
    errors = []
    for user in output:
        try:
            fields = auth.profile_fields(user.get('username', ''), user.get('email') or '',
                                         user.get('full_name') or user.get('username', ''), True)
            user.update(fields)
            if user.get('role') not in auth.ROLE_LABELS:
                raise ValueError('Vai trò chưa được hỗ trợ; cần chỉnh sửa dữ liệu trước migration.')
            if user.get('status') not in ('ACTIVE', 'LOCKED'):
                raise ValueError('Trạng thái tài khoản không hợp lệ.')
            if not user.get('password_hash', '').startswith(('pbkdf2_sha256$', '$2a$', '$2b$', '$2y$')):
                raise ValueError('Định dạng hash mật khẩu không được hỗ trợ.')
            for key in ('created_at', 'updated_at'):
                value = user.get(key)
                if isinstance(value, datetime):
                    value = value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat()
                elif value:
                    parsed = datetime.fromisoformat(value)
                    value = parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat()
                user[key] = value or auth.now_iso()
            user.setdefault('avatar_url', '')
            user.setdefault('session_version', 0)
            user.setdefault('sessions', [])
            user.pop('reset_token', None)
            if 'reset_token_hash' not in user:
                user.pop('reset_expires', None)
        except (ValueError, TypeError) as exc:
            errors.append(f"ID {user['_id']}: {exc}")
    for key in ('username_key', 'email_key'):
        seen = set()
        for user in output:
            value = user.get(key)
            if value and value in seen:
                errors.append(f"Trùng {key}; cần xử lý trước khi tiếp tục.")
            seen.add(value)
    return output, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--bootstrap', action='store_true')
    parser.add_argument('--cleanup-avatars', action='store_true')
    args = parser.parse_args()
    store = get_store()
    users = store.snapshot()
    proposed, errors = normalized(users)
    print(f"Tài khoản: {len(users)}; thiếu email: {sum(not u.get('email') for u in users)}")
    print('Thời gian cũ không có múi giờ được giả định UTC; kiểm tra trước khi --apply.')
    if errors:
        print('\n'.join(errors))
        return 1
    if args.apply:
        def migrate(current, state):
            migrated, conflicts = normalized(current)
            if conflicts:
                raise ValueError('\n'.join(conflicts))
            current[:] = migrated
        store.run(migrate)
        store.ensure_indexes()
        print('Đã migration và tạo index. Hash cũ được chuyển khi đăng nhập hợp lệ.')
    if args.bootstrap:
        username = os.getenv('ADMIN_USERNAME') or input('Admin username: ')
        email = os.getenv('ADMIN_EMAIL', '')
        fields = auth.profile_fields(username, email, os.getenv('ADMIN_FULLNAME', 'Quản trị viên'), True)
        password = os.getenv('ADMIN_PASSWORD') or getpass.getpass('Admin password: ')
        hashed = auth.hash_password(password)
        def bootstrap(current, state):
            if state.get('bootstrapped') or any(u.get('role') == auth.ROLE_ADMIN for u in current):
                raise ValueError('Đã có admin hoặc đã bootstrap; không tự tạo lại tài khoản.')
            auth.unique(current, fields)
            current.append(auth.new_user(fields, hashed, auth.ROLE_ADMIN,
                                         os.getenv('ADMIN_USER_CODE', ''), os.getenv('ADMIN_BRANCH', '')))
            state['bootstrapped'] = True
        store.run(bootstrap)
        print('Đã tạo admin. Không thay đổi mật khẩu tài khoản hiện hữu.')
    if args.cleanup_avatars:
        print(auth.cleanup_avatars())
    if not (args.apply or args.bootstrap or args.cleanup_avatars):
        print('Chỉ kiểm tra; chưa ghi dữ liệu. Dùng --apply để migration.')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as exc:
        # Avoid printing MongoDB errors containing deployment details.
        print(str(exc) if isinstance(exc, ValueError) else 'Không thể truy cập hoặc cập nhật kho tài khoản.')
        sys.exit(1)
