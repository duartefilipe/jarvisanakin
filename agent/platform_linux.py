"""Ajudante do agent no Linux: midia, volume, GPU, tela e abrir programas.

Faz no Linux o que o helper.ps1 faz no Windows, com a mesma cara de dados, para
o painel nao precisar saber de que sistema veio a leitura:

- midia: qualquer player que fale MPRIS (Spotify, Chrome, Firefox, VLC...),
  pelo busctl do systemd;
- volume: PipeWire pelo wpctl, ou PulseAudio pelo pactl;
- GPU: AMD pelo sysfs do amdgpu (NVIDIA continua no nvidia-smi, no agent);
- tela: bloquear pelo logind, apagar pelo Mutter (GNOME) ou pelo xset (X11);
- atalhos: cada programa abre na sua propria unidade do systemd, entao
  reiniciar o agent nao fecha o que ele abriu.

Sem dependencia externa. No Linux abrir um processo custa milissegundos, entao
nao precisa de um ajudante residente como o do Windows.
"""
import base64
import http.client
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

TIMEOUT = 3
ARTE_MAX = 400_000   # o mesmo teto do Windows: capa maior nao cabe no relatorio

MPRIS = "org.mpris.MediaPlayer2"
MPRIS_PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
MUTTER = ("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
          "org.gnome.Mutter.DisplayConfig")
IDLE = ("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core",
        "org.gnome.Mutter.IdleMonitor")

# o serviço do systemd nao enxerga o PATH da sessao: programas instalados pelo
# usuario, snap e flatpak ficam nestas pastas
PASTAS_EXTRAS = [Path.home() / ".local/bin", Path("/snap/bin"),
                 Path("/var/lib/flatpak/exports/bin"),
                 Path.home() / ".local/share/flatpak/exports/bin"]


def available():
    if not sys.platform.startswith("linux"):
        return False
    return any(shutil.which(x) for x in ("busctl", "wpctl", "pactl"))


# ---------------------------------------------------------------- utilidades
def _run(argv, timeout=TIMEOUT):
    """Roda e devolve a saida, ou None se falhar. Em ingles: a saida e lida."""
    try:
        res = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                             env=dict(os.environ, LC_ALL="C"))
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout if res.returncode == 0 else None


def _busctl(*args, system=False):
    """Uma chamada ao D-Bus; cada valor devolvido vem numa linha de JSON.

    Devolve a lista de valores ([] quando o metodo nao devolve nada), ou None se
    a chamada falhou.
    """
    if not shutil.which("busctl"):
        return None
    out = _run(["busctl", "--system" if system else "--user", "--json=short", *args])
    if out is None:
        return None
    valores = []
    for linha in out.splitlines():
        if linha.strip():
            try:
                valores.append(json.loads(linha))
            except ValueError:
                return None
    return valores


def _valor(v):
    return v.get("data") if isinstance(v, dict) else None


def _ler_num(caminho):
    try:
        return float(Path(caminho).read_text().strip())
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- midia
_identidade = {}


def _players():
    res = _busctl("call", "org.freedesktop.DBus", "/org/freedesktop/DBus",
                  "org.freedesktop.DBus", "ListNames")
    if not res:
        return []
    nomes = (_valor(res[0]) or [[]])[0]
    return sorted(n for n in nomes if isinstance(n, str) and n.startswith(MPRIS + "."))


def _nome_do_app(player):
    """O nome que o player da para si ("Chrome", "Spotify")."""
    if player not in _identidade:
        res = _busctl("get-property", player, MPRIS_PATH, MPRIS, "Identity")
        nome = _valor(res[0]) if res else None
        _identidade[player] = nome or player[len(MPRIS) + 1:].split(".")[0]
    return _identidade[player]


