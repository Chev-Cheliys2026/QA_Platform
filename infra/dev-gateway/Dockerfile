FROM python:3.14.2-slim-bookworm

WORKDIR /app
COPY gateway.py ./gateway.py

USER 65532:65532
EXPOSE 8080
CMD ["python", "gateway.py"]
