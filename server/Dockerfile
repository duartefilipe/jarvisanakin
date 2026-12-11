FROM python:3.12-alpine

WORKDIR /app
COPY server.py store.py ha.py catalog.py apk.py descoberta.py fotos.py google_fotos.py alexa.py lembretes.py /app/
COPY web /app/web

# config e layout vivem num volume, fora da imagem: o token do HA nunca entra no build
ENV JARVIS_DATA=/data
ENV PYTHONUNBUFFERED=1

EXPOSE 8780

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8780/api/health',timeout=3)"

CMD ["python", "/app/server.py"]
