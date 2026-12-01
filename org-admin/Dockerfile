FROM python:3.12-slim

WORKDIR /app
COPY sha512_crypt.py dms_store.py org_store.py app.py /app/
COPY static /app/static

ENV ORG_ADMIN_HOST=0.0.0.0
ENV ORG_ADMIN_PORT=1870
ENV DMS_CONFIG=/dms/config

EXPOSE 1870
CMD ["python3", "app.py"]
