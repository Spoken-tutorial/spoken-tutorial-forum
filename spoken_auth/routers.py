class DrupalAuthRouter(object):
    """Accounts, groups, FOSS and tutorials are in the database of the main site ('spoken'), all others in 'default'."""

    def db_for_read(self, model, **hints):
        if model._meta.app_label == 'spoken_auth':
            return 'spoken'
        return 'default'

    def db_for_write(self, model, **hints):
        if model._meta.app_label == 'spoken_auth':
            return 'spoken'
        return 'default'

    def allow_relation(self, obj1, obj2, **hints):
        return True

    def allow_migrate(self, db, app_label, **hints):
        # The forums never create or change tables of the main site.
        return db == 'default' and app_label != 'spoken_auth'
