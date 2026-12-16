import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from core import auth, consultation_service, email_service, mongo_connector
from core.user_repository import get_storage_mode

ROOT = Path(__file__).resolve().parents[1]


def _clean_auto_env(root: Path) -> dict:
    """Build an isolated environment dict with AUTH_BACKEND/EMAIL_BACKEND/MONGO_* unset."""
    env = dict(os.environ)
    for key in (
        'AUTH_BACKEND',
        'EMAIL_BACKEND',
        'APP_ENV',
        'AUTH_AUTO_SEED',
        'MONGO_URI',
        'MONGO_USER',
        'MONGO_PASS',
        'MONGO_HOST',
        'MONGO_DB_NAME',
        'SMTP_HOST',
        'SMTP_PORT',
        'SMTP_USERNAME',
        'SMTP_PASSWORD',
        'SMTP_FROM',
        'ADMIN_USERNAME',
        'ADMIN_PASSWORD',
        'ADMIN_EMAIL',
        'ADMIN_FULLNAME',
    ):
        env.pop(key, None)
    env.update({
        'AUTH_SQLITE_PATH': str(root / 'accounts.sqlite3'),
        'CONSULTATION_DB_PATH': str(root / 'consultations.sqlite3'),
        'EMAIL_OUTBOX_DIR': str(root / 'mail_outbox'),
        'AVATAR_DIR': str(root / 'avatars'),
        'APP_BASE_URL': 'http://localhost:8501',
    })
    return env


class _IsolatedEnvMixin:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        mongo_connector._availability_cache.clear()
        self.env = patch.dict(os.environ, _clean_auto_env(self.root), clear=True)
        self.env.start()
        salt = auth.bcrypt.gensalt
        self.cost = patch.object(auth.bcrypt, 'gensalt', side_effect=lambda rounds=12: salt(rounds=4))
        self.cost.start()
        st.cache_data.clear()

    def tearDown(self):
        st.cache_data.clear()
        self.cost.stop()
        self.env.stop()
        mongo_connector._availability_cache.clear()
        self.temp.cleanup()


class DefaultAccountsAndAutoBackendTest(_IsolatedEnvMixin, unittest.TestCase):
    def test_ensure_default_accounts_seeds_once_and_preserves_changed_passwords(self):
        self.assertNotIn('AUTH_BACKEND', os.environ)
        self.assertEqual(get_storage_mode(), 'sqlite')

        first = auth.ensure_default_accounts()
        self.assertTrue(first['success'])
        self.assertTrue(first['seeded'])
        self.assertEqual(first['count'], 4)

        second = auth.ensure_default_accounts()
        self.assertTrue(second['success'])
        self.assertFalse(second['seeded'])
        self.assertEqual(second['count'], 4)

        expected = [
            ('admin', 'Admin@123', 'ADMIN'),
            ('manager', 'Manager@123', 'MANAGER'),
            ('gdv', 'Gdv@1234', 'GDV'),
            ('user', 'User@1234', 'USER'),
        ]
        sessions = {}
        for username, password, expected_role in expected:
            res = auth.authenticate_user(username, password)
            self.assertTrue(res['success'], msg=f'{username} failed login: {res}')
            self.assertEqual(res['user']['role'], expected_role)
            sessions[username] = res['user']

        self.assertTrue(auth.change_password(sessions['admin'], 'Admin@123', 'NewAdmin@456')['success'])
        third = auth.ensure_default_accounts()
        self.assertTrue(third['success'])
        self.assertFalse(third['seeded'])
        self.assertFalse(auth.authenticate_user('admin', 'Admin@123')['success'])
        self.assertTrue(auth.authenticate_user('admin', 'NewAdmin@456')['success'])

    def test_lazy_seeding_on_first_login_without_explicit_seed(self):
        res = auth.authenticate_user('gdv', 'Gdv@1234')
        self.assertTrue(res['success'])
        self.assertEqual(res['user']['role'], 'GDV')

    def test_invalid_auth_backend_fails_closed(self):
        with patch.dict(os.environ, {'AUTH_BACKEND': 'invalid_mode'}):
            res = auth.ensure_default_accounts()
            self.assertFalse(res['success'])


