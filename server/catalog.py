"""Catalogo de widgets e secoes de configuracao.

O server descreve; a UI desenha. Um widget novo aqui aparece no editor e no
painel sem recompilar nada e sem app novo — e a diferenca central em relacao
ao PhoneBox, onde cada widget e codigo dentro do APK.

Cada widget tem:
  type        identificador unico
  category    agrupamento no catalogo
  name/desc   o que o usuario le
  primitive   como a UI desenha (value, gauge, chart, list, button, jarvis...)
  w/h         tamanho padrao na grade
  needs       capability que o agent precisa declarar (vazio = nao precisa de agent)
  source/map  de onde sai o dado e como ler
  options     campos que o usuario preenche
"""
import json


# A grade muda com a orientacao da pagina: em pe o celular tem poucas colunas e
# muitas linhas; deitado, o contrario. Cada pagina guarda a sua escolha.
GRID = {
    "portrait": {"cols": 6, "rows": 12, "name": "Em pé", "ratio": "9 / 16"},
    "landscape": {"cols": 12, "rows": 6, "name": "Deitado", "ratio": "16 / 9"},
}
DEFAULT_ORIENTATION = "landscape"

GRID_COLS = GRID[DEFAULT_ORIENTATION]["cols"]
GRID_ROWS = GRID[DEFAULT_ORIENTATION]["rows"]

# ---------------------------------------------------------------- aparência
# Controles que quase todo widget oferece. Ficam aqui para não repetir a mesma
# definição em trinta lugares — e para que acrescentar um valha para todos.
def escala(chave, rotulo, ajuda="", padrao=100):
    return {"key": chave, "label": rotulo, "type": "escala", "default": padrao,
            "min": 40, "max": 220, "step": 5, "help": ajuda}


# cada widget escolhe quais destes faz sentido mostrar
ESCALA_TITULO = escala("escTitulo", "Tamanho do título",
                       "O rótulo em letras pequenas no topo do cartão.")
ESCALA_NUMERO = escala("escNumero", "Tamanho do número",
                       "O valor grande, que se lê de longe.")
ESCALA_SUB = escala("escSub", "Tamanho do texto menor",
                    "A linha de apoio embaixo do número.")
ESCALA_LINHAS = escala("escLinhas", "Tamanho das linhas",
                       "Cada item da lista.")

OCULTAR_TITULO = {"key": "semTitulo", "label": "Esconder o título do cartão",
                  "type": "bool", "default": False,
                  "help": "Ganha espaço quando o conteúdo já diz o que é."}


