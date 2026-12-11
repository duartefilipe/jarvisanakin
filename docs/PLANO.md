# jarvisAnakin — plano de arquitetura

> Rascunho técnico. Requer validação antes de execução.
> Data: 2026-12-10 · Backup do HA feito antes de qualquer análise (ver §0).

---

## 0. Backup — feito ✅

| Item | Valor |
|---|---|
| Backup id | `a7f392f9` |
| Nome | Custom backup 2026.5.1 |
| Criado em | 2026-12-10 12:21:54 -03:00 |
| Tamanho | 31,9 MB |
| Cópia local | `D:\Anakin\backups-ha\ha-backup-a7f392f9-20261210-122254.tar` |
| SHA-256 | `897A027AC1FA4D2D0E6F5F1B25C9D98D58AE920E3ADEAC8E993A8830B7E65BD9` |
| Integridade | `tar -tf` ok: `backup.json` + `homeassistant.tar.gz` |

O HA roda em **Container** (sem Supervisor), versão **2026.5.1**, 433 entidades, 235 componentes.
Backups automáticos diários já estavam ativos (próximo: 11/12 08:43 UTC).

---

## 1. Descoberta que muda o projeto

**O Jarvis já existe e já funciona no seu Home Assistant.** Verificado ao vivo:

| Componente | Entidade | Status |
|---|---|---|
| Gemini conversa | `conversation.google_ai_conversation` | ✅ respondeu "ok" no teste |
| Gemini STT | `stt.google_ai_stt` | ✅ carregado |
| Gemini TTS | `tts.google_ai_tts` | ✅ carregado |
| Pipeline de voz | `assist_pipeline`, `assist_satellite` | ✅ carregados |
| Alexa | `alexa_media` (11 plataformas) | ✅ carregado |
| App oficial HA | `mobile_app` | ✅ carregado |

Teste executado:

```powershell
POST /api/services/conversation/process?return_response=true
{ "text": "Responda apenas: ok", "agent_id": "conversation.google_ai_conversation" }
→ "ok"
```

### Consequência direta

A ponte [jarvis.py](../../jarvis-ponte/jarvis.py) que construí na fase anterior **virou redundante**.
Ela fazia: receber texto → decidir casa ou LLM → chamar Gemini. O HA já faz exatamente isso,
melhor, com acesso nativo às entidades e sem chave duplicada.

**Decisão: descartar a ponte. O cérebro é o HA.** O projeto novo só precisa *falar* com ele —
uma chamada HTTP a `conversation/process`.

Isso elimina: um container, uma chave de API duplicada, um ponto de falha e ~450 linhas de código.

---

## 2. O que você pediu, e o que eu descobri sobre cada ponto

| Seu pedido | Viabilidade | Observação |
|---|---|---|
| Server no Portainer, agents nos PCs (modelo Zabbix) | ✅ Alta | O hub atual já é ~70% disso |
| Sem "duas telas iguais" — só a tela do server | ✅ Alta | É config, não arquitetura |
| APK com OTA, sem reinstalar na mão | ⚠️ Parcial | **Ver §4 — tem um limite do Android** |
| Jarvis pronto na config | ✅ Trivial | Já está no HA; é um widget |
| Simples, qualquer um usa | ✅ Média | Exige disciplina de escopo |
| Tudo no HA | ⚠️ Repensar | **Ver §3** |

---

## 3. "Fazer tudo no Home Assistant" — a decisão mais importante

Você disse "vamos fazer tudo nele". Há duas leituras, e a diferença é grande.

### Leitura A — HA como cérebro, PhoneBox como painel ✅ recomendado

O HA cuida de voz, IA e automação. O jarvisAnakin cuida do painel e das métricas de PC
(CPU, GPU, RAM, mídia, atalhos) — que o HA **não** sabe fazer.

### Leitura B — tudo virar add-on/integração do HA ❌ não recomendado

| Problema | Detalhe |
|---|---|
| Add-ons exigem Supervisor | O seu HA é **container puro**: add-ons não existem aí |
| Métricas de PC | O HA não tem como ler GPU/processos/mídia do Windows sem um agente externo de qualquer forma |
| Acoplamento | Uma atualização do HA poderia quebrar o painel inteiro |
| Perda do que funciona | O agente .NET atual já resolve isso bem |

