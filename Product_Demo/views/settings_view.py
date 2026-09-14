import streamlit as st
from core import auth
from core.avatar_service import avatar_path, preview_avatar
from Product_Demo.views.auth_views import show_result


def render_settings(actor):
    st.title('Cài đặt cá nhân')
    path = avatar_path(actor.get('avatar_url'))
    if path and path.is_file():
        st.image(str(path), width=128)
    with st.form('profile_form'):
        username = st.text_input('Tên đăng nhập', value=actor['username'])
        name = st.text_input('Tên hiển thị', value=actor.get('full_name') or '')
        email = st.text_input('Email', value=actor.get('email') or '')
        if st.form_submit_button('Lưu thông tin'):
            show_result(auth.update_profile(actor, username, email, name), rerun=True)
    st.subheader('Ảnh đại diện')
    upload = st.file_uploader('Chọn ảnh JPEG/PNG (tối đa 2 MB)', type=['jpg', 'jpeg', 'png'], key='account_avatar')
    if upload:
        try:
            st.image(preview_avatar(upload.getvalue()), caption='Xem trước', width=160)
            if st.button('Lưu ảnh đại diện'):
                show_result(auth.set_avatar(actor, upload.getvalue()), rerun=True)
        except ValueError as exc:
            st.error(str(exc))
    st.subheader('Đổi mật khẩu')
    with st.form('change_password_form'):
        old = st.text_input('Mật khẩu hiện tại', type='password')
        new = st.text_input('Mật khẩu mới', type='password')
        confirm = st.text_input('Nhập lại mật khẩu mới', type='password')
        if st.form_submit_button('Đổi mật khẩu'):
            if new != confirm:
                st.error('Mật khẩu nhập lại không khớp.')
            else:
                result = auth.change_password(actor, old, new)
                if result['success']:
                    st.session_state.clear()
                    st.query_params.clear()
                show_result(result, rerun=result['success'])
