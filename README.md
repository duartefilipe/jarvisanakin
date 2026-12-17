# jarvisAnakin

Painel de casa e de computadores, no modelo **server + agent** (como o Zabbix).
O cérebro do Jarvis é o **Home Assistant** que você já tem — nenhuma chave de IA vive aqui.

```
agent (PC, sem janela) ──métricas──►  server (Portainer)  ──pergunta──►  Home Assistant
                       ◄──comandos───                     ◄──resposta───  (Gemini)
                                              │
                                     painel (navegador/celular)
```

## Princípios

1. **O agent não tem interface.** Nenhuma janela, nenhuma porta aberta, nenhuma tela duplicada.
2. **O server é a fonte de verdade.** Config, layout e histórico vivem só nele.
3. **Widget novo é JSON, não código.** O server descreve, o painel renderiza.
4. **Sem chave de IA no projeto.** O Gemini já está configurado no seu HA.

## Estado atual

| Capacidade | Status |
|---|---|
| Server HTTP com painel | ✅ testado |
| Agent headless (CPU, RAM, disco, rede, GPU) | ✅ dados reais |
| **Música tocando, processos, bateria, volume, uptime** | ✅ no Windows e no Linux |
| **Controle de mídia e volume pelo painel** | ✅ testado no PC real |
| **Editor de páginas com arrastar e soltar** | ✅ mover, redimensionar, salvar |
| **Catálogo com 32 widgets em 8 categorias** | ✅ com busca |
| **Prévia no celular, editável** | ✅ arrasta e redimensiona ali também |
| **Orientação por página: em pé ou deitado** | ✅ reencaixa os widgets sozinho |
| **Seletor de computador** | ✅ no painel e no editor |
| **Aba Geral, 5 seções** | ✅ senhas mascaradas |
| **Pareamento Wi-Fi por QR code** | ✅ código de uso único |
| Jarvis via HA | ✅ responde no painel |
| Comandos server → agent | ✅ com recusa segura |
| Empacotamento Docker | ✅ |
| **Aplicativo Android (1,5 MB)** | ✅ testado em Mi 5X, Android 11 |
| **Atualização pela rede, sem cabo** | ✅ v1 → v2 detectada e instalada |
| **Agent acha o painel sozinho na rede** | ✅ sem endereço nem chave |
| **Assistente de primeira execução** | ✅ três passos, testa o HA |
| **Modelos de página prontos** | ✅ 6 modelos |
| **Instalador de um comando** | ✅ Windows, Linux e macOS |
| **Clima e agenda do Home Assistant** | ✅ dados reais |
| **Tela cheia no aplicativo** | ✅ sem barra de status nem menu |

### Telas

A aparência segue o PhoneBox — mesma paleta, mesmas medidas, mesmas formas —
para quem vem de lá não precisar reaprender nada.

| Tela | O que faz |
|---|---|
| **Painel** | o painel em si, com seletor de computador e de página |
| **Páginas** | editor: arrasta widgets, redimensiona, vê a prévia do celular |
| **Computadores** | agents conectados, capacidades e a chave para ligar novos |
| **Celulares** | pareamento por QR code, celulares e versão do aplicativo |
| **Geral** | configurações: casa, clima, segurança |
| **Avançado** | o layout em JSON, para copiar páginas ou guardar backup |

A barra do topo mostra o estado em pastilhas (computadores, Home Assistant) e os
botões **Reverter** e **Salvar**, que aparecem só onde há algo a salvar.

## Subir o server

**No servidor da casa (recomendado):** Portainer › Stacks › Add stack ›
**Repository**, com a URL deste repositório e Compose path `docker-compose.yml`.
O Portainer monta a imagem a partir de `server/`.

- Na primeira subida, com o volume vazio, o server importa config, páginas,
  lembretes e APKs de um server que já roda (`JARVIS_IMPORTAR_DE`, nas variáveis
  da stack). Com dados no volume, não importa mais nada.
- Depois aponte os agents (`server` no config) e pareie o celular de novo pelo
  QR em **Celulares**. O server antigo do PC sai com `.\instalar.ps1 -Remover`.
- Para atualizar: **Pull and redeploy** na stack.

O `restart: unless-stopped` faz o server voltar sozinho depois de reiniciar.

Ou, na pasta do projeto no servidor:

```sh
docker compose up -d --build
```

**Num PC Windows:** rode o instalador uma vez.

```powershell
cd server
.\instalar.ps1
```

Ele põe o server para subir **a cada login, sem janela**, e confirma que ele
respondeu antes de terminar. Para desinstalar: `.\instalar.ps1 -Remover`.