class EmailServiceOutboxTest(_IsolatedEnvMixin, unittest.TestCase):
    def test_local_demo_outbox_and_reset_link_modes(self):
        self.assertTrue(email_service.is_local_demo_outbox())
        self.assertIsNone(email_service.get_latest_demo_reset_link('user@rinrec.local'))

        auth.ensure_default_accounts()
        forgot = auth.forgot_password('user@rinrec.local')
        self.assertTrue(forgot['success'])

        info = email_service.get_latest_demo_reset_link('USER@RINREC.LOCAL')
        self.assertIsNotNone(info)
        self.assertIn('reset_token=', info['link'])
        self.assertTrue(Path(info['eml_path']).is_file())

        reset = auth.reset_password(info['token'], 'ChangedUser@123')
        self.assertTrue(reset['success'])
        self.assertTrue(auth.authenticate_user('user', 'ChangedUser@123')['success'])

        with patch.dict(os.environ, {'APP_ENV': 'production'}):
            self.assertFalse(email_service.is_local_demo_outbox())
            self.assertIsNone(email_service.get_latest_demo_reset_link('user@rinrec.local'))

        with patch.dict(os.environ, {'SMTP_HOST': 'smtp.example.test', 'SMTP_FROM': 'noreply@example.test'}):
            self.assertFalse(email_service.is_local_demo_outbox())
            self.assertIsNone(email_service.get_latest_demo_reset_link('user@rinrec.local'))


