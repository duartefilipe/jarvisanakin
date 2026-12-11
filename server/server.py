"""jarvisAnakin — server.

Roda num container (Portainer). Os agents saem para ele; o painel abre nele.
O cerebro do Jarvis fica no Home Assistant, que ja tem o Gemini configurado.

Uso:  python server.py            (sobe o server)
      python server.py --config   (mostra a configuracao, com segredos ocultos)
      python server.py --test     (testa o Home Assistant)
"""
import argparse
import base64
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import apk  # noqa: E402
import catalog  # noqa: E402
import descoberta  # noqa: E402
from fotos import Fotos  # noqa: E402
from google_fotos import AlbumGoogle
import alexa  # noqa: E402
import lembretes  # noqa: E402
from lembretes import Lembretes  # noqa: E402
from ha import HomeAssistant  # noqa: E402
from store import Store  # noqa: E402

DATA_DIR = Path(os.environ.get("JARVIS_DATA", HERE / "data"))
WEB_DIR = HERE / "web"
# a capa da música vai em base64 no relatório, e uma foto do porta-retrato
# chega perto de 1 MB em base64
MAX_BODY = 2 * 1024 * 1024

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


_LOG = os.path.join(os.environ.get("JARVIS_DATA") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"), "server.log")


def log(msg):
    linha = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    try:
        print(linha, flush=True)
    except (OSError, AttributeError):
        pass   # pythonw: não há console
    try:
        # o arquivo é o que sobra quando o servidor roda sem console
        if os.path.exists(_LOG) and os.path.getsize(_LOG) > 1_000_000:
            os.replace(_LOG, _LOG + ".1")
        with open(_LOG, "a", encoding="utf-8") as f:
            f.write(linha + "\n")
    except OSError:
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    store = None
    ha = None
    lembretes = None

    # ---------------------------------------------------------------- utilidades
    def _json(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _enviar_tar(self, dados, nome):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-tar")
        self.send_header("Content-Disposition", f'attachment; filename="{nome}"')
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None, "tamanho invalido"
        if length > MAX_BODY:
            return None, "corpo grande demais"
        if not length:
            return {}, None
        raw = self.rfile.read(length).decode("utf-8", "replace")
        try:
            parsed = json.loads(raw)
        except ValueError:
            return None, "corpo nao e JSON"
        return (parsed, None) if isinstance(parsed, dict) else (None, "esperava um objeto JSON")

    def _agent_ok(self):
        return self.store.agent_key_ok(self.headers.get("X-Agent-Key"))

    def _panel_ok(self, query=None):
        # um celular pareado entra com o seu token, sem precisar da senha do painel
        if self.store.phone_ok(self.headers.get("X-Phone-Token")):
            return True
        given = self.headers.get("X-Panel-Password")
        if not given and query:
            given = (query.get("password") or [""])[0]
        return self.store.panel_password_ok(given)

    def _send_file(self, caminho, ctype):
        """Envia um arquivo em blocos: um APK de dezenas de MB nao cabe na memoria."""
        tamanho = caminho.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(tamanho))
        self.send_header("Content-Disposition", f'attachment; filename="{caminho.name}"')
        self.end_headers()
        with open(caminho, "rb") as f:
            while True:
                bloco = f.read(64 * 1024)
                if not bloco:
                    break
                try:
                    self.wfile.write(bloco)
                except (BrokenPipeError, ConnectionResetError):
                    return  # o celular desistiu do download

    # ---------------------------------------------------------------- arquivos do painel
    def _static(self, path):
        name = path.lstrip("/") or "index.html"
        target = (WEB_DIR / name).resolve()
        # nunca servir fora de web/: um ../ na URL nao pode escapar
        if not str(target).startswith(str(WEB_DIR.resolve())) or not target.is_file():
            self._json(404, {"error": "nao encontrado"})
            return
        data = target.read_bytes()
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        path = parsed.path

        if path == "/api/health":
            self._json(200, {"ok": True, "agents": len(self.store.agents_view())})
            return

        # o código do server, para o Portainer montar a imagem por URL
        # (Imagens › Build › URL). Só código: config, token e dados ficam fora.
        if path == "/codigo.tar":
            self._enviar_tar(_tar_codigo(), "jarvis-server.tar")
            return

        # ------------------------------------------------ aplicativo
        # o celular pergunta se ha versao nova e baixa daqui mesmo; nada vai
        # para a internet. Sem token: o APK ja e publico no release, e exigir
        # pareamento para atualizar deixaria o app presa numa versao com defeito.
        if path == "/api/app/latest":
            self._json(200, apk.latest_info(DATA_DIR))
            return
        if path == "/api/app/apk":
            atual = apk.latest(DATA_DIR)
            if atual is None:
                self._json(404, {"error": "nenhum APK publicado"})
                return
            self._send_file(atual["file"], "application/vnd.android.package-archive")
            return

        if path.startswith("/api/panel/"):
            if not self._panel_ok(query):
                self._json(401, {"error": "senha do painel invalida"})
                return
            if path == "/api/panel/state":
                self._json(200, {
                    "title": self.store.config.get("title") or "jarvisAnakin",
                    "intervalSeconds": self.store.interval,
                    "agents": self.store.agents_view(),
                    "layout": self.store.layout,
                    "haReady": self.ha.configured,
                    "agentKey": self.store.config.get("agentKey") or "",
                    "server": _com_lembretes(dict(self.store.server_data(), fotos=self.fotos.lista(),
                                                  album=dict(self.album.estado))),
                    "avisos": _avisos(),
                    "tela": self.store.tela(catalog.SETTINGS_SECTIONS),
                    "layoutVersao": self.store.layout_versao,
                    "voz": _voz_painel(self.store.config.get("voz") or {}),
                    # o relógio do server: lastSeen dos agents se mede contra ele,
                    # não contra o do celular, que pode estar adiantado
                    "agora": int(time.time()),
                    "setup": not self.store.config.get("setupDone"),
                })
                return
            if path == "/api/panel/layout":
                self._json(200, self.store.layout)
                return
            # backup dos dados (config com o token do HA, páginas, lembretes,
            # APKs): o server novo busca daqui na primeira subida
            if path == "/api/panel/backup":
                self._enviar_tar(_tar_dados(), "jarvis-dados.tar")
                return
            if path == "/api/panel/catalog":
                self._json(200, catalog.catalog_json())
                return
            if path == "/api/panel/settings":
                self._json(200, {"sections": catalog.SETTINGS_SECTIONS,
                                 "values": self.store.settings_values(catalog.SETTINGS_SECTIONS)})
                return
            if path == "/api/panel/history":
                agent_id = (query.get("agent") or [""])[0]
                key = (query.get("key") or [""])[0]
                self._json(200, {"points": self.store.history_view(agent_id, key)})
                return
            if path == "/api/panel/ha/states":
                prefixes = [p for p in (query.get("prefix") or []) if p]
                self._json(200, {"states": self.ha.states(prefixes or None)})
                return
            if path == "/api/panel/ha/escolhas":
                # nomes amigáveis para a tela Geral oferecer em lista
                prefixo = (query.get("prefix") or [""])[0]
                itens = [{"id": s.get("entity_id"),
                          "nome": (s.get("attributes") or {}).get("friendly_name")
                                  or s.get("entity_id")}
                         for s in self.ha.states([prefixo] if prefixo else None)]
                self._json(200, {"itens": sorted(itens, key=lambda i: i["nome"].lower())})
                return
            if path.startswith("/api/panel/voz/audio/"):
                chave = path.rsplit("/", 1)[-1]
                dados = _AUDIOS.get(chave) or _AUDIOS_AVISO_MP3.get(chave)
                if not dados:
                    self._json(404, {"error": "audio expirou"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)
                return
            if path.startswith("/api/panel/foto/"):
                caminho = self.fotos.caminho(path.rsplit("/", 1)[-1])
                if caminho is None or not caminho.exists():
                    self._json(404, {"error": "foto nao encontrada"})
                    return
                dados = caminho.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(dados)))
                # o nome e o hash do conteudo: a mesma foto nunca muda
                self.send_header("Cache-Control", "private, max-age=31536000, immutable")
                self.end_headers()
                self.wfile.write(dados)
                return
            if path == "/api/panel/pedidos":
                self._json(200, {"pedidos": self.store.pedidos()})
                return
            if path == "/api/panel/phones":
                self._json(200, {"phones": self.store.phones(),
                                 "app": apk.latest_info(DATA_DIR),
                                 "apkDir": str(apk.pasta(DATA_DIR))})
                return
            self._json(404, {"error": "rota desconhecida"})
            return

        self._static(path)

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        path = parsed.path
        body, error = self._body()
        if error:
            self._json(400, {"error": error})
            return

        # ------------------------------------------------ entrada de agent
        # Antes do gate de chave: quem pede ainda não tem chave nenhuma. Isso
        # só cria um pedido na fila; nada entra sem a pessoa aprovar no painel.
        if path == "/api/agent/join":
            pedido = self.store.pedir_entrada(body)
            if pedido is None:
                self._json(400, {"error": "falta o id do computador"})
                return
            log(f"computador pedindo para entrar: {pedido['name']}")
            self._json(200, {"ok": True, "pending": True})
            return

        if path == "/api/agent/join/check":
            chave = self.store.chave_se_aprovado((body.get("id") or "").strip())
            if chave is None:
                self._json(200, {"approved": False})
                return
            self._json(200, {"approved": True, "agentKey": chave})
            return

        # ------------------------------------------------ agents
        if path.startswith("/api/agent/"):
            if not self._agent_ok():
                self._json(401, {"error": "chave de agent invalida"})
                return
            if path == "/api/agent/hello":
                agent = self.store.hello(body)
                if agent is None:
                    self._json(400, {"error": "falta o id do agent"})
                    return
                agent.precisa_hello = False
                log(f"agent conectou: {agent.name} ({agent.os}) caps={len(agent.capabilities)}")
                self._json(200, {"ok": True, "intervalSeconds": self.store.interval})
                return
            if path == "/api/agent/report":
                agent, commands = self.store.report(body)
                if agent is None:
                    self._json(400, {"error": "falta o id do agent"})
                    return
                self._json(200, {"ok": True, "intervalSeconds": self.store.interval,
                                 "commands": commands,
                                 # zero depois de o server reiniciar: o agent manda de novo
                                 "icones": len(agent.icones),
                                 # a pasta do porta-retrato vem da aba Geral
                                 "fotos": self.store.fotos_agent(),
                                 "hello": bool(getattr(agent, "precisa_hello", False))})
                return
            if path == "/api/agent/fotos":
                self._json(200, {"faltam": self.fotos.manifesto(body.get("hashes"))})
                return
            if path == "/api/agent/foto":
                erro = self.fotos.guardar((body.get("h") or "").strip(), body.get("dados"))
                self._json(400 if erro else 200, {"ok": not erro, "error": erro})
                return
            if path == "/api/agent/result":
                ok = self.store.results((body.get("id") or "").strip(), body.get("results"))
                self._json(200 if ok else 404, {"ok": ok})
                return
            self._json(404, {"error": "rota desconhecida"})
            return

        # ------------------------------------------------ celular
        # o celular troca o codigo do QR code pelo seu token; o codigo so vale uma vez
        if path == "/api/phone/claim":
            granted = self.store.pair_claim(body.get("code"), body.get("name"))
            if granted is None:
                self._json(403, {"error": "codigo invalido ou vencido"})
                return
            log(f"celular pareado: {body.get('name') or 'sem nome'}")
            self._json(200, {"ok": True, **granted})
            return

        # ------------------------------------------------ painel
        if path.startswith("/api/panel/"):
            if not self._panel_ok(query):
                self._json(401, {"error": "senha do painel invalida"})
                return

            if path == "/api/panel/ask":
                reply, err = self.ha.ask(body.get("text"), _conversa_viva())
                if err:
                    self._json(502, {"error": err})
                    return
                self._json(200, {"ok": True, "reply": reply})
                return

            # Falar com o Jarvis: o celular manda o áudio, o HA reconhece a
            # fala, o Gemini responde e a voz do HA lê a resposta. O áudio da
            # resposta fica guardado um pouco, para o celular buscar.
            if path == "/api/panel/voz":
                voz = self.store.config.get("voz") or {}
                pergunta = (body.get("texto") or "").strip()
                if not pergunta:
                    try:
                        wav = base64.b64decode(body.get("audio") or "", validate=True)
                    except (ValueError, TypeError):
                        self._json(400, {"error": "audio invalido"})
                        return
                    if len(wav) < 1000 or wav[:4] != b"RIFF":
                        self._json(400, {"error": "audio invalido"})
                        return
                    pergunta, err = self.ha.ouvir(wav, (voz.get("stt") or "").strip() or None)
                    log(f"voz: ouvi {pergunta!r}" if pergunta else f"voz: {err}")
                    if err:
                        self._json(200, {"ok": False, "error": err})
                        return
                # lembretes, alarmes e timers: ficam no próprio Jarvis
                resposta = _pedido_de_lembrete(pergunta)
                para_alexa = None if resposta else alexa.pedido(pergunta)
                err = None
                if resposta:
                    pass
                # música: quem sabe tocar do Spotify é a Alexa
                elif para_alexa:
                    tipo, comando = para_alexa
                    # "toca X na sala": vai para o cômodo ou aparelho falado
                    lugar = None
                    if tipo == "musica":
                        lugar, comando = alexa.onde(comando, self.ha.aparelhos_alexa())
                        comando = alexa.com_servico(tipo, comando)
                    echo, err = self.ha.alexa(
                        comando, lugar or (voz.get("alexa") or "").strip() or None)
                    resposta = None if err else alexa.resposta(tipo, comando, echo)
                    log(f"voz: para a Alexa ({tipo}) em {lugar or 'padrão'}: {comando}"
                        + (f" -> {err}" if err else ""))
                else:
                    resposta, err = self.ha.ask(pergunta, _conversa_viva())
                if err:
                    self._json(200, {"ok": False, "pergunta": pergunta, "error": err})
                    return
                audio_id = None
                if voz.get("responder", "sim") != "nao":
                    mp3, err_voz = self.ha.falar(resposta, (voz.get("tts") or "").strip() or None)
                    if mp3:
                        audio_id = _guardar_audio(mp3)
                    else:
                        log(f"voz: {err_voz}")
                self._json(200, {"ok": True, "pergunta": pergunta, "resposta": resposta,
                                 "audio": audio_id})
                return

            if path == "/api/panel/lembrete":
                item_id = str(body.get("id") or "")
                log(f"lembrete: {body.get('acao') or 'visto'} {item_id} por {self.client_address[0]}")
                if body.get("acao") == "apagar":
                    Handler.lembretes.apagar({item_id})
                else:
                    Handler.lembretes.visto(item_id)
                self._json(200, {"ok": True})
                return

            if path == "/api/panel/command":
                agent_id = (body.get("agent") or "").strip()
                command = body.get("command") or {}
                if not isinstance(command, dict) or not command.get("kind"):
                    self._json(400, {"error": "o comando precisa de um kind"})
                    return
                cid = self.store.queue(agent_id, command)
                if cid is None:
                    self._json(404, {"error": "agent desconhecido"})
                    return
                self._json(200, {"ok": True, "id": cid})
                return

            if path == "/api/panel/layout":
                if not isinstance(body.get("pages"), list):
                    self._json(400, {"error": "o layout precisa de uma lista pages"})
                    return
                base = body.pop("_base", None)
                if base is None:
                    # aba aberta antes desta proteção existir: não sabe dizer de
                    # qual versão partiu, então não grava às cegas
                    self._json(409, {"error": "esta aba está desatualizada: recarregue a "
                                              "página (F5) e refaça a mudança"})
                    return
                if base != self.store.layout_versao:
                    self._json(409, {"error": "as páginas mudaram em outro lugar depois que "
                                              "você abriu o editor: toque em Reverter para "
                                              "carregar a versão atual e refaça a mudança",
                                     "layoutVersao": self.store.layout_versao})
                    return
                self.store.set_layout(body, catalog.DEFAULT_ORIENTATION)
                self._json(200, {"ok": True, "layoutVersao": self.store.layout_versao})
                return

            if path == "/api/panel/settings":
                changed = self.store.apply_settings(catalog.SETTINGS_SECTIONS,
                                                    body.get("values") or {})
                # trocar o endereco ou o token do HA exige um cliente novo
                Handler.ha = HomeAssistant(self.store.config.get("homeAssistant"))
                # clima e agenda novos aparecem já, sem esperar o próximo ciclo
                _coletar_agora.set()
                if "fotos.album" in changed:
                    Handler.album.mudou.set()
                self._json(200, {"ok": True, "changed": changed,
                                 "restartNeeded": any(c.startswith("server.") for c in changed)})
                return

            if path == "/api/panel/pair/start":
                code = self.store.pair_start()
                host = self.headers.get("Host") or ""
                # o celular le isto do QR code: endereco do server + codigo de uso unico
                self._json(200, {"ok": True, "code": code,
                                 "link": f"jarvis://pair?host={host}&code={code}"})
                return

            if path == "/api/panel/pedido/aprovar":
                chave = self.store.aprovar((body.get("id") or "").strip())
                self._json(200 if chave is not None else 404, {"ok": chave is not None})
                return

            if path == "/api/panel/pedido/recusar":
                ok = self.store.recusar((body.get("id") or "").strip())
                self._json(200 if ok else 404, {"ok": ok})
                return

            if path == "/api/panel/phone/remove":
                ok = self.store.phone_remove((body.get("id") or "").strip())
                self._json(200 if ok else 404, {"ok": ok})
                return

            if path == "/api/panel/setup":
                # o assistente grava tudo de uma vez: configurações, a primeira
                # página escolhida e a marca de que já passou por aqui
                valores = body.get("values") or {}
                if valores:
                    self.store.apply_settings(catalog.SETTINGS_SECTIONS, valores)
                    Handler.ha = HomeAssistant(self.store.config.get("homeAssistant"))
                modelo = (body.get("template") or "").strip()
                if modelo:
                    pagina = catalog.build_page(modelo, "home")
                    if pagina is not None:
                        self.store.set_layout({"pages": [pagina]}, catalog.DEFAULT_ORIENTATION)
                self.store.config["setupDone"] = True
                self.store.save_config()
                ok, detalhe = Handler.ha.ping()
                self._json(200, {"ok": True, "haOk": ok, "haDetalhe": detalhe})
                return

            if path == "/api/panel/setup/testar-ha":
                teste = HomeAssistant({
                    "url": (body.get("url") or "").strip(),
                    "token": (body.get("token") or "").strip(),
                    "conversationAgent": (body.get("agent") or "").strip(),
                    "language": "pt-BR",
                })
                ok, detalhe = teste.ping()
                if not ok:
                    self._json(200, {"ok": False, "erro": detalhe})
                    return
                # lista os agentes de conversa que existem no HA, para a pessoa
                # escolher em vez de digitar o nome exato
                agentes = [s.get("entity_id") for s in teste.states(["conversation."])]
                self._json(200, {"ok": True, "agentes": agentes})
                return

            if path == "/api/panel/page/new":
                pagina = catalog.build_page(
                    (body.get("template") or "vazia").strip(),
                    "p" + str(int(time.time() * 1000)),
                    (body.get("name") or "").strip() or None)
                if pagina is None:
                    self._json(404, {"error": "modelo desconhecido"})
                    return
                self._json(200, pagina)
                return

            if path == "/api/panel/widget/new":
                spec = catalog.new_widget((body.get("type") or "").strip(),
                                          self.store.next_widget_id())
                if spec is None:
                    self._json(404, {"error": "widget desconhecido"})
                    return
                self._json(200, spec)
                return

            if path == "/api/panel/ha/service":
                domain = (body.get("domain") or "").strip()
                service = (body.get("service") or "").strip()
                if not domain or not service:
                    self._json(400, {"error": "informe domain e service"})
                    return
                ok, err = self.ha.call_service(domain, service, body.get("data"))
                self._json(200 if ok else 502, {"ok": ok, "error": err})
                return

            self._json(404, {"error": "rota desconhecida"})
            return

        self._json(404, {"error": "rota desconhecida"})

    def log_message(self, fmt, *args):
        pass  # o acesso nao vai para o log: o painel conversa a cada segundo