# ---------------------------------------------------------------- widgets
WIDGETS = [
    # ---- Computador -------------------------------------------------
    {"type": "cpu", "category": "Computador", "name": "CPU", "icon": "🧠",
     "desc": "Uso do processador agora.", "primitive": "value", "w": 3, "h": 2,
     "needs": "cpu", "source": {"path": "cpu"}, "map": {"value": "percent", "unit": "%"},
     "options": []},

    {"type": "cpu-chart", "category": "Computador", "name": "CPU no tempo", "icon": "📈",
     "desc": "Grafico do uso do processador.", "primitive": "chart", "w": 6, "h": 3,
     "needs": "cpu", "source": {"path": "cpu"},
     "map": {"value": "percent", "unit": "%", "name": "name"},
     "options": []},

    {"type": "ram", "category": "Computador", "name": "Memoria", "icon": "💾",
     "desc": "RAM usada, com medidor.", "primitive": "gauge", "w": 3, "h": 2,
     "needs": "ram", "source": {"path": "ram"},
     "map": {"value": "usedMb", "max": "totalMb", "unit": "MB"}, "options": []},

    {"type": "disk", "category": "Computador", "name": "Discos", "icon": "🗄️",
     "desc": "Espaco usado em cada disco.", "primitive": "list", "w": 3, "h": 3,
     "needs": "disk", "source": {"path": "disk"},
     "map": {"label": "mount", "value": "usedGb", "max": "totalGb", "unit": "GB"}, "options": []},

    {"type": "net", "category": "Computador", "name": "Rede", "icon": "🌐",
     "desc": "Download e upload no tempo, as duas linhas no mesmo grafico.",
     "primitive": "chart", "w": 6, "h": 3,
     "needs": "net", "source": {"path": "net"},
     "map": {"unit": "Kbps", "series": [
         {"field": "downKbps", "label": "↓", "color": "#f59e0b"},
         {"field": "upKbps", "label": "↑", "color": "#60a5fa"}]},
     "options": []},

    {"type": "gpu-chart", "category": "Computador", "name": "GPU no tempo", "icon": "📉",
     "desc": "Grafico do uso da placa de video, com o nome dela.", "primitive": "chart",
     "w": 6, "h": 3, "needs": "gpu", "source": {"path": "gpu"},
     "map": {"value": "percent", "unit": "%", "name": "name", "color": "#a3e635"},
     "options": []},

    {"type": "meters", "category": "Computador", "name": "Memoria e discos", "icon": "🧮",
     "desc": "RAM, VRAM e cada disco em barras, num cartao so.", "primitive": "meters",
     "w": 6, "h": 3, "needs": "ram", "options": []},

    {"type": "gpu", "category": "Computador", "name": "GPU", "icon": "🎮",
     "desc": "Uso da placa de video.", "primitive": "value", "w": 3, "h": 2,
     "needs": "gpu", "source": {"path": "gpu"}, "map": {"value": "percent", "unit": "%"},
     "options": []},

    {"type": "gpu-vram", "category": "Computador", "name": "VRAM", "icon": "🎞️",
     "desc": "Memoria da placa de video.", "primitive": "gauge", "w": 3, "h": 2,
     "needs": "gpu", "source": {"path": "gpu"},
     "map": {"value": "vramUsedMb", "max": "vramTotalMb", "unit": "MB"}, "options": []},

    {"type": "gpu-temp", "category": "Computador", "name": "Temperatura da GPU", "icon": "🌡️",
     "desc": "Quao quente esta a placa.", "primitive": "value", "w": 3, "h": 2,
     "needs": "gpu", "source": {"path": "gpu"}, "map": {"value": "tempC", "unit": "°C"},
     "options": []},

    {"type": "processes", "category": "Computador", "name": "Processos", "icon": "📋",
     "desc": "Os programas que mais pesam, com barra, CPU e memoria. Toque em CPU ou RAM "
             "para trocar a ordem.",
     "primitive": "processes", "w": 6, "h": 4,
     "needs": "processes", "source": {"path": "processes"},
     "options": [
         {"key": "ordem", "label": "Ordenar por", "type": "select", "default": "cpu",
          "choices": [["cpu", "CPU"], ["ram", "Memoria"]]},
         {"key": "colunas", "label": "Colunas", "type": "number", "default": 2},
         {"key": "max", "label": "Quantos mostrar", "type": "number", "default": 16},
     ]},

    {"type": "uptime", "category": "Computador", "name": "Tempo ligado", "icon": "⏱️",
     "desc": "Ha quanto tempo o computador esta ligado.", "primitive": "value", "w": 3, "h": 2,
     "needs": "cpu", "source": {"path": "system"}, "map": {"value": "uptimeHours", "unit": "h"},
     "options": []},

    {"type": "battery", "category": "Computador", "name": "Bateria", "icon": "🔋",
     "desc": "Carga da bateria do computador.", "primitive": "gauge", "w": 3, "h": 2,
     "needs": "battery", "source": {"path": "battery"},
     "map": {"value": "percent", "max": "full", "unit": "%"}, "options": []},

    # ---- Midia ------------------------------------------------------
    {"type": "nowplaying", "category": "Midia", "name": "Tocando agora", "icon": "🎵",
     "desc": "A musica que o computador esta tocando, com capa e controles.",
     "primitive": "media", "w": 4, "h": 3,
     "needs": "media", "source": {"path": "media"},
     "options": [
         {"key": "capa", "label": "Mostrar a capa", "type": "bool", "default": True},
         {"key": "fundo", "label": "Capa tambem no fundo", "type": "bool", "default": True},
         {"key": "controles", "label": "Mostrar os controles", "type": "bool", "default": True},
         {"key": "volume", "label": "Mostrar o volume", "type": "bool", "default": True},
         OCULTAR_TITULO,
         ESCALA_TITULO,
         escala("escCapa", "Tamanho da capa"),
         escala("escTexto", "Tamanho do titulo da musica"),
         escala("escControles", "Tamanho dos controles"),
     ]},

    {"type": "media-controls", "category": "Midia", "name": "Controle de midia", "icon": "⏯️",
     "desc": "Play, pausa e faixa anterior/seguinte.", "primitive": "button", "w": 4, "h": 2,
     "needs": "media",
     "actions": [{"kind": "media", "name": "prev", "label": "⏮"},
                 {"kind": "media", "name": "playpause", "label": "⏯"},
                 {"kind": "media", "name": "next", "label": "⏭"}],
     "options": []},

    {"type": "volume", "category": "Midia", "name": "Volume", "icon": "🔊",
     "desc": "Volume do computador; arraste para mudar e toque para mudo.",
     "primitive": "volume", "w": 4, "h": 2,
     "needs": "media", "source": {"path": "audio"}, "options": []},

    # ---- Hora -------------------------------------------------------
    {"type": "clock", "category": "Hora", "name": "Relogio", "icon": "🕐",
     "desc": "Hora e data grandes.", "primitive": "clock", "w": 4, "h": 3,
     "options": [{"key": "seconds", "label": "Mostrar segundos", "type": "bool", "default": False},
                 {"key": "date", "label": "Mostrar a data", "type": "bool", "default": True}]},

    {"type": "countdown", "category": "Hora", "name": "Contagem regressiva", "icon": "⏳",
     "desc": "Dias e horas ate uma data.", "primitive": "countdown", "w": 4, "h": 2,
     "options": [{"key": "label", "label": "Titulo", "type": "text", "default": "Faltam"},
                 {"key": "date", "label": "Data (AAAA-MM-DD)", "type": "text", "default": ""}]},

    {"type": "agenda", "category": "Hora", "name": "Agenda", "icon": "📆",
     "desc": "Proximos eventos dos seus calendarios, agrupados por dia.",
     "primitive": "agenda", "w": 4, "h": 4, "source": {"server": "agenda"},
     "options": [
         {"key": "max", "label": "Quantos eventos mostrar", "type": "number", "default": 6},
         OCULTAR_TITULO,
         ESCALA_TITULO,
         escala("escEventos", "Tamanho dos eventos"),
         escala("escDias", "Tamanho dos dias", "As linhas HOJE, AMANHÃ e as datas."),
     ]},

    # ---- Casa -------------------------------------------------------
    {"type": "jarvis", "category": "Casa", "name": "Jarvis", "icon": "🤖",
     "desc": "Converse com o Gemini que ja esta no seu Home Assistant.",
     "primitive": "jarvis", "w": 6, "h": 4, "options": []},

    {"type": "ha-entities", "category": "Casa", "name": "Home Assistant", "icon": "🏠",
     "desc": "Luzes, sensores e tomadas; toque para ligar ou desligar.",
     "primitive": "ha", "w": 4, "h": 4, "source": {"server": "ha"},
     "options": [{"key": "entities", "label": "Entidades (uma por linha)", "type": "textarea",
                  "default": ""},
                 {"key": "toggle", "label": "Permitir ligar/desligar pelo painel",
                  "type": "bool", "default": True}]},

    {"type": "ha-sensor", "category": "Casa", "name": "Sensor do HA", "icon": "📟",
     "desc": "Um valor do Home Assistant, grande.", "primitive": "ha-value", "w": 3, "h": 2,
     "source": {"server": "ha"},
     "options": [{"key": "entity", "label": "Entidade", "type": "text", "default": ""},
                 {"key": "unit", "label": "Unidade", "type": "text", "default": ""}]},

    {"type": "ha-scene", "category": "Casa", "name": "Cenas", "icon": "🎬",
     "desc": "Botoes que disparam cenas e scripts do HA.", "primitive": "ha-button", "w": 4, "h": 2,
     "options": [{"key": "entities", "label": "Cenas ou scripts (uma por linha)",
                  "type": "textarea", "default": ""}]},

    {"type": "alexa-reminders", "category": "Casa", "name": "Lembretes (Jarvis e Alexa)", "icon": "⏰",
     "desc": "Lembretes e alarmes dos seus Echos, agrupados por dia.",
     "primitive": "agenda", "w": 4, "h": 3, "source": {"server": "alexa"},
     "options": [
         {"key": "showDevice", "label": "Mostrar de qual Echo", "type": "bool", "default": True},
         {"key": "max", "label": "Quantos lembretes mostrar", "type": "number", "default": 6},
         OCULTAR_TITULO,
         ESCALA_TITULO,
         escala("escEventos", "Tamanho dos lembretes"),
         escala("escDias", "Tamanho dos dias", "As linhas HOJE, AMANHÃ e as datas."),
     ]},

    {"type": "forecast", "category": "Casa", "name": "Previsao", "icon": "🗓️",
     "desc": "Os proximos dias: condicao, maxima e minima. Vem do Home Assistant.",
     "primitive": "forecast", "w": 4, "h": 4, "source": {"server": "previsao"},
     "options": [{"key": "dias", "label": "Quantos dias", "type": "number", "default": 4},
                 OCULTAR_TITULO, ESCALA_TITULO,
                 escala("escDias", "Tamanho dos dias")]},

    {"type": "weather", "category": "Casa", "name": "Clima", "icon": "🌤️",
     "desc": "Temperatura, condicao e sensacao agora.", "primitive": "weather", "w": 3, "h": 3,
     "source": {"server": "weather"}, "options": []},

    {"type": "clock-weather", "category": "Hora", "name": "Relogio com clima", "icon": "🕰️",
     "desc": "Hora e data grandes, com o tempo logo abaixo. O painel de parede.",
     "primitive": "clock-weather", "w": 6, "h": 4, "source": {"server": "weather"},
     "options": [
         {"key": "seconds", "label": "Mostrar segundos", "type": "bool", "default": True},
         {"key": "estado", "label": "Mostrar o computador e a CPU", "type": "bool",
          "default": True},
         OCULTAR_TITULO,
         escala("escHora", "Tamanho da hora",
                "Menor abre espaço para a data e o clima."),
         escala("escData", "Tamanho da data"),
         escala("escClima", "Tamanho do clima",
                "Vale para o ícone, a temperatura e a condição."),
         escala("escEstado", "Tamanho da linha do computador"),
     ]},

    # ---- Controle ---------------------------------------------------
    {"type": "shortcuts", "category": "Controle", "name": "Atalhos", "icon": "⚡",
     "desc": "Uma grade de botoes coloridos, como um Stream Deck: abre programas, "
             "silencia, apaga a tela, bloqueia. Os atalhos ficam no config do agent.",
     "primitive": "shortcuts", "w": 6, "h": 3,
     "needs": "shortcuts",
     "options": [{"key": "names", "label": "Atalhos (um por linha; vazio = todos)",
                  "type": "textarea", "default": ""},
                 {"key": "colunas", "label": "Colunas (0 = automatico)", "type": "number",
                  "default": 0}]},

    {"type": "docker", "category": "Controle", "name": "Containers", "icon": "🐳",
     "desc": "Containers do servidor, com estado.", "primitive": "list", "w": 4, "h": 4,
     "source": {"server": "docker"}, "map": {"label": "name", "value": "state"},
     "options": []},

    # ---- Web e dados ------------------------------------------------
    {"type": "push", "category": "Web e dados", "name": "Valor enviado", "icon": "📡",
     "desc": "Mostra o que chegou por webhook.", "primitive": "list", "w": 3, "h": 2,
     "source": {"server": "push"}, "map": {"label": "label", "value": "value"},
     "options": [{"key": "key", "label": "Chave do webhook", "type": "text", "default": "meu-valor"}]},

    {"type": "camera", "category": "Web e dados", "name": "Camera", "icon": "📹",
     "desc": "Imagem de uma camera IP.", "primitive": "image", "w": 4, "h": 3,
     "options": [{"key": "url", "label": "Endereco da imagem", "type": "text", "default": ""},
                 {"key": "refresh", "label": "Atualizar a cada (s)", "type": "number", "default": 5}]},

    {"type": "image", "category": "Web e dados", "name": "Imagem", "icon": "🖼️",
     "desc": "Uma figura de um endereco.", "primitive": "image", "w": 4, "h": 3,
     "options": [{"key": "url", "label": "Endereco da imagem", "type": "text", "default": ""},
                 {"key": "refresh", "label": "Atualizar a cada (s)", "type": "number", "default": 0}]},

    # ---- Pessoal ----------------------------------------------------
    {"type": "photos", "category": "Pessoal", "name": "Porta-retrato", "icon": "🖼️",
     "desc": "Passa as fotos de uma pasta do computador (pode ser a do OneDrive ou do "
             "Google Drive). Elas ficam guardadas no server e continuam com o PC desligado.",
     "primitive": "photos", "w": 6, "h": 4, "source": {"server": "fotos"},
     "options": [
         {"key": "intervalo", "label": "Trocar a cada (segundos)", "type": "number",
          "default": 30},
         {"key": "ajuste", "label": "Enquadramento", "type": "select", "default": "auto",
          "choices": [["auto", "Automático: inteira quando a foto é em pé"],
                      ["cover", "Sempre preencher (corta)"],
                      ["contain", "Sempre a foto inteira"]]},
         {"key": "aleatorio", "label": "Ordem aleatoria", "type": "bool", "default": True},
         {"key": "movimento", "label": "Movimento suave (aproxima e desliza devagar)",
          "type": "bool", "default": True},
         dict(OCULTAR_TITULO, default=True),
     ]},

    {"type": "frame", "category": "Pessoal", "name": "Moldura digital", "icon": "🖼️",
     "desc": "Foto com hora, calendário do mês, clima e previsão, como um porta-retrato "
             "de mesa. Ao lado da foto ou por cima dela. Ótima para a página PC desligado.",
     "primitive": "moldura", "w": 12, "h": 6,
     "options": [
         {"key": "estilo", "label": "Arrumação", "type": "select", "default": "lado",
          "choices": [["lado", "Foto e painel lado a lado"],
                      ["sobre", "Informações por cima da foto"]]},
         {"key": "ladoFoto", "label": "Lado da foto (lado a lado)", "type": "select",
          "default": "esquerda", "choices": [["esquerda", "Esquerda"], ["direita", "Direita"]]},
         {"key": "caixa", "label": "Canto das informações (por cima)", "type": "select",
          "default": "direita", "choices": [["direita", "Direita"], ["esquerda", "Esquerda"]]},
         {"key": "calendario", "label": "Mostrar o calendário do mês", "type": "bool",
          "default": True},
         {"key": "clima", "label": "Mostrar o tempo agora", "type": "bool", "default": True},
         {"key": "previsao", "label": "Mostrar a previsão", "type": "bool", "default": True},
         {"key": "dias", "label": "Dias de previsão", "type": "number", "default": 4},
         {"key": "intervalo", "label": "Trocar a foto a cada (segundos)", "type": "number",
          "default": 30},
         {"key": "ajuste", "label": "Enquadramento", "type": "select", "default": "auto",
          "choices": [["auto", "Automático: inteira quando a foto é em pé"],
                      ["cover", "Sempre preencher (corta)"],
                      ["contain", "Sempre a foto inteira"]]},
         {"key": "aleatorio", "label": "Ordem aleatoria", "type": "bool", "default": True},
         {"key": "movimento", "label": "Movimento suave (aproxima e desliza devagar)",
          "type": "bool", "default": True},
         dict(OCULTAR_TITULO, default=True),
         escala("escTexto", "Tamanho das informações"),
     ]},

    {"type": "calendar", "category": "Hora", "name": "Calendario do mes", "icon": "📅",
     "desc": "O mês inteiro em grade, com hoje marcado.", "primitive": "calendario",
     "w": 4, "h": 4, "options": [escala("escTexto", "Tamanho dos números")]},

    {"type": "analog-clock", "category": "Hora", "name": "Relogio de ponteiros", "icon": "🕰️",
     "desc": "Um relógio de parede, com a data e o tempo embaixo.",
     "primitive": "relogio-ponteiros", "w": 4, "h": 4,
     "options": [{"key": "seconds", "label": "Ponteiro dos segundos", "type": "bool",
                  "default": True},
                 {"key": "data", "label": "Mostrar a data", "type": "bool", "default": True},
                 {"key": "clima", "label": "Mostrar o tempo", "type": "bool", "default": True}]},

    {"type": "day-clock", "category": "Hora", "name": "Dia por extenso", "icon": "🗒️",
     "desc": "QUINTA-FEIRA, MANHÃ, 8:17 e a data, bem grande: lê-se do outro lado da sala.",
     "primitive": "dia-extenso", "w": 6, "h": 6,
     "options": [{"key": "faixa", "label": "Faixa colorida no dia da semana", "type": "bool",
                  "default": True},
                 {"key": "cor", "label": "Cor da faixa", "type": "text", "default": "#dc2626"}]},

    {"type": "pixel-clock", "category": "Hora", "name": "Relogio de pixels (LED)", "icon": "👾",
     "desc": "A hora numa matriz de LEDs, com a data, o tempo em pixel art, o próximo "
             "compromisso passando em letreiro e um jardim. Tudo com cor ajustável. "
             "Nada depende do PC: serve para a página PC desligado.",
     "primitive": "relogio-pixel", "w": 6, "h": 4,
     "options": [
         {"key": "estilo", "label": "Estilo", "type": "select", "default": "led",
          "choices": [["led", "LEDs redondos"], ["pixel", "Pixels quadrados"]]},
         {"key": "tamanho", "label": "Tamanho dos LEDs", "type": "select", "default": "medios",
          "choices": [["pequenos", "Muitos LEDs pequenos"], ["medios", "Médios"],
                      ["grandes", "Poucos LEDs grandes"]]},
         {"key": "alinhar", "label": "Alinhar a hora", "type": "select", "default": "centro",
          "choices": [["centro", "No centro"], ["esquerda", "À esquerda"]]},
         {"key": "data", "label": "Mostrar a data", "type": "bool", "default": True},
         {"key": "clima", "label": "Mostrar a temperatura e o tempo", "type": "bool",
          "default": True},
         {"key": "evento", "label": "Letreiro com o próximo compromisso", "type": "select",
          "default": "ambos",
          "choices": [["ambos", "Agenda e lembretes da Alexa"], ["agenda", "Só a agenda"],
                      ["alexa", "Só os lembretes da Alexa"], ["nenhum", "Nenhum"]]},
         {"key": "cena", "label": "Cenário embaixo", "type": "select", "default": "jardim",
          "choices": [["jardim", "Jardim com flores"], ["cidade", "Cidade (janelas acendem à noite)"],
                      ["montanhas", "Montanhas"], ["mar", "Mar com ondas"],
                      ["nenhuma", "Nenhum"]]},
         {"key": "estrelas", "label": "Estrelas piscando no fundo", "type": "bool",
          "default": False},
         {"key": "apagados", "label": "Mostrar os LEDs apagados", "type": "bool",
          "default": True},
         {"key": "corHora", "label": "Cor da hora", "type": "color", "default": "#ff5fa2"},
         {"key": "corData", "label": "Cor da data", "type": "color", "default": "#7dd3fc"},
         {"key": "corTemp", "label": "Cor da temperatura", "type": "color", "default": "#fbbf24"},
         {"key": "corEvento", "label": "Cor do letreiro", "type": "color", "default": "#a7f3d0"},
         dict(OCULTAR_TITULO, default=True),
     ]},

    {"type": "note", "category": "Pessoal", "name": "Recado", "icon": "📝",
     "desc": "Um texto fixo no painel.", "primitive": "note", "w": 4, "h": 3,
     "options": [{"key": "text", "label": "Texto", "type": "textarea", "default": ""}]},

    {"type": "label", "category": "Pessoal", "name": "Titulo", "icon": "🔤",
     "desc": "Um titulo para separar partes do painel.", "primitive": "label", "w": 6, "h": 1,
     "options": [{"key": "text", "label": "Texto", "type": "text", "default": "Titulo"}]},

    # ---- Layout -----------------------------------------------------
    {"type": "pagebuttons", "category": "Layout", "name": "Botoes de pagina", "icon": "🧭",
     "desc": "Botoes para trocar de pagina.", "primitive": "pagebuttons", "w": 6, "h": 1,
     "options": []},

    {"type": "agents", "category": "Layout", "name": "Computadores", "icon": "🖥️",
     "desc": "Os computadores conectados e se estao online.", "primitive": "agents", "w": 4, "h": 2,
     "options": []},
]

