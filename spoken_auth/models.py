"""
Tables of the main site (spoken-tutorial.org) that the forums use. They belong to the main site:
managed = False, so that a migration of the forums never touches them.
"""
from django.db import models
from django.contrib.auth.models import AbstractBaseUser
from django.utils.crypto import salted_hmac


class Group(models.Model):
    id = models.IntegerField(primary_key=True)
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        managed = False
        db_table = 'auth_group'


class Users(AbstractBaseUser):
    id = models.AutoField(primary_key=True)
    username = models.CharField(max_length=100, unique=True)
    email = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    groups = models.ManyToManyField(Group, related_name="user_groups", through='UserGroups')
    USERNAME_FIELD = 'username'

    # Nobody has access to /admin/: people with special rights are recognised by their group (website/permissions.py).
    is_staff = False

    def has_perm(self, perm, obj=None):
        return False

    def has_module_perms(self, app_label):
        return False

    def get_session_auth_fallback_hash(self):
        # Logins that began on Django 2.2 stay valid (see forums/sessions.py).
        yield from super().get_session_auth_fallback_hash()
        yield salted_hmac('django.contrib.auth.models.AbstractBaseUser.get_session_auth_hash', self.password).hexdigest()

    class Meta:
        managed = False
        db_table = 'auth_user'


class UserGroups(models.Model):
    id = models.IntegerField(primary_key=True)
    user = models.ForeignKey(Users, on_delete=models.CASCADE,)
    group = models.ForeignKey(Group, on_delete=models.CASCADE,)

    class Meta:
        managed = False
        db_table = 'auth_user_groups'


class FossCategory(models.Model):
    foss = models.CharField(unique=True, max_length=255)
    description = models.TextField()
    status = models.BooleanField(max_length=2)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)
    show_on_homepage = models.PositiveSmallIntegerField(default=0, help_text ='0:Display on home page, 1:Series, 2:Archived')

    class Meta:
        managed = False
        db_table = 'creation_fosscategory'


class Language(models.Model):
    name = models.CharField(max_length=255, unique=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = 'creation_language'


class Level(models.Model):
    level = models.CharField(max_length=255)
    code = models.CharField(max_length=10)

    class Meta:
        managed = False
        db_table = 'creation_level'


class TutorialDetails(models.Model):
    foss = models.ForeignKey(FossCategory, on_delete=models.CASCADE,)
    tutorial = models.CharField(max_length=255)
    order = models.IntegerField()
    level = models.ForeignKey(Level, on_delete=models.CASCADE,)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = 'creation_tutorialdetail'


class TutorialResources(models.Model):
    id = models.IntegerField(primary_key=True)
    tutorial_detail = models.ForeignKey(TutorialDetails, on_delete=models.CASCADE,)
    language = models.ForeignKey(Language, on_delete=models.CASCADE,)
    video = models.TextField()
    status = models.PositiveSmallIntegerField(default=0)

    class Meta:
        managed = False
        db_table = 'creation_tutorialresource'


class Participant(models.Model):
    id = models.IntegerField(primary_key=True)
    email = models.EmailField(max_length=255,null=True)
    user = models.ForeignKey(Users, on_delete=models.PROTECT)

    class Meta:
        managed = False
        db_table = 'training_participant'
