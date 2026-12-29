"""
How many questions a student may ask on one day. On 29 December 2026 one class sent 467 questions in two hours.
"""
from django.utils import timezone

from website.models import Question

QUESTIONS_PER_DAY = 10
MESSAGE = (
    'You have asked {0} questions today. This is the limit for one day. '
    'You can ask your next question tomorrow.'.format(QUESTIONS_PER_DAY)
)


def limit_reached(user):
    """True: no more questions today (day in India). Only people with another role than Student have no limit."""
    midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    if Question.objects.filter(uid=user.id, date_created__gte=midnight).count() < QUESTIONS_PER_DAY:
        return False
    return not user.groups.exclude(name='Student').exists()
