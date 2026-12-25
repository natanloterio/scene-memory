FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py store.py firestore_store.py oauth.py ./
RUN useradd --create-home bridge && mkdir /data && chown bridge /data
USER bridge
ENV HOST=0.0.0.0 PORT=8080 AGENT_BRIDGE_DB=/data/bridge.db
CMD ["python", "server.py"]
