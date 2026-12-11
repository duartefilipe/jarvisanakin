"""Porta-retrato: as fotos que os agents mandam, guardadas no server.

O agent le uma pasta do computador (que pode ser a do OneDrive ou a do Google
Drive para computador), reduz cada foto e manda uma de cada vez. Elas ficam
aqui, no volume de dados, e por isso o porta-retrato continua passando com o
PC desligado — justamente quando a pagina "PC desligado" aparece.

Cada foto e identificada pelo hash do arquivo original: a mesma foto nunca e
mandada duas vezes, e uma foto apagada da pasta some daqui na proxima lista.
"""
import base64
import re
import threading
from pathlib import Path

# o hash que o agent calcula: so hexadecimal, sem barra nem ponto, para nunca
# virar um caminho fora da pasta
_HASH_OK = re.compile(r"^[0-9a-f]{16,64}$")
MAX_FOTOS = 500
MAX_FOTO_BYTES = 900 * 1024


class Fotos:
    def __init__(self, data_dir):
        self.dir = Path(data_dir) / "fotos"
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    @staticmethod
    def valido(h):
        return isinstance(h, str) and bool(_HASH_OK.match(h))

    def caminho(self, h):
        """A foto da pasta do PC ou, se não for dela, a do álbum do Google Fotos."""
        if not self.valido(h):
            return None
        for pasta in (self.dir, self.dir / "album"):
            if (pasta / f"{h}.jpg").exists():
                return pasta / f"{h}.jpg"
        return self.dir / f"{h}.jpg"

    def lista(self):
        """Os hashes guardados (pasta do PC e álbum juntos), do mais novo ao mais antigo."""
        with self._lock:
            arquivos = list(self.dir.glob("*.jpg")) + list((self.dir / "album").glob("*.jpg"))
            vivos = []
            for p in arquivos:
                try:
                    vivos.append((p.stat().st_mtime, p.stem))
                except OSError:
                    pass   # o álbum apagou a foto enquanto a lista era montada
        return [h for _, h in sorted(vivos, reverse=True)]

    def manifesto(self, hashes):
        """Recebe a lista da pasta do agent; devolve as que faltam e apaga as sobras."""
        queridas = [h for h in (hashes or []) if self.valido(h)][:MAX_FOTOS]
        quero = set(queridas)
        with self._lock:
            tenho = {p.stem for p in self.dir.glob("*.jpg")}
            for h in tenho - quero:
                try:
                    (self.dir / f"{h}.jpg").unlink()
                except OSError:
                    pass
        return [h for h in queridas if h not in tenho]

    def guardar(self, h, dados_b64):
        if not self.valido(h):
            return "hash invalido"
        try:
            dados = base64.b64decode(dados_b64 or "", validate=True)
        except (ValueError, TypeError):
            return "foto nao e base64"
        # JPEG comeca com FF D8: qualquer outra coisa nao e servida como foto
        if len(dados) < 4 or dados[:2] != b"\xff\xd8":
            return "foto nao e JPEG"
        if len(dados) > MAX_FOTO_BYTES:
            return "foto grande demais"
        with self._lock:
            if len(list(self.dir.glob("*.jpg"))) >= MAX_FOTOS:
                return "limite de fotos atingido"
            tmp = self.dir / f"{h}.tmp"
            tmp.write_bytes(dados)
            tmp.replace(self.dir / f"{h}.jpg")
        return None
