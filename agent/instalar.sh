#!/bin/sh
# Instala o agent do jarvisAnakin neste computador, no Linux ou no macOS.
#
#   ./instalar.sh            instala e deixa rodando a cada boot
#   ./instalar.sh --remover  desfaz tudo
#
# O agent acha o painel sozinho na rede; você só aprova o computador lá.

set -e
PASTA="$(cd "$(dirname "$0")" && pwd)"
SERVICO="jarvis-agent"

diga() { printf '  %s\n' "$1"; }

if [ "$1" = "--remover" ]; then
  printf '\nRemovendo o agent...\n'
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user stop "$SERVICO" 2>/dev/null || true
    systemctl --user disable "$SERVICO" 2>/dev/null || true
    rm -f "$HOME/.config/systemd/user/$SERVICO.service"
    systemctl --user daemon-reload 2>/dev/null || true
    diga "servico removido"
  fi
  plist="$HOME/Library/LaunchAgents/net.anakin.jarvis.agent.plist"
  if [ -f "$plist" ]; then
    launchctl unload "$plist" 2>/dev/null || true
    rm -f "$plist"
    diga "launch agent removido"
  fi
  printf '\nPronto. O config.json continua aqui, caso queira voltar.\n\n'
  exit 0
fi

printf '\nInstalando o agent do jarvisAnakin\n\n'

# ---------------------------------------------------------------- Python
PYTHON="$(command -v python3 || command -v python || true)"
if [ -z "$PYTHON" ]; then
  printf 'Python nao encontrado. Instale python3 e rode de novo.\n\n'
  exit 1
fi
diga "Python: $PYTHON"

# ---------------------------------------------------------------- psutil
if ! "$PYTHON" -c "import psutil" 2>/dev/null; then
  diga "instalando psutil (metricas completas)..."
  "$PYTHON" -m pip install --quiet --disable-pip-version-check psutil 2>/dev/null \
    || diga "psutil falhou; o agent roda assim mesmo, com menos dados"
else
  diga "psutil ja estava instalado"
fi

# ------------------------------------------------------------- systemd
if command -v systemctl >/dev/null 2>&1; then
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/$SERVICO.service" <<FIM
[Unit]
Description=Agent do painel jarvisAnakin
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$PASTA
ExecStart=$PYTHON $PASTA/agent.py
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
FIM
  systemctl --user daemon-reload
  systemctl --user enable "$SERVICO" >/dev/null 2>&1
  systemctl --user restart "$SERVICO"
  diga "servico criado: roda a cada boot, sem janela"
  # sem isto o servico para quando a sessao fecha
  command -v loginctl >/dev/null 2>&1 && loginctl enable-linger "$USER" 2>/dev/null || true

# --------------------------------------------------------------- macOS
elif [ "$(uname)" = "Darwin" ]; then
  mkdir -p "$HOME/Library/LaunchAgents"
  plist="$HOME/Library/LaunchAgents/net.anakin.jarvis.agent.plist"
  cat > "$plist" <<FIM
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>net.anakin.jarvis.agent</string>
  <key>ProgramArguments</key>
  <array><string>$PYTHON</string><string>$PASTA/agent.py</string></array>
  <key>WorkingDirectory</key><string>$PASTA</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict></plist>
FIM
  launchctl unload "$plist" 2>/dev/null || true
  launchctl load "$plist"
  diga "launch agent criado: roda a cada login"

else
  diga "sem systemd nem launchd: rode '$PYTHON agent.py' a mao"
fi

printf '\nQuase la!\n'
printf '  Abra o painel, va em Computadores e aprove este computador.\n'
printf '  Ele aparece na lista em alguns segundos.\n\n'
printf '  Para desinstalar:  ./instalar.sh --remover\n\n'