# ------------------------------------------------------------------ voz
# a conversa continua por alguns minutos ("e amanhã?"); depois começa outra
_CONVERSA = {"id": None, "ate": 0}
_AUDIOS = {}   # id -> mp3 da resposta, os últimos poucos


def _voz_painel(voz):
    """O que o painel do celular precisa saber da voz."""
    limiar = {"sensivel": 0.3, "rigida": 0.7}.get(voz.get("sensibilidade"), 0.5)
    return {"botao": voz.get("botao") != "nao", "palavra": voz.get("palavra") != "nao",
            "limiar": limiar}


def _conversa_viva():
    if time.time() > _CONVERSA["ate"]:
        _CONVERSA["id"] = None
    _CONVERSA["ate"] = time.time() + 5 * 60
    return _CONVERSA


# ------------------------------------------------------------------ lembretes
# o lembrete sem horário espera a próxima fala ("para quando?")
_SEM_HORA = {"titulo": None, "ate": 0}
_AUDIO_AVISO = {}   # id do lembrete -> id do áudio que o lê
_CONSULTA = re.compile(r"\b(quais|qual|que|tenho|tem|meus|lista\w*|fal\w*)\b.*\blembrete")
_CRIAR = re.compile(r"\b(lembr\w*|alarme|despert\w*|acord\w*|timer|temporizador|cronometro|"
                    r"me\s+avis\w*|avis\w*-me)\b")
