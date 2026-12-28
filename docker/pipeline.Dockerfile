FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt requirements-test.txt pytest.ini ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-test.txt
COPY config config
COPY disclosure disclosure
COPY tests tests
COPY databricks databricks
COPY web web
COPY results results
RUN chmod -R a+rX /app
ENV PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-m"]
