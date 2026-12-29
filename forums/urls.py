from django.contrib import admin
from django.urls import include, path, re_path

from forums import views

urlpatterns = [
    re_path(r'^', include('website.urls', namespace='website')),

    path('admin/', admin.site.urls),

    # User account urls
    re_path(r'^accounts/login/', views.user_login, name='user_login'),
    re_path(r'^accounts/logout/', views.user_logout, name='user_logout'),
    re_path(r'^sso/social-login/$', views.social_sso_login, name='social_sso_login'),
    re_path(r'^accounts/update-password/$', views.updatepassword, name='updatepassword'),

    re_path(r'^robots\.txt', views.robots_txt, name='robots-txt'),
]
