FROM python:3.12-slim
WORKDIR /app
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: Pillow==13.0.0
COPY ajustes.py main.py services.py instagram.py fila.py visao.py ./
ENV PYTHONUNBUFFERED=1
CMD ["python","main.py"]
