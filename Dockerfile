FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements ./requirements
RUN python -m pip install --no-cache-dir -r requirements/dev.txt

COPY . .

RUN useradd --create-home --uid 10001 agentwallet && chown -R agentwallet:agentwallet /app
USER agentwallet

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