Abra `http://IP-DO-SERVIDOR:8780`. Na primeira vez um **assistente de três
passos** pergunta o nome do painel, a senha, o Home Assistant e qual página
começar — e testa a conexão com o HA ali mesmo, listando os agentes de conversa
para você escolher.

Dá para pular tudo e configurar depois em **Geral**.

### Configurar à mão

Edite `/data/config.json` (console do container):

| Campo | O que pôr |
|---|---|
| `homeAssistant.url` | `http://192.168.31.229:8123` |
| `homeAssistant.token` | token de longa duração do HA |
| `homeAssistant.conversationAgent` | `conversation.google_ai_conversation` |
| `panelPassword` | **preencha** — sem isso qualquer um na rede abre o painel |

Teste: `docker exec jarvis-server python /app/server.py --test`

> **Rede:** com `network_mode: host` o anúncio de descoberta chega aos agents.
> Numa rede isolada do Docker, preencha `server` no config do agent à mão.

## Instalar um agent

Copie a pasta `agent` para o computador e rode o instalador:

```powershell
.\instalar.ps1              # Windows
```
```sh
./instalar.sh               # Linux ou macOS
```

Ele instala o `psutil`, põe o agent para rodar **sem janela** a cada login e o
inicia. Depois é só abrir o painel, ir em **Computadores** e clicar em *Aprovar*.

**Não é preciso endereço nem chave.** O server se anuncia na rede local (UDP
8779) e o agent o encontra sozinho; o pedido de entrada aparece no painel e nada
conecta sem a sua aprovação.

Para desinstalar: `.\instalar.ps1 -Remover` ou `./instalar.sh --remover`.

### À mão, se preferir

```powershell
pip install psutil
python agent.py --once      # mostra o que coletou e envia
python agent.py             # roda de verdade
```

Para fixar o endereço e pular a aprovação, preencha `server` e `agentKey` no
`agent/config.json` — a chave está em **Computadores › Prefiro configurar à mão**.

### O que o agent coleta

| Dado | Onde funciona | Precisa de |
|---|---|---|
| CPU, RAM, disco, rede | Windows, Linux, macOS | psutil |
| Processos (agrupados por programa) | Windows, Linux, macOS | psutil |
| Tempo ligado | Windows, Linux, macOS | psutil |
| Bateria | notebooks | psutil |
| GPU (uso, temperatura, VRAM) | NVIDIA em qualquer sistema; qualquer placa no Windows; AMD no Linux | `nvidia-smi`; PowerShell; `amdgpu` |
| **Música tocando** | Windows; Linux (qualquer player MPRIS) | PowerShell; `busctl` |
| **Volume e mudo** | Windows; Linux | PowerShell; `wpctl` (PipeWire) ou `pactl` |
| **Bloquear e apagar a tela** | Windows; Linux | PowerShell; logind e Mutter (GNOME) ou `xset` (X11) |

O agent declara no `hello` o que sabe fazer; o painel só oferece os widgets
correspondentes. Num Linux sem GPU, o widget de GPU simplesmente não aparece.

No Windows, mídia e volume vêm de [helper.ps1](./agent/helper.ps1) — um PowerShell
que fica vivo e responde em **0,02 s** por leitura. Abrir um processo novo a cada
ciclo custaria quase um segundo de CPU.

No Linux, o mesmo papel é de [platform_linux.py](./agent/platform_linux.py), com
a mesma cara de dados: a mídia vem de qualquer player que fale MPRIS (Spotify,
Chrome, Firefox, VLC), pelo `busctl` do systemd; o volume, do `wpctl`; a GPU AMD,
do sysfs do `amdgpu`. Lá abrir um processo custa milissegundos, então não há
ajudante residente — o ciclo inteiro leva uns 20 ms.

A placa Intel aparece no Linux só com o nome: o driver não publica o uso sem root.

### Atalhos

Defina no `config.json` do computador:

```json
"shortcuts": [
  { "name": "bloquear", "label": "Bloquear tela", "builtin": "lock" },
  { "name": "calc", "label": "Calculadora", "cmd": "calc.exe" }
]
```

Quando o mesmo PC liga em dois sistemas (dual boot com a pasta num disco
compartilhado), `cmd` aceita um comando por sistema — `windows`, `linux` ou `mac`.
Sistema sem chave fica sem o atalho; endereços (`https://...`) servem nos dois:

```json
{ "name": "calc", "label": "Calculadora",
  "cmd": { "windows": "calc.exe", "linux": "gnome-calculator" } }
```

O painel só mostra os atalhos que funcionam no sistema em que o PC está agora.
No Linux, cada programa abre na sua própria unidade do systemd (`systemd-run`):
herda a sessão gráfica, mesmo com o agent subindo antes do login, e não fecha
quando o agent reinicia.

