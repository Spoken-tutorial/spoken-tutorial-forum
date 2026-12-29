import json
import logging

import requests

from django.http import HttpResponse, HttpResponseRedirect, HttpResponseForbidden
from django.shortcuts import render, get_object_or_404
from django.template.context_processors import csrf
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, OuterRef, Prefetch, Subquery, Max, Count
from django.views.decorators.http import require_POST
from django.core.mail import EmailMultiAlternatives
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.contrib.auth import get_user_model
from forums.sso import SOCIAL_SSO_VERIFIED_SESSION_KEY
from forums.redirects import safe_next_url
from django.core.cache import cache

from website.models import Question, Answer, Notification, AnswerComment
from spoken_auth.models import TutorialDetails, TutorialResources
from website.forms import NewQuestionForm, AnswerQuesitionForm
from website.helpers import get_video_info, prettify, clean_user_data, get_similar_questions
from django.conf  import settings
from website.templatetags.permission_tags import can_edit, can_hide_delete
from spoken_auth.models import FossCategory, Participant
from .sortable import SortableHeader, get_sorted_list, get_field_index
from website.middleware import remember_verified
from website.view_counter import count_view
from website.permissions import is_administrator, is_forumsadmin
from website.question_limit import MESSAGE as QUESTION_LIMIT_MESSAGE, limit_reached

User = get_user_model()
logger = logging.getLogger(__name__)

HOME_CACHE_TIMEOUT = 3600


def attach_usernames(*lists):
    """Reads the usernames for all given questions, answers and comments with one query, not one for every row."""
    rows = [row for rows in lists for row in rows]
    names = dict(User.objects.filter(id__in={row.uid for row in rows}).values_list('id', 'username'))
    for row in rows:
        row.cached_user = names.get(row.uid, '')


def get_answers(question):
    """The answers and comments of a question in the order they were written, with the names of all writers."""
    comments = AnswerComment.objects.order_by('id')
    answers = question.answer_set.order_by('id').prefetch_related(Prefetch('answercomment_set', queryset=comments))
    attach_usernames([question], answers, *[answer.answercomment_set.all() for answer in answers])
    return answers


def _get_home_categories():
    cache_key = 'home:categories'
    categories = cache.get(cache_key)
    if categories is not None:
        return categories

    trs = TutorialResources.objects.filter(
        Q(status=1) | Q(status=2),
        tutorial_detail__foss__show_on_homepage__lt=2,
        language__name='English',
    )
    trs = trs.values_list('tutorial_detail__foss__foss', flat=True).order_by('tutorial_detail__foss__foss').distinct()
    categories = list(trs)
    cache.set(cache_key, categories, HOME_CACHE_TIMEOUT)
    return categories


def _get_home_questions(base_queryset):
    cache_key = 'home:recent_questions'
    questions = cache.get(cache_key)
    if questions is not None:
        return questions
    questions = list(base_queryset.filter(status=1).order_by('-date_created')[:100])
    cache.set(cache_key, questions, HOME_CACHE_TIMEOUT)
    return questions


def _get_home_active_questions(base_queryset):
    cache_key = 'home:active_questions'
    questions = cache.get(cache_key)
    if questions is not None:
        return questions
    questions = list(
        base_queryset.filter(status=1, last_active__isnull=False).order_by('-last_active')[:100]
    )
    cache.set(cache_key, questions, HOME_CACHE_TIMEOUT)
    return questions


def _get_home_slider_questions(base_queryset):
    cache_key = 'home:slider_questions'
    slider_questions = cache.get(cache_key)
    if slider_questions is not None:
        return slider_questions

    subquery = (
        Question.objects.filter(category=OuterRef('category'), status=1)
        .values('category')
        .annotate(max_date=Max('date_created'))
        .values('max_date')
    )
    slider_questions = list(
        base_queryset.filter(date_created=Subquery(subquery), status=1).order_by('category')
    )
    cache.set(cache_key, slider_questions, HOME_CACHE_TIMEOUT)
    return slider_questions


def _get_home_spam_questions(base_queryset):
    cache_key = 'home:spam_questions'
    spam_questions = cache.get(cache_key)
    if spam_questions is not None:
        return spam_questions
    spam_questions = list(base_queryset.filter(status=2).order_by('-date_created'))
    cache.set(cache_key, spam_questions, HOME_CACHE_TIMEOUT)
    return spam_questions


