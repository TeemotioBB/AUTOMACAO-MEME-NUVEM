FROM python:3.12-slim
WORKDIR /app
RUN python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: Pillow==13.0.0
COPY agenda.py ajustes.py main.py services.py instagram.py fila.py visao.py colar.py colar.jar legenda-reel.txt ./
ENV PYTHONUNBUFFERED=1
CMD ["python","agenda.py"]
