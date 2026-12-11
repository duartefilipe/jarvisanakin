# Protocolo agent ↔ server

Modelo Zabbix: o **agent** fala, o **server** manda. O agent nunca abre porta de escuta —
ele sai para o server, então funciona atrás de NAT e firewall doméstico sem configuração.

```
agent ──POST /api/agent/hello──────►  server   (registro, uma vez por boot)
agent ──POST /api/agent/report─────►  server   (métricas, a cada N segundos)
agent ◄─resposta com comandos──────── server   (o que executar, na mesma resposta)
agent ──POST /api/agent/result─────►  server   (o que deu em cada comando)
```

**Uma conexão, um sentido.** A resposta do `report` carrega os comandos pendentes — não há
polling separado nem conexão reversa.

---

## Autenticação

Cada agent tem uma chave (`agentKey`), gerada no server e colada no config do agent.
Vai no cabeçalho:

```
X-Agent-Key: <chave>
X-Agent-Id:  <id estável da máquina>
```

O painel (navegador/celular) usa uma sessão separada, com senha — nunca a chave de agent.

---

## `POST /api/agent/hello`

O agent se apresenta. Idempotente: pode repetir a cada boot.

```json
{
  "id": "a3f1...",
  "name": "PC-Anakin",
  "os": "Windows 11",
  "arch": "x64",
  "version": "0.1.0",
  "capabilities": ["cpu", "ram", "disk", "net", "gpu", "media", "shortcuts"]
}
```

Resposta:

```json
{ "ok": true, "intervalSeconds": 5, "serverVersion": "0.1.0" }
```

`capabilities` é o que **aquele** agent sabe fazer. O server só pede o que o agent declarou —
assim um agent Linux sem GPU não recebe pedido de GPU.

---

## `POST /api/agent/report`

O coração. O agent manda o que coletou; o server responde com o que fazer.

```json
{
  "id": "a3f1...",
  "at": 1765377600,
  "metrics": {
    "cpu":  { "percent": 23.4, "cores": 12, "tempC": 51 },
    "ram":  { "usedMb": 11240, "totalMb": 32768 },
    "disk": [ { "mount": "C:", "usedGb": 410, "totalGb": 931 } ],
    "net":  { "upKbps": 120, "downKbps": 3400 },
    "gpu":  { "name": "RTX 3060", "percent": 8, "tempC": 44, "vramUsedMb": 1200, "vramTotalMb": 12288 },
    "media":{ "playing": true, "title": "...", "artist": "...", "app": "Spotify" }
  }
}
```

Resposta:

```json
{
  "ok": true,
  "intervalSeconds": 5,
  "commands": [
    { "id": "c-88", "kind": "shortcut", "name": "abrir-vscode" },
    { "id": "c-89", "kind": "media", "action": "playpause" }
  ]
}
```

Sem comandos pendentes, `commands` vem vazio. O agent não precisa perguntar de novo.

---

## `POST /api/agent/result`

O que deu em cada comando. O painel mostra sucesso ou erro.

```json
{ "id": "a3f1...", "results": [ { "id": "c-88", "ok": true } ] }
```

---

## Regras de desenho

1. **O agent nunca escuta.** Sem porta aberta no PC, sem firewall para configurar.
2. **O server é a fonte de verdade.** Layout, config e histórico vivem só nele.
3. **O agent não tem UI.** Nada de janela, bandeja ou tela duplicada.
4. **Comandos têm id.** Executado uma vez; reenvio não repete o efeito.
5. **Agent calado = offline.** Sem report por 3 intervalos, o painel marca o PC como offline.
6. **O payload é um retrato, não um delta.** Um report perdido não corrompe o estado.

---

## API do painel

| Rota | Função |
|---|---|
| `GET /api/panel/state` | tudo que a tela precisa: agents, métricas, layout |
| `GET /api/panel/layout` | só o layout (páginas e widgets) |
| `POST /api/panel/layout` | salva o layout editado |
| `POST /api/panel/command` | enfileira um comando para um agent |
| `POST /api/panel/ask` | pergunta ao Jarvis (repassa ao HA) |

---

## Widgets data-driven

O server descreve; o app renderiza. Cinco primitivas cobrem os 10 widgets escolhidos:

| Primitiva | Para que serve |
|---|---|
| `value` | número grande com unidade (CPU %, temperatura) |
| `gauge` | medidor com mínimo/máximo (RAM, disco, VRAM) |
| `chart` | série no tempo (rede, histórico de CPU) |
| `list` | linhas rótulo/valor (lembretes, containers, entidades do HA) |
| `button` | ação com retorno (atalhos, cenas, mídia) |

Cada widget no layout é:

```json
{
  "id": "w1",
  "primitive": "gauge",
  "title": "RAM",
  "source": { "agent": "a3f1...", "path": "ram" },
  "map": { "value": "usedMb", "max": "totalMb", "unit": "MB" },
  "x": 0, "y": 0, "w": 3, "h": 2
}
```

`source` diz de onde vem o dado; `map` diz como ler. **Widget novo = JSON novo, não APK novo.**
