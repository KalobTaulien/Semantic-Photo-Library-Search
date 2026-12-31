# Production image. Development uses the Dockerfile at the repo root.

# Runs on the build machine's own architecture, since its output is plain files.
FROM --platform=$BUILDPLATFORM node:24-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
# Tailwind scans the templates to decide which classes to include.
COPY templates /app/templates
RUN npm run build

FROM python:3.12-slim
# The MALLOC settings make freed image buffers go back to the system, where
# otherwise every worker thread would hold on to its own.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MALLOC_ARENA_MAX=2 \
    MALLOC_MMAP_THRESHOLD_=1048576
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=frontend /app/frontend/dist frontend/dist

# These are placeholders for this one command and aren't kept in the image. The
# media volume takes its ownership from the directory created here.
RUN DJANGO_SECRET_KEY=build DATABASE_URL=postgres://build python manage.py collectstatic --noinput \
    && useradd --uid 1001 --create-home app \
    && install -d -o app media
USER app

EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", "--timeout", "120", "--worker-tmp-dir", "/dev/shm"]
