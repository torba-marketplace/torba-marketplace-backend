"""Налаштування оточення для pytest.

``config.settings`` читає ``DJANGO_SECRET_KEY`` як обовʼязкову змінну, а ``.env``
у git не зберігається. Root-рівневий conftest імпортується до ``django.setup()``,
тому тут можна підставити тестове значення, не послаблюючи продакшн.
"""

import os

os.environ.setdefault('DJANGO_SECRET_KEY', 'pytest-insecure-secret-key')
os.environ.setdefault('CORS_ALLOWED_ORIGINS', 'http://localhost:3000')