def _player_atual():
    """O player que importa: o que esta tocando; senao o pausado com faixa.

    Devolve (nome no D-Bus, estado, metadados) ou None. Player sem faixa (uma
    caixa de som Bluetooth parada) nao conta.
    """
    melhor, nota_melhor = None, -1
    for player in _players():
        res = _busctl("get-property", player, MPRIS_PATH, PLAYER, "PlaybackStatus", "Metadata")
        if not res or len(res) < 2:
            continue
        estado, meta = _valor(res[0]), _valor(res[1])
        if not isinstance(meta, dict) or not _valor(meta.get("xesam:title")):
            continue
        nota = {"Playing": 2, "Paused": 1}.get(estado, 0)
        if nota > nota_melhor:
            melhor, nota_melhor = (player, estado, meta), nota
    return melhor


def _midia():
    atual = _player_atual()
    if not atual:
        return {}
    player, estado, meta = atual
    titulo = str(_valor(meta.get("xesam:title")) or "")
    artistas = _valor(meta.get("xesam:artist")) or []
    if isinstance(artistas, str):
        artistas = [artistas]
    app = _nome_do_app(player)
    media = {"playing": estado == "Playing", "title": titulo,
             "artist": ", ".join(str(a) for a in artistas if a),
             "album": str(_valor(meta.get("xesam:album")) or ""), "app": app}
    # onde esta e quanto falta: e o que desenha a barra de progresso (MPRIS
    # conta em microssegundos)
    duracao = _valor(meta.get("mpris:length"))
    if isinstance(duracao, (int, float)) and duracao > 0:
        res = _busctl("get-property", player, MPRIS_PATH, PLAYER, "Position")
        posicao = _valor(res[0]) if res else None
        media["duration"] = int(duracao // 1_000_000)
        media["position"] = int(posicao // 1_000_000) \
            if isinstance(posicao, (int, float)) and posicao >= 0 else 0
    # quais botoes fazem sentido mostrar
    res = _busctl("get-property", player, MPRIS_PATH, PLAYER, "CanGoNext", "CanGoPrevious")
    if res and len(res) == 2:
        media["canNext"], media["canPrev"] = bool(_valor(res[0])), bool(_valor(res[1]))
    arte = _capa(str(_valor(meta.get("mpris:artUrl")) or ""),
                 f"{titulo}|{media['artist']}|{app}")
    if arte:
        media["art"] = arte
    return media


# A mesma capa nao e relida a cada ciclo: a chave e a faixa. O navegador publica
# o titulo antes da imagem, entao uma falha e tentada de novo alguns segundos
# depois, ate 10 vezes, como no Windows.
_capa_estado = {"chave": "", "dados": None, "falha_chave": "", "falha_em": 0.0,
                "tentativas": 0}


def _capa(url, chave):
    e = _capa_estado
    if chave == e["chave"]:
        return e["dados"]
    if chave == e["falha_chave"]:
        if e["tentativas"] >= 10 or time.time() - e["falha_em"] < 3:
            return None
    else:
        e.update(falha_chave=chave, tentativas=0)
    e["falha_em"] = time.time()
    e["tentativas"] += 1
    dados = _ler_imagem(url) if url else None
    if dados:
        e.update(chave=chave, dados=dados)
    return dados


def _tipo_de_imagem(b):
    if b[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    return None


def _ler_imagem(url):
    """A capa como data URI. O Chrome grava num arquivo; o Spotify manda https."""
    dados = None
    try:
        if url.startswith("file://"):
            caminho = Path(urllib.parse.unquote(urllib.parse.urlparse(url).path))
            if caminho.is_file() and caminho.stat().st_size <= ARTE_MAX:
                dados = caminho.read_bytes()
        elif url.startswith(("https://", "http://")):
            with urllib.request.urlopen(url, timeout=TIMEOUT) as res:
                dados = res.read(ARTE_MAX + 1)
    except (OSError, ValueError, http.client.HTTPException):
        return None
    if not dados or len(dados) > ARTE_MAX:
        return None
    # so imagem de verdade sai daqui: o endereco vem do player, e um file://
    # apontando para qualquer outro arquivo nao pode virar dado no server
    tipo = _tipo_de_imagem(dados)
    if not tipo:
        return None
    return f"data:image/{tipo};base64," + base64.b64encode(dados).decode("ascii")


METODOS_MIDIA = {"playpause": "PlayPause", "play": "Play", "pause": "Pause",
                 "next": "Next", "prev": "Previous", "stop": "Stop"}


def media_command(action):
    metodo = METODOS_MIDIA.get(action)
    if not metodo:
        raise RuntimeError(f"acao de midia desconhecida: {action}")
    atual = _player_atual()
    player = atual[0] if atual else next(iter(_players()), None)
    if not player:
        raise RuntimeError("nenhum player de midia aberto")
    if _busctl("call", player, MPRIS_PATH, PLAYER, metodo) is None:
        raise RuntimeError(f"o player nao aceitou {action}")


# ---------------------------------------------------------------- volume
def _audio():
    if shutil.which("wpctl"):
        out = _run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]) or ""
        m = re.search(r"Volume:\s*([\d.]+)", out)
        if m:
            return {"volume": round(float(m.group(1)) * 100), "max": 100,
                    "muted": "[MUTED]" in out}
    if shutil.which("pactl"):
        vol = _run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]) or ""
        mudo = _run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"]) or ""
        m = re.search(r"(\d+)%", vol)
        if m:
            return {"volume": int(m.group(1)), "max": 100, "muted": "yes" in mudo.lower()}
    return {}


