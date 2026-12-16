import base64
import math
from html import escape
import streamlit as st
from core import auth
from core.avatar_service import avatar_path
from Product_Demo.views.auth_views import show_result


def _render_html(html_str: str):
    if hasattr(st, 'html'):
        st.html(html_str)
    else:
        st.markdown(html_str, unsafe_allow_html=True)


def render_admin_users(actor):
    st.subheader('Quản lý người dùng')

    col_search, col_page = st.columns([3, 1])
    with col_search:
        search = st.text_input('Tìm theo tên, username hoặc email', key='admin_search')
    if st.session_state.get('last_admin_search') != search:
        st.session_state['admin_page'] = 1
        st.session_state['last_admin_search'] = search
    with col_page:
        page = int(st.number_input('Trang', min_value=1, step=1, key='admin_page'))

    result = auth.list_users(actor, search, page, 10)
    if not result['success']:
        st.error(result['message'])
        return

    rows = result['users']
    sys_res = auth.list_users(actor, '', 1, 1000) if search or page > 1 or result['total'] > 10 else result
    sys_users = sys_res.get('users', rows) if sys_res.get('success') else rows
    total_sys = sys_res.get('total', result['total']) if sys_res.get('success') else result['total']
    active_on_page = sum(1 for u in rows if u.get('status') == 'ACTIVE')
    locked_count = sum(1 for u in sys_users if u.get('status') == 'LOCKED')
    admin_count = sum(1 for u in sys_users if u.get('role') == auth.ROLE_ADMIN)

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        _render_html(f"""
        <div class="metric-card">
            <div class="metric-label">Tổng Tài Khoản Hệ Thống</div>
            <div class="metric-value">{total_sys}</div>
            <div class="metric-note">Khớp bộ lọc: {result['total']}</div>
        </div>
        """)
    with m2:
        _render_html(f"""
        <div class="metric-card">
            <div class="metric-label">Hoạt Động Trên Trang</div>
            <div class="metric-value">{active_on_page}</div>
            <div class="metric-note">Hiển thị {len(rows)} tài khoản</div>
        </div>
        """)
    with m3:
        _render_html(f"""
        <div class="metric-card">
            <div class="metric-label">Tài Khoản Đang Khóa</div>
            <div class="metric-value">{locked_count}</div>
            <div class="metric-note">Trạng thái LOCKED</div>
        </div>
        """)
    with m4:
        _render_html(f"""
        <div class="metric-card">
            <div class="metric-label">Quản Trị Viên (Admin)</div>
            <div class="metric-value">{admin_count}</div>
            <div class="metric-note">Toàn quyền RBAC</div>
        </div>
        """)

    st.caption(f"{result['total']} tài khoản · Trang {page}/{max(1, math.ceil(result['total'] / 10))}")
    display = []
    for user in rows:
        image = None
        path = avatar_path(user.get('avatar_url'))
        if path and path.is_file():
            image = 'data:image/png;base64,' + base64.b64encode(path.read_bytes()).decode()
        display.append({
            'Ảnh': image,
            'Tên đăng nhập': user['username'],
            'Tên': user['full_name'],
            'Email': user['email'],
            'Mã NV': user.get('user_code') or '-',
            'Chi nhánh': user.get('branch') or '-',
            'Quyền': auth.ROLE_LABELS.get(user['role'], user['role']),
            'Trạng thái': user['status'],
        })
    if display:
        st.dataframe(display, hide_index=True, use_container_width=True,
                     column_config={'Ảnh': st.column_config.ImageColumn('Avatar')})

    with st.expander('Thêm tài khoản'):
        with st.form('admin_create'):
            c1, c2 = st.columns(2)
            with c1:
                username = st.text_input('Tên đăng nhập')
                name = st.text_input('Tên hiển thị')
                email = st.text_input('Email')
                password = st.text_input('Mật khẩu khởi tạo', type='password')
            with c2:
                role = st.selectbox('Quyền', list(auth.ROLE_LABELS), format_func=auth.ROLE_LABELS.get)
                code = st.text_input('Mã nhân viên')
                branch = st.text_input('Chi nhánh')
            if st.form_submit_button('Tạo tài khoản', type='primary'):
                show_result(auth.create_user(actor, username, email, password, name, role, code, branch), rerun=True)

    if not rows:
        st.info('Không có tài khoản ở trang này.')
        return

    st.markdown('#### Tác nghiệp quản trị tài khoản')
    selected = st.selectbox('Chọn tài khoản trong trang để sửa', [u['id'] for u in rows],
                           format_func=lambda value: next(u['username'] for u in rows if u['id'] == value))
    target = next(u for u in rows if u['id'] == selected)

    target_name = escape(target.get('full_name') or target['username'])
    target_username = escape(target['username'])
    target_role = escape(auth.ROLE_LABELS.get(target['role'], target['role']))
    target_badge = auth.ROLE_BADGE_CLASSES.get(target['role'], 'badge-mass')
    target_status = escape(target.get('status') or 'ACTIVE')
    _render_html(f"""
    <div class="auth-card-container" style="padding:0.9rem 1.2rem;margin-bottom:1rem;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;">
            <div>
                <span style="font-weight:800;color:#043873;font-size:1.05rem;">{target_name}</span>
                <span style="color:#526981;font-size:0.86rem;margin-left:8px;">@{target_username}</span>
            </div>
            <div style="display:flex;gap:8px;align-items:center;">
                <span class="{target_badge}">{target_role}</span>
                <span class="badge-channel">{target_status}</span>
            </div>
        </div>
    </div>
    """)

    edit_col1, edit_col2 = st.columns(2, gap='large')
    with edit_col1:
        st.markdown('##### Hồ sơ & đơn vị công tác')
        with st.form('admin_edit_' + selected):
            username = st.text_input('Tên đăng nhập', value=target['username'])
            name = st.text_input('Tên hiển thị', value=target.get('full_name') or '')
            email = st.text_input('Email', value=target.get('email') or '')
            branch = st.text_input('Chi nhánh', value=target.get('branch') or '')
            code = st.text_input('Mã nhân viên', value=target.get('user_code') or '')
            if st.form_submit_button('Lưu hồ sơ'):
                show_result(auth.update_profile(actor, username, email, name, selected, branch, code), rerun=True)

    with edit_col2:
        st.markdown('##### Phân quyền & trạng thái')
        with st.form('admin_access_' + selected):
            roles = list(auth.ROLE_LABELS)
            role = st.selectbox('Quyền', roles, index=roles.index(target['role']) if target['role'] in roles else 0,
                                format_func=auth.ROLE_LABELS.get)
            status = st.selectbox('Trạng thái', ['ACTIVE', 'LOCKED'], index=0 if target['status'] == 'ACTIVE' else 1)
            if st.form_submit_button('Cập nhật quyền / trạng thái'):
                show_result(auth.update_user_access(actor, selected, role, status), rerun=True)

        st.markdown('##### Cấp lại mật khẩu')
        with st.form('admin_password_' + selected):
            password = st.text_input('Mật khẩu mới', type='password')
            if st.form_submit_button('Đặt lại mật khẩu'):
                show_result(auth.reset_user_password(actor, selected, password), rerun=True)

    with st.expander('Xóa tài khoản'):
        st.write(f"Xóa vĩnh viễn tài khoản {target['username']} và avatar liên quan.")
        confirmation = st.text_input('Nhập chính xác tên đăng nhập để xác nhận', key='delete_' + selected)
        if st.button('Xóa tài khoản', disabled=confirmation != target['username'], key='delete_button_' + selected):
            show_result(auth.delete_user(actor, selected), rerun=True)
