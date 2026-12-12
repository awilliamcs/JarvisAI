# Central dashboard of Jarvis IA. Build from the root of the Jarvis repository:
#   docker build -f setups/dashboard/Dockerfile -t jarvis-dashboard .
FROM python:3.12-slim
RUN useradd --create-home --uid 10001 jarvis && mkdir /data && chown jarvis /data
WORKDIR /app
COPY scripts/sdlc_dashboard.py scripts/sdlc_dashboard.html scripts/stats_dashboard.html ./
USER jarvis
ENV JARVIS_DASHBOARD_HOST=0.0.0.0 JARVIS_DASHBOARD_PORT=8780 PYTHONUNBUFFERED=1
EXPOSE 8780
VOLUME /data
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8780/healthz', timeout=2).status == 200 else 1)"
ENTRYPOINT ["python", "sdlc_dashboard.py", "--data", "/data"]