def _get_home_category_question_map(categories, slider_questions):
    cache_key = 'home:category_question_map'
    category_question_map = cache.get(cache_key)
    if category_question_map is not None:
        return category_question_map

    category_fosses = {val.replace(" ", "-"): val for val in categories}
    all_eligible_categories = list(category_fosses.keys())

    category_question_map = {}
    for question in slider_questions:
        if question.category in all_eligible_categories:
            foss = category_fosses.get(question.category)
            category_question_map[foss] = {
                "id": question.id,
                "question": question.title,
                "foss_url": question.category,
            }

    for category in category_fosses.keys():
        foss = category_fosses.get(category)
        if foss not in category_question_map:
            category_question_map[foss] = None

    category_question_map = dict(
        sorted(category_question_map.items(), key=lambda item: item[0].lower())
    )
    cache.set(cache_key, category_question_map, HOME_CACHE_TIMEOUT)
    return category_question_map


def home(request):
    base_queryset = Question.objects.defer('body').annotate(answer_count=Count('answer'))

    questions_full = _get_home_questions(base_queryset)
    active_questions_full = _get_home_active_questions(base_queryset)
    slider_questions = _get_home_slider_questions(base_queryset)

    spam_questions = None
    show_spam_list = is_administrator(request.user) or is_forumsadmin(request.user)
    if show_spam_list:
        spam_questions_full = _get_home_spam_questions(base_queryset)
        spam_paginator = Paginator(spam_questions_full, 10)
        spam_page_number = request.GET.get('spam_page')
        spam_questions = spam_paginator.get_page(spam_page_number)

    recent_paginator = Paginator(questions_full, 10)
    active_paginator = Paginator(active_questions_full, 10)

    recent_page_number = request.GET.get('recent_page')
    active_page_number = request.GET.get('active_page')

    questions = recent_paginator.get_page(recent_page_number)
    active_questions = active_paginator.get_page(active_page_number)

    if spam_questions is None:
        all_questions = list(questions.object_list) + list(active_questions.object_list) + list(slider_questions)
    else:
        all_questions = (
            list(questions.object_list) + list(active_questions.object_list)
            + list(slider_questions) + list(spam_questions.object_list)
        )
    uids = set()
    for q in all_questions:
        uids.add(q.uid)
        if q.last_post_by:
            uids.add(q.last_post_by)

    users = {u.id: u.username for u in User.objects.filter(id__in=uids)}

    # The lists come from the cache: read the numbers of views, which change all the time, anew
    views = dict(Question.objects.filter(id__in={q.id for q in all_questions}).values_list('id', 'views'))

    # Attach usernames to question objects so templates don't trigger queries

    for q in all_questions:
        q.views = views.get(q.id, q.views)
        q.cached_user = users.get(q.uid, "Unknown User")
        q.cached_last_post_user = users.get(q.last_post_by, "Unknown User") if q.last_post_by else "Unknown User"

    categories = _get_home_categories()
    category_question_map = _get_home_category_question_map(categories, slider_questions)

    context = {
        'questions': questions,
        'active_questions': active_questions,
        'spam_questions': spam_questions,
        'category_question_map': category_question_map,
        'show_spam_list': show_spam_list,
        'current_tab': request.GET.get('tab', 'recent_question'),
    }
    return render(request, "website/templates/index.html", context)


def questions(request):
    questions = Question.objects.defer('body').filter(status=1).order_by('category', 'tutorial', 'id')
    questions = questions.annotate(total_answers=Count('answer'))

    raw_get_data = request.GET.get('o', None)

    header = {
                1: SortableHeader('category', True, 'Foss'),
                2: SortableHeader('tutorial', True, 'Tutorial Name'),
                3: SortableHeader('minute_range', True, 'Mins'),
                4: SortableHeader('second_range', True, 'Secs'),
                5: SortableHeader('title', True, 'Title'),
                6: SortableHeader('date_created', True, 'Date'),
                7: SortableHeader('views', True, 'Views'),
                8: SortableHeader('total_answers', 'True', 'Answers'),
                9: SortableHeader('username', False, 'User')
            }

    tmp_recs = get_sorted_list(request, questions, header, raw_get_data)
    ordering = get_field_index(raw_get_data)
    paginator = Paginator(tmp_recs, 20)
    page = request.GET.get('page')
    try:
        questions = paginator.page(page)
    except PageNotAnInteger:
        questions = paginator.page(1)
    except EmptyPage:
        questions = paginator.page(paginator.num_pages)
    attach_usernames(questions)
    context = {
        'questions': questions,
        'header': header,
        'ordering': ordering
        }
    return render(request, 'website/templates/questions.html', context)


def hidden_questions(request):
    questions = Question.objects.defer('body').filter(status=0).order_by('date_created').reverse()
    paginator = Paginator(questions, 20)
    page = request.GET.get('page')

    try:
        questions = paginator.page(page)
    except PageNotAnInteger:
        questions = paginator.page(1)
    except EmptyPage:
        questions = paginator.page(paginator.num_pages)
    attach_usernames(questions)
    context = {
        'questions': questions
    }
    return render(request, 'website/templates/questions.html', context)