def volume_command(action, value=None):
    wpctl = bool(shutil.which("wpctl"))
    if not wpctl and not shutil.which("pactl"):
        raise RuntimeError("sem wpctl nem pactl para mexer no volume")
    if action == "set":
        if value is None:
            raise RuntimeError("faltou o valor do volume")
        nivel = max(0, min(100, int(value)))
        argv = (["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{nivel / 100:.2f}"]
                if wpctl else ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{nivel}%"])
    elif action in ("mute", "unmute", "toggle"):
        flag = {"mute": "1", "unmute": "0", "toggle": "toggle"}[action]
        argv = (["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", flag]
                if wpctl else ["pactl", "set-sink-mute", "@DEFAULT_SINK@", flag])
    else:
        raise RuntimeError(f"acao de volume desconhecida: {action}")
    if _run(argv) is None:
        raise RuntimeError("o controle de volume falhou")


def snapshot():
    """Midia e volume de uma vez, como o ajudante do Windows."""
    out = {}
    # uma leitura com defeito nao derruba o ciclo do agent
    for chave, ler in (("media", _midia), ("audio", _audio)):
        try:
            valor = ler()
        except Exception:
            valor = None
        if valor:
            out[chave] = valor
    return out


# ---------------------------------------------------------------- GPU
_nomes_gpu = {}
MARCAS = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}


def _encurtar(device):
    """O nome do lspci como a pessoa conhece.

    "Lexa PRO [Radeon 540/540X/550/550X / RX 540X/550/550X]" -> "Radeon RX 540X/550/550X"
    "CometLake-S GT2 [UHD Graphics 630]"                     -> "UHD Graphics 630"
    """
    m = re.search(r"\[([^\]]+)\]\s*$", device)
    if not m:
        return device
    partes = [p.strip() for p in m.group(1).split(" / ") if p.strip()]
    if not partes:
        return device
    ultima, marca = partes[-1], partes[0].split(" ", 1)[0]
    if len(partes) > 1 and not ultima.startswith(marca):
        ultima = f"{marca} {ultima}"
    return ultima


def _nome_da_gpu(slot, fabricante):
    if slot in _nomes_gpu:
        return _nomes_gpu[slot]
    nome = ""
    out = _run(["lspci", "-vmm", "-s", slot]) if shutil.which("lspci") else None
    for linha in (out or "").splitlines():
        if linha.startswith("Device:"):
            nome = _encurtar(linha.split(":", 1)[1].strip())
            break
    marca = MARCAS.get(fabricante, "")
    if not nome:
        nome = f"GPU {marca}".strip()
    elif marca == "Intel" and not nome.startswith("Intel"):
        nome = f"Intel {nome}"
    _nomes_gpu[slot] = nome
    return nome