class ConsultationServiceTest(_IsolatedEnvMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        auth.ensure_default_accounts()
        self.gdv = auth.authenticate_user('gdv', 'Gdv@1234')['user']
        self.manager = auth.authenticate_user('manager', 'Manager@123')['user']
        self.user = auth.authenticate_user('user', 'User@1234')['user']

    def test_rejects_unauthenticated_and_user_role(self):
        self.assertFalse(
            consultation_service.log_consultation(
                None, 'CUST_0001', 'Khach A', 'MASS', 'The Tin Dung', 'The', '90%',
                consultation_service.ACTION_OPEN_APP
            )['success']
        )
        self.assertFalse(
            consultation_service.log_consultation(
                {'id': self.gdv['id'], 'role': 'GDV', 'session_token': 'forged'},
                'CUST_0001', 'Khach A', 'MASS', 'The Tin Dung', 'The', '90%',
                consultation_service.ACTION_OPEN_APP
            )['success']
        )
        user_res = consultation_service.log_consultation(
            self.user, 'CUST_0001', 'Khach A', 'MASS', 'The Tin Dung', 'The', '90%',
            consultation_service.ACTION_OPEN_APP
        )
        self.assertFalse(user_res['success'])

    def test_persists_actions_validates_note_and_computes_kpi(self):
        empty_note = consultation_service.log_consultation(
            self.gdv, 'CUST_0001', 'Nguyen Van A', 'DIAMOND', 'Goi Diamond', 'Phan khuc', '98%',
            consultation_service.ACTION_SAVE_NOTE, note='   '
        )
        self.assertFalse(empty_note['success'])

        r1 = consultation_service.log_consultation(
            self.gdv, 'cust_0001', 'Nguyen Van A', 'DIAMOND', 'Goi Diamond', 'Phan khuc', '98%',
            consultation_service.ACTION_OPEN_APP
        )
        r2 = consultation_service.log_consultation(
            self.gdv, 'CUST_0001', 'Nguyen Van A', 'DIAMOND', 'The Travel', 'The', '95%',
            consultation_service.ACTION_SEND_APP
        )
        r3 = consultation_service.log_consultation(
            self.manager, 'CUST_0002', 'Tran Thi B', 'PRIME', 'Tiet Kiem', 'Tiet kiem', '91%',
            consultation_service.ACTION_SAVE_NOTE, note='KH hen cuoi tuan mo so'
        )
        self.assertTrue(r1['success'])
        self.assertTrue(r2['success'])
        self.assertTrue(r3['success'])

        c1_logs = consultation_service.get_customer_consultations('CUST_0001')
        self.assertEqual(len(c1_logs), 2)
        self.assertEqual(c1_logs[0]['action_type'], consultation_service.ACTION_SEND_APP)
        self.assertEqual(c1_logs[1]['action_type'], consultation_service.ACTION_OPEN_APP)

        recent_all = consultation_service.get_recent_consultations(limit=10)
        self.assertEqual(len(recent_all), 3)
        self.assertEqual(recent_all[0]['cif_number'], 'CUST_0002')
        self.assertEqual(recent_all[0]['note'], 'KH hen cuoi tuan mo so')

        only_open = consultation_service.get_recent_consultations(
            limit=10, action_type=consultation_service.ACTION_OPEN_APP
        )
        self.assertEqual(len(only_open), 1)
        self.assertEqual(only_open[0]['cif_number'], 'CUST_0001')

        ph_df = pd.DataFrame({'reviewerID': ['CUST_0001', 'CUST_0001', 'CUST_0002', 'CUST_0003']})
        rc_df = pd.DataFrame({'match_score': ['98%', '95%', '91%']})
        kpi = consultation_service.get_kpi_summary(ph_df, rc_df, enrolled_faces_count=2)
        self.assertEqual(kpi['total_customers'], 3)
        self.assertEqual(kpi['enrolled_ekyc_count'], 2)
        self.assertEqual(kpi['total_opportunities'], 3)
        self.assertEqual(kpi['avg_match_score'], 94.7)
        self.assertEqual(kpi['total_consultations'], 3)
        self.assertEqual(kpi['opened_applications'], 1)
        self.assertEqual(kpi['sent_to_app'], 1)
        self.assertEqual(kpi['saved_notes'], 1)
        self.assertEqual(kpi['conversion_rate'], 33.3)

        empty_kpi = consultation_service.get_kpi_summary(pd.DataFrame(), pd.DataFrame(), enrolled_faces_count=0)
        self.assertEqual(empty_kpi['total_customers'], 0)
        self.assertEqual(empty_kpi['total_opportunities'], 0)
        self.assertEqual(empty_kpi['avg_match_score'], 0.0)


class EndToEndConsultationUITest(_IsolatedEnvMixin, unittest.TestCase):
    def test_admin_login_tabs_single_logout_and_consultation_button(self):
        app = AppTest.from_file(str(ROOT / 'Product_Demo/demo_web.py')).run(timeout=30)
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, 'RinRec · Tài khoản')
        self.assertTrue(any('Tài khoản dùng thử mặc định' in e.label for e in app.expander))

        app.text_input[0].set_value('admin')
        app.text_input[1].set_value('Admin@123')
        next(b for b in app.button if b.label == 'Đăng nhập').click().run(timeout=30)
        self.assertFalse(app.exception)

        workspace_tabs = [
            t for t in app.tabs
            if any(k in t.label for k in ('Hồ Sơ', 'Báo Cáo', 'Danh Mục', 'Quản Lý Người Dùng'))
        ]
        self.assertEqual(len(workspace_tabs), 4)

        sidebar_logouts = [b for b in app.sidebar.button if b.label == 'Đăng xuất']
        all_logouts = [b for b in app.button if b.label == 'Đăng xuất']
        self.assertEqual(len(sidebar_logouts), 1)
        self.assertEqual(len(all_logouts), 1)

        open_cust_btn = next(b for b in app.button if b.label == 'Mở Hồ Sơ & Tư Vấn')
        open_cust_btn.click().run(timeout=30)
        self.assertFalse(app.exception)

        selected_cif = app.session_state['selected_cif']
        self.assertTrue(selected_cif)

        next(b for b in app.button if b.label == 'Mở Hồ Sơ #1').click().run(timeout=30)
        self.assertFalse(app.exception)

        logs = consultation_service.get_customer_consultations(selected_cif)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]['action_type'], consultation_service.ACTION_OPEN_APP)
        self.assertEqual(logs[0]['staff_username'], 'admin')

        note_input = next(t for t in app.text_input if t.label == 'Nội dung ghi chú phản hồi khách hàng')
        note_input.set_value('KH quan tam goi uu dai')
        next(b for b in app.button if b.label == 'Lưu Ghi Chú #1').click().run(timeout=30)
        self.assertFalse(app.exception)

        logs = consultation_service.get_customer_consultations(selected_cif)
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs[0]['action_type'], consultation_service.ACTION_SAVE_NOTE)
        self.assertEqual(logs[0]['note'], 'KH quan tam goi uu dai')

    def test_user_role_settings_and_readonly_catalog_without_purchase_history(self):
        real_read_csv = pd.read_csv

        def guarded_read_csv(filepath_or_buffer, *args, **kwargs):
            if 'purchase_history' in str(filepath_or_buffer):
                raise AssertionError('USER role must never load purchase_history.csv')
            return real_read_csv(filepath_or_buffer, *args, **kwargs)

        def guarded_mongo_df(collection_name, *args, **kwargs):
            if collection_name == 'purchase_history':
                raise AssertionError('USER role must never load purchase_history from MongoDB')
            return pd.DataFrame()

        with patch('core.mongo_connector.get_collection_df', side_effect=guarded_mongo_df), \
                patch('pandas.read_csv', side_effect=guarded_read_csv):
            app = AppTest.from_file(str(ROOT / 'Product_Demo/demo_web.py')).run(timeout=20)
            self.assertFalse(app.exception)

            app.text_input[0].set_value('user')
            app.text_input[1].set_value('User@1234')
            next(b for b in app.button if b.label == 'Đăng nhập').click().run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, 'Cài đặt cá nhân')

            nav_radio = next(r for r in app.sidebar.radio if r.label == 'Điều hướng')
            self.assertEqual(list(nav_radio.options), ['Cài đặt cá nhân', 'Danh mục sản phẩm'])
            nav_radio.set_value('Danh mục sản phẩm').run(timeout=20)
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, 'Danh mục sản phẩm')
            self.assertFalse(any('Mở Hồ Sơ #1' in b.label for b in app.button))

    def test_forgot_password_local_demo_reset_flow_end_to_end(self):
        app = AppTest.from_file(str(ROOT / 'Product_Demo/demo_web.py')).run(timeout=20)
        self.assertFalse(app.exception)

        forgot_email = next(t for t in app.text_input if t.label == 'Email đã đăng ký')
        forgot_email.set_value('user@rinrec.local')
        next(b for b in app.button if b.label == 'Gửi liên kết đặt lại mật khẩu').click().run(timeout=20)
        self.assertFalse(app.exception)

        demo_btn = next(b for b in app.button if b.label == 'Mở liên kết đặt lại mật khẩu (Local Demo)')
        demo_btn.click().run(timeout=20)
        self.assertFalse(app.exception)
        self.assertTrue(app.query_params['reset_token'])

        next(t for t in app.text_input if t.label == 'Mật khẩu mới').set_value('ResetFlow@123')
        next(t for t in app.text_input if t.label == 'Nhập lại mật khẩu mới').set_value('ResetFlow@123')
        next(b for b in app.button if b.label == 'Đặt lại mật khẩu').click().run(timeout=20)
        self.assertFalse(app.exception)
        self.assertNotIn('reset_token', app.query_params)
        self.assertTrue(auth.authenticate_user('user', 'ResetFlow@123')['success'])


if __name__ == '__main__':
    unittest.main()