# pergunta sobre a memória, não pedido: "você lembra o que eu disse?"
_NAO_E_PEDIDO = re.compile(r"\b(voce|vc|tu)\s+(se\s+)?lembr\w*")
_APAGA = re.compile(r"\b(cancel\w*|apag\w*|remov\w*|exclu\w*|tir\w*|delet\w*)\b.*\b(lembrete|alarme|timer|temporizador)")


def _pedido_de_lembrete(pergunta):
    """Cuida de criar, listar e cancelar lembretes. Devolve a resposta, ou None
    se a fala não for sobre lembretes."""
    texto = re.sub(r"^\s*(hey|ei|ok|oi)?\s*jarvis[\s,.!]*", "", pergunta or "", flags=re.I).strip()
    s = alexa._simples(texto)
    lista = Handler.lembretes.pendentes()

    if _APAGA.search(s):
        if not lista:
            return "Você não tem nenhum lembrete."
        alvo = [i for i in lista if any(p in alexa._simples(i["titulo"])
                                        for p in re.findall(r"[a-z]{4,}", s)
                                        if p not in ("cancela", "cancelar", "apaga", "apagar", "lembrete",
                                                     "alarme", "timer", "remove", "remover", "todos"))]
        if re.search(r"\btodos\b", s):
            alvo = lista
        elif not alvo:
            alvo = lista[:1] if len(lista) == 1 else []
        if not alvo:
            nomes = ", ".join(i["titulo"] for i in lista[:4])
            return f"Qual deles? Você tem: {nomes}."
        Handler.lembretes.apagar({i["id"] for i in alvo})
        log(f"lembrete: apagado {[i['titulo'] for i in alvo]}")
        return ("Pronto, cancelei: " + ", ".join(i["titulo"] for i in alvo) + ".")

    if _CONSULTA.search(s) and re.search(r"\b(quais|qual|tenho|tem|meus|lista\w*)\b", s) \
            and not re.search(r"\b(me lembr|lembre-me|cri|adicion)", s):
        if not lista:
            return "Você não tem nenhum lembrete do Jarvis."
        partes = [f"{i['titulo']}, {lembretes.falar_quando(datetime_iso(i['quando']))}" for i in lista[:5]]
        return f"Você tem {len(lista)} lembrete{'s' if len(lista) > 1 else ''}: " + "; ".join(partes) + "."

    # resposta ao "para quando?"
    if _SEM_HORA["titulo"] and time.time() < _SEM_HORA["ate"]:
        entendido = lembretes.entender(f"me lembra de x {texto}")
        if entendido:
            titulo = _SEM_HORA["titulo"]
            _SEM_HORA["titulo"] = None
            return _criar_lembrete(titulo, entendido["quando"], "lembrete")
        _SEM_HORA["titulo"] = None

    if not _CRIAR.search(s) or _NAO_E_PEDIDO.search(s):
        return None
    entendido = lembretes.entender(texto)
    if not entendido:
        titulo = lembretes._GATILHO.sub("", texto).strip(" ,.!?")
        if not titulo:
            return "Do que você quer que eu te lembre, e quando?"
        _SEM_HORA.update(titulo=titulo[0].upper() + titulo[1:], ate=time.time() + 90)
        return "Para quando?"
    return _criar_lembrete(entendido["titulo"], entendido["quando"], entendido["tipo"])