# O gpu_busy_percent do amdgpu e instantaneo e pula de 0 a 80 em meio segundo:
# uma leitura a cada 5 s quase sempre pega um 0. Uma thread amostra 5 vezes por
# segundo e o relatorio leva a media da janela, como os contadores do Windows.
AMOSTRA_S = 0.2
JANELA_S = 5.0
_amostras = {}            # caminho do gpu_busy_percent -> deque de (tempo, valor)
_amostras_lock = threading.Lock()
_amostrador = []


def _dormindo(caminho):
    """Placa em economia de energia (a dedicada de um notebook): ler acordaria."""
    try:
        estado = (Path(caminho).parent / "power" / "runtime_status").read_text().strip()
    except OSError:
        return False
    return estado == "suspended"


def _amostrar():
    while True:
        agora = time.time()
        with _amostras_lock:
            caminhos = list(_amostras)
        for caminho in caminhos:
            valor = 0.0 if _dormindo(caminho) else _ler_num(caminho)
            if valor is None:
                continue
            with _amostras_lock:
                fila = _amostras[caminho]
                fila.append((agora, valor))
                while fila and agora - fila[0][0] > JANELA_S:
                    fila.popleft()
        time.sleep(AMOSTRA_S)


def _uso_medio(caminho):
    """O uso medio dos ultimos segundos; na primeira chamada, a leitura do momento."""
    with _amostras_lock:
        fila = list(_amostras.setdefault(str(caminho), deque()))
        if not _amostrador:
            t = threading.Thread(target=_amostrar, daemon=True, name="uso-da-gpu")
            _amostrador.append(t)
            t.start()
    if not fila:
        return 0.0 if _dormindo(caminho) else _ler_num(caminho)
    return sum(v for _, v in fila) / len(fila)


def gpus():
    """As placas de video, no formato do ajudante do Windows.

    AMD (amdgpu) da uso, VRAM e temperatura pelo sysfs; Intel aparece so com o
    nome, porque o i915 nao publica uso sem root. NVIDIA fica de fora: o
    nvidia-smi do agent ja cobre.
    """
    placas, vistos = [], set()
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        if not re.fullmatch(r"card\d+", card.name):
            continue   # card1-HDMI-A-1 e afins sao saidas de video, nao placas
        dev = card / "device"
        try:
            slot = dev.resolve().name
            fabricante = (dev / "vendor").read_text().strip()
        except OSError:
            continue
        if slot in vistos or fabricante == "0x10de":
            continue
        vistos.add(slot)
        g = {"name": _nome_da_gpu(slot, fabricante)}
        uso = _uso_medio(dev / "gpu_busy_percent") \
            if (dev / "gpu_busy_percent").exists() else None
        if uso is not None:
            g["percent"] = round(min(100.0, uso), 1)
        usada, total = _ler_num(dev / "mem_info_vram_used"), _ler_num(dev / "mem_info_vram_total")
        if total:
            g["vramUsedMb"] = round((usada or 0) / 1048576)
            g["vramTotalMb"] = round(total / 1048576)
        for sensor in sorted(dev.glob("hwmon/hwmon*/temp1_input")):
            temp = _ler_num(sensor)
            if temp:
                g["tempC"] = round(temp / 1000, 1)
                break
        # o mesmo corte do Windows: abaixo de 600 MB a placa usa a memoria do sistema
        g["integrada"] = (g.get("vramTotalMb") or 0) < 600
        placas.append(g)
    return placas


# ---------------------------------------------------------------- tela
def _ambiente_grafico():
    """O ambiente da sessao grafica, que o agent nao tem se subiu antes do login."""
    env = dict(os.environ)
    out = _run(["systemctl", "--user", "show-environment"]) or ""
    for linha in out.splitlines():
        chave, _, valor = linha.partition("=")
        if chave in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"):
            env[chave] = valor
    return env


