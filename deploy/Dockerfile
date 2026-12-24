FROM registry.astralinux.ru/astra/ubi18:1.8.6

ENV PYTHONDONTWRITEBYTECODE=1         PYTHONUNBUFFERED=1         TMPDIR=/tmp         HOME=/tmp

WORKDIR /app
COPY sema /app/sema

RUN pip install --no-cache-dir "aiohttp>=3.9,<4" "pytest>=7" "pytest-asyncio>=0.21"

EXPOSE 8080
CMD ["python", "-m", "app.main"]
