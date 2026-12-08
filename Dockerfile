FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY . .
ENV HOST=0.0.0.0 PORT=8000
EXPOSE 8000
# one worker: the demo keeps its state in one process when DATA_BACKEND=memory
CMD ["gunicorn", "-w", "1", "--threads", "4", "-b", "0.0.0.0:8000", "app:app"]