**Recomendação: Leitura A.** Integração por HTTP, não fusão. O HA continua o que é, e o
jarvisAnakin conversa com ele.

---

## 4. OTA do APK — o limite que precisa ser dito

Mapeei o app Android atual. O que existe hoje:

- Kotlin + WebView, `minSdk 21`, `versionCode 50`, `versionName 0.9.29`
- Atualização **só por cabo**: o PC baixa o APK e roda `adb install -r`
- Sem cabo, o usuário baixa o APK do GitHub e instala na mão ← **sua dor**

### O limite do Android

Um app comum **não pode se auto-instalar silenciosamente**. Sempre haverá um toque de
confirmação do usuário. Não há como contornar, exceto:

| Via | Custo |
|---|---|
| **Device owner** (DPC) | Exige factory reset do celular |
| App de sistema | Exige ROM custom / root |
| adb install (hoje) | Exige cabo |

### O que dá para fazer — e resolve 90% da dor

**OTA assistido por Wi-Fi:** o app detecta a versão nova, baixa do server sozinho e abre o
instalador. **Um toque em "Atualizar", sem cabo, sem GitHub, sem procurar arquivo.**

O que já existe e será reaproveitado:
- Canal HTTPS com certificado fixado, funcionando por Wi-Fi
- O app já informa sua versão ao server a cada request (`X-PhoneBox-App`)
- O server já sabe qual é a versão mais recente e já valida SHA-256
- A UI já mostra "⬆ atualização disponível"

O que falta: endpoint que sirva o APK pela rede, download no app,
`REQUEST_INSTALL_PACKAGES` + `FileProvider` no manifesto, e comparação por `versionCode`.

### ⚠️ A armadilha do painel

Descoberta crítica do mapeamento: **os widgets são código JS compilado dentro do APK**
(18 módulos importados estaticamente). O server manda *onde* o widget fica e *com quais opções* —
mas *o que ele é* está no APK.

> Tipo de widget desconhecido é silenciosamente ignorado pelo app.

Ou seja: **todo widget novo exige um APK novo.** Isso contraria o espírito "server manda, agent
obedece" que você descreveu. Proposta na §5.

---

## 5. Arquitetura proposta

```mermaid
graph TB
    subgraph Portainer[" Portainer · 192.168.31.229 "]
        HA[Home Assistant<br/>Gemini + Alexa<br/>:8123]
        SRV[jarvisAnakin Server<br/>:8780 painel · :8781 agents]
    end
    subgraph PCs[" PCs "]
        A1[Agent Windows<br/>sem UI]
        A2[Agent Linux<br/>sem UI]
    end
    CEL[Celular<br/>APK fino]
    NAV[Navegador<br/>mesma UI]

    A1 -->|registra e envia<br/>métricas| SRV
    A2 -->|registra e envia<br/>métricas| SRV
    SRV -->|comando| A1
    SRV -->|conversation.process| HA
    HA -->|resposta do Jarvis| SRV
    SRV -->|layout + dados| CEL
    SRV --> NAV
    SRV -.->|OTA: versão + APK| CEL
```

### Modelo Zabbix, como você pediu

| Zabbix | jarvisAnakin | Papel |
|---|---|---|
| Server | Container no Portainer | Única fonte de verdade: config, layout, histórico |
| Agent | Serviço no PC, **sem janela** | Coleta e executa. Zero UI |
| Frontend | A mesma UI web do server | Uma tela só, acessível de qualquer lugar |

**Resolve o "duas telas iguais":** o agent não tem interface. Toda configuração vive no server.

### A mudança que destrava o OTA: painel data-driven

Em vez de cada widget ser código no APK, o **server descreve** o widget e o app **renderiza**
a partir dessa descrição. Um conjunto de primitivas genéricas (valor, gráfico, lista, botão,
medidor, texto) cobre a grande maioria dos casos.

| | Hoje | Proposto |
|---|---|---|
| Widget novo | Novo APK | Só config no server |
| Frequência de OTA | Alta | Rara (só mudanças no shell) |
| Tamanho do APK | Cresce sempre | Estável |

O OTA continua existindo para o shell, mas deixa de ser necessário no dia a dia.

---

## 6. Fases

