import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
from core import auth
from core.user_repository import AccountStore

ROOT = Path(__file__).resolve().parents[1]


class AccountUITest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'AUTH_BACKEND': 'sqlite',
            'AUTH_SQLITE_PATH': str(Path(self.temp.name) / 'accounts.db'),
            'AVATAR_DIR': str(Path(self.temp.name) / 'avatars')})
        self.env.start()
        self.assertTrue(auth.register_user('alice', 'alice@example.test', 'Password123!', 'Alice')['success'])

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_main_login_user_settings_and_logout(self):
        with patch('core.mongo_connector.get_collection_df', side_effect=AssertionError('USER must not load business data')) as business_data:
            app = AppTest.from_file(str(ROOT / 'Product_Demo/demo_web.py')).run(timeout=20)
            self.assertFalse(app.exception)
            app.text_input[0].set_value('alice@example.test')
            app.text_input[1].set_value('Password123!')
            app.button[0].click().run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, 'Cài đặt cá nhân')
            self.assertFalse(any('Khách Hàng' in x.value for x in app.markdown))
            profile = next(x for x in app.text_input if x.label == 'Tên hiển thị')
            profile.set_value('Alice Updated')
            next(x for x in app.button if x.label == 'Lưu thông tin').click().run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(auth.validate_session(app.session_state['authenticated_user'])['user']['full_name'], 'Alice Updated')
            next(x for x in app.button if x.label == 'Đăng xuất').click().run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, 'RinRec · Tài khoản')
            business_data.assert_not_called()

    def test_staff_workspace_tabs(self):
        store = AccountStore(os.environ['AUTH_SQLITE_PATH'])
        fake_face = types.ModuleType('face_engine')
        fake_face.get_face_engine = lambda: None
        fake_face.get_session_manager = lambda: None
        with patch.dict('sys.modules', {'face_engine': fake_face}), patch(
                'core.mongo_connector.get_collection_df', return_value=pd.DataFrame()):
            for role, count in [('GDV', 2), ('MANAGER', 3), ('ADMIN', 4)]:
                with self.subTest(role=role):
                    store.run(lambda users, state: users[0].update(role=role))
                    actor = auth.authenticate_user('alice', 'Password123!')['user']
                    app = AppTest.from_file(str(ROOT / 'Product_Demo/demo_web.py'))
                    app.session_state['authenticated_user'] = actor
                    app.run(timeout=30)
                    self.assertFalse(app.exception)
                    # The first tabs are the role-dependent workspace tabs.
                    self.assertEqual(len([t for t in app.tabs if 'Hồ Sơ' in t.label or 'Danh Mục' in t.label
                                          or 'Báo Cáo' in t.label or 'Quản Lý Người Dùng' in t.label]), count)

    def test_reset_link_form(self):
        with patch.dict(os.environ, {'APP_ENV': 'development', 'EMAIL_BACKEND': 'outbox'}), patch(
                'core.email_service.send_reset_email') as sender:
            auth.forgot_password('alice@example.test')
            token = sender.call_args.args[1]
        app = AppTest.from_file(str(ROOT / 'Product_Demo/demo_web.py'))
        app.query_params['reset_token'] = token
        app.run(timeout=20)
        self.assertFalse(app.exception)
        app.text_input[0].set_value('Changed123!')
        app.text_input[1].set_value('Changed123!')
        next(x for x in app.button if x.label == 'Đặt lại mật khẩu').click().run(timeout=20)
        self.assertFalse(app.exception)
        self.assertNotIn('reset_token', app.query_params)
        self.assertTrue(auth.authenticate_user('alice', 'Changed123!')['success'])

    def test_admin_view_create_search_and_permission_failure(self):
        store = AccountStore(os.environ['AUTH_SQLITE_PATH'])
        admin = auth.new_user(auth.profile_fields('admin', 'admin@example.test', 'Admin'),
                              auth.hash_password('Password123!'), 'ADMIN')
        store.run(lambda users, state: users.append(admin))
        actor = auth.authenticate_user('admin', 'Password123!')['user']
        app = AppTest.from_string('''
import streamlit as st
from Product_Demo.views.admin_users_view import render_admin_users
render_admin_users(st.session_state.actor)
''')
        app.session_state['actor'] = actor
        app.run(timeout=20)
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 2)
        next(x for x in app.text_input if x.label == 'Tìm theo tên, username hoặc email').set_value('alice').run(timeout=20)
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 1)
        inputs = [x for x in app.text_input if x.label == 'Tên đăng nhập']
        inputs[0].set_value('newuser')
        next(x for x in app.text_input if x.label == 'Tên hiển thị').set_value('New User')
        next(x for x in app.text_input if x.label == 'Email').set_value('new@example.test')
        next(x for x in app.text_input if x.label == 'Mật khẩu khởi tạo').set_value('Password123!')
        next(x for x in app.button if x.label == 'Tạo tài khoản').click().run(timeout=20)
        self.assertFalse(app.exception)
        self.assertTrue(auth.authenticate_user('newuser', 'Password123!')['success'])
        app.session_state['actor'] = auth.authenticate_user('alice', 'Password123!')['user']
        app.run(timeout=20)
        self.assertFalse(app.exception)
        self.assertTrue(app.error)
        self.assertFalse(app.dataframe)


if __name__ == '__main__':
    unittest.main()
