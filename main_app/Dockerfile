# syntax=docker/dockerfile:1

# Compile the SCSS. The build context is the repo root, so this stage can read
# scss/, which the main app shares with the React build (6g, 5e).
FROM node:22-slim AS sass
WORKDIR /build
COPY scss/ ./scss
RUN npm install -g sass \
    && sass scss/main.scss /build/main.css --style=compressed --no-source-map

# Build the React brand list into main_app/static/brand (5g).
FROM node:22-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./frontend/
RUN cd frontend && npm ci
COPY scss/ ./scss
COPY frontend/ ./frontend/
RUN cd frontend && npm run build

FROM python:3.15.2-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 app \
    && mkdir /data \
    && chown app:app /data

WORKDIR /app

COPY main_app/requirements.txt .
# The token exists only for this command. It is not written to git config or to a layer.
RUN --mount=type=secret,id=github_token,env=GITHUB_TOKEN \
    GIT_CONFIG_COUNT=1 \
    GIT_CONFIG_KEY_0="url.https://x-access-token:${GITHUB_TOKEN}@github.com/.insteadOf" \
    GIT_CONFIG_VALUE_0="https://github.com/" \
    pip install --no-cache-dir -r requirements.txt

COPY main_app/ ./
COPY --from=sass /build/main.css ./static/css/main.css
COPY --from=frontend /build/main_app/static/brand/brand-list.js ./static/brand/brand-list.js
RUN chown -R app:app /app

USER app

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