def get_question(request, question_id=None, pretty_url=None):
    question = get_object_or_404(Question, id=question_id)
    pretty_title = prettify(question.title)
    category = FossCategory.objects.all().order_by('foss')
    if (pretty_url or '') != pretty_title:
        return HttpResponseRedirect('/question/' + question_id + '/' + pretty_title)
    answers = get_answers(question)
    form = AnswerQuesitionForm()
    if question.status in (0,2):
        label = "Show"
    else:
        label = "Hide"
    
    context = {
        'question': question,
        'answers': answers,
        'category': category,
        'form': form,
        'label': label
    }
    user_has_role = has_role(request.user, request)
    context['require_recaptcha'] = not user_has_role
    context['recaptcha_site_key'] = settings.RECAPTCHA_SITE_KEY
    context.update(csrf(request))
    
    # updating views count
    count_view(question.id)
    return render(request, 'website/templates/get-question.html', context)


@login_required
def question_answer(request):
    if request.method == 'POST':
        form = AnswerQuesitionForm(request.POST)
        context = {}
        if form.is_valid():
            cleaned_data = form.cleaned_data
            qid = cleaned_data['question']
            user_has_role = has_role(request.user, request)
            # only require captcha for users without a role
            if not user_has_role:
                recaptcha_response = request.POST.get('g-recaptcha-response', '')
                if not recaptcha_response:
                    messages.error(request, "Please complete the reCAPTCHA verification.")
                    question = get_object_or_404(Question, id=qid)
                    answers = get_answers(question)
                    if question.status in (0,2):
                        label = "Show"
                    else:
                        label = "Hide"
                    context = {
                        'question': question,
                        'answers': answers,
                        'form': form,
                        'label': label,
                        'require_recaptcha': True,
                        'recaptcha_site_key': settings.RECAPTCHA_SITE_KEY
                    }
                    context.update(csrf(request))
                    return render(request, 'website/templates/get-question.html', context)
                # verify with google
                recaptcha_verification_url = settings.RECAPTCHA_VERIFY_URL
                recaptcha_data = {
                    'secret': settings.RECAPTCHA_SECRET_KEY,
                    'response': recaptcha_response
                }
                try:
                    recaptcha_result = requests.post(recaptcha_verification_url, data=recaptcha_data, timeout=5)
                    recaptcha_result.raise_for_status()
                    recaptcha_json = recaptcha_result.json()
                except requests.RequestException as e:
                    messages.error(request, "Error verifying reCAPTCHA. Please try again.")
                    question = get_object_or_404(Question, id=qid)
                    answers = get_answers(question)
                    if question.status in (0,2):
                        label = "Show"
                    else:
                        label = "Hide"
                    context = {
                        'question': question,
                        'answers': answers,
                        'form': form,
                        'label': label,
                        'require_recaptcha': True,
                        'recaptcha_site_key': settings.RECAPTCHA_SITE_KEY
                    }
                    context.update(csrf(request))
                    return render(request, 'website/templates/get-question.html', context)
                # check if verification was successful
                if not recaptcha_json.get('success', False):
                    messages.error(request, "reCAPTCHA verification failed. Please try again.")
                    question = get_object_or_404(Question, id=qid)
                    answers = get_answers(question)
                    if question.status in (0,2):
                        label = "Show"
                    else:
                        label = "Hide"
                    context = {
                        'question': question,
                        'answers': answers,
                        'form': form,
                        'label': label,
                        'require_recaptcha': True,
                        'recaptcha_site_key': settings.RECAPTCHA_SITE_KEY
                    }
                    context.update(csrf(request))
                    return render(request, 'website/templates/get-question.html', context)
            
            qid = cleaned_data['question']
            body = cleaned_data['body']
            question = get_object_or_404(Question, id=qid)
            answer = Answer()
            answer.uid = request.user.id
            answer.question = question
            answer.body = body
            answer.save()
            if question.uid != request.user.id:
                notification = Notification()
                notification.uid = question.uid
                notification.pid = request.user.id
                notification.qid = qid
                notification.aid = answer.id
                notification.save()
                
                
                # Sending email when an answer is posted and user answering the question has verified role in spoken
                try:
                    ans_user = User.objects.get(id=answer.uid)
                    user_has_role = has_role(ans_user, request)
                    if user_has_role:
                        user = User.objects.get(id=question.uid)
                        subject = 'Question has been answered'
                        message = """
                            Dear {0}<br><br>
                            Your question titled <b>"{1}"</b> has been answered.<br>
                            Link: {2}<br><br>
                            Regards,<br>
                            Spoken Tutorial Forums
                        """.format(
                            user.username,
                            question.title,
                            'http://forums.spoken-tutorial.org/question/' + str(question.id) + "#answer" + str(answer.id)
                        )

                        email = EmailMultiAlternatives(
                            subject, '', 'forums',
                            [user.email],
                            headers={"Content-type": "text/html;charset=iso-8859-1"}
                        )

                        email.attach_alternative(message, "text/html")
                        email.send(fail_silently=True)
                        # End of email send
                except User.DoesNotExist as e:
                    pass
            return HttpResponseRedirect('/question/' + str(qid) + "#answer" + str(answer.id))
    return HttpResponseRedirect('/')


