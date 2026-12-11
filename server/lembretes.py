"""Lembretes, alarmes e timers do próprio Jarvis.

Ficam guardados no servidor (data/lembretes.json), aparecem na tela de
lembretes junto com os da Alexa e, na hora, o painel avisa: um cartão na tela
e a voz do Jarvis lendo o lembrete.

O horário vem da fala, em português: "me lembra de bater o ponto às 15
horas", "amanhã às 8 da manhã", "daqui a 20 minutos", "timer de 10 minutos",
"me acorda às 7".
"""
import json
import re
import secrets
import threading
import unicodedata
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    _FUSO = ZoneInfo("America/Sao_Paulo")
except Exception:   # imagem sem a base de fusos: o Brasil não tem mais horário de verão
    _FUSO = timezone(timedelta(hours=-3))


def definir_fuso(nome):
    """O fuso do Home Assistant, quando ele disser qual é."""
    global _FUSO
    try:
        _FUSO = ZoneInfo(nome)
    except Exception:
        pass


def agora():
    return datetime.now(_FUSO)


# --------------------------------------------------------------- entender a fala
def _simples(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


_NUMEROS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5,
            "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12,
            "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15, "dezesseis": 16,
            "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30,
            "quarenta": 40, "quarenta e cinco": 45, "cinquenta": 50, "sessenta": 60,
            "noventa": 90}
_SEMANA = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5,
           "domingo": 6}

_GATILHO = re.compile(
    r"^(?:(?:por favor|jarvis)[\s,]*)*"
    r"(?:(?:me\s+)?lembr\w*(?:-me)?(?:\s+me)?|"
    r"(?:cri\w*|adicion\w*|coloc\w*|bot\w*|p[oõ]e|marc\w*|defin\w*|program\w*|faz\w*|faca)"
    r"\s+(?:um|uma|o|a)?\s*(?:lembrete|alarme|timer|temporizador|despertador)|"
    r"(?:um|uma|o)?\s*(?:lembrete|alarme|timer|temporizador|despertador)|"
    r"me\s+acord\w*|acord\w*(?:-me)?|me\s+avis\w*|avis\w*(?:-me)?)"
    r"\s*(?:de|que|para|pra|pro|por|sobre|:)?\s*", re.I)


def _troca_numeros(s):
    """'vinte minutos' -> '20    minutos': vira dígito e mantém o tamanho, para as
    posições continuarem valendo no texto original"""
    for palavra in sorted(_NUMEROS, key=len, reverse=True):
        s = re.sub(rf"\b{palavra}\b", lambda m: str(_NUMEROS[palavra]).ljust(len(m.group())), s)
    return s


_HORA = re.compile(
    r"\b(?:(?:para\s+as|pras|ate\s+as|as|a)\s+)?(\d{1,2})(?:\s*(?:horas?|h|:)\s*(\d{2})?)?"
    r"(?:\s*e\s+(meia|\d{1,2})(?:\s*minutos?)?)?(?:\s*(?:horas?|h)\b)?"
    r"(?:\s+(?:da|de)\s+(manha|tarde|noite|madrugada))?")
_REL = re.compile(
    r"\b(?:(daqui\s+a|daqui|em|dentro\s+de|de|por|para|pra)\s+)?"
    r"(\d+|meia)\s*(segundos?|seg|minutos?|min|horas?|h)\b"
    r"(?:\s+e\s+(meia|\d+)(?:\s*minutos?)?)?")


