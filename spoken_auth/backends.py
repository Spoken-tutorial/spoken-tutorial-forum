from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password

User = get_user_model()


class DrupalAuthBackend:
    """
    Login with the username and password of the main site (spoken-tutorial.org).

    The password is only checked. It is never stored again in another form here (User.check_password() would do that):
    this is left to the main site, to which the accounts belong.
    """

    def authenticate(self, request, username=None, password=None):
        try:
            user = User.objects.get(username=username, is_active=True)
        except User.DoesNotExist:
            return None
        if check_password(password, user.password):
            return user
        return None

    def get_user(self, user_id):
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None