CATEGORY_ORDER = ["Computador", "Midia", "Hora", "Casa", "Controle", "Web e dados",
                  "Pessoal", "Layout"]


# Controles de aparência que cada desenho ganha automaticamente. Evita repetir
# a mesma lista em dezenas de widgets e garante que todos sejam ajustáveis.
APARENCIA_POR_PRIMITIVA = {
    "value": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_NUMERO, ESCALA_SUB],
    "gauge": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_NUMERO, ESCALA_SUB],
    "list": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_LINHAS],
    "chart": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_SUB],
    "clock": [OCULTAR_TITULO, ESCALA_TITULO,
              escala("escHora", "Tamanho da hora"), escala("escData", "Tamanho da data")],
    "countdown": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_NUMERO, ESCALA_SUB],
    "weather": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_NUMERO, ESCALA_SUB],
    "ha": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_LINHAS],
    "ha-value": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_NUMERO, ESCALA_SUB],
    "ha-button": [OCULTAR_TITULO, ESCALA_TITULO, escala("escBotoes", "Tamanho dos botoes")],
    "button": [OCULTAR_TITULO, ESCALA_TITULO, escala("escBotoes", "Tamanho dos botoes")],
    "shortcuts": [OCULTAR_TITULO, ESCALA_TITULO, escala("escBotoes", "Tamanho dos botoes")],
    "volume": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_NUMERO, escala("escBotoes", "Tamanho dos botoes")],
    "note": [OCULTAR_TITULO, ESCALA_TITULO, escala("escTexto", "Tamanho do texto")],
    "label": [escala("escTexto", "Tamanho do texto")],
    "agents": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_LINHAS],
    "jarvis": [OCULTAR_TITULO, ESCALA_TITULO, escala("escTexto", "Tamanho da conversa")],
    "image": [OCULTAR_TITULO, ESCALA_TITULO],
    "media": [OCULTAR_TITULO, ESCALA_TITULO],
    "pagebuttons": [OCULTAR_TITULO, escala("escBotoes", "Tamanho dos botoes")],
    "processes": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_LINHAS],
    "meters": [OCULTAR_TITULO, ESCALA_TITULO, ESCALA_LINHAS],
    "calendario": [OCULTAR_TITULO, ESCALA_TITULO],
    "relogio-ponteiros": [dict(OCULTAR_TITULO, default=True)],
    "dia-extenso": [dict(OCULTAR_TITULO, default=True)],
}