@login_required
def answer_comment(request):
    if request.method != 'POST':
        return HttpResponseRedirect('/')
    if request.method == 'POST':
        answer_id = request.POST['answer_id']
        body = request.POST['body']
        answer = get_object_or_404(Answer, pk=answer_id)
        comment = AnswerComment()
        comment.uid = request.user.id
        comment.answer = answer
        comment.body = body
        comment.save()

        # notifying the answer owner
        if answer.uid != request.user.id:
            notification = Notification()
            notification.uid = answer.uid
            notification.pid = request.user.id
            notification.qid = answer.question.id
            notification.aid = answer.id
            notification.cid = comment.id
            notification.save()

            user = User.objects.filter(id=answer.uid).first()
            subject = 'Comment for your answer'
            message = """
                Dear {0}<br><br>
                A comment has been posted on your answer.<br>
                Link: {1}<br><br>
                Regards,<br>
                Spoken Tutorial Forums
            """.format(
                user.username if user else '',
                "http://forums.spoken-tutorial.org/question/" + str(answer.question.id) + "#answer" + str(answer.id)
            )
            if user:
                forums_mail(user.email, subject, message)

        # notifying other users in the comment thread
        uids = answer.answercomment_set.filter(answer=answer).values_list('uid', flat=True)
        # getting distinct uids
        uids = set(uids)
        uids.discard(request.user.id)
        for uid in uids:
            notification = Notification()
            notification.uid = uid
            notification.pid = request.user.id
            notification.qid = answer.question.id
            notification.aid = answer.id
            notification.cid = comment.id
            notification.save()

            user = User.objects.filter(id=uid).first()
            if not user:
                continue
            subject = 'Comment has a reply'
            message = """
                Dear {0}<br><br>
                A reply has been posted on your comment.<br>
                Link: {1}<br><br>
                Regards,<br>
                Spoken Tutorial Forums
            """.format(
                user.username,
                "http://forums.spoken-tutorial.org/question/" + str(answer.question.id) + "#answer" + str(answer.id)
            )
            forums_mail(user.email, subject, message)
    return HttpResponseRedirect("/question/" + str(answer.question.id) + "#")


def filter(request, category=None, tutorial=None, minute_range=None, second_range=None):
    context = {
        'category': category,
        'tutorial': tutorial,
        'minute_range': minute_range,
        'second_range': second_range
    }

    if category and tutorial and minute_range and second_range:
        questions = Question.objects.filter(category=category).filter(tutorial=tutorial).filter(
            minute_range=minute_range).filter(second_range=second_range, status=1)
    elif tutorial is None:
        questions = Question.objects.filter(category=category, status=1)
    elif minute_range is None:
        questions = Question.objects.filter(category=category).filter(tutorial=tutorial, status=1)
    else:  # second_range is None
        questions = Question.objects.filter(category=category).filter(
            tutorial=tutorial).filter(minute_range=minute_range, status=1)

    #context['questions'] = questions.order_by('category', 'tutorial', 'minute_range', 'second_range')
    questions = questions.defer('body').annotate(total_answers=Count('answer'))
    questions = questions.order_by('-date_created', 'category', 'tutorial', 'id')
    raw_get_data = request.GET.get('o', None)

    header = {
                1: SortableHeader('category', True, 'Foss'),
                2: SortableHeader('tutorial', True, 'Tutorial Name'),
                3: SortableHeader('minute_range', True, 'Mins'),
                4: SortableHeader('second_range', True, 'Secs'),
                5: SortableHeader('title', True, 'Title'),
                6: SortableHeader('date_created', True, 'Date'),
                7: SortableHeader('views', True, 'Views'),
                8: SortableHeader('total_answers', 'True', 'Answers'),
                9: SortableHeader('username', False, 'User')
            }

    tmp_recs = get_sorted_list(request, questions, header, raw_get_data)
    ordering = get_field_index(raw_get_data)
    paginator = Paginator(tmp_recs, 20)
    page = request.GET.get('page')
    try:
        questions = paginator.page(page)
    except PageNotAnInteger:
        questions = paginator.page(1)
    except EmptyPage:
        questions = paginator.page(paginator.num_pages)
    attach_usernames(questions)
    context = {
        'questions': questions,
        'header': header,
        'ordering': ordering
        }
    return render(request, 'website/templates/filter.html', context)

