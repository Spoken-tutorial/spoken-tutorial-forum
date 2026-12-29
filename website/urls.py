from django.urls import re_path

from website import views
app_name = 'website'
urlpatterns = [
    re_path(r'^$', views.home, name='home'),
    re_path(r'^questions/$', views.questions, name='questions'),
    re_path(r'^hidden-questions/$', views.hidden_questions, name='hidden_questions'),
    re_path(r'^question/(?P<question_id>\d+)/$', views.get_question, name='get_question'),
    re_path(r'^question/(?P<question_id>\d+)/(?P<pretty_url>.+)/$', views.get_question, name='get_question'),
    re_path(r'^question-answer/$', views.question_answer, name='question_answer'),
    re_path(r'^answer-comment/$', views.answer_comment, name='answer_comment'),
    re_path(r'^filter/(?P<category>[^/]+)/$', views.filter, name='filter'),
    re_path(r'^filter/(?P<category>[^/]+)/(?P<tutorial>[^/]+)/$', views.filter, name='filter'),
    re_path(r'^filter/(?P<category>[^/]+)/(?P<tutorial>[^/]+)/(?P<minute_range>[^/]+)/$', views.filter,
        name='filter'),
    re_path(r'^filter/(?P<category>[^/]+)/(?P<tutorial>[^/]+)/(?P<minute_range>[^/]+)/(?P<second_range>[^/]+)/$',
        views.filter, name='filter'),
    re_path(r'^new-question/$', views.new_question, name='new_question'),
    re_path(r'^user/(?P<user_id>\d+)/notifications/$', views.user_notifications, name='user_notifications'),
    re_path(r'^user/(?P<user_id>\d+)/questions/$', views.user_questions, name='user_questions'),
    re_path(r'^user/(?P<user_id>\d+)/answers/$', views.user_answers, name='user_answers'),
    re_path(r'^clear-notifications/$', views.clear_notifications, name='clear_notifications'),
    re_path(r'^search/$', views.search, name='search'),
    re_path(r'^unanswered-notification/$', views.unanswered_notification, name='unanswered_notification'),

    # Ajax helpers
    re_path(r'^ajax-tutorials/$', views.ajax_tutorials, name='ajax_tutorials'),
    re_path(r'^ajax-duration/$', views.ajax_duration, name='ajax_duration'),
    re_path(r'^ajax-question-update/$', views.ajax_question_update, name='ajax_question_update'),
    re_path(r'^ajax-details-update/$', views.ajax_details_update, name='ajax_details_update'),
    re_path(r'^ajax-answer-update/$', views.ajax_answer_update, name='ajax_answer_update'),
    re_path(r'^ajax-answer-delete/$', views.ajax_answer_delete, name='ajax_answer_delete'),
    re_path(r'^ajax-answer-comment-update/$', views.ajax_answer_comment_update,
        name='ajax_answer_comment_update'),
    re_path(r'^ajax-similar-questions/$', views.ajax_similar_questions, name='ajax_similar_questions'),
    re_path(r'^ajax-notification-remove/$', views.ajax_notification_remove, name='ajax_notification_remove'),
    re_path(r'^ajax-keyword-search/$', views.ajax_keyword_search, name='ajax_keyword_search'),
    re_path(r'^ajax-time-search/$', views.ajax_time_search, name='ajax_time_search'),
    re_path(r'^ajax-delete-question/$', views.ajax_delete_question, name='ajax_delete_question'),
    re_path(r'^ajax-hide-question/$', views.ajax_hide_question, name='ajax_hide_question'),

    #captcha
    re_path(r'^verify-filter-access/$', views.verify_filter_access, name='verify_filter_access'),
]
