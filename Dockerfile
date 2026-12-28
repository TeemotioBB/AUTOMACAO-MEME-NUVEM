FROM python:3.12-slim
WORKDIR /app
COPY ajustes.py main.py services.py instagram.py fila.py ./
ENV PYTHONUNBUFFERED=1
CMD ["python","main.py"]