def _completar_opcoes():
    """Acrescenta os controles de aparência a cada widget, sem duplicar."""
    for widget in WIDGETS:
        extras = APARENCIA_POR_PRIMITIVA.get(widget["primitive"])
        if not extras:
            continue
        existentes = {o["key"] for o in widget.get("options") or []}
        widget["options"] = (widget.get("options") or []) + [
            o for o in extras if o["key"] not in existentes]


_completar_opcoes()


def by_type(widget_type):
    return next((w for w in WIDGETS if w["type"] == widget_type), None)


def new_widget(widget_type, widget_id):
    """Monta a entrada de layout de um widget do catalogo, com as opcoes padrao."""
    spec = by_type(widget_type)
    if spec is None:
        return None
    widget = {
        "id": widget_id,
        "type": spec["type"],
        "primitive": spec["primitive"],
        "title": spec["name"],
        "x": 0, "y": 0, "w": spec.get("w", 3), "h": spec.get("h", 2),
        "options": {o["key"]: o.get("default") for o in spec.get("options", [])},
    }
    for key in ("source", "map", "actions", "needs"):
        if spec.get(key):
            widget[key] = spec[key]
    return widget


# ---------------------------------------------------------------- configuracoes
# A aba Geral e descrita aqui e desenhada pela UI: campo novo nao exige tela nova.
SETTINGS_SECTIONS = [
    {"id": "geral", "name": "Geral", "icon": "⚙️", "fields": [
        {"key": "title", "label": "Nome do painel", "type": "text", "default": "jarvisAnakin",
         "help": "Aparece no topo da tela e na aba do navegador."},
        {"key": "intervalSeconds", "label": "Atualizar a cada (segundos)", "type": "number",
         "default": 5, "help": "De quanto em quanto tempo os agents enviam dados."},
        {"key": "theme", "label": "Tema", "type": "select", "default": "dark",
         "choices": [["dark", "Escuro"], ["light", "Claro"]]},
    ]},
    {"id": "tela", "name": "Tela", "icon": "📱", "fields": [
        {"key": "tela.offlineSegundos", "label": "Mostrar a página \"PC desligado\" após (segundos)",
         "type": "number", "default": 60,
         "help": "Quanto tempo o computador pode ficar sem mandar dados antes de a página "
                 "marcada como \"PC desligado\" cobrir o painel. Ela some sozinha quando "
                 "ele volta."},
        {"key": "tela.voltarSegundos", "label": "Voltar à página inicial após (segundos)",
         "type": "number", "default": 0,
         "help": "Depois de passar para outra página com o dedo, volta para a primeira "
                 "sozinha. 0 = nunca: fica na página que você deixou."},
        {"key": "tela.pontos", "label": "Mostrar os pontinhos das páginas", "type": "select",
         "default": "sim", "choices": [["sim", "Sim"], ["nao", "Não"]]},
    ]},
    {"id": "fotos", "name": "Porta-retrato", "icon": "🖼️", "fields": [
        {"key": "fotos.pasta", "label": "Pasta das fotos, no computador", "type": "pasta",
         "default": "",
         "help": "O agent lê esta pasta, reduz as fotos e manda para o server, onde ficam "
                 "guardadas (passam mesmo com o PC desligado). Serve a do OneDrive ou a do "
                 "Google Drive para computador. Vazio = usa a do config do agent."},
        {"key": "fotos.subpastas", "label": "Incluir as subpastas", "type": "select",
         "default": "sim", "choices": [["sim", "Sim"], ["nao", "Não"]]},
        {"key": "fotos.album", "label": "Álbum compartilhado do Google Fotos (link)",
         "type": "album", "default": "",
         "help": "No Google Fotos: abra o álbum › Compartilhar › Criar link, e cole aqui "
                 "(https://photos.app.goo.gl/...). Quem lê o álbum é o server, a cada 30 "
                 "minutos, então funciona com o PC desligado. As fotos passam junto com as "
                 "da pasta. Vazio = sem álbum."},
    ]},
    {"id": "voz", "name": "Voz do Jarvis", "icon": "🎙️", "fields": [
        {"key": "voz.stt", "label": "Reconhecimento de voz", "type": "ha-entity", "default": "",
         "prefix": "stt.",
         "help": "Quem transforma a sua fala em texto. Vazio = o primeiro do Home Assistant."},
        {"key": "voz.tts", "label": "Voz da resposta", "type": "ha-entity", "default": "",
         "prefix": "tts.",
         "help": "Vazio = Google Tradutor, que responde em 1 segundo. A voz do Google AI "
                 "é mais natural, mas leva quase um minuto."},
        {"key": "voz.responder", "label": "Responder falando", "type": "select",
         "default": "sim", "choices": [["sim", "Sim"], ["nao", "Não, só por escrito"]]},
        {"key": "voz.palavra", "label": "Chamar dizendo \"Jarvis\" (sem tocar)",
         "type": "select", "default": "sim", "choices": [["sim", "Sim"], ["nao", "Não"]],
         "help": "O celular fica ouvindo a palavra, como a Alexa. A detecção roda no próprio "
                 "celular: o som só sai dele depois que ouve \"Jarvis\" (ou \"hey Jarvis\")."},
        {"key": "voz.sensibilidade", "label": "Sensibilidade do \"Jarvis\"",
         "type": "select", "default": "normal",
         "choices": [["sensivel", "Mais sensível (dispara mais à toa)"],
                     ["normal", "Normal"], ["rigida", "Menos sensível (só quando bem claro)"]]},
        {"key": "voz.alexa", "label": "Echo que toca a música", "type": "ha-entity",
         "default": "", "prefix": "media_player.",
         "help": "\"Toca Djavan\" vai para a Alexa, que sabe tocar do Spotify. Dizendo o lugar "
                 "(\"na sala\", \"na Echo Show 5\"), toca lá; sem dizer, nesta Echo. "
                 "Vazio = a primeira Echo encontrada. Lembretes, alarmes e timers ficam no "
                 "próprio Jarvis."},
        {"key": "voz.botao", "label": "Botão de microfone flutuante em todas as páginas",
         "type": "select", "default": "sim", "choices": [["sim", "Sim"], ["nao", "Não"]],
         "help": "Só aparece no app do celular, que é quem tem o microfone."},
    ]},
    {"id": "casa", "name": "Casa", "icon": "🏠", "fields": [
        {"key": "homeAssistant.url", "label": "Endereco do Home Assistant", "type": "text",
         "default": "", "help": "Por exemplo http://192.168.31.229:8123"},
        {"key": "homeAssistant.token", "label": "Token de longa duracao", "type": "password",
         "default": "", "help": "Perfil > Tokens de acesso de longa duracao, no proprio HA."},
        {"key": "homeAssistant.conversationAgent", "label": "Agente de conversa do Jarvis",
         "type": "text", "default": "conversation.google_ai_conversation",
         "help": "O agente que ja responde no seu HA. O Gemini fica la, nao aqui."},
        {"key": "homeAssistant.language", "label": "Idioma", "type": "text", "default": "pt-BR"},
    ]},
    {"id": "clima", "name": "Clima e agenda", "icon": "🌤️", "fields": [
        {"key": "weather.entity", "label": "Clima", "type": "ha-entity", "default": "",
         "prefix": "weather.",
         "help": "A entidade de clima do seu Home Assistant."},
        {"key": "calendars", "label": "Agendas", "type": "ha-lista", "default": "",
         "prefix": "calendar.",
         "help": "Marque quais calendarios aparecem no widget Agenda."},
    ]},
    {"id": "seguranca", "name": "Seguranca", "icon": "🔒", "fields": [
        {"key": "panelPassword", "label": "Senha do painel", "type": "password", "default": "",
         "help": "Vazio deixa o painel aberto para toda a rede."},
        {"key": "agentKey", "label": "Chave dos agents", "type": "password", "default": "",
         "help": "Cole esta chave no config de cada computador."},
    ]},
    {"id": "avancado", "name": "Avancado", "icon": "🔧", "fields": [
        {"key": "server.port", "label": "Porta do server", "type": "number", "default": 8780,
         "help": "Mudar exige reiniciar o container."},
        {"key": "historyPoints", "label": "Pontos de historico por metrica", "type": "number",
         "default": 120, "help": "Quantos pontos cada grafico guarda."},
    ]},
]


