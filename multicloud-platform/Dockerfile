FROM hashicorp/terraform:1.9 AS tf
FROM python:3.12-slim
COPY --from=tf /bin/terraform /usr/local/bin/terraform
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY terraform terraform
RUN useradd -m mcap && mkdir data && chown mcap data
USER mcap
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