def datetime_iso(texto):
    from datetime import datetime
    return datetime.fromisoformat(texto)


def _criar_lembrete(titulo, quando, tipo):
    Handler.lembretes.criar(titulo, quando, tipo)
    log(f"lembrete: {tipo} '{titulo}' para {quando.isoformat()}")
    _coletar_agora.set()
    falado = lembretes.falar_quando(quando)
    if tipo == "timer":
        return f"Timer marcado: termina {falado}."
    if tipo == "alarme":
        return f"Alarme marcado para {falado}."
    return f"Pronto, vou te lembrar de {titulo[0].lower() + titulo[1:]} {falado}."


def _com_lembretes(dados):
    """Os lembretes do Jarvis entram na mesma lista dos da Alexa, por horário."""
    proprios = Handler.lembretes.para_tela() if Handler.lembretes else []
    if proprios:
        dados["alexa"] = sorted(list(dados.get("alexa") or []) + proprios, key=lambda i: i["when"])
    return dados


def _avisos():
    if not Handler.lembretes:
        return []
    return [{"id": i["id"], "titulo": i["titulo"], "tipo": i["tipo"], "quando": i["quando"],
             "audio": _AUDIO_AVISO.get(i["id"])} for i in Handler.lembretes.avisos()]


def publicar_no_ha():
    """Os lembretes do Jarvis viram o sensor sensor.jarvis_lembretes no Home
    Assistant, no mesmo formato do Alexa Media Player (sorted_active, com
    alarmTime em milissegundos): um cartão que já lê a Alexa lê este também."""
    from datetime import datetime
    itens = Handler.lembretes.pendentes()
    ativos = [{"reminderLabel": i["titulo"], "tipo": i["tipo"],
               "alarmTime": int(datetime.fromisoformat(i["quando"]).timestamp() * 1000),
               "quando": i["quando"]} for i in itens]
    return Handler.ha.publicar("sensor.jarvis_lembretes", str(len(ativos)), {
        "friendly_name": "Jarvis Próximo lembrete",
        "icon": "mdi:bell-ring",
        "sorted_active": ativos,
        "proximo": ativos[0]["quando"] if ativos else None,
    })


