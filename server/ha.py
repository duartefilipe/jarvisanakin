"""Conversa com o Home Assistant.

O cerebro do Jarvis ja mora no HA: o agente de conversa (Gemini) esta configurado
la e responde por conversation.process. Aqui so repassamos a pergunta e lemos
entidades. Nenhuma chave de LLM vive neste projeto.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# O Alexa Media Player cria, por Echo, um sensor de proximo lembrete e um de
# proximo alarme, com o sufixo no idioma do HA.
_SUFIXOS_ALEXA = ("_next_reminder", "_proximo_lembrete", "_next_alarm", "_proximo_alarme")
# rotulos que o AMP acrescenta ao nome do Echo no friendly_name
_RABOS_ALEXA = (" next reminder", " next alarm", " proximo lembrete", " proximo alarme",
                " próximo lembrete", " próximo alarme")


def _quando_alexa(valor):
    """ISO 8601 ou epoch (o AMP usa milissegundos no alarmTime) -> datetime UTC."""
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto or texto.lower() in ("unknown", "unavailable", "none"):
        return None
    try:
        quando = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        return quando if quando.tzinfo else quando.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        numero = float(texto)
    except ValueError:
        return None
    if numero <= 0:
        return None
    if numero > 1e11:
        numero /= 1000.0
    return datetime.fromtimestamp(numero, tz=timezone.utc)


class HomeAssistant:
    def __init__(self, config):
        self._cfg = config or {}

    @property
    def configured(self):
        return bool((self._cfg.get("url") or "").strip() and (self._cfg.get("token") or "").strip())

    def _call(self, path, method="GET", payload=None, timeout=30):
        url = (self._cfg.get("url") or "").rstrip("/") + path
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {self._cfg.get('token')}")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as res:
            body = res.read().decode("utf-8")
            return json.loads(body) if body.strip() else None

    def ping(self):
        if not self.configured:
            return False, "falta url ou token do Home Assistant"
        try:
            res = self._call("/api/", timeout=10)
            return True, (res or {}).get("message", "ok")
        except urllib.error.HTTPError as ex:
            return False, f"HTTP {ex.code}"
        except (urllib.error.URLError, OSError) as ex:
            return False, str(ex)

    def ask(self, text, conversa=None):
        """Pergunta ao agente de conversa do HA. Devolve (resposta, erro).

        Com `conversa` (um dict), o id da conversa do HA vai e volta nele: a
        pergunta seguinte continua o assunto ("e amanhã?").
        """
        if not self.configured:
            return None, "o Home Assistant nao esta configurado"
        text = (text or "").strip()
        if not text:
            return None, "pergunta vazia"
        payload = {
            "text": text,
            "agent_id": self._cfg.get("conversationAgent") or "conversation.home_assistant",
            "language": self._cfg.get("language") or "pt-BR",
        }
        if conversa is not None and conversa.get("id"):
            payload["conversation_id"] = conversa["id"]
        try:
            res = self._call("/api/services/conversation/process?return_response=true",
                             method="POST", payload=payload, timeout=60)
        except urllib.error.HTTPError as ex:
            detail = ex.read().decode("utf-8", "replace")[:200] if ex.fp else ""
            return None, f"HTTP {ex.code} do Home Assistant. {detail}".strip()
        except (urllib.error.URLError, OSError) as ex:
            return None, f"nao alcancei o Home Assistant: {ex}"
        speech = (((res or {}).get("service_response") or {}).get("response") or {}) \
            .get("speech") or {}
        if conversa is not None:
            conversa["id"] = ((res or {}).get("service_response") or {}).get("conversation_id")
        reply = (speech.get("plain") or {}).get("speech")
        if not reply:
            return None, "o Home Assistant respondeu sem texto"
        return reply, None

    # ------------------------------------------------------------------ voz
    def _primeira(self, dominio, preferida=None):
        ids = [e.get("entity_id") for e in self.states([dominio + "."])]
        if preferida:
            for i in ids:
                if preferida in i:
                    return i
        return ids[0] if ids else None

    def ouvir(self, wav, entidade=None):
        """Áudio WAV (16 kHz, mono, 16 bits) -> (texto, erro), pelo STT do HA."""
        if not self.configured:
            return None, "o Home Assistant nao esta configurado"
        entidade = entidade or self._primeira("stt")
        if not entidade:
            return None, "o Home Assistant nao tem reconhecimento de voz (stt)"
        url = (self._cfg.get("url") or "").rstrip("/") + "/api/stt/" + urllib.parse.quote(entidade)
        req = urllib.request.Request(url, data=wav, method="POST")
        req.add_header("Authorization", f"Bearer {self._cfg.get('token')}")
        req.add_header("X-Speech-Content",
                       "format=wav; codec=pcm; sample_rate=16000; bit_rate=16; channel=1; "
                       f"language={self._cfg.get('language') or 'pt-BR'}")
        try:
            with urllib.request.urlopen(req, timeout=40) as res:
                corpo = json.loads(res.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as ex:
            return None, f"HTTP {ex.code} no reconhecimento de voz"
        except (urllib.error.URLError, OSError) as ex:
            return None, f"nao alcancei o Home Assistant: {ex}"
        texto = (corpo.get("text") or "").strip()
        if corpo.get("result") != "success" or not texto:
            return None, "nao entendi"
        return texto, None

    def falar(self, texto, entidade=None):
        """Texto -> (áudio MP3, erro), pela voz (TTS) do HA.

        Sem escolha, prefere o Google Tradutor: responde em 1 s, enquanto a voz
        do Google AI leva quase um minuto, longo demais para uma conversa.
        """
        if not self.configured:
            return None, "o Home Assistant nao esta configurado"
        entidade = entidade or self._primeira("tts", "google_translate")
        if not entidade:
            return None, "o Home Assistant nao tem voz (tts)"
        idioma = self._cfg.get("language") or "pt-BR"
        # o Google Tradutor quer "pt-br"; outras vozes aceitam "pt-BR"
        for lingua in (idioma, idioma.lower(), None):
            payload = {"engine_id": entidade, "message": texto}
            if lingua:
                payload["language"] = lingua
            try:
                res = self._call("/api/tts_get_url", method="POST", payload=payload, timeout=30)
                caminho = (res or {}).get("path") or urllib.parse.urlparse(
                    (res or {}).get("url") or "").path
                req = urllib.request.Request(
                    (self._cfg.get("url") or "").rstrip("/") + caminho)
                req.add_header("Authorization", f"Bearer {self._cfg.get('token')}")
                with urllib.request.urlopen(req, timeout=90) as r:
                    return r.read(4 * 1024 * 1024), None
            except urllib.error.HTTPError:
                continue
            except (urllib.error.URLError, OSError) as ex:
                return None, f"a voz do Home Assistant falhou: {ex}"
        return None, "a voz do Home Assistant recusou o texto"

    def echo_padrao(self):
        """A primeira Echo disponível: um media_player que tem sensor de lembrete."""
        estados = self.states(["media_player.", "sensor."])
        sensores = {e.get("entity_id") for e in estados}
        for e in estados:
            eid = e.get("entity_id") or ""
            if not eid.startswith("media_player.") or e.get("state") == "unavailable":
                continue
            nome = eid.split(".", 1)[1]
            if any(f"sensor.{nome}{suf}" in sensores for suf in _SUFIXOS_ALEXA):
                return eid
        return None

    def publicar(self, entidade, estado, atributos):
        """Cria ou atualiza uma entidade no HA (some se o HA reiniciar: quem
        publica repete de tempos em tempos)."""
        if not self.configured:
            return False
        try:
            self._call(f"/api/states/{entidade}", method="POST",
                       payload={"state": estado, "attributes": atributos}, timeout=15)
            return True
        except (urllib.error.URLError, OSError):
            return False

    def aparelhos_alexa(self):
        """[(entity_id, nome)] dos players que podem receber um pedido: as Echos,
        os grupos de cômodos da Alexa e as Fire TVs (o Spotify fica de fora)."""
        return [(e.get("entity_id"), e.get("attributes", {}).get("friendly_name") or "")
                for e in self.states(["media_player."])
                if e.get("state") != "unavailable"
                and not (e.get("entity_id") or "").startswith("media_player.spotify")]

    def alexa(self, comando, entidade=None):
        """Manda um pedido em texto para uma Echo, como se fosse falado.
        Devolve (nome da Echo, erro)."""
        if not self.configured:
            return None, "o Home Assistant nao esta configurado"
        entidade = entidade or self.echo_padrao()
        if not entidade:
            return None, "nao achei nenhuma Echo no Home Assistant"
        try:
            self._call("/api/services/media_player/play_media", method="POST", payload={
                "entity_id": entidade, "media_content_type": "custom",
                "media_content_id": comando})
        except urllib.error.HTTPError as ex:
            return None, f"a Alexa recusou o pedido (HTTP {ex.code})"
        except (urllib.error.URLError, OSError) as ex:
            return None, f"nao alcancei o Home Assistant: {ex}"
        nome = next((e.get("attributes", {}).get("friendly_name") for e in self.states([entidade])
                     if e.get("entity_id") == entidade), None)
        return nome or entidade, None

    def states(self, prefixes=None):
        """Entidades do HA, opcionalmente filtradas por prefixo de dominio."""
        if not self.configured:
            return []
        try:
            states = self._call("/api/states", timeout=20) or []
        except (urllib.error.HTTPError, urllib.error.URLError, OSError):
            return []
        if not prefixes:
            return states
        return [s for s in states if any(s.get("entity_id", "").startswith(p) for p in prefixes)]

    def calendarios(self):
        """As agendas que existem no HA, para o usuario escolher quais mostrar."""
        return [{"id": s.get("entity_id"),
                 "nome": (s.get("attributes") or {}).get("friendly_name") or s.get("entity_id")}
                for s in self.states(["calendar."])]

    def eventos(self, entidades, dias=7, limite=12):
        """Os proximos eventos das agendas pedidas, juntos e em ordem de horario."""
        if not self.configured or not entidades:
            return []
        agora = datetime.now().astimezone()
        inicio = urllib.parse.quote(agora.isoformat())
        fim = urllib.parse.quote((agora + timedelta(days=max(1, dias))).isoformat())
        juntos = []
        for entidade in entidades[:8]:      # oito agendas ja e muito para uma tela
            try:
                lista = self._call(
                    f"/api/calendars/{entidade}?start={inicio}&end={fim}", timeout=15) or []
            except (urllib.error.HTTPError, urllib.error.URLError, OSError):
                continue  # uma agenda fora do ar nao derruba as outras
            for ev in lista:
                comeco = (ev.get("start") or {})
                quando = comeco.get("dateTime") or comeco.get("date")
                if not quando:
                    continue
                juntos.append({
                    "title": ev.get("summary") or "(sem titulo)",
                    "when": quando,
                    "diaInteiro": "dateTime" not in comeco,
                })
        juntos.sort(key=lambda e: e["when"])
        return juntos[:limite]

    def lembretes_alexa(self, limite=12):
        """Lembretes e alarmes ativos dos Echos (Alexa Media Player), em ordem.

        O estado do sensor traz so o proximo; a lista completa, com o texto de
        cada um, vem do atributo "brief". O mesmo lembrete aparece em todos os
        Echos da conta, entao repetidos saem.
        """
        if not self.configured:
            return None
        agora = datetime.now(timezone.utc)
        achados = []
        for s in self.states(["sensor."]):
            entidade = s.get("entity_id") or ""
            sufixo = next((x for x in _SUFIXOS_ALEXA if entidade.endswith(x)), None)
            if not sufixo:
                continue
            attrs = s.get("attributes") or {}
            nome = str(attrs.get("friendly_name") or "")
            for rabo in _RABOS_ALEXA:
                if nome.lower().endswith(rabo):
                    nome = nome[: -len(rabo)].strip()
                    break
            if not nome:
                nome = entidade.split(".", 1)[-1][: -len(sufixo)].replace("_", " ").title()
            alarme = "alarm" in sufixo or "alarme" in sufixo

            itens = []
            brief = attrs.get("brief")
            ativos = brief.get("active") if isinstance(brief, dict) else None
            for bruto in ativos if isinstance(ativos, list) else []:
                if not isinstance(bruto, dict):
                    continue
                if str(bruto.get("status") or "ON").upper() != "ON":
                    continue
                itens.append((str(bruto.get("label") or "").strip(),
                              _quando_alexa(bruto.get("alarmTime"))))
            if not itens:
                itens.append((str(attrs.get("reminder") or attrs.get("label") or "").strip(),
                              _quando_alexa(s.get("state"))))

            for texto, quando in itens:
                # o que ja passou some; uma folga curta deixa o aviso na tela
                # enquanto a Alexa ainda esta falando
                if quando is None or quando < agora - timedelta(minutes=5):
                    continue
                achados.append({
                    "title": texto or ("Alarme" if alarme else "Lembrete"),
                    "when": quando.isoformat(),
                    "device": nome,
                    "_t": quando,
                })

        unicos, vistos = [], set()
        for item in sorted(achados, key=lambda i: i["_t"]):
            marca = (item["title"].lower(), int(item.pop("_t").timestamp()))
            if marca in vistos:
                continue
            vistos.add(marca)
            unicos.append(item)
        return unicos[:limite]

    def clima(self, entidade):
        """Temperatura e condicao de uma entidade de clima."""
        if not self.configured or not entidade:
            return None
        estado = next((s for s in self.states([entidade.split(".")[0] + "."])
                       if s.get("entity_id") == entidade), None)
        if estado is None or estado.get("state") in (None, "unavailable", "unknown"):
            return None
        a = estado.get("attributes") or {}
        dados = {
            "condicao": estado.get("state"),
            "temp": a.get("temperature"),
            "unidade": a.get("temperature_unit") or "°C",
            "umidade": a.get("humidity"),
            "sensacao": a.get("apparent_temperature"),
            "vento": a.get("wind_speed"),
            "nome": a.get("friendly_name") or entidade,
            "lugar": self.nome_do_lugar(),
        }
        # maxima e minima de hoje: vem da previsao, nao do estado atual
        hoje = self._previsao_de_hoje(entidade)
        if hoje:
            dados["maxima"] = hoje.get("temperature")
            dados["minima"] = hoje.get("templow")
        return dados

    def nome_do_lugar(self):
        """O nome que a pessoa deu à casa no Home Assistant."""
        try:
            conf = self._call("/api/config", timeout=10) or {}
            return conf.get("location_name") or ""
        except (urllib.error.HTTPError, urllib.error.URLError, OSError):
            return ""

    def _previsao_bruta(self, entidade):
        try:
            res = self._call(
                "/api/services/weather/get_forecasts?return_response=true",
                method="POST", payload={"type": "daily", "entity_id": entidade}, timeout=15)
        except (urllib.error.HTTPError, urllib.error.URLError, OSError):
            return []
        resposta = (res or {}).get("service_response") or {}
        return (resposta.get(entidade) or {}).get("forecast") or []

    def _previsao_de_hoje(self, entidade):
        lista = self._previsao_bruta(entidade)
        return lista[0] if lista else None

    def previsao(self, entidade, dias=7):
        """A previsao diaria: condicao, maxima, minima e chance de chuva."""
        if not self.configured or not entidade:
            return None
        saida = []
        for dia in self._previsao_bruta(entidade)[:dias]:
            saida.append({
                "dia": dia.get("datetime"),
                "condicao": dia.get("condition"),
                "maxima": dia.get("temperature"),
                "minima": dia.get("templow"),
                "chuva": dia.get("precipitation_probability"),
            })
        return {"lugar": self.nome_do_lugar(), "dias": saida}

    def call_service(self, domain, service, data=None):
        if not self.configured:
            return False, "o Home Assistant nao esta configurado"
        try:
            self._call(f"/api/services/{domain}/{service}", method="POST", payload=data or {})
            return True, None
        except urllib.error.HTTPError as ex:
            return False, f"HTTP {ex.code}"
        except (urllib.error.URLError, OSError) as ex:
            return False, str(ex)
