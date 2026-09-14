import streamlit as st
from core import auth


def show_result(result, rerun=False):
    if result['success']:
        if rerun:
            st.session_state['account_flash'] = result['message']
            st.rerun()
        st.success(result['message'])
    else:
        st.error(result['message'])


def sign_out():
    result = auth.logout_user(st.session_state.get('authenticated_user') or {})
    st.session_state.clear()
    st.query_params.clear()
    st.session_state['account_flash'] = ('Đã đăng xuất.' if result['success'] else
        'Đã đóng phiên trên thiết bị này. Không thể thu hồi phiên trên máy chủ lúc này.')
    st.rerun()


def render_auth():
    st.title('RinRec · Tài khoản')
    if st.session_state.get('account_flash'):
        st.success(st.session_state.pop('account_flash'))
    token = st.query_params.get('reset_token')
    if token:
        st.subheader('Đặt lại mật khẩu')
        with st.form('reset_password'):
            password = st.text_input('Mật khẩu mới', type='password')
            confirm = st.text_input('Nhập lại mật khẩu mới', type='password')
            if st.form_submit_button('Đặt lại mật khẩu'):
                if password != confirm:
                    st.error('Mật khẩu nhập lại không khớp.')
                else:
                    result = auth.reset_password(token, password)
                    if result['success']:
                        st.session_state.clear()
                        st.query_params.clear()
                    show_result(result, rerun=result['success'])
        if st.button('Về đăng nhập'):
            st.query_params.clear()
            st.rerun()
        return
    login, register, forgot = st.tabs(['Đăng nhập', 'Đăng ký', 'Quên mật khẩu'])
    with login:
        with st.form('login_form'):
            identifier = st.text_input('Tên đăng nhập hoặc email')
            password = st.text_input('Mật khẩu', type='password')
            if st.form_submit_button('Đăng nhập', type='primary'):
                result = auth.authenticate_user(identifier, password)
                if result['success']:
                    st.session_state.clear()
                    st.session_state['authenticated_user'] = result['user']
                    st.rerun()
                show_result(result)
    with register:
        st.caption('Tài khoản mới chỉ có quyền quản lý hồ sơ cá nhân.')
        with st.form('register_form'):
            name = st.text_input('Tên hiển thị')
            username = st.text_input('Tên đăng nhập')
            email = st.text_input('Email')
            password = st.text_input('Mật khẩu mới', type='password')
            confirm = st.text_input('Nhập lại mật khẩu', type='password')
            st.caption('Mật khẩu từ 8 ký tự, tối đa 72 byte UTF-8.')
            if st.form_submit_button('Tạo tài khoản'):
                if password != confirm:
                    st.error('Mật khẩu nhập lại không khớp.')
                else:
                    show_result(auth.register_user(username, email, password, name))
    with forgot:
        with st.form('forgot_form'):
            email = st.text_input('Email đã đăng ký')
            if st.form_submit_button('Gửi liên kết đặt lại mật khẩu'):
                show_result(auth.forgot_password(email))