def vigia_lembretes(intervalo=3):
    """Na hora marcada, o lembrete vira aviso: o painel mostra e lê em voz alta.
    Também mantém o sensor dos lembretes no Home Assistant em dia."""
    publicado, ultima = None, 0
    while True:
        try:
            # publica quando a lista muda, e a cada 5 min (o HA esquece ao reiniciar)
            marca = json.dumps(Handler.lembretes.pendentes(), sort_keys=True)
            if Handler.ha.configured and (marca != publicado or time.time() - ultima > 300):
                if publicar_no_ha():
                    publicado, ultima = marca, time.time()
        except Exception as ex:
            log(f"lembrete: não publiquei no HA: {ex}")
        try:
            for item in Handler.lembretes.vencidos():
                frase = {"timer": f"O {item['titulo'].lower()} acabou.",
                         "alarme": f"Alarme! {item['titulo']}." if item["titulo"] != "Alarme"
                         else "Alarme! Hora de acordar."}.get(item["tipo"],
                                                             f"Lembrete: {item['titulo']}.")
                log(f"lembrete: na hora: {item['titulo']}")
                voz = Handler.store.config.get("voz") or {}
                mp3, err = Handler.ha.falar(frase, (voz.get("tts") or "").strip() or None)
                if mp3:
                    _AUDIO_AVISO[item["id"]] = secrets.token_hex(8)
                    _AUDIOS_AVISO_MP3[_AUDIO_AVISO[item["id"]]] = mp3
                    while len(_AUDIOS_AVISO_MP3) > 20:
                        _AUDIOS_AVISO_MP3.pop(next(iter(_AUDIOS_AVISO_MP3)))
                else:
                    log(f"lembrete: sem voz ({err})")
        except Exception as ex:  # o vigia não pode morrer
            log(f"lembrete: falhou: {ex}")
        time.sleep(intervalo)