def has_role(user, request=None):
    if not (user and user.is_authenticated):
        return False
    if user.groups.exists():
        return True
    if Participant.objects.filter(user_id=user.id).exists():
        return True
    if request is not None and request.session.get(SOCIAL_SSO_VERIFIED_SESSION_KEY):
        return True
    return False

def show_question_form_again(request, user_has_role):
    """The page of a new question with everything that was typed in."""
    category = request.POST.get('category')
    tutorial = request.POST.get('tutorial')
    minute_range = request.POST.get('minute_range') or None
    second_range = request.POST.get('second_range') or None
    context = {
        'form': NewQuestionForm(request.POST, category=category, tutorial=tutorial,
                                minute_range=minute_range, second_range=second_range),
        'category': category,
        'tutorial': tutorial,
        'minute_range': minute_range,
        'second_range': second_range,
        'recaptcha_site_key': settings.RECAPTCHA_SITE_KEY,
        'require_recaptcha': not user_has_role,
    }
    context.update(csrf(request))
    return render(request, 'website/templates/new-question.html', context)


@login_required
def new_question(request):
    context = {}
    if request.method == 'POST':
        user_has_role = has_role(request.user, request)
        if limit_reached(request.user):
            messages.error(request, QUESTION_LIMIT_MESSAGE)
            return show_question_form_again(request, user_has_role)
        
        # only require captcha for users without a role
        if not user_has_role:
            
            recaptcha_response = request.POST.get('g-recaptcha-response', '')
            
            if not recaptcha_response:
                messages.error(request, "Please complete the reCAPTCHA verification.")
                _cat = request.POST.get('category')
                _tut = request.POST.get('tutorial')
                _min = request.POST.get('minute_range') or None
                _sec = request.POST.get('second_range') or None
                form = NewQuestionForm(request.POST, category=_cat, tutorial=_tut,
                                       minute_range=_min, second_range=_sec)
                context['form'] = form
                context['category'] = _cat
                context['tutorial'] = _tut
                context['minute_range'] = _min
                context['second_range'] = _sec
                context['recaptcha_site_key'] = settings.RECAPTCHA_SITE_KEY
                context['require_recaptcha'] = True
                context.update(csrf(request))
                return render(request, 'website/templates/new-question.html', context)
            
            # verify with google
            recaptcha_verification_url = settings.RECAPTCHA_VERIFY_URL
            recaptcha_data = {
                'secret': settings.RECAPTCHA_SECRET_KEY,
                'response': recaptcha_response
            }
            
            try:
                recaptcha_result = requests.post(recaptcha_verification_url, data=recaptcha_data, timeout=5)
                recaptcha_result.raise_for_status()
                recaptcha_json = recaptcha_result.json()
            except requests.RequestException as e:
                messages.error(request, "Error verifying reCAPTCHA. Please try again.")
                _cat = request.POST.get('category')
                _tut = request.POST.get('tutorial')
                _min = request.POST.get('minute_range') or None
                _sec = request.POST.get('second_range') or None
                form = NewQuestionForm(request.POST, category=_cat, tutorial=_tut,
                                       minute_range=_min, second_range=_sec)
                context['form'] = form
                context['category'] = _cat
                context['tutorial'] = _tut
                context['minute_range'] = _min
                context['second_range'] = _sec
                context['recaptcha_site_key'] = settings.RECAPTCHA_SITE_KEY
                context['require_recaptcha'] = True
                context.update(csrf(request))
                return render(request, 'website/templates/new-question.html', context)
            
            # check if verification was successful
            if not recaptcha_json.get('success', False):
                messages.error(request, "reCAPTCHA verification failed. Please try again.")
                _cat = request.POST.get('category')
                _tut = request.POST.get('tutorial')
                _min = request.POST.get('minute_range') or None
                _sec = request.POST.get('second_range') or None
                form = NewQuestionForm(request.POST, category=_cat, tutorial=_tut,
                                       minute_range=_min, second_range=_sec)
                context['form'] = form
                context['category'] = _cat
                context['tutorial'] = _tut
                context['minute_range'] = _min
                context['second_range'] = _sec
                context['recaptcha_site_key'] = settings.RECAPTCHA_SITE_KEY
                context['require_recaptcha'] = True
                context.update(csrf(request))
                return render(request, 'website/templates/new-question.html', context)
        
        form = NewQuestionForm(request.POST)
        if form.is_valid():
            cleaned_data = form.cleaned_data
            question = Question()
            question.uid = request.user.id
            question.category = cleaned_data['category'].replace(' ', '-')
            question.tutorial = cleaned_data['tutorial'].replace(' ', '-')
            question.minute_range = cleaned_data['minute_range']
            question.second_range = cleaned_data['second_range']
            question.title = cleaned_data['title']
            question.body = cleaned_data['body']
            question.views = 1
            if not user_has_role:
                question.status = 2 # mark as spam by default for non verified users

            question.save()
            # The team gets one mail an hour with all new questions: manage.py mail_new_questions
            return HttpResponseRedirect('/')

        # If form not valid -> re-render with errors
        return show_question_form_again(request, user_has_role)

    else:
        # GET request -> render empty form
        if limit_reached(request.user):
            messages.error(request, QUESTION_LIMIT_MESSAGE)     # before somebody types a long text
        category = request.GET.get('category', None)
        tutorial = request.GET.get('tutorial', None)
        minute_range = request.GET.get('minute_range', None)
        second_range = request.GET.get('second_range', None)

        if not (category or tutorial or minute_range or second_range):
            referer = request.META.get('HTTP_REFERER')
            if referer:
                import re
                from urllib.parse import urlparse
                path = urlparse(referer).path
                # Match /question/<question_id>/
                match = re.search(r'/question/(\d+)/', path)
                if match:
                    question_id = match.group(1)
                    try:
                        #from website.models import Question
                        question = Question.objects.get(id=question_id)
                        # Replace hyphens with spaces to match ChoiceField choice values
                        category = question.category.replace('-', ' ')
                        tutorial = question.tutorial.replace('-', ' ')
                        minute_range = question.minute_range
                        second_range = question.second_range
                    except Question.DoesNotExist:
                        pass

        # pass minute_range and second_range value to NewQuestionForm to populate on select
        form = NewQuestionForm(category=category, tutorial=tutorial,
                               minute_range=minute_range, second_range=second_range)
        context['category'] = category
        context['tutorial'] = tutorial
        context['minute_range'] = minute_range
        context['second_range'] = second_range
        context['form'] = form
        context['recaptcha_site_key'] = settings.RECAPTCHA_SITE_KEY
        # check if user needs to complete captcha
        # user_has_role = request.user.is_authenticated and request.user.groups.exists()
        user_has_role = has_role(request.user, request)
        context['require_recaptcha'] = not user_has_role
        context.update(csrf(request))
        return render(request, 'website/templates/new-question.html', context)

