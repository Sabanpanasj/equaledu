FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt requirements-turso.txt ./
RUN pip install --no-cache-dir -r requirements-turso.txt
COPY . .
# run as an unprivileged user
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser
EXPOSE 8000
# Secrets are passed at runtime (docker run -e / platform secrets) — never baked into the image.
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:8000", "--access-logfile", "-", "app:app"]