_AUDIOS_AVISO_MP3 = {}


def _guardar_audio(mp3):
    audio_id = secrets.token_hex(8)
    _AUDIOS[audio_id] = mp3
    while len(_AUDIOS) > 6:
        _AUDIOS.pop(next(iter(_AUDIOS)))
    return audio_id


class _Servidor(ThreadingHTTPServer):
    """No Windows, SO_REUSEADDR deixa um segundo servidor abrir a mesma porta
    sem erro, e os dois passam a dividir as requisições. Lá a porta é exclusiva."""
    if sys.platform == "win32":
        allow_reuse_address = False

        def server_bind(self):
            import socket
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()


# ------------------------------------------------------------------ mudança
_CODIGO = ("Dockerfile", "*.py", "web/*")
_DADOS = ("config.json", "layout.json", "lembretes.json", "apk/*")


def _tar(base, padroes):
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for padrao in padroes:
            for arq in sorted(Path(base).glob(padrao)):
                if arq.is_file() and "__pycache__" not in arq.parts:
                    tar.add(arq, arcname=arq.relative_to(base).as_posix())
    return buf.getvalue()


def _tar_codigo():
    return _tar(HERE, _CODIGO)


def _tar_dados():
    return _tar(DATA_DIR, _DADOS)


def importar_dados(origem, senha=""):
    """Primeira subida de um server novo: copia os dados do antigo.

    Só roda com JARVIS_IMPORTAR_DE e sem config.json ainda: nunca sobrescreve
    um server que já tem dados."""
    import io
    import tarfile
    import urllib.request
    if (DATA_DIR / "config.json").exists():
        return
    url = origem.rstrip("/") + "/api/panel/backup"
    log(f"importando os dados de {origem}...")
    try:
        req = urllib.request.Request(url)
        if senha:
            req.add_header("X-Panel-Password", senha)
        with urllib.request.urlopen(req, timeout=60) as res:
            dados = res.read()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(dados)) as tar:
            for membro in tar.getmembers():
                nome = membro.name
                permitido = nome in ("config.json", "layout.json", "lembretes.json") or (
                    nome.startswith("apk/") and nome.count("/") == 1 and nome.endswith(".apk"))
                if not membro.isfile() or not permitido or ".." in nome:
                    continue
                destino = DATA_DIR / nome
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(tar.extractfile(membro).read())
        log("dados importados: config, páginas, lembretes e APKs")
    except Exception as ex:
        log(f"não deu para importar de {origem}: {ex} (segue do zero)")