# Notification Section


@login_required
def user_questions(request, user_id):
    marker = request.GET.get('marker', '')
    marker = int(marker) if marker.isdecimal() else 0

    if str(user_id) == str(request.user.id):
        total = Question.objects.filter(uid=user_id).count()
        total = int(total - (total % 10 - 10))
        questions = Question.objects.filter(uid=user_id).order_by('date_created').reverse()[marker:marker + 10]

        context = {
            'questions': questions,
            'total': total,
            'marker': marker
        }
        return render(request, 'website/templates/user-questions.html', context)
    return HttpResponse("go away")


@login_required
def user_answers(request, user_id):
    marker = request.GET.get('marker', '')
    marker = int(marker) if marker.isdecimal() else 0

    if str(user_id) == str(request.user.id):
        total = Answer.objects.filter(uid=user_id).count()
        total = int(total - (total % 10 - 10))
        answers = Answer.objects.filter(uid=user_id).order_by('date_created').reverse()[marker:marker + 10]
        context = {
            'answers': answers,
            'total': total,
            'marker': marker
        }
        return render(request, 'website/templates/user-answers.html', context)
    return HttpResponse("go away")


@login_required
def user_notifications(request, user_id):
    if str(user_id) == str(request.user.id):
        notifications = list(Notification.objects.filter(uid=user_id).order_by('-date_created'))

        # Read the questions, answers and posters in bulk
        questions = Question.objects.defer('body').in_bulk({n.qid for n in notifications if n.qid})
        answers = Answer.objects.defer('body').in_bulk({n.aid for n in notifications if n.aid})
        users = dict(User.objects.filter(id__in={n.pid for n in notifications if n.pid}).values_list('id', 'username'))

        for n in notifications:
            n.cached_question = questions.get(n.qid)
            n.cached_answer = answers.get(n.aid)
            n.cached_poster = users.get(n.pid, "Unknown User")

        context = {
            'notifications': notifications
        }
        return render(request, 'website/templates/notifications.html', context)
    return HttpResponse("go away ...")


@login_required
def clear_notifications(request):
    Notification.objects.filter(uid=request.user.id).delete()
    return HttpResponseRedirect("/user/{0}/notifications/".format(request.user.id))


def search(request):
    categories = _get_home_categories()
    context = {
        'categories': categories
    }
    return render(request, 'website/templates/search.html', context)

# Ajax Section
# All the ajax views go below


