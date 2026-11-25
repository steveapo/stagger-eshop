"""WSGI entry point: the object a web server calls for every request.

WSGI is the standard interface between a Python web server and a Python web
application. The server imports this module and calls ``application``.

Who uses it:
- Vercel: it finds manage.py, reads WSGI_APPLICATION from settings.py
  ("stagger.wsgi.application") and serves that object. The name must be
  exactly ``application``.
- Gunicorn, for a production-style run on your own machine:
  gunicorn stagger.wsgi

https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

# Tell Django which settings file to load, unless the host already did.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "stagger.settings")

application = get_wsgi_application()
