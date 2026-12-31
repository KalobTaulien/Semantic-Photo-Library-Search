from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(env_file)

DEBUG = env.bool("DJANGO_DEBUG", default=False)
# Only debug mode gets a fallback key; production refuses to start without its own.
SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-local-dev-key") if DEBUG else env("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_vite",
    "django_htmx",
    "common",
    "accounts",
    "photos",
    "search",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL"),
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "frontend" / "dist"]


def is_immutable_static_file(path, url):
    """Vite puts a content hash in every filename under assets/, so those can be cached forever."""
    return url.startswith("/static/assets/")


WHITENOISE_IMMUTABLE_FILE_TEST = is_immutable_static_file

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "photos:library"
LOGOUT_REDIRECT_URL = "accounts:login"

# Whether anyone can create an account without an invitation. Off in production
# unless asked for, since every upload costs money. Invitations always work.
ALLOW_SIGNUP = env.bool("ALLOW_SIGNUP", default=DEBUG)

# Max size (bytes) accepted for a single uploaded photo.
MAX_UPLOAD_SIZE = 15 * 1024 * 1024
# Max width x height. A small file can still decode to an image that fills the worker's memory.
# JPEGs get a higher limit because they can be decoded at reduced size.
MAX_JPEG_PIXELS = 50_000_000
MAX_OTHER_PIXELS = 25_000_000
# Refuse uploads once the disk has less than this free, for servers shared with other apps.
MIN_FREE_DISK_BYTES = env.int("MIN_FREE_DISK_GB", default=0) * 1024**3

if not DEBUG:
    # In production the app is only reachable through a reverse proxy that ends
    # TLS and sets this header itself (see deploy/).
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# Django only emails errors when DEBUG is off; send them to the container logs instead.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

# django-vite: no dev server -- Vite/Tailwind/npm run on the host and build
# into frontend/dist, which Django serves itself (via STATICFILES_DIRS below)
# on :8000. Run `npm run build` (or `npm run dev` to watch) inside frontend/
# whenever JS/CSS changes.
DJANGO_VITE = {
    "default": {
        "dev_mode": False,
        "manifest_path": BASE_DIR / "frontend" / "dist" / ".vite" / "manifest.json",
    }
}

# Celery
CELERY_BROKER_URL = env("REDIS_URL", default="redis://redis:6379/0")
CELERY_RESULT_BACKEND = env("REDIS_URL", default="redis://redis:6379/0")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TASK_TRACK_STARTED = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
# How long until a task whose worker died is handed out again.
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 10 * 60}

# OpenAI / LangChain. Model names are plain config on purpose -- check your
# OpenAI account/docs for the current vision-capable model name rather than
# trusting a value written down in the past.
OPENAI_API_KEY = env("OPENAI_API_KEY", default="")
OPENAI_VISION_MODEL = env("OPENAI_VISION_MODEL", default="")
OPENAI_EMBEDDING_MODEL = env("OPENAI_EMBEDDING_MODEL", default="text-embedding-3-small")
OPENAI_EMBEDDING_DIMENSIONS = env.int("OPENAI_EMBEDDING_DIMENSIONS", default=1536)
