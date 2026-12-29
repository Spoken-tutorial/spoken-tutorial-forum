"""
Removes expired sessions in small steps, so that the database can always serve the websites in between.

"manage.py clearsessions" deletes all of them in one step. With the millions of sessions that robots left behind until
December 2026 this would block the database.
"""
import time

from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone


class Command(BaseCommand):
    help = 'Removes expired sessions in small steps.'

    def add_arguments(self, parser):
        parser.add_argument('--minutes', type=float, default=20, help='stop after this time (default: 20)')
        parser.add_argument('--rows', type=int, default=1000, help='rows per step (default: 1000)')
        parser.add_argument('--pause', type=float, default=0.3, help='seconds between two steps (default: 0.3)')

    def handle(self, *args, minutes, rows, pause, **options):
        end = time.monotonic() + minutes * 60
        now = timezone.now()
        removed = 0
        finished = False
        with connection.cursor() as cursor:
            while time.monotonic() < end:
                cursor.execute('SELECT session_key FROM django_session WHERE expire_date < %s ORDER BY expire_date LIMIT %s',
                               [now, rows])
                keys = [key for key, in cursor.fetchall()]
                if not keys:
                    finished = True
                    break
                cursor.execute('DELETE FROM django_session WHERE session_key IN (%s)' % ', '.join(['%s'] * len(keys)), keys)
                removed += len(keys)
                time.sleep(pause)
        self.stdout.write('%d expired sessions removed%s' % (removed, '' if finished else ', time is up, more next time'))
