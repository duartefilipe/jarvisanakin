"""Estado do server: agents, metricas, comandos e layout.

Tudo em memoria, com o que precisa sobreviver a reinicio gravado em disco
(config e layout). Metrica e historico sao volateis de proposito: o agent
reenvia tudo no proximo report, entao nao ha o que recuperar.
"""
import json
import secrets
import threading
import time
from collections import deque
from pathlib import Path

# quantos relatorios o agent pode perder antes de aparecer como offline
MISSED_REPORTS_OFFLINE = 3
# pontos de historico por metrica (para os graficos)
HISTORY_POINTS = 120
# comandos pendentes por agent; acima disso os mais antigos caem
MAX_PENDING = 50


def now():
    return int(time.time())


class Agent:
    """Um computador que se registrou. O que ele mandou por ultimo e o que deve fazer."""

    def __init__(self, agent_id, name, os_name="", arch="", version="", capabilities=None,
                 shortcuts=None):
        self.id = agent_id
        self.name = name or agent_id[:8]
        self.os = os_name
        self.arch = arch
        self.version = version
        self.capabilities = list(capabilities or [])
        # o que o painel pode oferecer como botao neste computador
        self.shortcuts = list(shortcuts or [])
        self.first_seen = now()
        self.last_seen = 0
        self.metrics = {}
        self.history = {}
        # ícone de cada programa, mandado uma vez só: viajar a cada relatório
        # seria dezenas de KB a cada poucos segundos
        self.icones = {}
        # pastas de fotos que o agent achou no PC, para a aba Geral sugerir
        self.pastas_fotos = []
        self.pending = deque(maxlen=MAX_PENDING)
        self.results = {}

    def online(self, interval):
        if not self.last_seen:
            return False
        return (now() - self.last_seen) <= interval * MISSED_REPORTS_OFFLINE

    def record(self, metrics):
        self.last_seen = now()
        self.metrics = metrics or {}
        stamp = self.last_seen
        # so numeros entram no historico: e o que um grafico sabe desenhar
        for group, data in (metrics or {}).items():
            if not isinstance(data, dict):
                continue
            for field, value in data.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                key = f"{group}.{field}"
                series = self.history.setdefault(key, deque(maxlen=HISTORY_POINTS))
                series.append([stamp, round(float(value), 2)])

    def view(self, interval):
        return {
            "id": self.id,
            "name": self.name,
            "os": self.os,
            "arch": self.arch,
            "version": self.version,
            "capabilities": self.capabilities,
            "shortcuts": self.shortcuts,
            "online": self.online(interval),
            "lastSeen": self.last_seen,
            "metrics": self.metrics,
            "icones": self.icones,
            "pastasFotos": self.pastas_fotos,
        }


