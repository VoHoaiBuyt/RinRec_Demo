from html import escape
import streamlit as st
from core import auth
from core import email_service
from core.user_repository import get_storage_mode


def _render_html(html_str: str):
    if hasattr(st, 'html'):
        st.html(html_str)
    else:
        st.markdown(html_str, unsafe_allow_html=True)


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


def _storage_badge_html() -> str:
    try:
        mode = get_storage_mode()
    except Exception:
        mode = 'sqlite'
    if mode == 'mongo':
        return '<span class="storage-mode-pill-light">Cơ sở dữ liệu: MongoDB Atlas</span>'
    return '<span class="storage-mode-pill-light">Cơ sở dữ liệu: SQLite Cục Bộ</span>'


def render_auth():
    st.sidebar.empty()
    with st.container():
        st.title('RinRec · Tài khoản')
        _render_html(f"""
    <div class="auth-brand-banner">
        <div>
            <div class="auth-brand-title">VPBank SmartAdvisor 360</div>
            <div class="auth-brand-sub">Cổng xác thực tập trung RBAC &amp; Trợ lý Tư vấn Bán chéo Tài chính Thông minh</div>
        </div>
        <div>{_storage_badge_html()}</div>
    </div>
    """)

        if st.session_state.get('account_flash'):
            st.success(st.session_state.pop('account_flash'))

        token = st.query_params.get('reset_token')
        if token:
            _render_html("""
        <div class="auth-card-container">
            <div style="font-size:1.1rem;font-weight:800;color:#043873;">Khôi phục mật khẩu tài khoản</div>
            <div style="font-size:0.86rem;color:#526981;margin-top:4px;">Nhập mật khẩu mới (từ 8 ký tự, tối đa 72 byte UTF-8) để hoàn tất đặt lại mật khẩu.</div>
        </div>
        """)
            st.subheader('Đặt lại mật khẩu')
            with st.form('reset_password'):
                password = st.text_input('Mật khẩu mới', type='password')
                confirm = st.text_input('Nhập lại mật khẩu mới', type='password')
                if st.form_submit_button('Đặt lại mật khẩu', type='primary'):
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

            if email_service.is_local_demo_outbox():
                with st.expander('Tài khoản dùng thử mặc định (Chế độ Local)'):
                    st.caption('Hệ thống tự động khởi tạo 4 tài khoản mẫu theo từng vai trò khi chạy thử nghiệm cục bộ:')
                    _render_html("""
                <div class="demo-creds-card">
                    <div class="demo-creds-grid">
                        <div class="demo-cred-item">
                            <div><span class="badge-diamond-small">ADMIN</span> <b>Quản Trị Viên</b></div>
                            <div style="margin-top:6px;">User: <code>admin</code> &nbsp;|&nbsp; Pass: <code>Admin@123</code></div>
                        </div>
                        <div class="demo-cred-item">
                            <div><span class="badge-prime-small">MANAGER</span> <b>Giám Đốc Chi Nhánh</b></div>
                            <div style="margin-top:6px;">User: <code>manager</code> &nbsp;|&nbsp; Pass: <code>Manager@123</code></div>
                        </div>
                        <div class="demo-cred-item">
                            <div><span class="badge-mass-small">GDV</span> <b>Giao Dịch Viên</b></div>
                            <div style="margin-top:6px;">User: <code>gdv</code> &nbsp;|&nbsp; Pass: <code>Gdv@1234</code></div>
                        </div>
                        <div class="demo-cred-item">
                            <div><span class="badge-mass-small">USER</span> <b>Người Dùng</b></div>
                            <div style="margin-top:6px;">User: <code>user</code> &nbsp;|&nbsp; Pass: <code>User@1234</code></div>
                        </div>
                    </div>
                </div>
                """)

        with register:
            st.caption('Tài khoản mới chỉ có quyền quản lý hồ sơ cá nhân và xem danh mục sản phẩm công khai.')
            with st.form('register_form'):
                name = st.text_input('Tên hiển thị')
                username = st.text_input('Tên đăng nhập')
                email = st.text_input('Email')
                password = st.text_input('Mật khẩu mới', type='password')
                confirm = st.text_input('Nhập lại mật khẩu', type='password')
                st.caption('Mật khẩu từ 8 ký tự, tối đa 72 byte UTF-8.')
                if st.form_submit_button('Tạo tài khoản', type='primary'):
                    if password != confirm:
                        st.error('Mật khẩu nhập lại không khớp.')
                    else:
                        show_result(auth.register_user(username, email, password, name))

        with forgot:
            st.caption('Nhập email đã đăng ký để nhận liên kết đặt lại mật khẩu (hiệu lực 15 phút).')
            with st.form('forgot_form'):
                email = st.text_input('Email đã đăng ký')
                if st.form_submit_button('Gửi liên kết đặt lại mật khẩu', type='primary'):
                    result = auth.forgot_password(email)
                    if result['success'] and email_service.is_local_demo_outbox():
                        info = email_service.get_latest_demo_reset_link(email)
                        if info:
                            st.session_state['demo_reset_info'] = info
                        else:
                            st.session_state.pop('demo_reset_info', None)
                    else:
                        st.session_state.pop('demo_reset_info', None)
                    show_result(result)

            if email_service.is_local_demo_outbox() and st.session_state.get('demo_reset_info'):
                info = st.session_state['demo_reset_info']
                eml_path_escaped = escape(info.get('eml_path', ''))
                st.info(f"Chế độ Local Demo: Email đặt lại mật khẩu đã được lưu tại `{info['eml_path']}`.")
                _render_html(f"""
            <div class="demo-creds-card" style="margin-bottom:0.75rem;">
                <div style="font-weight:700;color:#043873;">Hộp thư Local Demo (.eml)</div>
                <div style="font-size:0.84rem;color:#334155;margin-top:4px;word-break:break-all;">
                    Tệp: <code>{eml_path_escaped}</code>
                </div>
            </div>
            """)
                if st.button('Mở liên kết đặt lại mật khẩu (Local Demo)', key='btn_open_demo_reset_link', type='primary'):
                    st.session_state.pop('demo_reset_info', None)
                    st.query_params['reset_token'] = info['token']
                    st.rerun()
