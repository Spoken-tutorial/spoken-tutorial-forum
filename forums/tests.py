import os
import shutil
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

import django
import jwt

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'forums.settings')
django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.core import mail  # noqa: E402
from django.core.cache import cache  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import OperationalError, connections  # noqa: E402
from django.test import RequestFactory, SimpleTestCase, override_settings  # noqa: E402

from forums.sso import (  # noqa: E402
    SOCIAL_SSO_ALGORITHM,
    SOCIAL_SSO_AUDIENCE,
    SOCIAL_SSO_ISSUER,
    SOCIAL_SSO_VERIFIED_SESSION_KEY,
    clean_next_url,
)
from website import view_counter  # noqa: E402
from website.models import Question  # noqa: E402
from website.question_limit import limit_reached  # noqa: E402
from website.views import has_role  # noqa: E402

TEST_SSO_SECRET = 'test-forums-sso-secret-key-32-bytes'


def _make_sso_token(
    secret=TEST_SSO_SECRET,
    email='learner@example.com',
    name='Asha Learner',
    jti='jti-1234',
    exp_delta_seconds=60,
    audience=SOCIAL_SSO_AUDIENCE,
    issuer=SOCIAL_SSO_ISSUER,
    return_to=None,
):
    now = datetime.now(timezone.utc)
    payload = {
        'iss': issuer,
        'aud': audience,
        'sub': 'user-uuid-1',
        'email': email,
        'name': name,
        'jti': jti,
        'iat': int(now.timestamp()),
        'exp': int((now + timedelta(seconds=exp_delta_seconds)).timestamp()),
    }
    if return_to is not None:
        payload['return_to'] = return_to
    return jwt.encode(payload, secret, algorithm=SOCIAL_SSO_ALGORITHM)


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class SocialSSOTests(SimpleTestCase):
    databases = '__all__'

    @classmethod
    def setUpClass(cls):
        super(SocialSSOTests, cls).setUpClass()
        tmp = tempfile.NamedTemporaryFile(suffix='.sqlite3', delete=False)
        tmp.close()
        cls._db_path = tmp.name
        base_sqlite = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'db.sqlite3')
        if os.path.exists(base_sqlite):
            shutil.copyfile(base_sqlite, cls._db_path)

        conn = connections['default']
        cls._orig_db_name = conn.settings_dict['NAME']
        conn.close()
        conn.settings_dict['NAME'] = cls._db_path
        if 'spoken' in connections:
            cls._orig_spoken_name = connections['spoken'].settings_dict['NAME']
            connections['spoken'].close()
            connections['spoken'].settings_dict['NAME'] = cls._db_path
        else:
            cls._orig_spoken_name = None

        with conn.cursor() as cursor:
            existing = set(conn.introspection.table_names(cursor))
            if 'django_session' not in existing:
                cursor.execute(
                    'CREATE TABLE django_session ('
                    'session_key VARCHAR(40) PRIMARY KEY NOT NULL, '
                    'session_data TEXT NOT NULL, '
                    'expire_date DATETIME NOT NULL'
                    ')'
                )
            if 'auth_user' not in existing:
                cursor.execute(
                    'CREATE TABLE auth_user ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'password VARCHAR(128) NOT NULL, '
                    'last_login DATETIME NULL, '
                    'username VARCHAR(100) UNIQUE NOT NULL, '
                    'email VARCHAR(100) UNIQUE NOT NULL, '
                    'is_active BOOLEAN NOT NULL'
                    ')'
                )
            if 'creation_fosscategory' not in existing:
                cursor.execute(
                    'CREATE TABLE creation_fosscategory ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'foss VARCHAR(255) UNIQUE NOT NULL, '
                    'description TEXT NOT NULL, '
                    'status BOOLEAN NOT NULL, '
                    'created DATETIME NOT NULL, '
                    'updated DATETIME NOT NULL, '
                    'show_on_homepage SMALLINT NOT NULL'
                    ')'
                )
            if 'creation_language' not in existing:
                cursor.execute(
                    'CREATE TABLE creation_language ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'name VARCHAR(255) UNIQUE NOT NULL, '
                    'created DATETIME NOT NULL, '
                    'updated DATETIME NOT NULL'
                    ')'
                )
            if 'creation_level' not in existing:
                cursor.execute(
                    'CREATE TABLE creation_level ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'level VARCHAR(255) NOT NULL, '
                    'code VARCHAR(10) NOT NULL'
                    ')'
                )
            if 'creation_tutorialdetail' not in existing:
                cursor.execute(
                    'CREATE TABLE creation_tutorialdetail ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'foss_id INTEGER NOT NULL, '
                    'tutorial VARCHAR(255) NOT NULL, '
                    '"order" INTEGER NOT NULL, '
                    'level_id INTEGER NOT NULL, '
                    'created DATETIME NOT NULL, '
                    'updated DATETIME NOT NULL'
                    ')'
                )
            if 'creation_tutorialresource' not in existing:
                cursor.execute(
                    'CREATE TABLE creation_tutorialresource ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'tutorial_detail_id INTEGER NOT NULL, '
                    'language_id INTEGER NOT NULL, '
                    'video TEXT NOT NULL, '
                    'status SMALLINT NOT NULL'
                    ')'
                )
            if 'auth_group' not in existing:
                cursor.execute(
                    'CREATE TABLE auth_group ('
                    'id INTEGER PRIMARY KEY, '
                    'name VARCHAR(100) UNIQUE NOT NULL'
                    ')'
                )
            if 'auth_user_groups' not in existing:
                cursor.execute(
                    'CREATE TABLE auth_user_groups ('
                    'id INTEGER PRIMARY KEY, '
                    'user_id INTEGER NOT NULL, '
                    'group_id INTEGER NOT NULL'
                    ')'
                )
            if 'training_participant' not in existing:
                cursor.execute(
                    'CREATE TABLE training_participant ('
                    'id INTEGER PRIMARY KEY, '
                    'email VARCHAR(255) NULL, '
                    'user_id INTEGER NOT NULL'
                    ')'
                )
            if 'website_question' not in existing:
                cursor.execute(
                    'CREATE TABLE website_question ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'uid INTEGER NOT NULL, '
                    'category VARCHAR(200) NOT NULL, '
                    'tutorial VARCHAR(200) NOT NULL, '
                    'minute_range VARCHAR(10) NOT NULL, '
                    'second_range VARCHAR(10) NOT NULL, '
                    'title VARCHAR(200) NOT NULL, '
                    'body TEXT NOT NULL, '
                    'date_created DATETIME NOT NULL, '
                    'date_modified DATETIME NOT NULL, '
                    'views INTEGER NOT NULL, '
                    'status INTEGER NOT NULL, '
                    'last_active DATETIME NULL, '
                    'last_post_by INTEGER NULL'
                    ')'
                )

        # all other tables, so that the tests also run without a db.sqlite3 of the developer
        with conn.schema_editor() as editor:
            existing = set(conn.introspection.table_names())
            for model in django.apps.apps.get_models(include_auto_created=True):
                if model._meta.db_table not in existing:
                    editor.create_model(model)
                    existing.add(model._meta.db_table)

    @classmethod
    def tearDownClass(cls):
        connections['default'].close()
        connections['default'].settings_dict['NAME'] = cls._orig_db_name
        if cls._orig_spoken_name is not None and 'spoken' in connections:
            connections['spoken'].close()
            connections['spoken'].settings_dict['NAME'] = cls._orig_spoken_name
        if os.path.exists(cls._db_path):
            os.unlink(cls._db_path)
        super(SocialSSOTests, cls).tearDownClass()

    def setUp(self):
        cache.clear()
        self.User = get_user_model()
        with connections['default'].cursor() as cursor:
            cursor.execute('DELETE FROM django_session')
            cursor.execute('DELETE FROM auth_user')
            cursor.execute("DELETE FROM website_question WHERE title = 'Question from Social SSO student'")

    def test_clean_next_url(self):
        self.assertEqual(clean_next_url(None), '/')
        self.assertEqual(clean_next_url(''), '/')
        self.assertEqual(clean_next_url('/new-question/?category=Linux'), '/new-question/?category=Linux')
        self.assertEqual(clean_next_url('https://evil.example.com/'), '/')
        self.assertEqual(clean_next_url('//evil.example.com/'), '/')
        self.assertEqual(clean_next_url('/bad\\path'), '/')
        self.assertEqual(clean_next_url('/bad\r\nheader'), '/')

    @override_settings(FORUM_SSO_SECRET='')
    def test_missing_secret_returns_500(self):
        res = self.client.get('/sso/social-login/?token=abc')
        self.assertEqual(res.status_code, 500)

    @override_settings(FORUM_SSO_SECRET=TEST_SSO_SECRET)
    def test_missing_invalid_and_expired_token(self):
        self.assertEqual(self.client.get('/sso/social-login/').status_code, 400)
        self.assertEqual(self.client.get('/sso/social-login/?token=not-a-jwt').status_code, 401)

        expired = _make_sso_token(exp_delta_seconds=-10, jti='expired-1')
        self.assertEqual(self.client.get('/sso/social-login/?token=' + expired).status_code, 401)

    @override_settings(FORUM_SSO_SECRET=TEST_SSO_SECRET)
    def test_existing_user_logs_in_without_modification_and_rejects_replay(self):
        user = self.User.objects.create(
            username='existing_user',
            email='existing@example.com',
            is_active=True,
        )
        user.set_password('original-password')
        user.save()

        token = _make_sso_token(email='EXISTING@example.com', name='Changed Name', jti='once-1')
        res = self.client.get(
            '/sso/social-login/?token={}&next=/new-question/?category=Linux'.format(token)
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res['Location'], '/new-question/?category=Linux')
        self.assertEqual(int(self.client.session['_auth_user_id']), user.id)

        user.refresh_from_db()
        self.assertEqual(user.username, 'existing_user')
        self.assertTrue(user.check_password('original-password'))

        replay_res = self.client.get('/sso/social-login/?token=' + token)
        self.assertEqual(replay_res.status_code, 401)

    @override_settings(FORUM_SSO_SECRET=TEST_SSO_SECRET)
    def test_blocked_user_is_rejected(self):
        self.User.objects.create(
            username='blocked_user',
            email='blocked@example.com',
            password='!unusable',
            is_active=False,
        )
        token = _make_sso_token(email='blocked@example.com', jti='blocked-1')
        res = self.client.get('/sso/social-login/?token=' + token)
        self.assertEqual(res.status_code, 403)

    @override_settings(FORUM_SSO_SECRET=TEST_SSO_SECRET)
    def test_jit_provisions_missing_user_and_sanitizes_next(self):
        token = _make_sso_token(email='new.student@example.com', name='New Student', jti='jit-1')
        res = self.client.get(
            '/sso/social-login/?token={}&next=https://evil.example.com/phish'.format(token)
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res['Location'], '/')

        created = self.User.objects.get(email='new.student@example.com')
        self.assertEqual(created.username, 'new.student@example.com')
        self.assertTrue(created.is_active)
        self.assertFalse(created.has_usable_password())
        self.assertEqual(int(self.client.session['_auth_user_id']), created.id)

    @override_settings(FORUM_SSO_SECRET=TEST_SSO_SECRET)
    def test_jit_inserts_extra_spoken_db_columns_when_present(self):
        fake_cols = [
            SimpleNamespace(name=col)
            for col in (
                'id', 'password', 'last_login', 'is_superuser', 'username',
                'first_name', 'last_name', 'email', 'is_staff', 'is_active', 'date_joined',
            )
        ]
        with connections['default'].cursor() as cursor:
            cursor.execute('DROP TABLE auth_user')
            cursor.execute(
                'CREATE TABLE auth_user ('
                'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                'password VARCHAR(128) NOT NULL, '
                'last_login DATETIME NULL, '
                'is_superuser BOOLEAN NOT NULL, '
                'username VARCHAR(100) UNIQUE NOT NULL, '
                'first_name VARCHAR(30) NOT NULL, '
                'last_name VARCHAR(150) NOT NULL, '
                'email VARCHAR(100) UNIQUE NOT NULL, '
                'is_staff BOOLEAN NOT NULL, '
                'is_active BOOLEAN NOT NULL, '
                'date_joined DATETIME NOT NULL'
                ')'
            )

        try:
            token = _make_sso_token(email='spoken.jit@example.com', name='Rohan Verma', jti='jit-extra-1')
            with patch.object(connections['default'].introspection, 'get_table_description', return_value=fake_cols):
                res = self.client.get('/sso/social-login/?token=' + token)

            self.assertEqual(res.status_code, 302)
            created = self.User.objects.get(email='spoken.jit@example.com')
            self.assertEqual(int(self.client.session['_auth_user_id']), created.id)

            with connections['default'].cursor() as cursor:
                cursor.execute(
                    'SELECT first_name, last_name, is_staff, is_superuser FROM auth_user WHERE id = %s',
                    [created.id],
                )
                row = cursor.fetchone()
            self.assertEqual(row, ('Rohan', 'Verma', 0, 0))
        finally:
            with connections['default'].cursor() as cursor:
                cursor.execute('DROP TABLE auth_user')
                cursor.execute(
                    'CREATE TABLE auth_user ('
                    'id INTEGER PRIMARY KEY AUTOINCREMENT, '
                    'password VARCHAR(128) NOT NULL, '
                    'last_login DATETIME NULL, '
                    'username VARCHAR(100) UNIQUE NOT NULL, '
                    'email VARCHAR(100) UNIQUE NOT NULL, '
                    'is_active BOOLEAN NOT NULL'
                    ')'
                )

    @override_settings(SOCIAL_BASE_URL='https://social.edupyramids.org')
    def test_back_to_social_link_rendered_in_navbar(self):
        res = self.client.get('/accounts/login/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Back to Social')
        self.assertContains(res, 'https://social.edupyramids.org/')

    @override_settings(
        FORUM_SSO_SECRET=TEST_SSO_SECRET,
        SOCIAL_BASE_URL='https://social.edupyramids.org',
    )
    def test_back_to_social_uses_session_return_to_and_sanitizes_unsafe_values(self):
        token = _make_sso_token(
            email='return.user@example.com',
            jti='return-1',
            return_to='/courses/linux/tutorials/3/video?step=1',
        )
        sso_res = self.client.get('/sso/social-login/?token=' + token)
        self.assertEqual(sso_res.status_code, 302)

        search_res = self.client.get('/search/')
        self.assertEqual(search_res.status_code, 200)
        self.assertContains(
            search_res,
            'href="https://social.edupyramids.org/courses/linux/tutorials/3/video?step=1"',
        )

        # Unsafe return_to values fall back to root
        evil_token = _make_sso_token(
            email='return.user@example.com',
            jti='return-2',
            return_to='https://evil.example.com/phish',
        )
        self.client.get('/sso/social-login/?token=' + evil_token)
        search_res2 = self.client.get('/search/')
        self.assertContains(search_res2, 'href="https://social.edupyramids.org/"')

    @override_settings(FORUM_SSO_SECRET=TEST_SSO_SECRET)
    def test_social_sso_user_passes_has_role_and_posts_without_captcha_or_spam(self):
        # 1. Non-SSO user with no groups/Participant fails has_role and requires captcha
        plain_user = self.User.objects.create(
            username='plain_user',
            email='plain@example.com',
            is_active=True,
        )
        plain_req = RequestFactory().get('/new-question/')
        plain_req.session = {}
        self.assertFalse(has_role(plain_user, plain_req))

        # 2. SSO-authenticated JIT user gets social_sso_verified in session and passes has_role
        token = _make_sso_token(email='sso.poster@example.com', name='SSO Poster', jti='post-1')
        sso_res = self.client.get('/sso/social-login/?token=' + token)
        self.assertEqual(sso_res.status_code, 302)
        self.assertTrue(self.client.session.get(SOCIAL_SSO_VERIFIED_SESSION_KEY))

        sso_user = self.User.objects.get(email='sso.poster@example.com')
        sso_req = RequestFactory().get('/new-question/')
        sso_req.session = self.client.session
        self.assertTrue(has_role(sso_user, sso_req))

        get_res = self.client.get('/new-question/')
        self.assertEqual(get_res.status_code, 200)
        self.assertNotContains(get_res, 'g-recaptcha')

        # 3. Posting a question skips reCAPTCHA and saves with status=1 (visible, not spam=2)
        from website.forms import get_category_choices
        categories = [value for value, label in get_category_choices() if value]
        if categories:
            category = categories[0]
            with patch('website.signals._send_webhook'), \
                    patch('website.views.EmailMultiAlternatives.send'):
                post_res = self.client.post('/new-question/', {
                    'category': category,
                    'tutorial': 'Select a Tutorial',
                    'minute_range': '0',
                    'second_range': '10',
                    'title': 'Question from Social SSO student',
                    'body': 'Testing visible post without captcha.',
                })
            self.assertEqual(post_res.status_code, 302)
            created_q = Question.objects.get(uid=sso_user.id, title='Question from Social SSO student')
            self.assertEqual(created_q.status, 1)

    def _questions(self, user, number, **values):
        ids = []
        for i in range(number):
            fields = dict(uid=user.id, category='HTML', tutorial='Lists', title='Q%d' % i, body='<p>What &lt;ul&gt; is</p>')
            fields.update(values)
            ids.append(Question.objects.create(**fields).id)
        return Question.objects.filter(id__in=ids)

    def test_ten_questions_a_day_for_students(self):
        user = self.User.objects.create(username='class_member', email='class@example.com', is_active=True)
        self.assertFalse(limit_reached(user))
        self._questions(user, 12).update(date_created=datetime.now(timezone.utc) - timedelta(days=1))
        self._questions(user, 9)
        self.assertFalse(limit_reached(user))       # yesterday does not count
        self._questions(user, 1, status=2)
        self.assertTrue(limit_reached(user))        # questions held back do count

        other = self.User.objects.create(username='other_member', email='other@example.com', is_active=True)
        self.assertFalse(limit_reached(other))

        memberships = user.groups.through.objects
        for number, role in enumerate(('Student', 'Invigilator'), 9001):
            user.groups.model.objects.create(id=number, name=role)
        memberships.create(id=9001, user=user, group_id=9001)
        self.assertTrue(limit_reached(user))
        memberships.create(id=9002, user=user, group_id=9002)
        self.assertFalse(limit_reached(user))       # staff

    @override_settings(FORUM_SSO_SECRET=TEST_SSO_SECRET)
    def test_page_says_that_the_limit_is_reached_and_keeps_the_text(self):
        self.client.get('/sso/social-login/?token=' + _make_sso_token(email='busy@example.com', jti='busy-1'))
        user = self.User.objects.get(email='busy@example.com')
        self._questions(user, 10)
        message = 'You have asked 10 questions today'
        self.assertContains(self.client.get('/new-question/'), message)
        answer = self.client.post('/new-question/', {'title': 'Number eleven', 'body': 'My long text'})
        self.assertContains(answer, message)
        self.assertContains(answer, 'Number eleven')
        self.assertEqual(Question.objects.filter(uid=user.id).count(), 10)

    def test_one_mail_for_all_new_questions(self):
        user = self.User.objects.create(username='mail_user', email='mail@example.com', is_active=True)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        state = os.path.join(folder, 'last-question')

        def run():
            mail.outbox = []
            call_command('mail_new_questions', state, stdout=StringIO())
            return mail.outbox

        self._questions(user, 3)
        self.assertEqual(run(), [])                 # first time: only remembers where to start
        self.assertEqual(run(), [])                 # nothing new: no mail
        self._questions(user, 60, title='A <b>bold</b> title')
        self._questions(user, 1, title='Held back', status=2)
        with patch('website.management.commands.mail_new_questions.EmailMultiAlternatives.send', side_effect=OSError):
            with self.assertRaises(OSError):
                run()                               # mail not possible: the next run has the same questions
        sent, = run()
        self.assertEqual(sent.subject, '60 new forum questions')
        self.assertEqual(sent.to, ['team@spoken-tutorial.org', 'team@fossee.in'])
        self.assertEqual(sent.body.count('/question/'), 50)
        self.assertIn('And 10 more', sent.body)
        self.assertIn('What <ul> is', sent.body)
        page = sent.alternatives[0][0]
        self.assertIn('A &lt;b&gt;bold&lt;/b&gt; title', page)
        self.assertNotIn('Held back', page)
        self.assertEqual(run(), [])