def ajax_category(request):
    categories = _get_home_categories()
    context = {
        'categories': categories
    }
    return render(request, 'website/templates/ajax_categories.html', context)


@require_POST
def ajax_tutorials(request):
    if request.method == 'POST':
        category = request.POST.get('category')
        tutorials = TutorialDetails.objects.using('spoken').filter(
            foss__foss=category).order_by('level', 'order')
        context = {
            'tutorials': tutorials
        }
        return render(request, 'website/templates/ajax-tutorials.html', context)


@require_POST
def ajax_duration(request):
    if request.method == 'POST':
        category = request.POST['category']
        tutorial = request.POST['tutorial']
        video_detail = get_object_or_404(TutorialDetails, foss__foss=category, tutorial=tutorial)
        video_resource = get_object_or_404(TutorialResources, tutorial_detail_id=video_detail.id, language__name='English')
        video_path = '{0}/{1}/{2}/{3}'.format(
            settings.VIDEO_PATH,
            str(video_detail.foss_id),
            str(video_detail.id),
            video_resource.video
        )

        try:
            minutes = get_video_info(video_path)['minutes']
        except Exception as e:
            # Without the video people can still choose any minute.
            logger.warning('No length for the video of tutorial %s: %s', video_detail.id, e)
            minutes = 59
        seconds = 60
        context = {
            'minutes': minutes,
            'seconds': seconds,
        }
        return render(request, 'website/templates/ajax-duration.html', context)


@login_required
def ajax_question_update(request):
    if request.method == 'POST':
        qid = request.POST['question_id']
        title = request.POST['question_title']
        body = request.POST['question_body']
        question = get_object_or_404(Question, pk=qid)
        if can_edit(user=request.user, obj=question) or can_hide_delete(user=request.user, obj=question):
            question.title = title
            question.body = body
            question.save()
            return HttpResponse("saved")

    return HttpResponseForbidden("Not Authorised")


@login_required
def ajax_details_update(request):
    if request.method == 'POST':
        qid = request.POST['qid']
        category = request.POST['category']
        category = category.replace(' ', '-')
        tutorial = request.POST['tutorial']
        tutorial = tutorial.replace(' ', '-')
        minute_range = request.POST['minute_range']
        second_range = request.POST['second_range']
        question = get_object_or_404(Question, pk=qid)
        if can_edit(user=request.user, obj=question) or can_hide_delete(user=request.user, obj=question):
            question.category = category
            question.tutorial = tutorial
            question.minute_range = minute_range
            question.second_range = second_range
            question.save()
            return HttpResponse("saved")

    return HttpResponseForbidden("Not Authorised")


@login_required
def ajax_answer_update(request):
    if request.method == 'POST':
        aid = request.POST['answer_id']
        body = request.POST['answer_body']
        answer = get_object_or_404(Answer, pk=aid)
        if can_edit(user=request.user, obj=answer):
            answer.body = body
            answer.save()
            return HttpResponse("saved")

    return HttpResponseForbidden("Not Authorised")


@login_required
def ajax_answer_delete(request):
    if request.method == 'POST':
        aid = request.POST['answer_id']
        answer = get_object_or_404(Answer, pk=aid)
        if can_edit(user=request.user, obj=answer):
            answer.delete()
            return HttpResponse("deleted")

    return HttpResponseForbidden("Not Authorised")


@login_required
def ajax_answer_comment_update(request):
    if request.method == "POST":
        comment_id = request.POST["comment_id"]
        comment_body = request.POST["comment_body"]
        comment = get_object_or_404(AnswerComment, pk=comment_id)
        if can_edit(user=request.user, obj=comment):
            comment.body = comment_body
            comment.save()
            return HttpResponse("saved")

    return HttpResponseForbidden("Not Authorised")


@require_POST
def ajax_similar_questions(request):
    if request.method == 'POST':
        category = request.POST['category'].replace(' ','-')
        tutorial = request.POST['tutorial'].replace(' ','-')
        title = request.POST['title']
        user_title = clean_user_data(title)
        # Increase the threshold as the Forums questions increase
        THRESHOLD = 0.3
        top_ques = []
        questions = Question.objects.defer('body').filter(category=category, tutorial=tutorial).order_by('id')
        for question in questions:
             question.similarity= get_similar_questions(user_title,question.title)
             if question.similarity >= THRESHOLD:
                top_ques.append(question)
        top_ques = sorted(top_ques,key=lambda x : x.similarity, reverse=True)
        context = {
            'questions': top_ques,
            'questions_count':len(top_ques)
        }
        return render(request, 'website/templates/ajax-similar-questions.html', context)


@login_required
def ajax_notification_remove(request):
    if request.method == "POST":
        nid = request.POST["notification_id"]
        notification = get_object_or_404(Notification, pk=nid)
        if notification.uid == request.user.id:
            notification.delete()
            return HttpResponse("removed")
    return HttpResponseForbidden("failed")


