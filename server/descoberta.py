"""Descoberta na rede local.

O server anuncia a si mesmo por UDP e responde a quem pergunta. Assim o agent
e o celular acham o endereço sozinhos, em vez de a pessoa ter de descobrir o IP
e digitar.

Dois caminhos, porque nenhum funciona em toda rede:

  * difusão (broadcast) a cada poucos segundos — chega a quem só escuta;
  * resposta a uma pergunta direta — para quem acabou de ligar e não quer
    esperar o próximo anúncio.

A chave de agent **nunca** é anunciada: o pacote diz apenas onde o server está.
Quem quiser entrar ainda precisa da chave ou de um código de pareamento.
"""
import json
import socket
import threading
import time

PORTA = 8779
MAGICA = "jarvisAnakin"
INTERVALO = 5


def _ips_locais():
    """Os endereços deste computador na rede, para o anúncio dizer onde achá-lo."""
    ips = set()
    try:
        # não envia nada: só faz o sistema escolher a rota de saída
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                ips.add(ip)
    except socket.gaierror:
        pass
    return sorted(ips)


class Anunciante(threading.Thread):
    """Diz 'estou aqui' na rede e responde a quem pergunta."""

    def __init__(self, porta_http, nome, log=print):
        super().__init__(daemon=True)
        self.porta_http = porta_http
        self.nome = nome
        self.log = log
        self._parar = threading.Event()
        self._sock = None

    def _pacote(self):
        return json.dumps({
            "magic": MAGICA,
            "name": self.nome,
            "port": self.porta_http,
            "ips": _ips_locais(),
        }).encode("utf-8")

    def run(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", PORTA))
            sock.settimeout(1.0)
            self._sock = sock
        except OSError as ex:
            # porta ocupada ou rede sem permissão: o painel continua, só perde
            # a descoberta automática
            self.log(f"descoberta indisponivel: {ex}")
            return

        self.log(f"anunciando na rede (UDP {PORTA})")
        ultimo = 0.0
        while not self._parar.is_set():
            agora = time.time()
            if agora - ultimo >= INTERVALO:
                ultimo = agora
                try:
                    sock.sendto(self._pacote(), ("255.255.255.255", PORTA))
                except OSError:
                    pass
            try:
                dados, origem = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            # responde a "quem está aí?" — quem acabou de ligar não espera
            if dados.strip() == b"jarvis?":
                try:
                    sock.sendto(self._pacote(), origem)
                except OSError:
                    pass
        try:
            sock.close()
        except OSError:
            pass

    def parar(self):
        self._parar.set()


def procurar(timeout=4.0):
    """Do lado do agent: pergunta e espera. Devolve a lista de servers achados."""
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
        # o IP de quem respondeu é o mais confiável: foi por onde o pacote veio
        ips = [origem[0]] + [ip for ip in (info.get("ips") or []) if ip != origem[0]]
        achados[f"{origem[0]}:{porta}"] = {
            "name": info.get("name") or "jarvisAnakin",
            "host": f"{origem[0]}:{porta}",
            "ips": ips,
            "port": porta,
        }
    sock.close()
    return list(achados.values())
