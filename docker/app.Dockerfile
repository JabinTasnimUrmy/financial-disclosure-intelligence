FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY disclosure disclosure
COPY web web
COPY results results
RUN chmod -R a+rX /app
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["uvicorn", "disclosure.service:app", "--host", "0.0.0.0", "--port", "8000"]
