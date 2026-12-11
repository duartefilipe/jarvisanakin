"""Pedidos que o Jarvis repassa para a Alexa.

O Gemini do Home Assistant não sabe criar lembretes da Alexa nem começar uma
música no Spotify (a integração do Spotify só controla o que já está tocando).
A Alexa sabe as duas coisas, e o Alexa Media Player aceita um comando em texto
como se a pessoa tivesse falado com a Echo. Então, quando a fala é um desses
pedidos, ela vai direto para a Alexa, sem passar pelo Gemini.
"""
import re
import unicodedata


def _simples(texto):
    """minúsculas e sem acento, só para comparar"""
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


_LEMBRETE = re.compile(r"\b(lembr\w*|alarme\w*|despert\w*|timer|temporizador\w*|cronometro)\b")
_TOCAR = re.compile(r"^(to[cq]\w*|coloc\w*|poe|ponha|bota|bote|quero ouvir|reproduz\w*|play)\b")
_MUSICA = re.compile(r"\b(musica\w*|spotify|playlist|album|cancao|cancoes|radio|podcast)\b")
_CONTROLE = re.compile(r"^(pausa\w*|pause|pare|para|continu\w*|retom\w*|proxim\w*|pul\w*|volt\w*|"
                       r"aument\w*|abaix\w*|diminu\w*|desliga\w*)\b")
_SOM = re.compile(r"\b(musica|som|volume|faixa|spotify|cancao)\b")
_SERVICO = re.compile(r"\b(spotify|amazon music|deezer|apple music|youtube|tunein|radio)\b")
_CHAMADO = re.compile(r"^\s*(hey|ei|ok|oi)?\s*jarvis[\s,.!]*", re.I)


def pedido(texto):
    """Se a fala é para a Alexa, devolve ('musica', comando); senão None."""
    texto = _CHAMADO.sub("", (texto or "").strip()).strip()
    if not texto:
        return None
    s = _simples(texto)
    # lembretes, alarmes e timers ficam no próprio Jarvis: nunca vão para a Alexa
    if _LEMBRETE.search(s):
        return None
    if _TOCAR.search(s) or (_MUSICA.search(s) and re.search(r"\b(to[cq]|coloc|ouvir)\w*", s)):
        return "musica", texto
    if _CONTROLE.search(s) and _SOM.search(s):
        return "musica", texto
    return None


# outros jeitos de falar o nome de um cômodo
_APELIDOS = {"toda casa": ["casa toda", "toda a casa", "casa inteira"]}
_PREPOSICOES = {"na", "no", "nas", "nos", "da", "do", "em", "pela", "pelo", "pra", "pro", "para"}
_ARTIGOS = {"a", "o"}
# o reconhecimento de voz escreve "Eco Show cinco", "EcoShow 5", "Eco Date"...
_TROCAS = {"eco": "echo", "xou": "show", "chou": "show", "date": "dot", "dote": "dot",
           "doti": "dot", "um": "1", "dois": "2", "tres": "3", "quatro": "4", "cinco": "5",
           "seis": "6", "sete": "7", "oito": "8", "nove": "9", "dez": "10", "segundo": "2o"}


def _palavras(texto):
    """[(palavra simplificada, início, fim)] — as posições valem no texto original"""
    s = _simples(unicodedata.normalize("NFC", texto))
    return [(_TROCAS.get(m.group(), m.group()), m.start(), m.end())
            for m in re.finditer(r"[a-z0-9]+", s)]


def _nome(nome):
    """'Echo Show 8 de fulano' -> 'echoshow8': o jeito de alguém falar, sem espaços"""
    n = re.sub(r"\s+de\s+\w+$", "", _simples(nome).replace("'s ", " ")).strip()
    return _junto(_palavras(n))


def _junto(ps):
    """palavras grudadas, com 'EcoShow' virando 'echoshow'"""
    return "".join(p for p, _, _ in ps).replace("eco", "echo")


def onde(texto, aparelhos):
    """Procura na fala o aparelho ou cômodo ('na sala', 'no Echo Dot').
    aparelhos: [(entity_id, nome)]. Devolve (entity_id ou None, texto sem o lugar)."""
    texto = unicodedata.normalize("NFC", texto)
    ps = _palavras(texto)
    nomes = []
    for entidade, nome in aparelhos:
        n = _nome(nome)
        for jeito in [n] + [_junto(_palavras(a))
                            for a in _APELIDOS.get(_simples(nome).strip(), [])]:
            if jeito:
                nomes.append((jeito, entidade))
    melhor = None   # (tamanho, entidade, início, fim)
    # o lugar vem depois de "na/no/da..."; no fim da frase, mesmo sem ela
    # (o reconhecimento às vezes come o "no": "toca Djavan Eco Date")
    for k in range(len(ps)):
        antes = k - 1
        if antes >= 0 and ps[antes][0] in _ARTIGOS:
            antes -= 1
        tem_prep = antes >= 0 and ps[antes][0] in _PREPOSICOES
        for fim in range(k + 1, min(k + 4, len(ps)) + 1):
            if not tem_prep and fim != len(ps):
                continue
            junto = _junto(ps[k:fim])
            for jeito, entidade in nomes:
                if junto == jeito and (not melhor or len(jeito) > melhor[0]):
                    ini = ps[antes][1] if tem_prep else ps[k][1]
                    melhor = (len(jeito), entidade, ini, ps[fim - 1][2])
    if not melhor:
        return None, texto
    _, entidade, ini, fim = melhor
    return entidade, re.sub(r"\s+", " ", texto[:ini] + texto[fim:]).strip()


def com_servico(tipo, comando):
    """'toca Djavan' -> 'toca Djavan no Spotify' (sem dizer, a Alexa usaria a Amazon Music)"""
    if tipo == "musica" and _TOCAR.search(_simples(comando)) and not _SERVICO.search(_simples(comando)):
        return comando.rstrip(" .!") + " no Spotify"
    return comando


def resposta(tipo, comando, echo):
    if tipo == "lembrete":
        return f"Pronto, pedi para a Alexa: {comando.rstrip('.!')}."
    return f"Certo, pedi para a Alexa ({echo})."