def entender(texto, base=None):
    """Fala -> {'titulo', 'quando' (datetime), 'tipo'} ou None se não achar o horário."""
    base = base or agora()
    original = unicodedata.normalize("NFC", texto.strip())
    n = _troca_numeros(_simples(original))      # mesmo tamanho do original
    tipo = "lembrete"
    if re.search(r"\b(timer|temporizador|cronometro)\b", n):
        tipo = "timer"
    elif re.search(r"\b(alarme|despert\w*|acord\w*)\b", n):
        tipo = "alarme"

    trechos = []     # (início, fim) do que é horário: some do título
    quando = None
    tem_hora_marcada = re.search(r"\b(as|ao)\s+\d|\b\d{1,2}\s*(h|:)\s*\d{0,2}\b|\bmei[oa][\s-](dia|noite)\b", n)

    # 1) relativo: "daqui a 20 minutos", "em 2 horas", "timer de 10 minutos", "meia hora"
    for rel in _REL.finditer(n):
        prep = rel.group(1) or ""
        if tem_hora_marcada and tipo != "timer" and not re.match(r"daqui|em|dentro", prep):
            continue
        qtd = 0.5 if rel.group(2) == "meia" else float(rel.group(2))
        un, extra = rel.group(3), rel.group(4)
        if un.startswith("h"):
            seg = qtd * 3600 + ((1800 if extra == "meia" else int(extra) * 60) if extra else 0)
        elif un.startswith("min"):
            seg = qtd * 60
        else:
            seg = qtd
        if seg > 0:
            quando = base + timedelta(seconds=seg)
            trechos.append(rel.span())
            break

    duracao = quando - base if quando else None

    if quando is None:
        # 2) dia: hoje, amanhã, depois de amanhã, dia da semana, "dia 20"
        dia = semana = None
        m = re.search(r"\bdepois\s+de\s+amanha\b", n)
        if m:
            dia = (base + timedelta(days=2)).date()
        elif re.search(r"\bamanha\b", n):
            m = re.search(r"\bamanha\b", n)
            dia = (base + timedelta(days=1)).date()
        elif re.search(r"\bhoje\b", n):
            m = re.search(r"\bhoje\b", n)
            dia = base.date()
        else:
            m = re.search(r"\b(?:(?:na|no|nesta|neste|na\s+proxima|no\s+proximo|proxima|proximo)\s+)?"
                          r"(segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:-feira|\s+feira)?\b", n)
            if m:
                semana = (_SEMANA[m.group(1)] - base.weekday()) % 7
                dia = (base + timedelta(days=semana)).date()
            else:
                m = re.search(r"\b(?:no\s+)?dia\s+(\d{1,2})\b", n)
                if m:
                    d = int(m.group(1))
                    try:
                        dia = base.replace(day=d).date()
                        if dia < base.date():
                            dia = (base.replace(day=1) + timedelta(days=32)).replace(day=d).date()
                    except ValueError:
                        dia, m = None, None
        if m and dia:
            trechos.append(m.span())

        # 3) hora: "às 15 horas", "15h30", "15:30", "3 da tarde", "meio-dia", "7 e meia"
        hora = minuto = None
        m = re.search(r"\b(?:(?:ao|as|a)\s+)?meio[\s-]dia(\s+e\s+meia)?\b", n)
        if m:
            hora, minuto = 12, (30 if m.group(1) else 0)
            trechos.append(m.span())
        elif re.search(r"\b(?:(?:a|as)\s+)?meia[\s-]noite\b", n):
            m = re.search(r"\b(?:(?:a|as)\s+)?meia[\s-]noite\b", n)
            hora, minuto = 0, 0
            trechos.append(m.span())
        else:
            for m in _HORA.finditer(n):
                pedaco = m.group(0)
                # só é hora com "às", "h", ":", "horas" ou período ("3 da tarde")
                if not re.search(r"^(as|a|para|pras|ate)\s|h|:|hora|manha|tarde|noite|madrugada", pedaco):
                    continue
                if dia and m.span() == trechos[-1]:
                    continue
                h = int(m.group(1))
                mi = int(m.group(2)) if m.group(2) else 0
                if m.group(3):
                    mi = 30 if m.group(3) == "meia" else int(m.group(3))
                periodo = m.group(4)
                if periodo in ("tarde", "noite") and h < 12:
                    h += 12
                if periodo == "noite" and h == 24:
                    h = 0
                if h > 23 or mi > 59:
                    continue
                hora, minuto = h, mi
                trechos.append(m.span())
                break
        if hora is not None:
            d = dia or base.date()
            quando = datetime(d.year, d.month, d.day, hora, minuto, tzinfo=base.tzinfo)
            if quando <= base:
                if semana == 0:
                    quando += timedelta(days=7)      # "sexta às 10" numa sexta, depois das 10
                elif dia is None:
                    # "às 3" depois das 3 da manhã: 3 da tarde; alarme: amanhã
                    if tipo != "alarme" and hora < 12 and quando + timedelta(hours=12) > base:
                        quando += timedelta(hours=12)
                    else:
                        quando += timedelta(days=1)
        elif dia is not None:
            if semana == 0:
                dia = dia + timedelta(days=7)
            quando = datetime(dia.year, dia.month, dia.day, 9, 0, tzinfo=base.tzinfo)

    if quando is None:
        return None

    # o título: a fala sem o horário e sem o pedido ("me lembra de")
    resto = original
    for ini, fim in sorted(trechos, reverse=True):
        resto = resto[:ini] + " " + resto[fim:]
    resto = re.sub(r"\s+", " ", resto).strip(" ,.!?")
    titulo = _GATILHO.sub("", resto).strip()
    for _ in range(3):
        titulo = re.sub(r"^(?:de|que|para|pra|pro|um|uma|o|a|e|às|as)\s+", "", titulo.strip(" ,.!?"),
                        flags=re.I)
        titulo = re.sub(r"\s+(?:de|que|para|pra|pro|e|às|as|a|na|no)$", "", titulo,
                        flags=re.I).strip(" ,.!?")
    if tipo == "timer" and duracao:
        total = int(duracao.total_seconds())
        partes = []
        if total >= 3600:
            partes.append(f"{total // 3600} h")
        if total % 3600 >= 60:
            partes.append(f"{total % 3600 // 60} min")
        if total < 60:
            partes.append(f"{total} s")
        titulo = "Timer de " + " ".join(partes)
    elif len(titulo) < 2:
        titulo = {"timer": "Timer", "alarme": "Alarme"}.get(tipo, "Lembrete")
    else:
        titulo = titulo[0].upper() + titulo[1:]
    return {"titulo": titulo, "quando": quando, "tipo": tipo}