O agent publica apenas **nome e rótulo** no `hello`; o comando nunca sai do PC.
O painel manda só o nome — então ninguém na rede faz o agent rodar o que quiser.

## Widgets

Monte o painel pela tela **Páginas**: escolha na lista à direita, arraste para
posicionar, puxe o canto verde para redimensionar, clique para editar as opções.

### Duas formas de montar — as duas editáveis

| Aba | Para quê |
|---|---|
| **Disposição** | blocos grandes com o nome do widget; bom para organizar rápido |
| **Prévia no celular** | os widgets de verdade, com dados ao vivo, **e também arrastáveis** |

No PhoneBox a prévia é só leitura. Aqui dá para ajustar vendo o resultado final.

### Orientação

Cada página escolhe a sua, no seletor **Orientação**:

| Orientação | Grade | Tela da prévia |
|---|---|---|
| **Deitado** | 12 × 6 | 16:9, como o celular virado |
| **Em pé** | 6 × 12 | 9:16, como o celular normal |

Ao trocar, **tudo se ajusta sozinho**:

- a prévia assume a proporção real do aparelho;
- a altura da linha é calculada para as 6 (ou 12) linhas caberem exatamente na tela;
- as fontes acompanham a escala, então nada vira letra minúscula ilegível;
- os widgets são **reencaixados** na grade nova, mantendo a ordem de leitura;
- se não couberem, todos encolhem na mesma proporção até caber;
- se sobrar espaço, os de baixo esticam para preencher.

Resultado: **o que você vê é o que o celular mostra**, sem rolagem e sem
sobreposição. A lista de páginas indica a orientação com `▭` ou `▯`.

O botão **Encaixar na tela** refaz esse ajuste quando quiser, sem trocar a
orientação — útil depois de adicionar vários widgets.

Páginas salvas antes desse recurso recebem `landscape` ao subir o server.

### Como um widget é descrito

O catálogo vive em [catalog.py](./server/catalog.py). Cada entrada diz o que o
widget mostra e de onde tira o dado:

```python
{"type": "ram", "category": "Computador", "name": "Memoria", "icon": "💾",
 "desc": "RAM usada, com medidor.", "primitive": "gauge", "w": 3, "h": 2,
 "needs": "ram", "source": {"path": "ram"},
 "map": {"value": "usedMb", "max": "totalMb", "unit": "MB"}, "options": []}
```

**Widget novo é uma entrada nessa lista** — nada de recompilar, nada de aplicativo
novo. É a diferença central em relação ao PhoneBox, onde cada widget é código
dentro do APK.

### Ajustar a aparência de cada widget

Em **Páginas**, clique num widget: o painel à direita traz controles
deslizantes para cada parte dele — no estilo do Home Assistant. A prévia
responde enquanto você arrasta.

| Widget | O que dá para ajustar |
|---|---|
| **Relógio com clima** | hora, data, clima e a linha do computador, cada um separado |
| **Agenda** | tamanho dos eventos e dos cabeçalhos de dia |
| **Tocando agora** | capa, texto e controles; e esconder capa, fundo, controles ou volume |
| **CPU, RAM e afins** | número, texto de apoio e título |

Cada controle começa em **padrão** e tem um botão para voltar. Também dá para
**esconder o título** de qualquer cartão, ganhando espaço.

O valor é um multiplicador sobre o tamanho que o cartão comporta — então, mesmo
em 160%, o conteúdo continua respeitando os limites do widget.

### Tudo se mede pelo próprio cartão

Cada widget é um **container CSS**: o texto, os ícones e o espaçamento são
calculados a partir do tamanho do cartão, não da tela. Redimensione um widget no
editor e o conteúdo acompanha — nada fica sobrando nem estourando.

O CSS dá o ponto de partida com `min(Xcqw, Ycqh, teto)`. Depois, a função
`ajustar` em [render.js](./server/web/render.js) **mede o texto que está lá** e
cresce a fonte até o limite real do cartão, por busca binária.

Isso é necessário porque proporção fixa não serve: `30cqw` fica bom em "13.9%" e
estoura em "Parcialmente nublado". Medir o conteúdo real resolve os dois.

Em cartões muito baixos, o que é secundário sai de cena na ordem certa —
primeiro a máxima/mínima, depois o nome do computador, por fim a data. O relógio
e a temperatura ficam até o fim.

Testado de 1920×1080 a 280×180 sem nada vazar. Vale no navegador, na prévia do
editor e no aplicativo, sem código específico para cada um.

### Primitivas de desenho

