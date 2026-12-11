"""Porta-retrato: as fotos de um álbum compartilhado do Google Fotos.

Quem lê o álbum é o server, não o agent: assim ele segue atualizado com o PC
desligado. O Google não oferece API para ler um álbum compartilhado por link
(a API de Fotos só lê o que o próprio app criou), então lemos a página pública
do álbum, como o navegador faz, e tiramos dela os endereços das fotos. Se o
Google mudar a página, isto para de achar fotos e o painel continua com as que
já estão guardadas.
"""
import hashlib
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ALBUM_A_CADA = 30 * 60
MAX_FOTOS = 500
MAX_FOTO_BYTES = 2 * 1024 * 1024
TAMANHO = "=w1600-h1600-rj"   # o Google entrega a foto já reduzida e em JPEG
_CABECALHOS = {"User-Agent": "Mozilla/5.0 (jarvisAnakin porta-retrato)"}

# só estes endereços são lidos: o link vem de um campo do painel, e sem essa
# trava ele faria o server buscar qualquer endereço da rede
_HOSTS_ALBUM = {"photos.app.goo.gl", "photos.google.com", "goo.gl"}
_FOTO_URL = re.compile(r'\["(https://lh3\.googleusercontent\.com/pw/[A-Za-z0-9_\-]+)",(\d+),(\d+)')


def link_valido(link):
    try:
        p = urllib.parse.urlparse((link or "").strip())
    except ValueError:
        return False
    return p.scheme == "https" and (p.hostname or "") in _HOSTS_ALBUM


def _baixar(url, limite, timeout=30):
    req = urllib.request.Request(url, headers=_CABECALHOS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        final = urllib.parse.urlparse(r.geturl()).hostname or ""
        dados = r.read(limite + 1)
    if len(dados) > limite:
        raise ValueError("resposta grande demais")
    return final, dados


def ler_album(link):
    """Os endereços das fotos do álbum, na ordem do álbum."""
    if not link_valido(link):
        raise ValueError("o link não é de um álbum do Google Fotos")
    final, html = _baixar(link.strip(), 20 * 1024 * 1024)
    if final != "photos.google.com":
        raise ValueError("o link não levou a um álbum do Google Fotos")
    urls = [u for u, _, _ in _FOTO_URL.findall(html.decode("utf-8", "replace"))]
    return list(dict.fromkeys(urls))[:MAX_FOTOS]


def _hash(url):
    # o endereço é longo e estável para cada foto do álbum
    return hashlib.sha1(url.encode("ascii", "replace")).hexdigest()[:40]


class AlbumGoogle:
    """Mantém data/fotos/album igual ao álbum: baixa as novas, apaga as que saíram."""

    def __init__(self, fotos_dir, ler_link, log):
        self.dir = Path(fotos_dir) / "album"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ler_link = ler_link
        self.log = log
        self.mudou = threading.Event()
        self.estado = {"link": "", "fotos": 0, "erro": None}

    def iniciar(self):
        threading.Thread(target=self._laco, daemon=True).start()

    def _laco(self):
        while True:
            try:
                self.sincronizar()
            except Exception as ex:  # nunca derruba o server por causa do álbum
                self.estado["erro"] = str(ex)
                self.log(f"album do Google Fotos: {ex}")
            self.mudou.wait(ALBUM_A_CADA)
            self.mudou.clear()

    def sincronizar(self):
        link = (self.ler_link() or "").strip()
        self.estado.update(link=link, erro=None)
        if not link:
            # álbum tirado do painel: as fotos dele saem também
            for p in self.dir.glob("*.jpg"):
                p.unlink(missing_ok=True)
            self.estado["fotos"] = 0
            return
        urls = ler_album(link)
        if not urls:
            raise ValueError("nenhuma foto encontrada (o álbum está compartilhado por link?)")
        quero = {_hash(u): u for u in urls}
        for p in self.dir.glob("*.jpg"):
            if p.stem not in quero:
                p.unlink(missing_ok=True)
        novas = 0
        for h, url in quero.items():
            if self.mudou.is_set():
                return   # link trocado no meio: recomeça com o novo
            alvo = self.dir / f"{h}.jpg"
            if alvo.exists():
                continue
            try:
                final, dados = _baixar(url + TAMANHO, MAX_FOTO_BYTES)
            except (urllib.error.URLError, OSError, ValueError) as ex:
                self.log(f"album: uma foto falhou ({ex})")
                continue
            if not final.endswith(".googleusercontent.com") or dados[:2] != b"\xff\xd8":
                continue   # vídeo ou coisa que não é JPEG: fica de fora
            tmp = alvo.with_suffix(".tmp")
            tmp.write_bytes(dados)
            tmp.replace(alvo)
            novas += 1
        self.estado["fotos"] = len(list(self.dir.glob("*.jpg")))
        if novas:
            self.log(f"album do Google Fotos: {novas} foto(s) nova(s)")