def falar_quando(quando, base=None):
    """'hoje às 15:00', 'amanhã às 8:30', 'em 10 minutos', 'sexta às 9:00'"""
    base = base or agora()
    quando = quando.astimezone(base.tzinfo)
    falta = (quando - base).total_seconds()
    if falta < 60:
        return f"em {max(1, round(falta))} segundos"
    if falta < 3600:
        minutos = max(1, round(falta / 60))
        return "em 1 minuto" if minutos == 1 else f"em {minutos} minutos"
    hora = f"{quando.hour}:{quando.minute:02d}"
    if quando.date() == base.date():
        return f"hoje às {hora}"
    if quando.date() == base.date() + timedelta(days=1):
        return f"amanhã às {hora}"
    dias = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    if (quando.date() - base.date()).days < 7:
        return f"{dias[quando.weekday()]} às {hora}"
    return f"dia {quando.day}/{quando.month} às {hora}"


# --------------------------------------------------------------- guardar
class Lembretes:
    """Lista em disco. Um lembrete: id, titulo, quando (ISO), tipo, disparado, visto."""

    def __init__(self, arquivo):
        self.arquivo = arquivo
        self._lock = threading.Lock()
        try:
            self._itens = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._itens = []

    def _salvar(self):
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._itens, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.arquivo)

    def criar(self, titulo, quando, tipo="lembrete"):
        item = {"id": secrets.token_hex(6), "titulo": titulo, "tipo": tipo,
                "quando": quando.isoformat(), "disparado": False, "visto": False}
        with self._lock:
            self._itens.append(item)
            self._salvar()
        return item

    def apagar(self, ids):
        with self._lock:
            antes = len(self._itens)
            self._itens = [i for i in self._itens if i["id"] not in ids]
            if len(self._itens) != antes:
                self._salvar()
            return antes - len(self._itens)

    def pendentes(self):
        with self._lock:
            return sorted((dict(i) for i in self._itens if not i["disparado"]),
                          key=lambda i: i["quando"])

    def vencidos(self, momento=None):
        """Os que chegaram na hora agora: marca como disparados e devolve."""
        momento = momento or agora()
        saem = []
        with self._lock:
            for i in self._itens:
                if not i["disparado"] and datetime.fromisoformat(i["quando"]) <= momento:
                    i["disparado"] = True
                    i["disparadoEm"] = momento.isoformat()
                    saem.append(dict(i))
            # avisos vistos ou esquecidos há mais de 15 min saem da lista
            limite = momento - timedelta(minutes=15)
            antes = len(self._itens)
            self._itens = [i for i in self._itens if not (
                i["disparado"] and (i["visto"] or
                                    datetime.fromisoformat(i.get("disparadoEm", i["quando"])) < limite))]
            if saem or len(self._itens) != antes:
                self._salvar()
        return saem

    def avisos(self):
        """Disparados e ainda não vistos: o painel mostra e fala."""
        with self._lock:
            return [dict(i) for i in self._itens if i["disparado"] and not i["visto"]]

    def visto(self, item_id):
        with self._lock:
            for i in self._itens:
                if i["id"] == item_id:
                    i["visto"] = True
            self._salvar()

    def para_tela(self):
        """No formato da tela de lembretes (o mesmo dos da Alexa)."""
        return [{"title": i["titulo"], "when": datetime.fromisoformat(i["quando"])
                 .astimezone(timezone.utc).isoformat(), "device": "Jarvis", "id": i["id"]}
                for i in self.pendentes()]
