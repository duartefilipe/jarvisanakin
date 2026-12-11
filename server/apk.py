"""Distribuicao do aplicativo pela rede.

O APK fica numa pasta do volume de dados. O celular pergunta qual e a versao
mais nova, compara com a sua, baixa e abre o instalador. Nenhum download sai
para a internet: o arquivo vem do proprio server da casa.

O nome do arquivo carrega a versao: jarvis-<versionCode>-<versionName>.apk
Por exemplo: jarvis-3-0.3.0.apk
"""
import hashlib
import re
import threading
from pathlib import Path

NOME = re.compile(r"^jarvis-(\d+)-([0-9A-Za-z.\-]+)\.apk$", re.IGNORECASE)
# o hash e caro para arquivos de alguns MB: calcula uma vez por arquivo
_cache = {}
_lock = threading.Lock()


def pasta(data_dir):
    destino = Path(data_dir) / "apk"
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def _sha256(caminho):
    chave = (str(caminho), caminho.stat().st_mtime_ns, caminho.stat().st_size)
    with _lock:
        if chave in _cache:
            return _cache[chave]
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 256), b""):
            h.update(bloco)
    digest = h.hexdigest()
    with _lock:
        _cache.clear()          # so o arquivo atual interessa
        _cache[chave] = digest
    return digest


def latest(data_dir):
    """O APK de maior versionCode na pasta, ou None."""
    melhor = None
    for arquivo in pasta(data_dir).glob("*.apk"):
        m = NOME.match(arquivo.name)
        if not m:
            continue  # nome fora do padrao: ignorado, para nao servir lixo
        code = int(m.group(1))
        if melhor is None or code > melhor["versionCode"]:
            melhor = {
                "versionCode": code,
                "versionName": m.group(2),
                "file": arquivo,
                "size": arquivo.stat().st_size,
            }
    return melhor


def latest_info(data_dir):
    """O que o celular precisa saber para decidir se vale baixar."""
    atual = latest(data_dir)
    if atual is None:
        return {"available": False}
    return {
        "available": True,
        "versionCode": atual["versionCode"],
        "versionName": atual["versionName"],
        "size": atual["size"],
        "sha256": _sha256(atual["file"]),
        "url": "/api/app/apk",
    }
