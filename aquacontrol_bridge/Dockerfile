FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY aquacontrol_bridge ./aquacontrol_bridge

# Same install as the standalone bridge/Dockerfile — pystray/pillow are
# unconditional dependencies of the package but are only ever imported by
# gui.py, which this add-on never invokes (it runs the headless
# aquacontrol-bridge console script directly, see run.sh).
RUN pip install --no-cache-dir .

COPY run.sh /run.sh
RUN chmod +x /run.sh

CMD ["/run.sh"]
