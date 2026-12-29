import html
import os

from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand
from django.db.models import Max
from django.utils.html import escape, strip_tags

from website.models import Question

TO = ['team@spoken-tutorial.org', 'team@fossee.in']
SITE = 'https://forums.spoken-tutorial.org'
MOST = 50           # questions listed in one mail
TEXT_LENGTH = 250   # characters shown of every question


class Command(BaseCommand):
    help = 'Sends the team one mail with all questions since the last mail. Without new questions: no mail.'

    def add_arguments(self, parser):
        parser.add_argument('state', help='file with the number of the last question that was reported')

    def handle(self, *args, **options):
        path = options['state']
        newest = Question.objects.aggregate(newest=Max('id'))['newest'] or 0
        if not os.path.exists(path):        # first time: do not report the questions of all years
            self.remember(path, newest)
            self.stdout.write('starts after question %d' % newest)
            return
        with open(path) as state:
            last = int(state.read())
        # Questions held back as spam (status 2) were never reported by mail.
        questions = Question.objects.filter(id__gt=last, id__lte=newest, status=1).order_by('id')
        rows = list(questions[:MOST])
        if rows:
            count = questions.count()
            people = questions.order_by().values('uid').distinct().count()
            self.mail(rows, count, people)
            self.stdout.write('%d questions reported in one mail' % count)
        # Only now: if the mail could not be sent, the next run reports the same questions.
        if newest > last:
            self.remember(path, newest)

    def mail(self, rows, count, people):
        title = '1 new forum question' if count == 1 else '%d new forum questions' % count
        intro = title + (' from 1 person.' if people == 1 else ' from %d people.' % people)
        text, page = [intro, ''], ['<p>%s</p>' % intro]
        for question in rows:
            link = '%s/question/%d' % (SITE, question.id)
            place = ' / '.join(part.replace('-', ' ') for part in (question.category, question.tutorial) if part)
            body = ' '.join(html.unescape(strip_tags(question.body)).split())
            if len(body) > TEXT_LENGTH:
                body = body[:TEXT_LENGTH] + ' ...'
            name = ' '.join(question.title.split())
            text += [name, place, body, link, '']
            page.append('<p><b><a href="%s">%s</a></b><br>%s<br>%s</p>' % (link, escape(name), escape(place), escape(body)))
        if count > len(rows):
            more = 'And %d more: %s/questions/' % (count - len(rows), SITE)
            text.append(more)
            page.append('<p>%s</p>' % more)
        email = EmailMultiAlternatives(title, '\n'.join(text), 'forums', TO)
        email.attach_alternative('\n'.join(page), 'text/html')
        email.send()

    def remember(self, path, number):
        with open(path + '.new', 'w') as state:
            state.write('%d\n' % number)
        os.replace(path + '.new', path)