| Primitiva | Mostra |
|---|---|
| `value` | número grande (CPU %, temperatura) |
| `gauge` | medidor com máximo (RAM, disco, VRAM) |
| `chart` | série no tempo (rede, CPU) |
| `list` | linhas rótulo/valor (discos, lembretes, containers) |
| `button` / `shortcuts` | ações no computador |
| `clock` / `countdown` | hora e contagem regressiva |
| `media` | o que está tocando |
| `clock-weather` | computador, hora com segundos, data e o tempo com máxima/mínima |
| `media` | capa, progresso, controles e volume — a capa também pinta o fundo |
| `weather` / `agenda` | clima e próximos eventos, do Home Assistant |
| `ha` / `ha-value` / `ha-button` | entidades, sensores e cenas do Home Assistant |
| `jarvis` | conversa com o Gemini do HA |
| `image` / `note` / `label` / `agents` | imagem, recado, título, computadores |

Só é preciso mexer em [render.js](./server/web/render.js) ao inventar uma forma de
desenho que ainda não exista.

### Clima e agenda

Em **Geral › Clima e agenda** você escolhe numa lista — o painel lê as entidades
do seu Home Assistant, então não há nome para digitar errado.

O server busca esses dados a cada 2 minutos, em segundo plano. O painel atualiza
a cada 2 segundos, mas a previsão do tempo não muda nesse ritmo: consultar toda
vez só deixaria o HA ocupado à toa.

### Configurações

A aba **Geral** também é descrita em `catalog.py`, em `SETTINGS_SECTIONS`. Campo
novo aparece na tela sozinho. Campos do tipo `password` chegam mascarados ao
navegador e não são sobrescritos quando o usuário não os altera.

Os tipos `ha-entity` e `ha-lista` leem o Home Assistant e oferecem as opções
numa lista ou em caixas de seleção.

## Depois de reiniciar

Para o painel voltar sozinho, três coisas precisam estar no lugar:

| O quê | Como |
|---|---|
| **Server** | Docker com `restart: unless-stopped`, ou `server\instalar.ps1` no Windows |
| **Agent** | `agent\instalar.ps1` (Windows) ou `agent/instalar.sh` (Linux/macOS) |
| **Aplicativo** | volta sozinho ao ligar o celular, desde a versão 0.11 |

Se o server demorar a subir, o aplicativo mostra **"Sem conexão com o painel"**
no rodapé e continua tentando — os últimos dados ficam na tela. Quando o server
volta, o aviso some sozinho; não é preciso reabrir nada.

> **Xiaomi, Oppo, Vivo e afins:** esses fabricantes bloqueiam o início
> automático por padrão. Em *Configurações › Apps › jarvisAnakin*, ative
> **"Iniciar automaticamente"** e tire o app da otimização de bateria.

## Celulares

Na tela **Celulares**, clique em *Gerar código de pareamento*. O QR code carrega
`jarvis://pair?host=…&code=…`. O aplicativo troca o código pelo seu próprio token
em `POST /api/phone/claim`.

- O código **vale uma vez só** e vence em 5 minutos.
- Cada celular fica com um token próprio, removível pela mesma tela.
- Com o token, o celular lê o painel sem precisar da senha.

### O aplicativo

Veja [app/README.md](./app/README.md). Em resumo: uma casca de **1,5 MB** que
mostra o painel do server em tela cheia, sem menu.

**Atualização pela rede**, sem cabo e sem GitHub: coloque o APK em
`server/data/apk/` com o nome `jarvis-<versionCode>-<versionName>.apk` e os
celulares percebem sozinhos na próxima abertura.

```powershell
Copy-Item app\build\outputs\apk\release\app-release.apk `
          server\data\apk\jarvis-4-0.4.0.apk
```

O Android sempre pede a confirmação do usuário para instalar — não há como um
aplicativo comum se atualizar em silêncio. O que o OTA elimina é o resto: fica
**um toque em "Atualizar" e um em "Instalar"**.

## Segurança

- O painel manda o **nome** do atalho, nunca um comando. Só executa o que está no
  config local do PC — ninguém na rede faz o agent rodar o que quiser.
- Chave de agent, senha do painel e token de celular são três coisas separadas.
- O agent não escuta em porta nenhuma.
- Arquivos estáticos são servidos só de `web/` (testado contra `../`).
- Senhas e tokens nunca voltam em claro para o navegador.

## Documentação

- [Plano de arquitetura](./docs/PLANO.md) — decisões, fases e riscos
- [Protocolo agent ↔ server](./docs/PROTOCOLO.md) — rotas e formatos

## Próximas fases

5. **APK fino + OTA** — app que renderiza o que o server manda e se atualiza por Wi-Fi
6. **Facilidade** — primeira execução guiada, autodescoberta de agents na rede
