"""jarvisAnakin — agent.

Roda no computador, sem janela nenhuma. Coleta metricas, manda para o server e
executa o que ele pedir. Nunca abre porta de escuta: so sai para o server, entao
nao precisa de regra de firewall nem de IP fixo.

Uso:  python agent.py --config   (cria/mostra o config.json)
      python agent.py --once     (coleta e envia uma vez, mostrando o que viu)
      python agent.py            (fica enviando)

Sem dependencia externa. Com psutil instalado as metricas ficam mais completas,
mas ele e opcional.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.environ.get("JARVIS_AGENT_CONFIG", HERE / "config.json"))
VERSION = "0.1.0"

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

try:
    import psutil
except ImportError:
    psutil = None

# o ajudante do Windows e opcional: sem ele, nao ha midia, volume nem bateria,
# e o resto continua funcionando
sys.path.insert(0, str(HERE))
if sys.platform == "win32":
    try:
        import platform_win as winhelp
    except ImportError:
        winhelp = None
else:
    winhelp = None

# no Linux, midia, volume, GPU e tela vem de outro ajudante, com a mesma cara
linhelp = None
if sys.platform.startswith("linux"):
    try:
        import platform_linux as linhelp
    except ImportError:
        linhelp = None

# o nome do sistema nas chaves de "cmd" dos atalhos
SISTEMA = {"win32": "windows", "darwin": "mac"}.get(
    sys.platform, "linux" if sys.platform.startswith("linux") else sys.platform)


def ajudante():
    """O ajudante deste sistema (midia, volume, GPU e tela), ou None."""
    for mod in (winhelp, linhelp):
        if mod and mod.available():
            return mod
    return None

try:
    import achar_server
except ImportError:
    achar_server = None

DEFAULT_CONFIG = {
    # vazio = procura o server sozinho na rede local
    "server": "",
    # vazio = pede para entrar e espera a aprovação no painel
    "agentKey": "",
    # vazio = usa o nome da maquina
    "name": "",
    "intervalSeconds": 5,
    # atalhos que o painel pode disparar neste computador. "cmd" abre um
    # programa, um endereco (https://, ms-settings:, shell:AppsFolder\...) ou
    # roda uma linha de comando; "builtin" e uma acao pronta: lock, mute,
    # monitor-off, playpause, next, prev. "icon" e "color" sao so aparencia.
    "shortcuts": [
        {"name": "bloquear", "label": "Bloquear", "icon": "🔒", "color": "#ef4444",
         "builtin": "lock"},
    ],
    # porta-retrato: uma pasta deste computador (a do OneDrive ou a do Google
    # Drive para computador servem). Vazio = este agent nao manda fotos.
    "fotos": {"pasta": "", "subpastas": True},
}


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def load_config():
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False), encoding="utf-8")
        log(f"config criado em {CONFIG_PATH} - preencha agentKey e rode de novo")
        return None
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    except ValueError as ex:
        log(f"{CONFIG_PATH} nao e um JSON valido: {ex}")
        return None
    merged = json.loads(json.dumps(DEFAULT_CONFIG))
    if isinstance(cfg, dict):
        merged.update(cfg)
    return merged


def machine_id():
    """Um id estavel para esta maquina: o mesmo apos reiniciar."""
    base = f"{platform.node()}|{uuid.getnode()}"
    return uuid.uuid5(uuid.NAMESPACE_DNS, base).hex


def post(cfg, path, payload, timeout=15):
    url = cfg["server"].rstrip("/") + path
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Agent-Key", cfg.get("agentKey") or "")
    req.add_header("X-Agent-Id", machine_id())
    with urllib.request.urlopen(req, timeout=timeout) as res:
        body = res.read().decode("utf-8")
        return json.loads(body) if body.strip() else {}


def gravar_config(cfg):
    """Guarda o que foi descoberto, para o próximo boot já saber tudo."""
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as ex:
        log(f"nao consegui gravar o config: {ex}")


def achar_o_server(cfg):
    """Procura o server na rede quando o config não traz o endereço."""
    if (cfg.get("server") or "").strip():
        return True
    if achar_server is None:
        log("falta achar_server.py ao lado do agent")
        return False
    log("procurando o server na rede...")
    achados = achar_server.procurar(timeout=6)
    if not achados:
        log("nenhum server achado; preencha \"server\" no config.json")
        return False
    escolhido = achados[0]
    if len(achados) > 1:
        log(f"{len(achados)} servers na rede; usando {escolhido['name']}")
    cfg["server"] = escolhido["url"]
    gravar_config(cfg)
    log(f"server achado: {escolhido['name']} em {escolhido['url']}")
    return True


def pedir_para_entrar(cfg, hello):
    """Sem chave, pede entrada e espera a aprovação no painel."""
    try:
        post(cfg, "/api/agent/join", {
            "id": machine_id(), "name": hello["name"], "os": hello["os"],
        }, timeout=10)
    except (urllib.error.HTTPError, urllib.error.URLError, OSError) as ex:
        log(f"nao consegui pedir entrada: {ex}")
        return False
    log("pedido enviado — aprove este computador no painel, em Computadores")
    for _ in range(120):          # até 10 minutos esperando
        time.sleep(5)
        try:
            res = post(cfg, "/api/agent/join/check", {"id": machine_id()}, timeout=10)
        except (urllib.error.HTTPError, urllib.error.URLError, OSError):
            continue
        if res.get("approved"):
            cfg["agentKey"] = res.get("agentKey") or ""
            gravar_config(cfg)
            log("aprovado! conectando")
            return True
    log("ninguem aprovou a tempo; rode de novo quando quiser")
    return False


# ---------------------------------------------------------------- coleta
_net_last = {"at": 0.0, "sent": 0, "recv": 0}


_cpu_nome = None


def nome_da_cpu():
    """O nome do processador como a pessoa conhece ("Core i9-10850K")."""
    global _cpu_nome
    if _cpu_nome is not None:
        return _cpu_nome
    nome = ""
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                nome = winreg.QueryValueEx(k, "ProcessorNameString")[0]
        elif Path("/proc/cpuinfo").exists():
            for linha in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
                if linha.lower().startswith("model name"):
                    nome = linha.split(":", 1)[1]
                    break
    except OSError:
        pass
    _cpu_nome = " ".join(str(nome or platform.processor() or "").split())
    return _cpu_nome


def collect_cpu():
    if psutil:
        # interval=None usa a diferenca desde a ultima chamada: nao bloqueia o ciclo
        return {"percent": round(psutil.cpu_percent(interval=None), 1),
                "cores": psutil.cpu_count(logical=True) or 0, "name": nome_da_cpu()}
    return {"percent": 0.0, "cores": os.cpu_count() or 0, "name": nome_da_cpu()}


def collect_ram():
    if psutil:
        mem = psutil.virtual_memory()
        return {"usedMb": round(mem.used / 1048576), "totalMb": round(mem.total / 1048576)}
    return {}


def collect_disk():
    rows = []
    if psutil:
        for part in psutil.disk_partitions(all=False):
            # no Linux cada snap e um squashfs montado, e o /boot/efi e minusculo:
            # sem pular esses, eles ocupam as 6 vagas e os discos de verdade somem
            if part.fstype in ("squashfs", "overlay", "tmpfs") \
                    or part.mountpoint.startswith(("/snap/", "/boot")):
                continue
            # cdrom vazio e unidade de rede caida travam o usage: pular o que falhar
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except (PermissionError, OSError):
                continue
            rows.append({"mount": part.mountpoint,
                         "usedGb": round(usage.used / 1073741824, 1),
                         "totalGb": round(usage.total / 1073741824, 1)})
    else:
        try:
            usage = shutil.disk_usage(Path.home().anchor or "/")
            rows.append({"mount": Path.home().anchor or "/",
                         "usedGb": round(usage.used / 1073741824, 1),
                         "totalGb": round(usage.total / 1073741824, 1)})
        except OSError:
            pass
    return rows[:6]


def collect_net():
    if not psutil:
        return {}
    io = psutil.net_io_counters()
    now = time.time()
    last = _net_last
    out = {}
    if last["at"]:
        span = max(0.1, now - last["at"])
        out = {"upKbps": round((io.bytes_sent - last["sent"]) / span / 128, 1),
               "downKbps": round((io.bytes_recv - last["recv"]) / span / 128, 1)}
    _net_last.update({"at": now, "sent": io.bytes_sent, "recv": io.bytes_recv})
    return out


def collect_gpu():
    """A placa de video principal, mais a lista de todas.

    NVIDIA pelo nvidia-smi, que da a temperatura; no Windows, qualquer placa
    (AMD, Intel) pelos contadores do sistema, os mesmos do Gerenciador de Tarefas;
    no Linux, AMD pelo sysfs do amdgpu.
    """
    nvidia = collect_gpu_nvidia()
    h = ajudante()
    placas = h.gpus() if h else []
    if nvidia:
        if placas:
            if h is linhelp:
                # o sysfs nao le placa NVIDIA: ela entra na lista pelo nvidia-smi
                placas = [dict(nvidia, integrada=False)] + placas
            nvidia["placas"] = placas
        return nvidia
    if not placas:
        return {}
    # a principal e a placa dedicada com mais memoria; a integrada fica na lista
    dedicadas = [g for g in placas if not g.get("integrada")] or placas
    principal = dict(max(dedicadas, key=lambda g: g.get("vramTotalMb") or 0))
    principal.pop("integrada", None)
    principal["placas"] = placas
    return principal


def collect_gpu_nvidia():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5)
    except (subprocess.SubprocessError, OSError):
        return {}
    line = (out.stdout or "").strip().splitlines()
    if not line:
        return {}
    parts = [p.strip() for p in line[0].split(",")]
    if len(parts) < 5:
        return {}
    try:
        return {"name": parts[0], "percent": float(parts[1]), "tempC": float(parts[2]),
                "vramUsedMb": float(parts[3]), "vramTotalMb": float(parts[4])}
    except ValueError:
        return {}


# o "ocioso" nao e um programa: e o tempo em que a CPU nao faz nada
IGNORAR_PROCESSOS = {"system idle process", "idle"}


# onde fica o executavel de cada programa: e de la que sai o icone
_caminho_do_programa = {}


def collect_processes(limit=20):
    """Os programas que mais pesam agora, agrupados por nome.

    O navegador e o editor abrem dezenas de processos com o mesmo nome; somados,
    o numero vira o que a pessoa realmente reconhece na tela. Vao os que mais
    usam CPU e os que mais usam memoria, para o painel ordenar pelos dois.
    """
    if not psutil:
        return []
    cores = psutil.cpu_count(logical=True) or 1
    somados = {}
    for proc in psutil.process_iter(["name", "cpu_percent", "memory_info", "exe"]):
        try:
            info = proc.info
            nome = (info.get("name") or "").strip()
            if not nome or nome.lower() in IGNORAR_PROCESSOS:
                continue
            mem = info.get("memory_info")
            linha = somados.setdefault(nome, {"name": nome, "cpu": 0.0, "ramMb": 0, "n": 0})
            linha["cpu"] += info.get("cpu_percent") or 0.0
            linha["ramMb"] += round(mem.rss / 1048576) if mem else 0
            linha["n"] += 1
            if info.get("exe") and nome not in _caminho_do_programa:
                _caminho_do_programa[nome] = info["exe"]
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue  # processo morreu ou e de outro usuario: segue
    linhas = list(somados.values())
    for linha in linhas:
        # psutil soma por nucleo: 200% em 20 nucleos sao 10% da maquina
        linha["cpu"] = round(min(100.0, linha["cpu"] / cores), 1)
    por_cpu = sorted(linhas, key=lambda p: (p["cpu"], p["ramMb"]), reverse=True)[:limit]
    por_ram = sorted(linhas, key=lambda p: p["ramMb"], reverse=True)[:limit]
    vistos, saida = set(), []
    for linha in por_cpu + por_ram:
        if linha["name"] not in vistos:
            vistos.add(linha["name"])
            saida.append(linha)
    return saida


_icones_enviados = set()


def icones_novos(metrics, por_vez=6):
    """Os icones dos programas que o server ainda nao tem, alguns por ciclo."""
    if not (winhelp and winhelp.available()):
        return {}
    novos = {}
    for linha in metrics.get("processes") or []:
        nome = linha.get("name")
        if not nome or nome in _icones_enviados:
            continue
        _icones_enviados.add(nome)   # sem icone tambem conta: nao pergunta de novo
        caminho = _caminho_do_programa.get(nome)
        png = winhelp.icone(caminho) if caminho else None
        if png:
            novos[nome] = png
        if len(novos) >= por_vez:
            break
    return novos


def collect_system():
    if not psutil:
        return {}
    try:
        ligado = (time.time() - psutil.boot_time()) / 3600
    except OSError:
        return {}
    return {"uptimeHours": round(ligado, 1)}


def collect_battery():
    """Bateria pelo psutil; no Windows o ajudante cobre o que ele nao ve."""
    if not psutil or not hasattr(psutil, "sensors_battery"):
        return {}
    try:
        b = psutil.sensors_battery()
    except (OSError, NotImplementedError):
        return {}
    if b is None:
        return {}
    return {"percent": round(b.percent), "full": 100, "charging": bool(b.power_plugged)}


def capabilities():
    caps = ["cpu", "disk", "shortcuts"]
    if psutil:
        caps += ["ram", "net", "processes"]
        if collect_battery():
            caps.append("battery")
    h = ajudante()
    # placa so com nome (a Intel no Linux) nao tem o que mostrar no widget
    placas = h.gpus() if h else []
    if shutil.which("nvidia-smi") or any("percent" in g or g.get("vramTotalMb") for g in placas):
        caps.append("gpu")
    if h:
        caps.append("media")
    return caps


def collect():
    metrics = {"cpu": collect_cpu(), "disk": collect_disk()}
    for key, value in (("ram", collect_ram()), ("net", collect_net()), ("gpu", collect_gpu()),
                       ("processes", collect_processes()), ("system", collect_system()),
                       ("battery", collect_battery())):
        if value:
            metrics[key] = value
    # midia e volume (e a bateria, no Windows) vêm do ajudante, numa chamada só
    h = ajudante()
    if h:
        for key, value in (h.snapshot() or {}).items():
            if value:
                metrics[key] = value
    return metrics


# ---------------------------------------------------------------- comandos
def lock_screen():
    if sys.platform == "win32":
        subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], timeout=10)
        return
    if linhelp:
        linhelp.lock()
        return
    for cmd in (["loginctl", "lock-session"], ["xdg-screensaver", "lock"]):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, timeout=10)
            return
    raise RuntimeError("nao sei bloquear a tela neste sistema")


def run_command(cfg, command):
    kind = (command.get("kind") or "").strip()

    if kind == "media":
        h = ajudante()
        if not h:
            raise RuntimeError("controle de midia indisponivel neste sistema")
        h.media_command((command.get("name") or "").strip())
        return

    if kind == "volume":
        h = ajudante()
        if not h:
            raise RuntimeError("controle de volume indisponivel neste sistema")
        h.volume_command((command.get("name") or "").strip(), command.get("value"))
        return

    if kind != "shortcut":
        raise RuntimeError(f"comando desconhecido: {kind}")
    name = (command.get("name") or "").strip()
    # o painel manda o nome do atalho, nunca o comando: assim ninguem na rede
    # consegue fazer o agent rodar algo que nao esteja no config local
    shortcut = next((s for s in cfg.get("shortcuts") or [] if s.get("name") == name), None)
    if shortcut is None:
        raise RuntimeError(f"atalho nao configurado: {name}")
    if shortcut.get("builtin") == "lock":
        lock_screen()
        return
    builtin = shortcut.get("builtin")
    if builtin:
        h = ajudante()
        if builtin in BUILTINS_DO_AJUDANTE and not h:
            raise RuntimeError(f"\"{builtin}\" indisponivel neste sistema")
        if builtin == "mute":
            h.volume_command("toggle")
        elif builtin == "monitor-off":
            h.tela("desligar")
        elif builtin in ("playpause", "next", "prev"):
            h.media_command(builtin)
        else:
            raise RuntimeError(f"acao pronta desconhecida: {builtin}")
        return
    cmd = comando_do_atalho(shortcut)
    if not cmd:
        if shortcut.get("cmd"):
            raise RuntimeError(f"atalho \"{name}\" sem comando para {SISTEMA}")
        raise RuntimeError(f"atalho \"{name}\" sem cmd nem builtin")
    abrir(cmd)


# as acoes prontas que dependem do ajudante do sistema; "lock" anda sozinho
BUILTINS_DO_AJUDANTE = ("mute", "monitor-off", "playpause", "next", "prev")


def comando_do_atalho(shortcut):
    """O comando do atalho para este sistema.

    "cmd" pode ser um texto, que vale em qualquer sistema, ou um objeto por
    sistema, para o mesmo config servir quando o PC liga no Windows ou no Linux:
    {"windows": "calc.exe", "linux": "gnome-calculator"}. Sistema sem chave no
    objeto fica sem o atalho.
    """
    cmd = shortcut.get("cmd")
    if isinstance(cmd, dict):
        return cmd.get(SISTEMA)
    return cmd


def atalho_disponivel(shortcut):
    """Se o atalho funciona neste sistema: so esses aparecem no painel."""
    builtin = shortcut.get("builtin")
    if builtin:
        return builtin == "lock" or (builtin in BUILTINS_DO_AJUDANTE and ajudante() is not None)
    return bool(comando_do_atalho(shortcut))


def abrir(cmd):
    """Abre um programa, um endereco ou roda uma linha de comando."""
    if linhelp:
        linhelp.abrir(cmd)
        return
    if sys.platform == "win32" and isinstance(cmd, str):
        texto = cmd.strip()
        # endereco (https:, ms-settings:, shell:AppsFolder\...) ou programa sem
        # argumentos: o Windows abre como se fosse um clique duplo
        tem_esquema = len(texto) > 2 and ":" in texto.split(" ", 1)[0] and texto[1] != ":"
        if tem_esquema or " " not in texto:
            os.startfile(texto)
            return
    subprocess.Popen(cmd, shell=isinstance(cmd, str))


def handle_commands(cfg, commands):
    results = []
    for command in commands or []:
        try:
            run_command(cfg, command)
            results.append({"id": command.get("id"), "ok": True})
            log(f"comando: {command.get('kind')}/{command.get('name')} ok")
        except Exception as ex:
            results.append({"id": command.get("id"), "ok": False, "error": str(ex)})
            log(f"comando falhou: {ex}")
    if results:
        try:
            post(cfg, "/api/agent/result", {"id": machine_id(), "results": results})
        except (urllib.error.HTTPError, urllib.error.URLError, OSError):
            pass  # o resultado e informativo: perder um nao quebra nada


# ---------------------------------------------------------------- porta-retrato
FOTO_EXTENSOES = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}
FOTOS_MAX = 500
FOTOS_A_CADA = 600   # a pasta e relida a cada 10 minutos


def listar_fotos(pasta, subpastas):
    """As fotos da pasta, das mais novas para as mais antigas, com um hash cada.

    O hash vem do caminho, tamanho e data, nao do conteudo: ler 500 fotos
    inteiras a cada 10 minutos seria pesado, e uma foto editada ganha hash novo
    do mesmo jeito.
    """
    raiz = Path(pasta).expanduser()
    if not raiz.is_dir():
        return []
    arquivos = raiz.rglob("*") if subpastas else raiz.glob("*")
    achadas = []
    for arq in arquivos:
        try:
            if arq.suffix.lower() not in FOTO_EXTENSOES or not arq.is_file():
                continue
            st = arq.stat()
        except OSError:
            continue
        marca = f"{arq.relative_to(raiz)}|{st.st_size}|{int(st.st_mtime)}"
        achadas.append((st.st_mtime, hashlib.sha1(marca.encode("utf-8")).hexdigest(), arq))
    achadas.sort(reverse=True)
    return [(h, arq) for _, h, arq in achadas[:FOTOS_MAX]]


def sugerir_pastas():
    """Pastas de fotos comuns que existem neste PC, para a aba Geral oferecer."""
    casa = Path.home()
    candidatas = [(casa / "Pictures", "Imagens")]
    for raiz in [Path(os.environ[v]) for v in ("OneDrive", "OneDriveConsumer") if os.environ.get(v)] \
            + [casa / "OneDrive"]:
        for nome in ("Imagens", "Pictures", "Fotos", "Imagens/Álbum da Câmera",
                     "Pictures/Camera Roll", "Imagens/Camera Roll"):
            candidatas.append((raiz / nome, f"OneDrive › {nome.replace('/', ' › ')}"))
    # o Google Drive para computador monta uma unidade (G:) com "Meu Drive"
    for letra in "DEFGHIJKLMNOPQRSTUVWXYZ":
        for nome in ("Meu Drive", "My Drive"):
            candidatas.append((Path(f"{letra}:/{nome}"), f"Google Drive ({letra}:)"))
    vistas, saida = set(), []
    for caminho, nome in candidatas:
        try:
            if not caminho.is_dir():
                continue
            real = str(caminho.resolve())
        except OSError:
            continue
        if real.lower() in vistas:
            continue
        vistas.add(real.lower())
        n = 0
        try:
            for arq in caminho.rglob("*"):
                if arq.suffix.lower() in FOTO_EXTENSOES:
                    n += 1
                    if n >= 5000:
                        break
        except OSError:
            pass
        if n:   # pasta vazia não ajuda ninguém a escolher
            saida.append({"caminho": real, "nome": nome, "fotos": n})
    return saida[:12]


# a pasta em uso: a da aba Geral, quando escolhida; senão a do config local
_fotos_atual = {"pasta": "", "subpastas": True}
_fotos_mudou = threading.Event()


def definir_pasta_fotos(cfg, do_server):
    local = cfg.get("fotos") or {}
    escolhida = (do_server or {}) if (do_server or {}).get("pasta") else local
    nova = {"pasta": (escolhida.get("pasta") or "").strip(),
            "subpastas": escolhida.get("subpastas", True) is not False}
    if nova != _fotos_atual:
        _fotos_atual.update(nova)
        if nova["pasta"]:
            log(f"porta-retrato: pasta {nova['pasta']}")
        _fotos_mudou.set()


def sincronizar_fotos(cfg):
    """Mantem no server as fotos da pasta: manda as novas, e ele apaga as que sairam."""
    if not (winhelp and winhelp.available()):
        log("porta-retrato: reduzir as fotos precisa do ajudante do Windows")
        return
    while True:
        _fotos_mudou.wait(FOTOS_A_CADA)
        _fotos_mudou.clear()
        pasta, subpastas = _fotos_atual["pasta"], _fotos_atual["subpastas"]
        if not pasta:
            continue   # sem pasta: as fotos que já estão no server ficam
        try:
            fotos = listar_fotos(pasta, subpastas)
            if not fotos and not Path(pasta).expanduser().is_dir():
                log(f"porta-retrato: a pasta {pasta} nao existe")
            res = post(cfg, "/api/agent/fotos", {"id": machine_id(),
                                                 "hashes": [h for h, _ in fotos]})
            faltam = set(res.get("faltam") or [])
            enviadas = 0
            for h, arq in fotos:
                if h not in faltam:
                    continue
                if _fotos_mudou.is_set():
                    break      # trocaram a pasta no meio: recomeça com a nova
                dados = winhelp.foto(str(arq))
                if not dados:
                    continue   # formato que o Windows nao abre: fica de fora
                post(cfg, "/api/agent/foto", {"id": machine_id(), "h": h, "dados": dados},
                     timeout=60)
                enviadas += 1
                time.sleep(0.5)  # devagar: o PC esta sendo usado
            if enviadas:
                log(f"porta-retrato: {enviadas} foto(s) nova(s) no server")
        except urllib.error.HTTPError as ex:
            log(f"porta-retrato: erro HTTP {ex.code}")
        except (urllib.error.URLError, OSError, ValueError) as ex:
            log(f"porta-retrato: {ex}")


def main():
    parser = argparse.ArgumentParser(description="jarvisAnakin agent")
    parser.add_argument("--config", action="store_true", help="cria/mostra o config")
    parser.add_argument("--once", action="store_true", help="coleta e envia uma vez")
    args = parser.parse_args()

    cfg = load_config()
    if cfg is None:
        return 1
    if args.config:
        shown = json.loads(json.dumps(cfg))
        if shown.get("agentKey"):
            shown["agentKey"] = "(definida)"
        log(f"config: {CONFIG_PATH}")
        log(f"id desta maquina: {machine_id()}")
        print(json.dumps(shown, indent=2, ensure_ascii=False))
        return 0

    if not psutil:
        log("psutil nao instalado: metricas reduzidas (pip install psutil)")

    name = (cfg.get("name") or "").strip() or socket.gethostname()
    hello = {"id": machine_id(), "name": name, "os": f"{platform.system()} {platform.release()}",
             "arch": platform.machine(), "version": VERSION, "capabilities": capabilities(),
             # só o nome e o rótulo viajam: o comando em si nunca sai daqui
             "shortcuts": [{"name": s.get("name"), "label": s.get("label") or s.get("name"),
                            "icon": s.get("icon") or "", "color": s.get("color") or ""}
                           for s in cfg.get("shortcuts") or []
                           if s.get("name") and atalho_disponivel(s)],
             "pastasFotos": sugerir_pastas()}

    # nada a configurar à mão: acha o server na rede e pede para entrar
    if not achar_o_server(cfg):
        return 1
    if not (cfg.get("agentKey") or "").strip():
        if not pedir_para_entrar(cfg, hello):
            return 1

    if args.once:
        metrics = collect()
        time.sleep(1)           # cpu_percent precisa de dois pontos no tempo
        metrics = collect()
        print(json.dumps(metrics, indent=2, ensure_ascii=False))
        try:
            post(cfg, "/api/agent/hello", hello)
            res = post(cfg, "/api/agent/report", {"id": machine_id(), "at": int(time.time()),
                                                  "metrics": metrics})
            log(f"enviado - o server pediu {len(res.get('commands') or [])} comando(s)")
            return 0
        except urllib.error.HTTPError as ex:
            log(f"erro HTTP {ex.code}: {ex.reason}")
            return 1
        except (urllib.error.URLError, OSError) as ex:
            log(f"nao alcancei o server: {ex}")
            return 1

    interval = max(1, int(cfg.get("intervalSeconds") or 5))
    log(f"{name} -> {cfg['server']} a cada {interval}s (sem janela, sem porta aberta)")
    greeted = False
    collect()  # primeira leitura descartada: a seguinte ja tem delta de CPU e rede
    # sempre de pé: a pasta pode ser escolhida depois, na aba Geral do painel
    threading.Thread(target=sincronizar_fotos, args=(cfg,), daemon=True).start()

    while True:
        try:
            if not greeted:
                res = post(cfg, "/api/agent/hello", hello)
                interval = max(1, int(res.get("intervalSeconds") or interval))
                greeted = True
                log("registrado no server")
            metrics = collect()
            res = post(cfg, "/api/agent/report",
                       {"id": machine_id(), "at": int(time.time()), "metrics": metrics,
                        "icones": icones_novos(metrics)})
            interval = max(1, int(res.get("intervalSeconds") or interval))
            # o server reiniciou e perdeu os icones: manda todos de novo
            if res.get("icones") == 0 and _icones_enviados:
                _icones_enviados.clear()
            # ...e perdeu o nome e os atalhos: se reapresenta no próximo ciclo
            if res.get("hello"):
                greeted = False
            definir_pasta_fotos(cfg, res.get("fotos"))
            handle_commands(cfg, res.get("commands"))
        except urllib.error.HTTPError as ex:
            log(f"erro HTTP {ex.code}: {ex.reason}")
            greeted = False  # chave trocada ou server reiniciado: se reapresenta
        except (urllib.error.URLError, OSError) as ex:
            log(f"server fora do ar ({ex}); tentando de novo")
            greeted = False
        time.sleep(interval)


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except KeyboardInterrupt:
        sys.exit(0)