class ViewCounterTests(SimpleTestCase):
    """The views are written in the background, all of them, also when the database was away in between."""

    def setUp(self):
        self.saved = {}
        self.broken = 0
        for p in (patch.object(view_counter, 'INTERVAL', 0.05), patch.object(view_counter, 'Question'), patch.object(view_counter, 'connection')):
            mock = p.start()
            self.addCleanup(p.stop)
            if p.attribute == 'Question':
                mock.objects.filter.side_effect = lambda id: SimpleNamespace(update=lambda **values: self.update(id, values))

    def update(self, question_id, values):
        if self.broken:
            self.broken -= 1
            raise OperationalError('the database is away')
        self.saved[question_id] = self.saved.get(question_id, 0) + values['views'].rhs.value

    def wait(self):
        for _ in range(100):
            if view_counter._writer is None:
                return
            time.sleep(0.05)
        self.fail('the writer does not end')

    def test_views_are_added_up(self):
        for question_id in (5, 7, 5, 5):
            view_counter.count_view(question_id)
        self.assertEqual(self.saved, {})        # nobody has to wait for the database
        self.wait()
        self.assertEqual(self.saved, {5: 3, 7: 1})

    def test_nothing_is_lost_when_the_database_is_away(self):
        self.broken = 2
        view_counter.count_view(5)
        view_counter.count_view(7)
        with self.assertLogs('website.view_counter', 'ERROR'):
            self.wait()
        self.assertEqual(self.saved, {5: 1, 7: 1})

if __name__ == '__main__':
    unittest.main()