def lock():
    # "session/auto" e a sessao grafica do usuario, mesmo chamando de um servico
    if _busctl("call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
               "org.freedesktop.login1.Session", "Lock", system=True) is not None:
        return
    for cmd in (["loginctl", "lock-session"], ["xdg-screensaver", "lock"]):
        if shutil.which(cmd[0]) and _run(cmd, timeout=10) is not None:
            return
    raise RuntimeError("nao consegui bloquear a tela")


def tela(acao):
    if acao != "desligar":
        raise RuntimeError(f"acao de tela desconhecida: {acao}")
    if _busctl("set-property", *MUTTER, "PowerSaveMode", "i", "1") is not None:
        threading.Thread(target=_religar_no_toque, daemon=True).start()
        return
    if shutil.which("xset"):
        try:
            # no X11 o proprio servidor religa a tela ao mexer no mouse
            if subprocess.run(["xset", "dpms", "force", "off"], env=_ambiente_grafico(),
                              capture_output=True, timeout=TIMEOUT).returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
    raise RuntimeError("nao sei apagar a tela neste sistema")


def _ocioso_ms():
    res = _busctl("call", *IDLE, "GetIdletime")
    valor = _valor(res[0]) if res else None
    return valor[0] if isinstance(valor, list) and valor else None


def _religar_no_toque(prazo=12 * 3600):
    """O GNOME nao garante religar uma tela apagada por fora: religa no primeiro toque.

    O tempo ocioso so cresce enquanto ninguem mexe no PC; quando ele volta a
    diminuir, alguem tocou no mouse ou no teclado.
    """
    time.sleep(1.5)
    anterior = _ocioso_ms()
    fim = time.time() + prazo
    while time.time() < fim:
        time.sleep(0.5)
        res = _busctl("get-property", *MUTTER, "PowerSaveMode")
        if not res or _valor(res[0]) == 0:
            return   # alguem ja religou
        agora = _ocioso_ms()
        if agora is None:
            return
        if anterior is not None and agora < anterior:
            _busctl("set-property", *MUTTER, "PowerSaveMode", "i", "0")
            return
        anterior = agora


# ---------------------------------------------------------------- abrir
METACARACTERES = set("|&;<>()$`*?")


def _achar(programa):
    if "/" in programa:
        return programa if os.access(programa, os.X_OK) else None
    caminho = os.pathsep.join([os.environ.get("PATH", "")] + [str(p) for p in PASTAS_EXTRAS])
    return shutil.which(programa, path=caminho)


def abrir(cmd):
    """Abre um programa, um endereco ou roda uma linha de comando."""
    if isinstance(cmd, list):
        argv = [str(x) for x in cmd]
    else:
        texto = str(cmd).strip()
        if re.match(r"^[a-zA-Z][\w+.-]*:\S*$", texto) and not texto.startswith("/"):
            argv = ["xdg-open", texto]        # https://, mailto:, file:...
        elif METACARACTERES & set(texto):
            argv = ["sh", "-c", texto]        # linha com pipe, &&, variavel...
        else:
            argv = shlex.split(texto)
    if not argv:
        raise RuntimeError("atalho sem comando")
    exe = _achar(argv[0])
    if not exe:
        raise RuntimeError(f"{argv[0]} nao esta instalado")
    argv[0] = exe
    if shutil.which("systemd-run"):
        # numa unidade propria: herda o ambiente da sessao grafica e nao morre
        # quando o agent reinicia. Type=exec faz o erro voltar se nao abrir.
        try:
            res = subprocess.run(["systemd-run", "--user", "--collect", "--quiet",
                                  "--property=Type=exec", "--", *argv],
                                 capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError) as ex:
            raise RuntimeError(f"nao consegui abrir {argv[0]}: {ex}")
        if res.returncode != 0:
            raise RuntimeError((res.stderr or "").strip() or f"nao consegui abrir {argv[0]}")
        return
    subprocess.Popen(argv, start_new_session=True, env=_ambiente_grafico(),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)
