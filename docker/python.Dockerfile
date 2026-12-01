FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Kod se u razvoju montira preko volumena, ali COPY cini image samostalnim.
COPY api /app/api
COPY generator /app/generator
COPY config.json /app/config.json

EXPOSE 8000

# Podrazumevano pokrece CRUD API; HTML se generise kroz `python -m generator html`.
CMD ["python", "-m", "api", "--config", "config.json", "--host", "0.0.0.0"]