class Store:
    def __init__(self, data_dir):
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.dir / "config.json"
        self.layout_path = self.dir / "layout.json"
        self._lock = threading.RLock()
        self._agents = {}
        self._seq = 0
        self._pairings = {}
        self._pushed = {}
        # computadores que pediram para entrar e aguardam aprovação no painel
        self._pedidos = {}
        # clima e agenda, buscados de tempos em tempos em segundo plano
        self._cache_ha = {}
        self.config = self._load(self.config_path, DEFAULT_CONFIG)
        self.layout = self._load(self.layout_path, DEFAULT_LAYOUT)
        self.layout_versao = int(time.time())

    @staticmethod
    def _load(path, fallback):
        if not path.exists():
            path.write_text(json.dumps(fallback, indent=2, ensure_ascii=False), encoding="utf-8")
            return json.loads(json.dumps(fallback))
        try:
            # utf-8-sig: editores no Windows gravam um BOM que o utf-8 puro recusa
            loaded = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError:
            return json.loads(json.dumps(fallback))
        merged = json.loads(json.dumps(fallback))
        if isinstance(loaded, dict):
            for key, value in loaded.items():
                if isinstance(value, dict) and isinstance(merged.get(key), dict):
                    merged[key].update(value)
                else:
                    merged[key] = value
        return merged

    @staticmethod
    def _save(path, data):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        # troca atomica: um desligamento no meio nao deixa arquivo pela metade.
        # no Windows o antivirus abre o arquivo recem-criado e nega o replace por
        # um instante, entao insiste um pouco antes de desistir.
        for attempt in range(6):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if attempt == 5:
                    tmp.unlink(missing_ok=True)
                    raise
                time.sleep(0.1 * (attempt + 1))

    @property
    def interval(self):
        return max(1, int(self.config.get("intervalSeconds") or 5))

    def agent_key_ok(self, key):
        expected = (self.config.get("agentKey") or "").strip()
        return bool(expected) and (key or "").strip() == expected

    def panel_password_ok(self, given):
        expected = (self.config.get("panelPassword") or "").strip()
        if not expected:
            return True
        return (given or "").strip() == expected

    def hello(self, body):
        agent_id = (body.get("id") or "").strip()
        if not agent_id:
            return None
        with self._lock:
            agent = self._agents.get(agent_id)
            if agent is None:
                agent = Agent(agent_id, body.get("name"), body.get("os", ""),
                              body.get("arch", ""), body.get("version", ""),
                              body.get("capabilities"), body.get("shortcuts"))
                self._agents[agent_id] = agent
            else:
                agent.name = body.get("name") or agent.name
                agent.os = body.get("os") or agent.os
                agent.arch = body.get("arch") or agent.arch
                agent.version = body.get("version") or agent.version
                agent.capabilities = list(body.get("capabilities") or agent.capabilities)
                if body.get("shortcuts") is not None:
                    agent.shortcuts = list(body["shortcuts"])
            pastas = body.get("pastasFotos")
            if isinstance(pastas, list):
                agent.pastas_fotos = [
                    {"caminho": str(p.get("caminho"))[:400], "nome": str(p.get("nome") or "")[:80],
                     "fotos": int(p.get("fotos") or 0)}
                    for p in pastas[:12]
                    if isinstance(p, dict) and isinstance(p.get("caminho"), str)]
            agent.last_seen = now()
            return agent

    def report(self, body):
        agent_id = (body.get("id") or "").strip()
        with self._lock:
            agent = self._agents.get(agent_id)
            if agent is None:
                # o server reiniciou e o agent não: aceita e registra pelo report,
                # e pede que ele se reapresente para vir com nome e atalhos
                agent = self.hello({"id": agent_id, "name": body.get("name")})
                if agent is None:
                    return None, []
                agent.precisa_hello = True
            agent.record(body.get("metrics") or {})
            icones = body.get("icones")
            if isinstance(icones, dict):
                for nome, png in icones.items():
                    if isinstance(png, str) and png.startswith("data:image/png;base64,") \
                            and len(png) < 20000:
                        agent.icones[str(nome)[:120]] = png
                while len(agent.icones) > 400:
                    agent.icones.pop(next(iter(agent.icones)))
            commands = list(agent.pending)
            agent.pending.clear()
            return agent, commands

    def results(self, agent_id, results):
        with self._lock:
            agent = self._agents.get(agent_id)
            if agent is None:
                return False
            for row in results or []:
                cid = row.get("id")
                if cid:
                    agent.results[cid] = {"ok": bool(row.get("ok")), "error": row.get("error"),
                                          "at": now()}
            # o painel so precisa dos ultimos: sem isso o dicionario cresce sem fim
            if len(agent.results) > MAX_PENDING:
                for cid in sorted(agent.results, key=lambda c: agent.results[c]["at"])[:-MAX_PENDING]:
                    del agent.results[cid]
            return True

    def queue(self, agent_id, command):
        with self._lock:
            agent = self._agents.get(agent_id)
            if agent is None:
                return None
            self._seq += 1
            cmd = dict(command)
            cmd["id"] = f"c-{self._seq}"
            agent.pending.append(cmd)
            return cmd["id"]

    def agents_view(self):
        with self._lock:
            return [a.view(self.interval) for a in self._agents.values()]

    def server_data(self):
        """Dados que nao vem de agent nenhum: webhooks e o que o server coleta."""
        with self._lock:
            dados = {"push": list(self._pushed.values())}
            dados.update(self._cache_ha)
            return dados

    def guardar_ha(self, chave, valor):
        """Clima e agenda sao caros de buscar: ficam aqui entre uma busca e outra."""
        with self._lock:
            self._cache_ha[chave] = valor

    def push(self, key, payload):
        with self._lock:
            if isinstance(payload, dict) and "items" in payload:
                self._pushed[key] = payload
            else:
                self._pushed[key] = {"label": key, "value": payload}
            if len(self._pushed) > 100:
                self._pushed.pop(next(iter(self._pushed)))

    def history_view(self, agent_id, key):
        with self._lock:
            agent = self._agents.get(agent_id)
            if agent is None:
                return []
            return list(agent.history.get(key) or [])

    def set_layout(self, layout, default_orientation="landscape"):
        with self._lock:
            # paginas antigas nao tinham orientacao: completa para a UI nunca
            # precisar adivinhar qual grade usar
            for page in layout.get("pages") or []:
                if not page.get("orientation"):
                    page["orientation"] = default_orientation
            self.layout = layout
            # cada gravação ganha um número novo: o editor manda o número em que
            # se baseou, e uma aba antiga não grava por cima do que mudou depois
            self.layout_versao += 1
            self._save(self.layout_path, layout)

    def save_config(self):
        with self._lock:
            self._save(self.config_path, self.config)

    def next_widget_id(self):
        """Id curto e unico, mesmo depois de apagar widgets."""
        with self._lock:
            used = {w.get("id") for page in self.layout.get("pages") or []
                    for w in page.get("widgets") or []}
            n = 1
            while f"w-{n}" in used:
                n += 1
            return f"w-{n}"

    # ------------------------------------------------------------ configuracoes
    @staticmethod
    def _dig(data, dotted):
        node = data
        for part in dotted.split("."):
            if not isinstance(node, dict):
                return None
            node = node.get(part)
        return node

    @staticmethod
    def _plant(data, dotted, value):
        parts = dotted.split(".")
        node = data
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                return
        node[parts[-1]] = value

    def settings_values(self, sections):
        """Os valores atuais dos campos. Senhas saem mascaradas, nunca em claro."""
        with self._lock:
            out = {}
            for section in sections:
                for field in section["fields"]:
                    key = field["key"]
                    value = self._dig(self.config, key)
                    if value is None:
                        value = field.get("default")
                    if field.get("type") == "password":
                        value = "********" if value else ""
                    out[key] = value
            return out

    def tela(self, sections):
        """As opcoes da secao Tela, que o painel precisa sem abrir a aba Geral."""
        valores = self.settings_values([x for x in sections if x["id"] == "tela"])
        return {chave.split(".", 1)[1]: valor for chave, valor in valores.items()}

    def fotos_agent(self):
        """A pasta do porta-retrato escolhida na aba Geral, para o agent ler."""
        with self._lock:
            pasta = (self._dig(self.config, "fotos.pasta") or "").strip()
            sub = self._dig(self.config, "fotos.subpastas")
            return {"pasta": pasta, "subpastas": sub != "nao"}

    def apply_settings(self, sections, values):
        """Grava os campos recebidos. Devolve quais mudaram de fato."""
        known = {f["key"]: f for s in sections for f in s["fields"]}
        changed = []
        with self._lock:
            for key, raw in (values or {}).items():
                field = known.get(key)
                if field is None:
                    continue  # campo fora do catalogo: ignorado de proposito
                # a UI devolve a mascara quando o usuario nao mexeu na senha
                if field.get("type") == "password" and raw == "********":
                    continue
                if field.get("type") == "number":
                    try:
                        raw = int(raw)
                    except (TypeError, ValueError):
                        continue
                elif field.get("type") == "bool":
                    raw = bool(raw)
                if self._dig(self.config, key) != raw:
                    self._plant(self.config, key, raw)
                    changed.append(key)
            if changed:
                self._save(self.config_path, self.config)
        return changed

    # ------------------------------------------------- entrada de computador
    # Em vez de copiar a chave à mão, o agent pede para entrar e a pessoa
    # aprova no painel — como aceitar um aparelho novo na rede.
    def pedir_entrada(self, info):
        agent_id = (info.get("id") or "").strip()
        if not agent_id:
            return None
        with self._lock:
            # o agent já conhecido não precisa pedir de novo
            if agent_id in self._agents and self.config.get("agentKey"):
                pass
            self._pedidos[agent_id] = {
                "id": agent_id,
                "name": info.get("name") or agent_id[:8],
                "os": info.get("os") or "",
                "at": now(),
                "aprovado": False,
            }
            # pedidos velhos somem: 15 minutos é tempo de sobra para aprovar
            for pid, p in list(self._pedidos.items()):
                if not p["aprovado"] and now() - p["at"] > 900:
                    del self._pedidos[pid]
            return self._pedidos[agent_id]

    def pedidos(self):
        with self._lock:
            return [p for p in self._pedidos.values() if not p["aprovado"]]

    def aprovar(self, agent_id):
        with self._lock:
            pedido = self._pedidos.get(agent_id)
            if pedido is None:
                return None
            pedido["aprovado"] = True
            return self.config.get("agentKey") or ""

    def recusar(self, agent_id):
        with self._lock:
            return self._pedidos.pop(agent_id, None) is not None

    def chave_se_aprovado(self, agent_id):
        """O agent pergunta de tempos em tempos se já foi aceito."""
        with self._lock:
            pedido = self._pedidos.get(agent_id)
            if pedido is None or not pedido["aprovado"]:
                return None
            return self.config.get("agentKey") or ""

    # ------------------------------------------------------------ celulares
    def pair_start(self, ttl=300):
        """Cria um codigo de pareamento de uso unico, valido por alguns minutos."""
        with self._lock:
            code = secrets.token_urlsafe(9)
            self._pairings[code] = {"at": now(), "ttl": ttl}
            # codigos velhos nao servem mais: some com eles a cada novo pedido
            for old, info in list(self._pairings.items()):
                if now() - info["at"] > info["ttl"]:
                    del self._pairings[old]
            return code

    def pair_claim(self, code, name):
        """Troca o codigo por um token de celular. O codigo morre no uso."""
        with self._lock:
            info = self._pairings.pop((code or "").strip(), None)
            if info is None or now() - info["at"] > info["ttl"]:
                return None
            token = secrets.token_urlsafe(24)
            phone_id = secrets.token_hex(8)
            self.config.setdefault("phones", []).append({
                "id": phone_id, "name": name or "Celular", "token": token, "at": now(),
            })
            self._save(self.config_path, self.config)
            return {"id": phone_id, "token": token}

    def phone_ok(self, token):
        token = (token or "").strip()
        if not token:
            return False
        return any(p.get("token") == token for p in self.config.get("phones") or [])

    def phones(self):
        return [{"id": p.get("id"), "name": p.get("name"), "at": p.get("at")}
                for p in self.config.get("phones") or []]

    def phone_remove(self, phone_id):
        with self._lock:
            phones = self.config.get("phones") or []
            keep = [p for p in phones if p.get("id") != phone_id]
            if len(keep) == len(phones):
                return False
            self.config["phones"] = keep
            self._save(self.config_path, self.config)
            return True


