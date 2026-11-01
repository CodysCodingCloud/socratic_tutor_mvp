FROM python:3.11-slim
WORKDIR /seed
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
CMD ["python", "seed_if_needed.py"]
