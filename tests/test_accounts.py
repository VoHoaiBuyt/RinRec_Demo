import concurrent.futures
import hashlib
import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from core import auth
from core.avatar_service import avatar_path, delete_avatar
from core.user_repository import AccountStore
from scripts.migrate_users import normalized


class AccountsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = AccountStore(str(self.root / 'accounts.db'))
        self.env = patch.dict(os.environ, {
            'AUTH_BACKEND': 'sqlite', 'AUTH_SQLITE_PATH': str(self.root / 'accounts.db'),
            'AVATAR_DIR': str(self.root / 'avatars'), 'APP_ENV': 'development',
            'EMAIL_BACKEND': 'outbox', 'EMAIL_OUTBOX_DIR': str(self.root / 'mail'),
            'APP_BASE_URL': 'http://localhost:8501',
        })
        self.env.start()
        # Lower cost only in tests; still use real bcrypt, never a fake verifier.
        salt = auth.bcrypt.gensalt
        self.cost = patch.object(auth.bcrypt, 'gensalt', side_effect=lambda rounds=12: salt(rounds=4))
        self.cost.start()
        admin = auth.new_user(auth.profile_fields('admin', 'admin@example.test', 'Admin'),
                              auth.hash_password('Password123!'), auth.ROLE_ADMIN)
        self.store.run(lambda users, state: users.append(admin))
        self.admin = auth.authenticate_user('admin', 'Password123!')['user']
        self.assertTrue(auth.register_user('alice', 'alice@example.test', 'Password123!', 'Alice')['success'])
        self.alice = auth.authenticate_user('alice', 'Password123!')['user']

    def tearDown(self):
        self.cost.stop()
        self.env.stop()
        self.temp.cleanup()

    def test_registration_email_and_unique(self):
        self.assertEqual(self.alice['role'], 'USER')
        self.assertTrue(auth.authenticate_user('ALICE@EXAMPLE.TEST', 'Password123!')['success'])
        self.assertFalse(auth.register_user('ALICE', 'b@example.test', 'Password123!', 'B')['success'])
        self.assertFalse(auth.register_user('bob', 'ALICE@example.test', 'Password123!', 'B')['success'])
        self.assertFalse(auth.register_user('a@b', 'c@example.test', 'Password123!', 'C')['success'])
        user = self.store.snapshot()[1]
        self.assertTrue(user['password_hash'].startswith('$2'))
        self.assertNotIn('password_hash', self.alice)

    def test_concurrent_duplicate_registration(self):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: auth.register_user('bob', 'bob@example.test', 'Password123!', 'Bob'), range(2)))
        self.assertEqual(sum(r['success'] for r in results), 1)

    def test_legacy_password_migration(self):
        salt = b'1234567890123456'
        legacy = 'pbkdf2_sha256$' + salt.hex() + '$' + hashlib.pbkdf2_hmac('sha256', b'oldpwd', salt, 100000).hex()
        self.store.run(lambda users, state: users[1].update(password_hash=legacy))
        self.assertTrue(auth.authenticate_user('alice', 'oldpwd')['success'])
        self.assertTrue(self.store.snapshot()[1]['password_hash'].startswith('$2'))

    def test_cannot_forge_actor_or_edit_other(self):
        fake = {'id': self.admin['id'], 'role': 'ADMIN', 'session_token': 'fake'}
        self.assertFalse(auth.list_users(fake)['success'])
        self.assertFalse(auth.list_users({**self.alice, 'role': 'ADMIN'})['success'])
        self.assertFalse(auth.update_profile(self.alice, 'other', 'other@example.test', 'X', self.admin['id'])['success'])
        self.assertFalse(auth.create_user(self.alice, 'other', 'other@example.test', 'Password123!', 'X', 'ADMIN')['success'])
        self.assertFalse(auth.delete_user(self.alice, self.admin['id'])['success'])
        self.assertFalse(auth.reset_user_password(self.alice, self.admin['id'], 'Another123!')['success'])
        self.assertFalse(auth.update_user_access(self.alice, self.admin['id'], 'USER', 'ACTIVE')['success'])

    def test_last_admin_protection(self):
        self.assertFalse(auth.delete_user(self.admin, self.admin['id'])['success'])
        self.assertFalse(auth.update_user_access(self.admin, self.admin['id'], 'USER', 'ACTIVE')['success'])
        self.assertFalse(auth.update_user_access(self.admin, self.admin['id'], 'ADMIN', 'LOCKED')['success'])

    def test_concurrent_admin_demotions(self):
        self.assertTrue(auth.create_user(self.admin, 'admin2', 'admin2@example.test', 'Password123!', 'Second', 'ADMIN')['success'])
        other = auth.authenticate_user('admin2', 'Password123!')['user']
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda actor: auth.update_user_access(actor, actor['id'], 'USER', 'ACTIVE'), [self.admin, other]))
        self.assertEqual(sum(r['success'] for r in results), 1)
        self.assertEqual(sum(u['role'] == 'ADMIN' and u['status'] == 'ACTIVE' for u in self.store.snapshot()), 1)

    def test_password_change_revokes_all_sessions(self):
        second = auth.authenticate_user('alice', 'Password123!')['user']
        self.assertFalse(auth.change_password(self.alice, 'bad', 'Changed123!')['success'])
        self.assertTrue(auth.change_password(self.alice, 'Password123!', 'Changed123!')['success'])
        self.assertFalse(auth.validate_session(self.alice)['success'])
        self.assertFalse(auth.validate_session(second)['success'])
        self.assertTrue(auth.authenticate_user('alice', 'Changed123!')['success'])

    def test_access_change_delete_and_logout_revoke(self):
        self.assertTrue(auth.update_user_access(self.admin, self.alice['id'], 'GDV', 'ACTIVE')['success'])
        self.assertFalse(auth.validate_session(self.alice)['success'])
        actor = auth.authenticate_user('alice', 'Password123!')['user']
        self.assertTrue(auth.logout_user(actor)['success'])
        self.assertFalse(auth.validate_session(actor)['success'])
        actor = auth.authenticate_user('alice', 'Password123!')['user']
        self.assertTrue(auth.delete_user(self.admin, actor['id'])['success'])
        self.assertFalse(auth.validate_session(actor)['success'])

    def test_unknown_role_and_expired_session(self):
        self.store.run(lambda users, state: users[1].update(role='UNKNOWN'))
        self.assertFalse(auth.validate_session(self.alice)['success'])
        self.assertFalse(auth.authenticate_user('alice', 'Password123!')['success'])
        self.store.run(lambda users, state: users[0]['sessions'][0].update(expires=0))
        self.assertFalse(auth.validate_session(self.admin)['success'])

    def test_update_username_preserves_id(self):
        self.assertTrue(auth.update_profile(self.alice, 'alice_new', 'new@example.test', 'New Name')['success'])
        result = auth.validate_session(self.alice)
        self.assertEqual(result['user']['id'], self.alice['id'])
        self.assertEqual(result['user']['username'], 'alice_new')

    def test_search_pagination_and_no_sensitive_fields(self):
        result = auth.list_users(self.admin, 'ALI', 1, 1)
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['users'][0]['username'], 'alice')
        self.assertNotIn('sessions', result['users'][0])
        self.assertEqual(auth.list_users(self.admin, '', 3, 1)['users'], [])
        self.assertEqual(auth.list_users(self.admin, '%')['total'], 0)

    def issue_token(self):
        with patch('core.email_service.send_reset_email') as sender:
            result = auth.forgot_password('alice@example.test')
            self.assertTrue(result['success'])
            return sender.call_args.args[1]

    def test_reset_hash_expiry_replacement_and_replay(self):
        old = self.issue_token()
        token = self.issue_token()
        stored = self.store.snapshot()[1]
        self.assertEqual(stored['reset_token_hash'], auth.digest(token))
        self.assertNotEqual(stored['reset_token_hash'], token)
        self.assertFalse(auth.reset_password(old, 'Changed123!')['success'])
        self.assertTrue(auth.reset_password(token, 'Changed123!')['success'])
        self.assertFalse(auth.reset_password(token, 'Changed456!')['success'])
        self.assertFalse(auth.validate_session(self.alice)['success'])
        token = self.issue_token()
        self.store.run(lambda users, state: users[1].update(reset_expires=time.time() - 1))
        self.assertFalse(auth.reset_password(token, 'Changed789!')['success'])

    def test_concurrent_reset_consumed_once(self):
        token = self.issue_token()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: auth.reset_password(token, 'Changed123!'), range(2)))
        self.assertEqual(sum(r['success'] for r in results), 1)

    def test_reset_outbox_generic_response_and_dev_only(self):
        known = auth.forgot_password('alice@example.test')
        unknown = auth.forgot_password('unknown@example.test')
        self.assertEqual(known, unknown)
        self.assertEqual(len(list((self.root / 'mail').glob('*.eml'))), 1)
        with patch.dict(os.environ, {'APP_ENV': 'production'}):
            self.assertFalse(auth.forgot_password('alice@example.test')['success'])

    def test_login_and_reset_rate_limits(self):
        for _ in range(10):
            auth.authenticate_user('alice', 'incorrect')
        self.assertFalse(auth.authenticate_user('alice', 'Password123!')['success'])
        with patch('core.email_service.send_reset_email') as sender:
            for _ in range(5):
                auth.forgot_password('alice@example.test')
            self.assertEqual(sender.call_count, 3)

    def test_avatar_validation_replacement_and_cleanup(self):
        self.assertFalse(auth.set_avatar(self.alice, b'not an image')['success'])
        self.assertFalse(auth.set_avatar(self.alice, b'x' * (2 * 1024 * 1024 + 1))['success'])
        stream = io.BytesIO()
        Image.new('RGB', (40, 40), 'red').save(stream, format='PNG')
        self.assertTrue(auth.set_avatar(self.alice, stream.getvalue())['success'])
        first = avatar_path(self.store.snapshot()[1]['avatar_url'])
        self.assertTrue(first.is_file())
        self.assertTrue(auth.set_avatar(self.alice, stream.getvalue())['success'])
        self.assertFalse(first.exists())
        second = avatar_path(self.store.snapshot()[1]['avatar_url'])
        self.assertTrue(auth.delete_user(self.admin, self.alice['id'])['success'])
        self.assertFalse(second.exists())
        outside = self.root / 'outside.png'
        outside.write_bytes(b'keep')
        delete_avatar('../outside.png')
        self.assertTrue(outside.exists())

    def test_database_failure_fails_closed(self):
        with patch('core.auth.get_store', side_effect=OSError('offline')):
            self.assertFalse(auth.authenticate_user('admin', 'Password123!')['success'])
            self.assertFalse(auth.validate_session(self.admin)['success'])
            self.assertFalse(auth.delete_user(self.admin, self.alice['id'])['success'])

    def test_avatar_cleanup_retry_and_orphan_grace_period(self):
        from core.avatar_service import avatar_root
        root = avatar_root()
        root.mkdir()
        orphan = root / 'orphan.png'
        recent = root / 'recent.png'
        orphan.write_bytes(b'old')
        recent.write_bytes(b'new')
        os.utime(orphan, (time.time() - 90000, time.time() - 90000))
        with patch('core.avatar_service.delete_avatar', side_effect=OSError('busy')):
            self.assertEqual(auth.cleanup_avatars()['pending'], 1)
        self.assertTrue(orphan.exists())
        self.assertEqual(auth.cleanup_avatars()['pending'], 0)
        self.assertFalse(orphan.exists())
        self.assertTrue(recent.exists())

    def test_migration_is_idempotent_and_reports_duplicates(self):
        users = self.store.snapshot()
        users[1].pop('email', None)
        users[1].pop('email_key', None)
        users[1]['created_at'] = '2026-01-01 12:00:00'
        first, errors = normalized(users)
        self.assertFalse(errors)
        second, errors = normalized(first)
        self.assertEqual(first, second)
        self.assertIsNone(first[1]['email'])
        users[1]['username'] = 'ADMIN'
        self.assertTrue(normalized(users)[1])


if __name__ == '__main__':
    unittest.main()
