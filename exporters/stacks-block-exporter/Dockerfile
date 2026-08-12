FROM python:3.11-slim

LABEL org.opencontainers.image.title="Stacks Block Exporter"
LABEL org.opencontainers.image.description="Optional public Stacks block-height reference exporter"
LABEL org.opencontainers.image.source="https://github.com/alexlmiller/stacks-monitoring"

WORKDIR /app
COPY stacks-block-exporter.py .

EXPOSE 9817

RUN useradd -r -s /bin/false exporter
USER exporter

CMD ["python3", "stacks-block-exporter.py"]
