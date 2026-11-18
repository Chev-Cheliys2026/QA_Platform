FROM python:3.14.2-slim-bookworm

WORKDIR /app
COPY server.py ./server.py
COPY test_server.py ./test_server.py
COPY public ./public

USER 65532:65532
EXPOSE 8080
CMD ["python", "server.py"]
