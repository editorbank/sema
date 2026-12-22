FROM registry.astralinux.ru/astra/ubi18:1.8.6

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TMPDIR=/tmp \
    HOME=/tmp

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /app/requirements.txt

COPY app /app/app

EXPOSE 8080
USER 1000:1000
CMD ["python3", "-m", "app.main"]
