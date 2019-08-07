"""SQLite database settings."""

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': 'debusine.sqlite',
        'TEST': {
            'NAME': 'debusine-test.sqlite',
        }
    }
}
