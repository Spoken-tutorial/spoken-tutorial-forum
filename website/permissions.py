def _group_names(user):
    """The names of the user's groups on the main site, read only once for a page."""
    names = getattr(user, '_forum_group_names', None)
    if names is None:
        names = set(user.groups.values_list('name', flat=True)) if user.is_authenticated else set()
        user._forum_group_names = names
    return names


def is_administrator(user):
    return bool(user) and 'Administrator' in _group_names(user)


def is_forumsadmin(user):
    return bool(user) and 'Forums-Admin' in _group_names(user)
