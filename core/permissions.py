"""Roles and authorization policies. Actor identity must come from a stored session."""
ROLE_USER = 'USER'
ROLE_TELLER = 'GDV'
ROLE_MANAGER = 'MANAGER'
ROLE_ADMIN = 'ADMIN'
ROLE_LABELS = {ROLE_USER: 'Người dùng', ROLE_TELLER: 'Giao Dịch Viên',
               ROLE_MANAGER: 'Giám Đốc Chi Nhánh', ROLE_ADMIN: 'Quản Trị Viên'}
ROLE_BADGE_CLASSES = {role: 'badge-mass' for role in ROLE_LABELS}
ROLE_BADGE_CLASSES.update({ROLE_MANAGER: 'badge-prime', ROLE_ADMIN: 'badge-diamond'})


def require_admin(user):
    if user.get('role') != ROLE_ADMIN:
        raise ValueError('Bạn không có quyền quản trị tài khoản.')


def protect_last_admin(users, target, role=None, status=None, deleting=False):
    losing = deleting or (role is not None and role != ROLE_ADMIN) or (status is not None and status != 'ACTIVE')
    if target.get('role') == ROLE_ADMIN and target.get('status') == 'ACTIVE' and losing:
        if sum(u.get('role') == ROLE_ADMIN and u.get('status') == 'ACTIVE' for u in users) <= 1:
            raise ValueError('Không thể xóa, khóa hoặc hạ quyền quản trị viên cuối cùng.')