def build(store):
    Handler.store = store
    Handler.ha = HomeAssistant(store.config.get("homeAssistant"))
    Handler.fotos = Fotos(DATA_DIR)
    Handler.lembretes = Lembretes(Path(DATA_DIR) / "lembretes.json")
    Handler.album = AlbumGoogle(Handler.fotos.dir,
                                lambda: (store.config.get("fotos") or {}).get("album"), log)
    return Handler


# acordado quando as configurações mudam, para não esperar o próximo ciclo
_coletar_agora = threading.Event()


def coletar_ha_uma_vez(store):
    ha = Handler.ha
    if ha is None or not ha.configured:
        return
    entidade = (store.config.get("weather") or {}).get("entity") or ""
    store.guardar_ha("weather", ha.clima(entidade) if entidade else None)
    store.guardar_ha("previsao", ha.previsao(entidade) if entidade else None)
    agendas = [a.strip() for a in
               str(store.config.get("calendars") or "").split("\n") if a.strip()]
    store.guardar_ha("agenda", ha.eventos(agendas) if agendas else [])
    store.guardar_ha("alexa", ha.lembretes_alexa())


def coletor_ha(store, intervalo=120):
    """Busca clima e agenda de tempos em tempos.

    Fora do ciclo do painel de proposito: o painel atualiza a cada 2 s, e a
    agenda do Home Assistant nao muda nesse ritmo — consultar toda vez seria
    desperdicio e deixaria o HA ocupado a toa.
    """
    while True:
        try:
            coletar_ha_uma_vez(store)
        except Exception as ex:
            log(f"coleta do Home Assistant falhou: {ex}")
        # acorda antes da hora se alguem mudou a configuracao
        _coletar_agora.wait(timeout=intervalo)
        _coletar_agora.clear()


