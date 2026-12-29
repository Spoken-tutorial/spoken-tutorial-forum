from django.db import models
from django.contrib.auth import get_user_model
from django.urls import NoReverseMatch, reverse
from django.utils.functional import cached_property

User = get_user_model()


class Question(models.Model):
    uid = models.IntegerField()
    category = models.CharField(max_length=200)
    tutorial = models.CharField(max_length=200)
    minute_range = models.CharField(max_length=10)
    second_range = models.CharField(max_length=10)
    title = models.CharField(max_length=200)
    body = models.TextField()
    date_created = models.DateTimeField(auto_now_add=True)
    date_modified = models.DateTimeField(auto_now=True)
    views = models.IntegerField(default=1)
    status = models.IntegerField(default=1) # 2 = spam
    last_active = models.DateTimeField(null=True)
    last_post_by = models.IntegerField(null=True)
    # votes = models.IntegerField(default=0)

    def user(self):
        cached_username = getattr(self, "cached_user", None)
        if cached_username is not None:
            return cached_username
        user = User.objects.get(id=self.uid)
        username = user.username
        self.cached_user = username
        return username
    
    def last_post_user(self):
        cached_username = getattr(self, "cached_last_post_user", None)
        if cached_username is not None:
            return cached_username
        user = User.objects.filter(id=self.last_post_by).first()
        username = user.username if user else "Unknown User"
        self.cached_last_post_user = username
        return username

    @cached_property
    def filter_urls(self):
        """
        Addresses of the lists with the same category, tutorial, minute and second. An old question has no minute: its links
        lead to the list of the tutorial (before, one such question made the whole page fail).
        """
        parts = [self.category, self.tutorial, self.minute_range, self.second_range]
        urls, url = {}, reverse('website:questions')
        for number, name in enumerate(('category', 'tutorial', 'minute', 'second'), 1):
            try:
                url = reverse('website:filter', args=parts[:number])
            except NoReverseMatch:
                pass
            urls[name] = url
        return urls

    class Meta:
        get_latest_by = "date_created"


class QuestionVote(models.Model):
    uid = models.IntegerField()
    question = models.ForeignKey(Question, on_delete=models.CASCADE,)


class QuestionComment(models.Model):
    uid = models.IntegerField()
    question = models.ForeignKey(Question, on_delete=models.CASCADE,)
    body = models.TextField()
    date_created = models.DateTimeField(auto_now_add=True)
    date_modified = models.DateTimeField(auto_now=True)


class Answer(models.Model):
    uid = models.IntegerField()
    question = models.ForeignKey(Question, on_delete=models.CASCADE,)
    body = models.TextField()
    date_created = models.DateTimeField(auto_now_add=True)
    date_modified = models.DateTimeField(auto_now=True)
    # votes = models.IntegerField(default=0)

    def user(self):
        cached_username = getattr(self, "cached_user", None)
        if cached_username is not None:
            return cached_username
        user = User.objects.get(id=self.uid)
        username = user.username
        self.cached_user = username
        return username


class AnswerVote(models.Model):
    uid = models.IntegerField()
    answer = models.ForeignKey(Answer, on_delete=models.CASCADE,)


class AnswerComment(models.Model):
    uid = models.IntegerField()
    answer = models.ForeignKey(Answer, on_delete=models.CASCADE,)
    body = models.TextField()
    date_created = models.DateTimeField(auto_now_add=True)
    date_modified = models.DateTimeField(auto_now=True)

    def user(self):
        cached_username = getattr(self, "cached_user", None)
        if cached_username is not None:
            return cached_username
        user = User.objects.get(id=self.uid)
        username = user.username
        self.cached_user = username
        return username


class Notification(models.Model):
    uid = models.IntegerField()
    pid = models.IntegerField()
    qid = models.IntegerField()
    aid = models.IntegerField(default=0)
    cid = models.IntegerField(default=0)
    date_created = models.DateTimeField(auto_now_add=True)

    def poster(self):
        cached_username = getattr(self, "cached_poster", None)
        if cached_username is not None:
            return cached_username
        user = User.objects.get(id=self.pid)
        username = user.username
        self.cached_poster = username
        return username

# CDEEP database created using inspectdb arg of manage.py