# ---------------------------------------------------------------- modelos
# Páginas prontas: montar da estaca zero afasta quem só quer ver funcionando.
# Cada entrada lista os widgets pelo tipo, com posição e tamanho.
TEMPLATES = [
    {
        "id": "essencial", "name": "Essencial", "icon": "🏠",
        "desc": "Relógio, CPU, memória e o Jarvis. Um bom começo.",
        "orientation": "landscape",
        "widgets": [
            {"type": "clock", "x": 0, "y": 0, "w": 5, "h": 3},
            {"type": "cpu", "x": 5, "y": 0, "w": 3, "h": 2},
            {"type": "ram", "x": 8, "y": 0, "w": 4, "h": 2},
            {"type": "jarvis", "x": 5, "y": 2, "w": 7, "h": 4},
            {"type": "disk", "x": 0, "y": 3, "w": 5, "h": 3},
        ],
    },
    {
        "id": "computador", "name": "Computador", "icon": "🖥️",
        "desc": "Tudo sobre a máquina: processador, memória, discos, rede e processos.",
        "orientation": "landscape",
        "widgets": [
            {"type": "cpu", "x": 0, "y": 0, "w": 3, "h": 2},
            {"type": "ram", "x": 3, "y": 0, "w": 3, "h": 2},
            {"type": "gpu", "x": 6, "y": 0, "w": 3, "h": 2},
            {"type": "uptime", "x": 9, "y": 0, "w": 3, "h": 2},
            {"type": "cpu-chart", "x": 0, "y": 2, "w": 6, "h": 2},
            {"type": "net", "x": 0, "y": 4, "w": 6, "h": 2},
            {"type": "processes", "x": 6, "y": 2, "w": 3, "h": 4},
            {"type": "disk", "x": 9, "y": 2, "w": 3, "h": 4},
        ],
    },
    {
        "id": "casa", "name": "Casa", "icon": "🛋️",
        "desc": "Jarvis, luzes do Home Assistant, clima e os lembretes da Alexa.",
        "orientation": "landscape",
        "widgets": [
            {"type": "clock", "x": 0, "y": 0, "w": 4, "h": 3},
            {"type": "weather", "x": 4, "y": 0, "w": 4, "h": 3},
            {"type": "alexa-reminders", "x": 8, "y": 0, "w": 4, "h": 3},
            {"type": "jarvis", "x": 0, "y": 3, "w": 6, "h": 3},
            {"type": "ha-entities", "x": 6, "y": 3, "w": 6, "h": 3},
        ],
    },
    {
        "id": "musica", "name": "Música", "icon": "🎵",
        "desc": "O que está tocando, controle e volume.",
        "orientation": "landscape",
        "widgets": [
            {"type": "nowplaying", "x": 0, "y": 0, "w": 7, "h": 3},
            {"type": "clock", "x": 7, "y": 0, "w": 5, "h": 3},
            {"type": "media-controls", "x": 0, "y": 3, "w": 7, "h": 3},
            {"type": "volume", "x": 7, "y": 3, "w": 5, "h": 3},
        ],
    },
    {
        "id": "sistema", "name": "Sistema", "icon": "📊",
        "desc": "Graficos de CPU, GPU e rede, com memoria e discos em barras.",
        "orientation": "landscape",
        "widgets": [
            {"type": "cpu-chart", "x": 0, "y": 0, "w": 6, "h": 3},
            {"type": "gpu-chart", "x": 6, "y": 0, "w": 6, "h": 3},
            {"type": "meters", "x": 0, "y": 3, "w": 6, "h": 3},
            {"type": "net", "x": 6, "y": 3, "w": 6, "h": 3},
        ],
    },
    {
        "id": "processos", "name": "Processos", "icon": "⚙️",
        "desc": "Os programas abertos, do que mais pesa ao que menos pesa.",
        "orientation": "landscape",
        "widgets": [
            {"type": "processes", "x": 0, "y": 0, "w": 12, "h": 6},
        ],
    },
    {
        "id": "atalhos", "name": "Atalhos", "icon": "🎛️",
        "desc": "A tela inteira de botoes, como um Stream Deck.",
        "orientation": "landscape",
        "widgets": [
            {"type": "shortcuts", "x": 0, "y": 0, "w": 12, "h": 6},
        ],
    },
    {
        "id": "musica-grande", "name": "Music", "icon": "🎶",
        "desc": "O tocador grande, com relogio e a previsao dos proximos dias.",
        "orientation": "landscape",
        "widgets": [
            {"type": "nowplaying", "x": 0, "y": 0, "w": 8, "h": 6},
            {"type": "clock", "x": 8, "y": 0, "w": 4, "h": 2},
            {"type": "forecast", "x": 8, "y": 2, "w": 4, "h": 4},
        ],
    },
    {
        "id": "porta-retrato", "name": "Porta-retrato", "icon": "🖼️",
        "desc": "As fotos de uma pasta, uma de cada vez, na tela inteira.",
        "orientation": "landscape",
        "widgets": [
            {"type": "photos", "x": 0, "y": 0, "w": 12, "h": 6},
        ],
    },
    {
        "id": "moldura", "name": "Moldura com calendário", "icon": "🖼️",
        "desc": "A foto à esquerda; hora, calendário, clima e previsão à direita. "
                "Marque \"PC desligado\" para virar o enfeite da tela offline.",
        "orientation": "landscape",
        "widgets": [{"type": "frame", "x": 0, "y": 0, "w": 12, "h": 6}],
    },
    {
        "id": "moldura-sobre", "name": "Foto com relógio", "icon": "🌅",
        "desc": "A foto na tela inteira, com a data, a hora e o tempo por cima.",
        "orientation": "landscape",
        "widgets": [{"type": "frame", "x": 0, "y": 0, "w": 12, "h": 6,
                     "options": {"estilo": "sobre"}}],
    },
    {
        "id": "ponteiros", "name": "Relógio de ponteiros", "icon": "🕰️",
        "desc": "Relógio de parede, calendário do mês e a previsão.",
        "orientation": "landscape",
        "widgets": [
            {"type": "analog-clock", "x": 0, "y": 0, "w": 6, "h": 6},
            {"type": "calendar", "x": 6, "y": 0, "w": 6, "h": 3},
            {"type": "forecast", "x": 6, "y": 3, "w": 6, "h": 3},
        ],
    },
    {
        "id": "pixel", "name": "Relógio de pixels", "icon": "👾",
        "desc": "O relógio de LEDs na tela inteira, com data, tempo, letreiro e jardim. "
                "Bom de enfeite na página PC desligado.",
        "orientation": "landscape",
        "widgets": [{"type": "pixel-clock", "x": 0, "y": 0, "w": 12, "h": 6}],
    },
    {
        "id": "extenso", "name": "Dia por extenso", "icon": "🗒️",
        "desc": "O dia da semana, a parte do dia e a hora em letras enormes.",
        "orientation": "landscape",
        "widgets": [{"type": "day-clock", "x": 0, "y": 0, "w": 12, "h": 6}],
    },
    {
        "id": "pc-desligado", "name": "PC desligado", "icon": "🌙",
        "desc": "Aparece sozinha quando o computador para de responder: relogio, "
                "fotos e lembretes, que nao dependem do PC.",
        "orientation": "landscape", "offline": True,
        "widgets": [
            {"type": "clock-weather", "x": 0, "y": 0, "w": 6, "h": 4},
            {"type": "photos", "x": 6, "y": 0, "w": 6, "h": 6},
            {"type": "alexa-reminders", "x": 0, "y": 4, "w": 6, "h": 2},
        ],
    },
    {
        "id": "bolso", "name": "No bolso", "icon": "📱",
        "desc": "Em pé, para o celular na mão: relógio, Jarvis e o essencial.",
        "orientation": "portrait",
        "widgets": [
            {"type": "clock", "x": 0, "y": 0, "w": 6, "h": 3},
            {"type": "cpu", "x": 0, "y": 3, "w": 3, "h": 2},
            {"type": "ram", "x": 3, "y": 3, "w": 3, "h": 2},
            {"type": "jarvis", "x": 0, "y": 5, "w": 6, "h": 4},
            {"type": "shortcuts", "x": 0, "y": 9, "w": 6, "h": 3},
        ],
    },
    {
        "id": "vazia", "name": "Em branco", "icon": "▢",
        "desc": "Sem nada: monte do seu jeito.",
        "orientation": "landscape",
        "widgets": [],
    },
]