@login_required
def ajax_delete_question(request):
    result = False
    if request.method == "POST":
        key = request.POST['question_id']
        question = get_object_or_404(Question, pk=key)
        if can_edit(user=request.user, obj=question) or can_hide_delete(user=request.user, obj=question):
            question.delete()
            result = True
    return HttpResponse(json.dumps(result), content_type='application/json')


@login_required
def ajax_hide_question(request):
    result = False
    if request.method == "POST":
        key = request.POST['question_id']
        question = get_object_or_404(Question, pk=key)
        if can_edit(user=request.user, obj=question) or can_hide_delete(user=request.user, obj=question):
            question.status = 0
            if request.POST['status'] in ('0', '2'):
                question.status = 1
            question.save()
            result = True
    return HttpResponse(json.dumps(result))


@require_POST
def ajax_keyword_search(request):
    if request.method == "POST":
        key = request.POST['key']
        questions = Question.objects.defer('body').filter(
            Q(title__icontains=key) | Q(category__icontains=key) |
            Q(tutorial__icontains=key) | Q(body__icontains=key), status=1
            ).order_by('-date_created')
        paginator = Paginator(questions, 20)
        page = request.POST.get('page')
        try:
            questions = paginator.page(page)
        except PageNotAnInteger:
            questions = paginator.page(1)
        except EmptyPage:
            questions = paginator.page(paginator.num_pages)
        attach_usernames(questions)
        context = {
            'questions': questions
        }
        return render(request, 'website/templates/ajax-keyword-search.html', context)


@require_POST
def ajax_time_search(request):
    if request.method == "POST":
        category = request.POST.get('category')
        tutorial = request.POST.get('tutorial')
        minute_range = request.POST.get('minute_range')
        second_range = request.POST.get('second_range')
        questions = Question.objects.none()
        if category:
            questions = Question.objects.defer('body').filter(category=category.replace(' ', '-'), status=1)
        if tutorial:
            questions = questions.filter(tutorial=tutorial.replace(' ', '-'))
        if minute_range:
            questions = questions.filter(minute_range=minute_range)
        if second_range:
            questions = questions.filter(second_range=second_range)
        attach_usernames(questions)
        context = {
            'questions': questions
        }
        return render(request, 'website/templates/ajax-time-search.html', context)


def forums_mail(to='', subject='', message=''):
    # Start of email send
    email = EmailMultiAlternatives(
        subject, '', 'forums',
        [address.strip() for address in to.split(',')],
        headers={"Content-type": "text/html;charset=iso-8859-1"}
    )
    email.attach_alternative(message, "text/html")
    email.send(fail_silently=True)
    # End of email send

# daily notifications for unanswered questions.


def unanswered_notification(request):
    questions = Question.objects.defer('body').filter(status=1, answer__isnull=True).order_by('id')
    total_count = 0
    message = """
        The following questions are left unanswered.
        Please take a look at them. <br><br>
    """
    for question in questions:
        total_count += 1
        message += """
                #{0}<br>
                Title: <b>{1}</b><br>
                Category: <b>{2}</b><br>
                Link: <b>{3}</b><br>
                <hr>
            """.format(
            total_count,
            question.title,
            question.category,
            'http://forums.spoken-tutorial.org/question/' + str(question.id)
        )
    to = "team@spoken-tutorial.org, team@fossee.in"
    subject = "Unanswered questions in the forums."
    if total_count:
        forums_mail(to, subject, message)
    return HttpResponse(message)


def verify_filter_access(request):
    if request.method != 'POST':
        return HttpResponseForbidden("Invalid request method")
    
    token = request.POST.get('token', "").strip()
    next_url = request.POST.get('next', "").strip()

    if not token:
        return HttpResponseForbidden("Missing captcha token")

    try:
        data = {'secret': settings.RECAPTCHA_V3_SECRET_KEY, 'response': token}
        resp = requests.post(settings.RECAPTCHA_VERIFY_URL, data, timeout=5)
        result = resp.json()
    except Exception:
        return HttpResponseForbidden("Captcha verification service unavailable")
    
    success = result.get('success', False)
    score = result.get('score', 0.0)
    action = result.get('action', "")
    

    # Tune score threshold as needed.
    if not success:
        return HttpResponseForbidden("Captcha verification failed")
    if action != 'filter_page':
        return HttpResponseForbidden("Invalid captcha action")
    if score < 0.5:
        return HttpResponseForbidden("Request looks suspicious")

    # kept in a signed cookie, not in a session: robots made a million sessions a day that way
    return remember_verified(HttpResponseRedirect(safe_next_url(request, next_url)))
