# core/settings.py
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

# ===== Seguridad (OK para dev) =====
SECRET_KEY = os.environ.get("SECRET_KEY", "django-insecure-un-secret-key-para-desarrollo")
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

# ===== Apps =====
INSTALLED_APPS = [
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.sitemaps",

    # ASGI / WebSockets
    "channels",

    # Apps del proyecto
    "App1.apps.App1Config",
    "Mensajeria.apps.MensajeriaConfig",   # (incluye ready() para signals)
    "Reputacion.apps.ReputacionConfig",
]

# ===== Middleware =====
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"

# ===== Templates =====
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "templates",
            BASE_DIR / "App1" / "templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Unread mensajes para el badge del header
                "Mensajeria.context_processors.mensajes_unread_count",
                "App1.context_processors.user_plan",
                "App1.context_processors.nav_counters",
            ],
        },
    },
]

# ===== WSGI / ASGI =====
WSGI_APPLICATION = "core.wsgi.application"
ASGI_APPLICATION = "core.asgi.application"

# ===== Base de datos (sqlite dev) =====
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# ===== Passwords =====
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ===== Localización =====
LANGUAGE_CODE = "es-ar"
TIME_ZONE = "America/Argentina/Buenos_Aires"
USE_I18N = True
USE_TZ = True

# ===== Static & Media =====
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ===== Auth =====
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"
LOGIN_URL = "login"

# ===== Email (consola en dev) =====
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# ===== Moderación (flag opcional) =====
MODERATION_REQUIRE_APPROVAL = False

# ===== CHANNEL LAYERS =====
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels.layers.InMemoryChannelLayer",  # dev
    }
    # Producción: Redis
    # "default": {
    #     "BACKEND": "channels_redis.core.RedisChannelLayer",
    #     "CONFIG": {"hosts": [("127.0.0.1", 6379)]},
    # }
}

# ===== Mensajería: límites y validaciones de adjuntos =====
MENSAJERIA_MAX_ATTACH_MB = 10  # tamaño máx por archivo
MENSAJERIA_ALLOWED_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".pdf", ".txt", ".doc", ".docx"
}
MENSAJERIA_ALLOWED_MIME = {
    "image/png", "image/jpeg", "image/webp", "image/gif",
    "application/pdf", "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

# Endurecer memoria para subidas (opcional recomendado)
FILE_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024  # 15 MB en memoria (el resto va a disco temporal)

# ===== Antivirus (ClamAV) – no bloqueante =====
CLAMAV_ENABLED = True           # activar/desactivar escaneo
CLAMAV_MODE = "clamd"           # preferido (rápido). Si no hay clamd, cae a clamscan

# Conexión a clamd (elegí uno)
CLAMD_HOST = "127.0.0.1"
CLAMD_PORT = 3310
# o socket Unix:
# CLAMD_UNIX_SOCKET = "/var/run/clamav/clamd.ctl"

# Fallback binario (si no hay clamd)
CLAMSCAN_PATH = "clamscan"