### Fase 0 — Fundação (sem quebrar nada)
Repositório, decisões registradas, protocolo agent↔server definido.
O PhoneBox atual **continua rodando** o tempo todo.

### Fase 1 — Server mínimo no Portainer
Container que aceita registro de agent, recebe métricas e serve a UI.
*Entregável: abrir o navegador no server e ver um PC listado.*

### Fase 2 — Agent headless
Serviço no Windows, sem janela, que se registra e envia métricas.
*Entregável: métricas reais do seu PC na tela do server.*

### Fase 3 — Painel data-driven
Renderização a partir da descrição do server, com as primitivas genéricas.
*Entregável: criar um widget novo sem tocar em código.*

### Fase 4 — Jarvis integrado
Widget de conversa ligado ao `conversation.google_ai_conversation` que **já funciona** no seu HA.
*Entregável: perguntar pelo painel e receber a resposta do Gemini.*

### Fase 5 — APK fino + OTA
App que renderiza o que o server manda e se atualiza por Wi-Fi com um toque.
*Entregável: atualizar sem cabo e sem GitHub.*

### Fase 6 — Facilidade
Assistente de primeira execução, autodescoberta de agents na rede, templates prontos.
*Entregável: do zero ao painel funcionando sem ler documentação.*

---

## 7. Custos

| Item | Custo |
|---|---|
| HA, Portainer, Proxmox, Docker | R$0 — já rodando |
| Gemini via HA | R$0 — já configurado, tier gratuito |
| Server e agent | R$0 |
| Distribuição do APK | R$0 — servido pelo próprio server |
| **Total** | **R$0** |

Sem GPU, sem Nabu Casa, sem assinatura.

---

## 8. Riscos

| Risco | Severidade | Mitigação |
|---|---|---|
| Reescrever o que já funciona | 🔴 Alta | Fases incrementais; PhoneBox atual intacto |
| Widgets data-driven menos capazes que nativos | 🟡 Média | Manter escotilha de widget nativo para casos raros |
| HA fora do ar derruba o Jarvis | 🟡 Média | Painel degrada com aviso, não quebra |
| Complexidade voltar a crescer | 🟡 Média | Regra: toda função nova precisa caber na UI sem submenu |
| Assinatura do APK | 🟠 Alta | Mesma keystore sempre; perdê-la força reinstalação manual |

---

## 9. Pendências de segurança (anteriores a este projeto)

1. Token do HA em texto puro em `alexa-lembretes/config.json` → revogar e gerar outro
2. Senhas em `acessos/credenciais.md`, incluindo `root` do Proxmox → trocar e migrar para cofre
3. O backup `.tar` em `D:\Anakin\backups-ha\` contém segredos do HA → não versionar

---

## 10. Decisões tomadas ✅

| Decisão | Escolha |
|---|---|
| Ponte `jarvis.py` | **Descartada** — o HA já faz, e melhor |
| Linguagem | **Python** — container leve, stdlib, sem dependências |
| Abordagem | **Recomeçar enxuto** — só o essencial |
| Primeiro alvo | Windows (agent), Linux (server em container) |

### Widgets escolhidos (10)

| Widget | Origem do dado | Fase |
|---|---|---|
| CPU / RAM / disco / rede | agent | 2 |
| GPU (temp, uso, VRAM) | agent | 2 |
| Música / controle de mídia | agent | 2 |
| Atalhos e macros no PC | agent | 2 |
| Jarvis (Gemini) | HA → `conversation.process` | 4 |
| Home Assistant (luzes, sensores, cenas) | HA → `/api/states` | 4 |
| Lembretes da Alexa | HA → `alexa_media` | 4 |
| Relógio / clima / agenda | server + HA | 4 |
| Câmeras | HA / RTSP | 5 |
| Docker / containers | server (socket) | 5 |

**Observação sobre escopo:** 10 widgets é bastante para "enxuto". A mitigação é a arquitetura
data-driven da §5 — nenhum deles é código novo no app. São **5 primitivas** de renderização
(valor, gráfico, lista, botão, medidor) combinadas por configuração do server.

Ordem: os de agent primeiro (fase 2, prova que o pipeline funciona), os de HA depois
(fase 4, só consumo de API), e câmeras/Docker por último (os mais pesados).
