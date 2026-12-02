FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY inbox_tracker/ inbox_tracker/

# Listen on all interfaces inside the container so -p 5000:5000 works.
ENV HOST=0.0.0.0 \
    PORT=5000 \
    PYTHONUNBUFFERED=1
EXPOSE 5000

CMD ["python", "-m", "inbox_tracker"]
