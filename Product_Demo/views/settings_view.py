import base64
from html import escape
import streamlit as st
from core import auth
from core.avatar_service import avatar_path, preview_avatar
from Product_Demo.views.auth_views import show_result


def _render_html(html_str: str):
    if hasattr(st, 'html'):
        st.html(html_str)
    else:
        st.markdown(html_str, unsafe_allow_html=True)


def render_settings(actor):
    st.title('Cài đặt cá nhân')

    path = avatar_path(actor.get('avatar_url'))
    has_avatar = bool(path and path.is_file())
    full_name = escape(actor.get('full_name') or actor.get('username') or 'Người dùng')
    username_val = escape(actor.get('username') or '')
    role_code = actor.get('role') or auth.ROLE_USER
    role_label = escape(auth.ROLE_LABELS.get(role_code, role_code))
    role_badge = auth.ROLE_BADGE_CLASSES.get(role_code, 'badge-mass')
    user_code = escape(actor.get('user_code') or 'Chưa cấp')
    branch_raw = actor.get('branch') or ''
    branch_display = escape(branch_raw if branch_raw else 'Hồ sơ cá nhân')

    if has_avatar:
        b64 = base64.b64encode(path.read_bytes()).decode()
        avatar_html = f'<img src="data:image/png;base64,{b64}" class="sidebar-avatar-img" style="width:64px;height:64px;" alt="Avatar">'
    else:
        initials = escape((actor.get('full_name') or actor.get('username') or 'U')[:2].upper())
        avatar_html = (
            '<div style="width:64px;height:64px;border-radius:50%;background:#043873;'
            'color:#FFFFFF;display:flex;align-items:center;justify-content:center;'
            f'font-weight:800;font-size:1.25rem;flex-shrink:0;">{initials}</div>'
        )

    _render_html(f"""
    <div class="settings-profile-card">
        {avatar_html}
        <div style="flex:1;min-width:200px;">
            <div style="font-size:1.2rem;font-weight:800;color:#043873;">{full_name}</div>
            <div style="font-size:0.86rem;color:#526981;margin-top:2px;">
                Tên đăng nhập: <code>{username_val}</code> &nbsp;|&nbsp; Mã: <b>{user_code}</b> &nbsp;|&nbsp; Đơn vị: <b>{branch_display}</b>
            </div>
            <div style="margin-top:8px;">
                <span class="{role_badge}">{role_label}</span>
            </div>
        </div>
    </div>
    """)

    col_left, col_right = st.columns([1.25, 1], gap='large')

    with col_left:
        st.subheader('Thông tin hồ sơ')
        with st.form('profile_form'):
            username = st.text_input('Tên đăng nhập', value=actor['username'])
            name = st.text_input('Tên hiển thị', value=actor.get('full_name') or '')
            email = st.text_input('Email', value=actor.get('email') or '')
            info_c1, info_c2 = st.columns(2)
            with info_c1:
                st.text_input('Vai trò hệ thống', value=auth.ROLE_LABELS.get(role_code, role_code), disabled=True)
            with info_c2:
                st.text_input('Mã tài khoản', value=actor.get('user_code') or 'Chưa gán', disabled=True)
            if branch_raw:
                st.text_input('Chi nhánh / Đơn vị', value=branch_raw, disabled=True)
            if st.form_submit_button('Lưu thông tin', type='primary'):
                show_result(auth.update_profile(actor, username, email, name), rerun=True)

        st.subheader('Đổi mật khẩu')
        with st.form('change_password_form'):
            old = st.text_input('Mật khẩu hiện tại', type='password')
            new = st.text_input('Mật khẩu mới', type='password')
            confirm = st.text_input('Nhập lại mật khẩu mới', type='password')
            st.caption('Mật khẩu từ 8 ký tự, tối đa 72 byte UTF-8.')
            if st.form_submit_button('Đổi mật khẩu'):
                if new != confirm:
                    st.error('Mật khẩu nhập lại không khớp.')
                else:
                    result = auth.change_password(actor, old, new)
                    if result['success']:
                        st.session_state.clear()
                        st.query_params.clear()
                    show_result(result, rerun=result['success'])

    with col_right:
        st.subheader('Ảnh đại diện')
        if has_avatar:
            st.image(str(path), width=128)
        else:
            st.info('Chưa có ảnh đại diện. Bạn có thể tải ảnh JPEG/PNG lên bên dưới.')
        upload = st.file_uploader('Chọn ảnh JPEG/PNG (tối đa 2 MB)', type=['jpg', 'jpeg', 'png'], key='account_avatar')
        if upload:
            try:
                st.image(preview_avatar(upload.getvalue()), caption='Xem trước', width=160)
                if st.button('Lưu ảnh đại diện', type='primary'):
                    show_result(auth.set_avatar(actor, upload.getvalue()), rerun=True)
            except ValueError as exc:
                st.error(str(exc))
