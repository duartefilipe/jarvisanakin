"""Acha o server na rede local, para o agent não precisar do endereço digitado.

O server anuncia por UDP; aqui perguntamos e esperamos a resposta. É uma cópia
curta do lado cliente de server/descoberta.py — o agent é distribuído sozinho,
então não pode depender dos arquivos do server.
"""
import json
import socket
import time

PORTA = 8779
MAGICA = "jarvisAnakin"


def procurar(timeout=4.0):
    """Devolve a lista de servers achados, o mais próximo primeiro."""
    achados = {}
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.5)
        sock.bind(("", 0))
    except OSError:
        return []

    fim = time.time() + timeout
    perguntou = 0.0
    while time.time() < fim:
        if time.time() - perguntou > 1.0:
            perguntou = time.time()
            try:
                sock.sendto(b"jarvis?", ("255.255.255.255", PORTA))
            except OSError:
                pass
        try:
            dados, origem = sock.recvfrom(2048)
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            info = json.loads(dados.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        if info.get("magic") != MAGICA:
            continue
        porta = int(info.get("port") or 8780)
        achados[f"{origem[0]}:{porta}"] = {
            "name": info.get("name") or "jarvisAnakin",
            "url": f"http://{origem[0]}:{porta}",
        }
    sock.close()
    return list(achados.values())
