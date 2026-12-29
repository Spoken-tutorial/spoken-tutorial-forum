"""
Counts how often the questions are opened, without letting the visitors wait.

Every write to the database waits for the disk. When the disks were busy, the pages of all visitors stood in a queue behind
the counting of views. Therefore the views are collected in memory, and a thread adds them to the database after two
seconds. It ends when there is nothing left to write.
"""
import atexit
import logging
import threading
from collections import Counter

from django.db import connection
from django.db.models import F
from django.utils import timezone

from website.models import Question

INTERVAL = 2  # seconds

logger = logging.getLogger(__name__)
_views = Counter()
_lock = threading.Lock()
_ending = threading.Event()
_writer = None


def count_view(question_id):
    global _writer
    with _lock:
        _views[question_id] += 1
        if _writer is None:
            _writer = threading.Thread(target=_write_until_empty, name='views', daemon=True)
            _writer.start()


def _write_until_empty():
    global _writer
    while True:
        _ending.wait(INTERVAL)
        with _lock:
            views = Counter(_views)
            _views.clear()
            if not views:
                _writer = None
                return
        if not _write(views) and _ending.is_set():
            return


def _write(views):
    try:
        for question_id in sorted(views):
            # The main site shows date_modified below its videos. It has always been the time of the last visit, too.
            Question.objects.filter(id=question_id).update(views=F('views') + views[question_id], date_modified=timezone.now())
            views[question_id] = 0
        return True
    except Exception:
        # for example a restart of the database: try again with the next ones
        logger.exception('The number of views could not be saved')
        with _lock:
            _views.update(+views)
        return False
    finally:
        connection.close()


@atexit.register
def _write_the_rest():
    """The process ends: do not wait any more."""
    _ending.set()
    writer = _writer
    if writer is not None:
        writer.join(10)
