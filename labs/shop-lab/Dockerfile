FROM python:3.14.2-slim-bookworm

WORKDIR /app
COPY index.html ./index.html

USER 65532:65532
EXPOSE 8080
CMD ["python", "-m", "http.server", "8080", "--bind", "0.0.0.0"]