DEFAULT_CONFIG = {
    "server": {"host": "0.0.0.0", "port": 8780},
    # cole esta chave no config de cada agent
    "agentKey": "",
    # senha do painel; vazio = sem senha (so faca isso numa rede de confianca)
    "panelPassword": "",
    "intervalSeconds": 5,
    "homeAssistant": {
        "url": "http://192.168.31.229:8123",
        "token": "",
        # o agente de conversa que ja existe no seu HA
        "conversationAgent": "conversation.google_ai_conversation",
        "language": "pt-BR",
    },
    "weather": {"entity": ""},
    "calendars": "",
    "theme": "dark",
    "historyPoints": 120,
    # vira true quando a pessoa termina a primeira execução
    "setupDone": False,
    # celulares pareados; cada um ganha o seu token ao ler o QR code
    "phones": [],
    "title": "jarvisAnakin",
}

DEFAULT_LAYOUT = {
    "pages": [{
        "id": "home",
        "name": "Casa",
        # "landscape" (12x6) ou "portrait" (6x12); cada pagina escolhe a sua
        "orientation": "landscape",
        "widgets": [
            {"id": "w-cpu", "primitive": "value", "title": "CPU",
             "source": {"path": "cpu"}, "map": {"value": "percent", "unit": "%"},
             "x": 0, "y": 0, "w": 3, "h": 2},
            {"id": "w-ram", "primitive": "gauge", "title": "RAM",
             "source": {"path": "ram"}, "map": {"value": "usedMb", "max": "totalMb", "unit": "MB"},
             "x": 3, "y": 0, "w": 3, "h": 2},
            {"id": "w-cpu-hist", "primitive": "chart", "title": "CPU ao longo do tempo",
             "source": {"path": "cpu"}, "map": {"value": "percent", "unit": "%"},
             "x": 0, "y": 2, "w": 6, "h": 3},
            {"id": "w-disk", "primitive": "list", "title": "Discos",
             "source": {"path": "disk"}, "map": {"label": "mount", "value": "usedGb", "unit": "GB"},
             "x": 6, "y": 0, "w": 3, "h": 3},
            {"id": "w-jarvis", "primitive": "jarvis", "title": "Jarvis",
             "x": 6, "y": 3, "w": 6, "h": 4},
        ],
    }],
}
