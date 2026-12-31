FROM python:3.12-slim

WORKDIR /app

COPY archivist_harness /app/archivist_harness/
COPY tools /app/tools/
COPY config /app/config/
COPY docs /app/docs/
COPY prompts /app/prompts/
COPY START_HERE.md /app/START_HERE.md
COPY LICENSE /app/LICENSE

USER nobody

ENTRYPOINT ["python3", "-B", "/app/tools/archivist_mcp.py"]