def template(template_id):
    return next((t for t in TEMPLATES if t["id"] == template_id), None)


def build_page(template_id, page_id, name=None):
    """Monta uma página a partir de um modelo, com os widgets já posicionados."""
    modelo = template(template_id)
    if modelo is None:
        return None
    widgets = []
    for i, posto in enumerate(modelo["widgets"], start=1):
        widget = new_widget(posto["type"], f"w{i}")
        if widget is None:
            continue  # tipo removido do catálogo: o modelo segue sem ele
        widget.update({k: posto[k] for k in ("x", "y", "w", "h") if k in posto})
        widget["options"].update(posto.get("options") or {})
        widgets.append(widget)
    pagina = {
        "id": page_id,
        "name": name or modelo["name"],
        "orientation": modelo.get("orientation", DEFAULT_ORIENTATION),
        "widgets": widgets,
    }
    if modelo.get("offline"):
        pagina["offline"] = True
    # na tela "PC desligado" o relogio nao mostra a CPU de um PC que nao responde
    for w in widgets:
        if pagina.get("offline") and w["type"] == "clock-weather":
            w["options"]["estado"] = False
            w["options"]["semTitulo"] = True
    return pagina


def migrar_layout(layout):
    """Atualiza widgets gravados com um desenho que o catalogo ja trocou.

    O layout guarda uma copia da primitiva de cada widget; quando o catalogo
    muda a primitiva de um tipo, o widget antigo continuaria com a velha.
    """
    por_tipo = {w["type"]: w for w in WIDGETS}
    for page in (layout or {}).get("pages") or []:
        for widget in page.get("widgets") or []:
            tipo = widget.get("type")
            spec = por_tipo.get(tipo)
            if not spec or tipo not in TIPOS_REDESENHADOS:
                continue
            widget["primitive"] = spec["primitive"]
            for chave in ("source", "map"):
                if spec.get(chave):
                    widget[chave] = json.loads(json.dumps(spec[chave]))
                else:
                    widget.pop(chave, None)
            # opcoes novas entram com o padrao; as que a pessoa ja mexeu ficam
            opcoes = widget.setdefault("options", {})
            for o in spec.get("options") or []:
                opcoes.setdefault(o["key"], o.get("default"))
    return layout


# tipos cujo desenho, origem ou leitura mudaram depois de existirem layouts
# gravados com eles: na subida do server, os widgets salvos acompanham
TIPOS_REDESENHADOS = {"alexa-reminders", "processes", "net", "cpu-chart", "shortcuts"}


def catalog_json():
    return {
        "grid": {"cols": GRID_COLS, "rows": GRID_ROWS},
        "orientations": GRID,
        "defaultOrientation": DEFAULT_ORIENTATION,
        "categories": CATEGORY_ORDER,
        "widgets": WIDGETS,
        "settings": SETTINGS_SECTIONS,
        "templates": [{k: t[k] for k in ("id", "name", "icon", "desc", "orientation")}
                      for t in TEMPLATES],
    }
