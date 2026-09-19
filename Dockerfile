FROM python:3.11-slim-bookworm

WORKDIR /app

# Install wkhtmltopdf
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       wkhtmltopdf \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 5000

CMD ["python", "app.py"]