def main():
    parser = argparse.ArgumentParser(description="jarvisAnakin server")
    parser.add_argument("--config", action="store_true", help="mostra a configuracao")
    parser.add_argument("--test", action="store_true", help="testa o Home Assistant")
    args = parser.parse_args()

    origem = (os.environ.get("JARVIS_IMPORTAR_DE") or "").strip()
    if origem:
        importar_dados(origem, os.environ.get("JARVIS_IMPORTAR_SENHA") or "")

    store = Store(DATA_DIR)
    # layouts gravados antes da orientacao existir ganham o padrao ao subir
    store.set_layout(catalog.migrar_layout(store.layout), catalog.DEFAULT_ORIENTATION)

    # sem chave de agent nenhum agent consegue falar: gera uma na primeira subida
    if not (store.config.get("agentKey") or "").strip():
        store.config["agentKey"] = secrets.token_urlsafe(24)
        store.save_config()
        log(f"chave de agent gerada: {store.config['agentKey']}")
        log("cole essa chave no config.json de cada agent")

    handler = build(store)

    if args.config:
        shown = json.loads(json.dumps(store.config))
        if shown.get("agentKey"):
            shown["agentKey"] = "(definida)"
        if shown.get("panelPassword"):
            shown["panelPassword"] = "(definida)"
        if shown.get("homeAssistant", {}).get("token"):
            shown["homeAssistant"]["token"] = "(definido)"
        log(f"config: {store.config_path}")
        print(json.dumps(shown, indent=2, ensure_ascii=False))
        return 0

    if args.test:
        ok, detail = Handler.ha.ping()
        log(f"Home Assistant: {'ok' if ok else 'FALHOU'} - {detail}")
        if ok:
            reply, err = Handler.ha.ask("Responda apenas: ok")
            log(f"Jarvis: {'ok -> ' + reply if not err else 'FALHOU - ' + err}")
            return 0 if not err else 1
        return 1

    srv = store.config.get("server") or {}
    host, port = srv.get("host") or "0.0.0.0", int(srv.get("port") or 8780)
    if not (store.config.get("homeAssistant") or {}).get("token"):
        log("aviso: falta o token do Home Assistant - o Jarvis nao vai responder")
    if not (store.config.get("panelPassword") or "").strip():
        log("aviso: painel sem senha - qualquer um na rede abre")

    httpd = _Servidor((host, port), handler)
    # o anúncio deixa o agent e o celular acharem o endereço sozinhos
    anunciante = descoberta.Anunciante(port, store.config.get("title") or "jarvisAnakin", log)
    anunciante.start()
    threading.Thread(target=coletor_ha, args=(store,), daemon=True).start()
    handler.album.iniciar()
    threading.Thread(target=vigia_lembretes, daemon=True).start()

    log(f"painel em http://{host}:{port}/  |  agents em /api/agent/*")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("encerrando")
    finally:
        anunciante.parar()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
