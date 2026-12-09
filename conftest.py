"""Environment setup for pytest.

``config.settings`` reads ``DJANGO_SECRET_KEY`` as a required variable, and ``.env``
is not stored in git. The root-level conftest is imported before ``django.setup()``,
so a test value can be injected here without weakening production.
"""

import os

os.environ.setdefault('DJANGO_SECRET_KEY', 'pytest-insecure-secret-key')
os.environ.setdefault('CORS_ALLOWED_ORIGINS', 'http://localhost:3000')
