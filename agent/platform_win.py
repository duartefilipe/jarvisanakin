"""Ponte para o ajudante do Windows (helper.ps1).

O ajudante fica rodando e responde uma linha de JSON por pedido: abrir um
PowerShell a cada ciclo custaria quase um segundo de CPU por leitura. Se ele
morrer, a proxima chamada sobe outro.

Nada aqui e obrigatorio: sem PowerShell, tudo devolve vazio e o painel
simplesmente nao mostra os widgets que dependem disso.
"""
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HELPER = Path(__file__).resolve().parent / "helper.ps1"
START_TIMEOUT = 30   # o Add-Type compila na primeira vez e demora
CALL_TIMEOUT = 6


class Helper:
    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._broken = False

    @property
    def available(self):
        if sys.platform != "win32" or self._broken:
            return False
        return HELPER.exists() and bool(shutil.which("powershell") or shutil.which("pwsh"))

    def _start(self):
        exe = shutil.which("powershell") or shutil.which("pwsh")
        if not exe:
            return None
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.Popen(
                [exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(HELPER)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=flags)
        except OSError:
            return None
        linha = _read_line(proc, START_TIMEOUT)
        if not linha or "ready" not in linha:
            try:
                proc.kill()
            except OSError:
                pass
            return None
        return proc

    def ask(self, pedido, timeout=CALL_TIMEOUT):
        """Manda um pedido e devolve o dicionario da resposta, ou None."""
        if not self.available:
            return None
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                self._proc = self._start()
                if self._proc is None:
                    # sem ajudante: nao insiste a cada ciclo
                    self._broken = True
                    return None
            try:
                self._proc.stdin.write(pedido.strip() + "\n")
                self._proc.stdin.flush()
            except (OSError, ValueError):
                self._proc = None
                return None
            linha = _read_line(self._proc, timeout)
            if linha is None:
                # travou: derruba e tenta de novo no proximo ciclo
                try:
                    self._proc.kill()
                except OSError:
                    pass
                self._proc = None
                return None
            try:
                data = json.loads(linha)
            except ValueError:
                return None
            return data if isinstance(data, dict) else None

    def stop(self):
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self._proc.stdin.write("quit\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=2)
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    try:
                        self._proc.kill()
                    except OSError:
                        pass
            self._proc = None


def _read_line(proc, timeout):
    """Le uma linha com prazo: readline sozinho travaria para sempre."""
    caixa = {}

    def ler():
        try:
            caixa["linha"] = proc.stdout.readline()
        except (OSError, ValueError):
            caixa["linha"] = ""

    t = threading.Thread(target=ler, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        return None
    return (caixa.get("linha") or "").strip() or None


_helper = Helper()


def available():
    return _helper.available


def snapshot():
    """Midia, volume e bateria de uma vez."""
    return _helper.ask("snapshot") or {}


def media_command(action):
    res = _helper.ask(f"media {action}")
    if res is None:
        raise RuntimeError("o ajudante do Windows nao respondeu")
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "o comando de midia falhou")


def volume_command(action, value=None):
    pedido = f"volume {action}" + (f" {int(value)}" if value is not None else "")
    res = _helper.ask(pedido)
    if res is None:
        raise RuntimeError("o ajudante do Windows nao respondeu")
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "o controle de volume falhou")


def gpus():
    """Todas as placas de video, de qualquer fabricante. A primeira leitura demora:
    o Windows monta a lista de contadores."""
    res = _helper.ask("gpu", timeout=25) or {}
    lista = res.get("gpus")
    return [g for g in lista if isinstance(g, dict)] if isinstance(lista, list) else []


def icone(caminho):
    res = _helper.ask(f"icone {caminho}") or {}
    return res.get("png") if res.get("ok") else None


def foto(caminho):
    """A foto reduzida, em JPEG base64, ou None se o Windows nao souber abri-la."""
    res = _helper.ask(f"foto {caminho}", timeout=30) or {}
    return res.get("dados") if res.get("ok") else None


def tela(acao):
    res = _helper.ask(f"tela {acao}")
    if res is None:
        raise RuntimeError("o ajudante do Windows nao respondeu")
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "o comando de tela falhou")


def stop():
    _helper.stop()
