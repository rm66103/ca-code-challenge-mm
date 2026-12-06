FROM python:3.15.2-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# The export volume takes its ownership from /export the first time it is mounted.
RUN useradd --create-home --uid 1000 app \
    && mkdir /export \
    && chown app:app /export

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

USER app

CMD ["python", "export.py"]
