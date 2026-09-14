import base64
import math
import streamlit as st
from core import auth
from core.avatar_service import avatar_path
from Product_Demo.views.auth_views import show_result


def render_admin_users(actor):
    st.subheader('Quản lý người dùng')
    search = st.text_input('Tìm theo tên, username hoặc email', key='admin_search')
    if st.session_state.get('last_admin_search') != search:
        st.session_state['admin_page'] = 1
        st.session_state['last_admin_search'] = search
    page = int(st.number_input('Trang', min_value=1, step=1, key='admin_page'))
    result = auth.list_users(actor, search, page, 10)
    if not result['success']:
        st.error(result['message'])
        return
    st.caption(f"{result['total']} tài khoản · Trang {page}/{max(1, math.ceil(result['total'] / 10))}")
    rows = result['users']
    display = []
    for user in rows:
        image = None
        path = avatar_path(user.get('avatar_url'))
        if path and path.is_file():
            image = 'data:image/png;base64,' + base64.b64encode(path.read_bytes()).decode()
        display.append({'Ảnh': image, 'Tên đăng nhập': user['username'], 'Tên': user['full_name'],
                        'Email': user['email'], 'Quyền': auth.ROLE_LABELS.get(user['role'], user['role']),
                        'Trạng thái': user['status']})
    if display:
        st.dataframe(display, hide_index=True, use_container_width=True,
                     column_config={'Ảnh': st.column_config.ImageColumn('Avatar')})
    with st.expander('Thêm tài khoản'):
        with st.form('admin_create'):
            username = st.text_input('Tên đăng nhập')
            name = st.text_input('Tên hiển thị')
            email = st.text_input('Email')
            password = st.text_input('Mật khẩu khởi tạo', type='password')
            role = st.selectbox('Quyền', list(auth.ROLE_LABELS), format_func=auth.ROLE_LABELS.get)
            code = st.text_input('Mã nhân viên')
            branch = st.text_input('Chi nhánh')
            if st.form_submit_button('Tạo tài khoản'):
                show_result(auth.create_user(actor, username, email, password, name, role, code, branch), rerun=True)
    if not rows:
        st.info('Không có tài khoản ở trang này.')
        return
    selected = st.selectbox('Chọn tài khoản trong trang để sửa', [u['id'] for u in rows],
                           format_func=lambda value: next(u['username'] for u in rows if u['id'] == value))
    target = next(u for u in rows if u['id'] == selected)
    with st.form('admin_edit_' + selected):
        username = st.text_input('Tên đăng nhập', value=target['username'])
        name = st.text_input('Tên hiển thị', value=target.get('full_name') or '')
        email = st.text_input('Email', value=target.get('email') or '')
        branch = st.text_input('Chi nhánh', value=target.get('branch') or '')
        code = st.text_input('Mã nhân viên', value=target.get('user_code') or '')
        if st.form_submit_button('Lưu hồ sơ'):
            show_result(auth.update_profile(actor, username, email, name, selected, branch, code), rerun=True)
    with st.form('admin_access_' + selected):
        roles = list(auth.ROLE_LABELS)
        role = st.selectbox('Quyền', roles, index=roles.index(target['role']) if target['role'] in roles else 0,
                            format_func=auth.ROLE_LABELS.get)
        status = st.selectbox('Trạng thái', ['ACTIVE', 'LOCKED'], index=0 if target['status'] == 'ACTIVE' else 1)
        if st.form_submit_button('Cập nhật quyền / trạng thái'):
            show_result(auth.update_user_access(actor, selected, role, status), rerun=True)
    with st.form('admin_password_' + selected):
        password = st.text_input('Mật khẩu mới', type='password')
        if st.form_submit_button('Đặt lại mật khẩu'):
            show_result(auth.reset_user_password(actor, selected, password), rerun=True)
    with st.expander('Xóa tài khoản'):
        st.write(f"Xóa vĩnh viễn tài khoản {target['username']} và avatar liên quan.")
        confirmation = st.text_input('Nhập chính xác tên đăng nhập để xác nhận', key='delete_' + selected)
        if st.button('Xóa tài khoản', disabled=confirmation != target['username'], key='delete_button_' + selected):
            show_result(auth.delete_user(actor, selected), rerun=True)
