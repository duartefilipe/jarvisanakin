import { aplicarEscalas, el, mount } from './render.js';
import { drawQr } from './qr.js';

let state = null;       // /api/panel/state
let catalog = null;     // /api/panel/catalog
let layout = { pages: [] };
let haStates = new Map();

let view = 'painel';
let pickedAgent = '';   // '' = o primeiro online
let viewPage = 0;
let editPage = 0;
let editWidget = null;
let dirty = false;
// a versão do layout em que o editor se baseia: o server recusa salvar por
// cima de uma versão mais nova, gravada por outra aba ou pelo celular
let versaoBase = null;
let editMode = 'layout';
let settingsValues = {};

const $ = (id) => document.getElementById(id);

// Dentro do aplicativo o painel ocupa a tela inteira: a barra e o menu são para
// configurar no computador, não para olhar na parede. O aplicativo se identifica
// de três formas, porque o WebView de celular antigo às vezes ignora o
// User-Agent personalizado — e aí o painel apareceria com menu na parede.
const NO_APP = (function () {
  try {
    if (String(navigator.userAgent || '').indexOf('JarvisApp') >= 0) return true;
    if (window.JarvisApp) return true;                       // ponte nativa
    if (location.search.indexOf('app=1') >= 0) return true;  // marca na URL
  } catch (ex) { /* nada disso é essencial */ }
  return false;
})();
if (NO_APP) document.body.classList.add('no-app');

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.statusText);
  return res.json();
}

const post = (path, body) => api(path, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

function aviso(texto, ruim, duracao = 2600) {
  const n = $('salvar-aviso');
  n.textContent = texto;
  n.className = 'hint' + (ruim ? ' err' : '');
  if (texto) setTimeout(() => { if (n.textContent === texto) n.textContent = ''; }, duracao);
}

// ---------------------------------------------------------------- orientação
function orientationOf(page) {
  return (page && page.orientation) || (catalog && catalog.defaultOrientation) || 'landscape';
}
function gridOf(page) {
  const all = (catalog && catalog.orientations) || {};
  return all[orientationOf(page)] || { cols: 12, rows: 6, ratio: '16 / 9' };
}
function pageAtual() {
  return view === 'painel' ? (layout.pages || [])[viewPage] : currentPage();
}

// ---------------------------------------------------------------- contexto
function agentFor(widget) {
  const list = (state && state.agents) || [];
  const wanted = (widget && widget.source && widget.source.agent) || pickedAgent;
  if (wanted) return list.find(a => a.id === wanted) || null;
  return list.find(a => a.online) || list[0] || null;
}

const fotosCache = new Map();

const ctx = {
  data(widget) {
    const agent = agentFor(widget);
    const src = widget.source || {};
    if (src.server) return { agent, data: (state && state.server && state.server[src.server]) || null };
    if (!agent) return { agent: null, data: null };
    return { agent, data: src.path ? agent.metrics[src.path] : agent.metrics };
  },
  agents: () => (state && state.agents) || [],
  pages: () => layout.pages || [],
  currentPage: () => ((layout.pages || [])[viewPage] || {}).id,
  goPage(id) {
    const i = (layout.pages || []).findIndex(p => p.id === id);
    if (i >= 0) irParaPagina(i);
  },
  haState: (id) => haStates.get(id) || null,
  async history(agentId, key) {
    const q = `agent=${encodeURIComponent(agentId)}&key=${encodeURIComponent(key)}`;
    return (await api('/api/panel/history?' + q)).points || [];
  },
  // a foto vem por fetch, não por <img src>: assim o token do celular vai junto
  async foto(h) {
    if (fotosCache.has(h)) return fotosCache.get(h);
    try {
      const res = await fetch('/api/panel/foto/' + encodeURIComponent(h));
      if (!res.ok) return null;
      const url = URL.createObjectURL(await res.blob());
      fotosCache.set(h, url);
      // guarda poucas na memória: o celular antigo tem pouca RAM
      if (fotosCache.size > 12) {
        const [velha, u] = fotosCache.entries().next().value;
        URL.revokeObjectURL(u);
        fotosCache.delete(velha);
      }
      return url;
    } catch { return null; }
  },
  ask: async (text) => (await post('/api/panel/ask', { text })).reply,
  async run(widget, action, btn) {
    const agent = agentFor(widget);
    const original = btn.textContent;
    btn.disabled = true;
    try {
      if (!agent) throw new Error('nenhum computador');
      await post('/api/panel/command', { agent: agent.id, command: action });
      btn.textContent = '✓';
    } catch { btn.textContent = '✕'; }
    setTimeout(() => { btn.textContent = original; btn.disabled = false; }, 1200);
  },
  async haToggle(entity, isOn, btn) {
    btn.disabled = true;
    try {
      await post('/api/panel/ha/service', {
        domain: 'homeassistant', service: isOn ? 'turn_off' : 'turn_on',
        data: { entity_id: entity },
      });
      await loadHa();
    } catch { /* o próximo ciclo mostra o estado real */ }
    btn.disabled = false;
  },
  async haRun(entity, btn) {
    const original = btn.textContent;
    btn.disabled = true;
    try {
      await post('/api/panel/ha/service', {
        domain: entity.split('.')[0], service: 'turn_on', data: { entity_id: entity },
      });
      btn.textContent = '✓';
    } catch { btn.textContent = '✕'; }
    setTimeout(() => { btn.textContent = original; btn.disabled = false; }, 1200);
  },
};

// ---------------------------------------------------------------- voz
// Falar com o Jarvis. O app do celular grava (o painel no navegador não tem
// como), o server leva o áudio ao Home Assistant, que reconhece a fala, pergunta
// ao Gemini e lê a resposta. A conversa é uma só: o widget Jarvis e o botão
// flutuante mostram as mesmas perguntas.
const voz = {
  conversa: [],            // [{q, a, err}]
  estado: 'parado',        // parado | ouvindo | pensando | falando
  nivel: 0,
  ouvintes: new Set(),
  audio: null,
  disponivel() {
    try { return !!(window.JarvisApp && window.JarvisApp.temMicrofone && window.JarvisApp.temMicrofone()); }
    catch { return false; }
  },
  avisar() { for (const f of this.ouvintes) { try { f(); } catch { /* segue */ } } },
  mudar(estado) { this.estado = estado; this.avisar(); },
  ouvir() {
    if (!this.disponivel()) return;
    if (this.estado === 'ouvindo') { window.JarvisApp.pararDeOuvir(); return; }
    if (this.audio) { this.audio.pause(); this.audio = null; }
    window.JarvisApp.ouvir();
  },
  async perguntar(corpo) {
    const linha = { q: corpo.texto || '🎤 …', a: 'pensando…' };
    this.conversa.push(linha);
    this.mudar('pensando');
    try {
      const res = await post('/api/panel/voz', corpo);
      if (res.pergunta) linha.q = res.pergunta;
      if (!res.ok) { linha.a = res.error || 'não deu certo'; linha.err = true; this.mudar('parado'); return; }
      linha.a = res.resposta;
      if (res.audio) await this.tocar(res.audio); else this.mudar('parado');
    } catch (ex) {
      linha.a = String(ex.message || ex); linha.err = true; this.mudar('parado');
    }
  },
  async tocar(id) {
    try {
      // fetch leva o token do celular; um <audio src> direto não levaria
      const r = await fetch('/api/panel/voz/audio/' + id);
      if (!r.ok) throw new Error();
      const url = URL.createObjectURL(await r.blob());
      const a = new Audio(url);
      this.audio = a;
      this.mudar('falando');
      a.onended = a.onerror = () => { URL.revokeObjectURL(url); if (this.audio === a) this.audio = null; this.mudar('parado'); };
      await a.play();
    } catch { this.mudar('parado'); }
  },
};
// o app chama isto: 'ouvindo', 'nivel' (0–100), 'fim' (o WAV) ou 'erro'
window.jarvisVoz = (evento, dado) => {
  if (evento === 'ouvindo') { voz.nivel = 0; voz.mudar('ouvindo'); }
  else if (evento === 'nivel') { voz.nivel = dado; voz.avisar(); }
  else if (evento === 'fim') voz.perguntar({ audio: dado });
  else if (evento === 'erro') {
    voz.conversa.push({ q: '🎤', a: dado || 'o microfone falhou', err: true });
    voz.mudar('parado');
  }
};
ctx.voz = voz;

// Liga o "hey Jarvis" no app conforme a aba Geral; só chama quando muda.
let palavraVista = '';
function configurarPalavra(cfg) {
  if (!cfg || !window.JarvisApp || !window.JarvisApp.configurarPalavra) return;
  const chave = `${!!cfg.palavra}|${cfg.limiar}`;
  if (chave === palavraVista) return;
  palavraVista = chave;
  try { window.JarvisApp.configurarPalavra(!!cfg.palavra, Number(cfg.limiar) || 0.5); } catch { /* app antigo */ }
}

// ---------------------------------------------------------------- avisos
// Na hora de um lembrete do Jarvis: um cartão por cima de tudo e, no celular,
// a voz lendo o lembrete. Repete a cada minuto até alguém tocar em OK.
const avisosVistos = new Map();   // id -> {el, vezes, timer}
function mostrarAvisos(lista) {
  const ids = new Set((lista || []).map(a => a.id));
  for (const [id, a] of avisosVistos) {
    if (!ids.has(id)) { clearInterval(a.timer); a.el.remove(); avisosVistos.delete(id); }
  }
  for (const aviso of lista || []) {
    const ja = avisosVistos.get(aviso.id);
    if (ja) {
      // o áudio fica pronto um pouco depois do aviso aparecer
      if (aviso.audio && !ja.audio) { ja.audio = aviso.audio; falarAviso(ja); }
      continue;
    }
    const el = document.createElement('div');
    el.className = 'aviso-lembrete';
    const icone = { timer: '⏱️', alarme: '⏰' }[aviso.tipo] || '🔔';
    const hora = new Date(aviso.quando).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    el.innerHTML = `<div class="aviso-caixa"><div class="aviso-icone">${icone}</div>
      <div class="aviso-titulo"></div><div class="aviso-hora">${hora}</div>
      <button class="aviso-ok">OK</button></div>`;
    el.querySelector('.aviso-titulo').textContent = aviso.titulo;
    const estado = { el, vezes: 0, audio: aviso.audio, timer: 0 };
    el.querySelector('.aviso-ok').onclick = async (ev) => {
      ev.stopPropagation();
      clearInterval(estado.timer);
      if (voz.audio) { voz.audio.pause(); voz.audio = null; voz.mudar('parado'); }
      el.remove();
      try { await post('/api/panel/lembrete', { id: aviso.id }); } catch { /* o servidor some com ele em 15 min */ }
    };
    document.body.append(el);
    avisosVistos.set(aviso.id, estado);
    // só o celular fala: o editor aberto no PC não precisa gritar junto
    estado.timer = setInterval(() => falarAviso(estado), 60000);
    if (estado.audio) falarAviso(estado);
  }
}
function falarAviso(estado) {
  if (!window.JarvisApp || !estado.audio || estado.vezes >= 5) return;
  if (voz.estado === 'ouvindo' || voz.estado === 'pensando') return;
  estado.vezes += 1;
  voz.tocar(estado.audio);
}

// O botão flutuante: em qualquer página, um toque e fala. Enquanto ouve, um
// anel acompanha o volume da voz; a resposta aparece num balão.
function montarMicFlutuante() {
  if (!voz.disponivel() || document.getElementById('mic-flutuante')) return;
  const btn = document.createElement('button');
  btn.id = 'mic-flutuante';
  btn.className = 'mic-flutuante hidden';
  btn.textContent = '🎤';
  btn.setAttribute('aria-label', 'Falar com o Jarvis');
  const balao = document.createElement('div');
  balao.className = 'mic-balao hidden';
  document.body.append(btn, balao);
  btn.onclick = (ev) => { ev.stopPropagation(); voz.ouvir(); };
  let esconder = 0;
  voz.ouvintes.add(() => {
    btn.dataset.estado = voz.estado;
    btn.style.setProperty('--nivel', String(voz.estado === 'ouvindo' ? voz.nivel / 100 : 0));
    btn.textContent = { ouvindo: '●', pensando: '…', falando: '🔊' }[voz.estado] || '🎤';
    const ultima = voz.conversa[voz.conversa.length - 1];
    if (voz.estado === 'ouvindo') { balao.textContent = 'Ouvindo…'; balao.classList.remove('hidden'); }
    else if (ultima) {
      balao.innerHTML = '';
      const q = document.createElement('div'); q.className = 'mic-q'; q.textContent = ultima.q;
      const a = document.createElement('div'); a.className = 'mic-a' + (ultima.err ? ' err' : ''); a.textContent = ultima.a;
      balao.append(q, a);
      balao.classList.remove('hidden');
    }
    clearTimeout(esconder);
    if (voz.estado === 'parado') esconder = setTimeout(() => balao.classList.add('hidden'), 9000);
  });
  balao.onclick = () => balao.classList.add('hidden');
}


// ---------------------------------------------------------------- navegação
function go(next) {
  view = next;
  for (const btn of document.querySelectorAll('.nav')) {
    btn.classList.toggle('on', btn.dataset.view === next);
  }
  for (const section of document.querySelectorAll('.view')) {
    section.classList.toggle('hidden', section.id !== 'view-' + next);
  }
  // a barra do topo só mostra Salvar onde há algo a salvar
  const salvavel = next === 'paginas' || next === 'geral';
  $('btn-salvar').classList.toggle('hidden', !salvavel);
  $('btn-reverter').classList.toggle('hidden', !salvavel);

  if (next === 'painel') renderPanel(true);
  if (next === 'paginas') renderEditor();
  if (next === 'agents') renderAgents();
  if (next === 'celulares') loadPhones();
  if (next === 'geral') loadSettings();
  if (next === 'avancado') renderAvancado();
}

for (const btn of document.querySelectorAll('.nav')) {
  btn.onclick = () => go(btn.dataset.view);
}

$('btn-salvar').onclick = async () => {
  if (view === 'geral') return salvarSettings();
  try {
    // w0/h0 são memória do encaixe, só do navegador: não vão para o server
    const limpo = JSON.parse(JSON.stringify(layout));
    for (const page of limpo.pages || []) {
      for (const w of page.widgets || []) { delete w.w0; delete w.h0; }
    }
    if (versaoBase !== null) limpo._base = versaoBase;
    const res = await post('/api/panel/layout', limpo);
    if (res.layoutVersao !== undefined) versaoBase = res.layoutVersao;
    dirty = false;
    aviso('salvo');
    panelKey = '';
  } catch (ex) {
    aviso(String(ex.message || ex), true, 15000);
  }
};

$('btn-reverter').onclick = async () => {
  if (view === 'geral') { loadSettings(); aviso('revertido'); return; }
  const atual = await api('/api/panel/state');
  layout = atual.layout;
  versaoBase = atual.layoutVersao;
  dirty = false;
  renderEditor();
  aviso('revertido');
};

// ---------------------------------------------------------------- painel
let panelUpdates = [];
let panelKey = '';

function fillPicks() {
  const agents = (state && state.agents) || [];
  const sel = $('agent-pick');
  const antes = sel.value;
  sel.innerHTML = '';
  sel.append(new Option('Primeiro online', ''));
  for (const a of agents) sel.append(new Option(`${a.name}${a.online ? '' : ' (offline)'}`, a.id));
  sel.value = antes || pickedAgent || '';

  const pages = layout.pages || [];
  const pg = $('page-pick');
  const antesP = pg.value;
  pg.innerHTML = '';
  pages.forEach((p, i) => pg.append(new Option(p.name || `Página ${i + 1}`, String(i))));
  pg.value = antesP && Number(antesP) < pages.length ? antesP : String(viewPage);
}

$('agent-pick').onchange = (ev) => { pickedAgent = ev.target.value; renderPanel(true); };
$('page-pick').onchange = (ev) => irParaPagina(Number(ev.target.value) || 0);

// Arrastar o dedo para os lados troca de página. Só conta um gesto claramente
// horizontal, para não brigar com a rolagem nem com a barra de volume.
(function gestos() {
  const g = $('grid');
  let x0 = null, y0 = 0, t0 = 0, alvo = null;
  const ignorar = (n) => n && n.closest && n.closest('input, textarea, select, .media-vol-barra, .media-barra');
  g.addEventListener('touchstart', (ev) => {
    ultimoToque = Date.now();
    if (ev.touches.length !== 1 || ignorar(ev.target)) { x0 = null; return; }
    x0 = ev.touches[0].clientX; y0 = ev.touches[0].clientY; t0 = Date.now(); alvo = ev.target;
  }, { passive: true });
  g.addEventListener('touchend', (ev) => {
    if (x0 === null) return;
    const t = ev.changedTouches[0];
    const dx = t.clientX - x0, dy = t.clientY - y0;
    x0 = null;
    if (document.body.classList.contains('pc-desligado')) return;
    if (Math.abs(dx) < 60 || Math.abs(dx) < Math.abs(dy) * 1.5 || Date.now() - t0 > 900) return;
    // o toque que virou arrasto não pode também apertar o botão de baixo
    const bloquear = (e) => { e.stopPropagation(); e.preventDefault(); };
    if (alvo) {
      alvo.addEventListener('click', bloquear, { capture: true, once: true });
      setTimeout(() => alvo && alvo.removeEventListener('click', bloquear, { capture: true }), 400);
    }
    passarPagina(dx < 0 ? 1 : -1);
  }, { passive: true });
  // no computador, as setas fazem o mesmo
  document.addEventListener('keydown', (ev) => {
    if (view !== 'painel' || ignorar(ev.target)) return;
    if (ev.key === 'ArrowRight') passarPagina(1);
    if (ev.key === 'ArrowLeft') passarPagina(-1);
  });
  document.addEventListener('pointerdown', () => { ultimoToque = Date.now(); }, { passive: true });
})();

// No aplicativo a altura da linha vem da tela: as linhas ocupadas precisam
// caber no aparelho, senão o painel vira uma lista que rola.
function fitAppRow(grid) {
  const host = $('grid');
  if (!NO_APP) {
    // no navegador a linha é fixa: a página rola, como qualquer site
    host.style.removeProperty('--app-row');
    host.style.removeProperty('--app-scale');
    return;
  }
  const s = getComputedStyle(host);
  const gap = parseFloat(s.gap) || 8;
  const padY = (parseFloat(s.paddingTop) || 0) + (parseFloat(s.paddingBottom) || 0);
  // a altura que sobra de verdade: a barra de status do Android fica por cima,
  // e usar a janela inteira empurraria a primeira linha para fora da tela
  const topo = host.getBoundingClientRect().top;
  const disponivel = (window.visualViewport ? window.visualViewport.height : window.innerHeight);
  const altura = Math.max(120, disponivel - topo);
  // divide pelas linhas realmente ocupadas, não pela grade cheia: uma página
  // com 3 linhas numa grade de 6 deixaria metade da tela vazia
  const usadas = Math.max(1, ...[...host.querySelectorAll('.widget')].map(c => {
    const m = (c.style.gridRow || '').match(/^(\d+) \/ span (\d+)$/);
    return m ? Number(m[1]) - 1 + Number(m[2]) : 0;
  }));
  const util = altura - padY - gap * (usadas - 1);
  const linha = Math.max(20, util / usadas);
  host.style.setProperty('--app-row', linha.toFixed(2) + 'px');
  host.style.setProperty('--app-scale', Math.min(1.5, Math.max(0.6, linha / 52)).toFixed(3));
}

// ------------------------------------------------- páginas no painel
// As páginas que se passam com o dedo: as exibidas, menos a "PC desligado",
// que só aparece sozinha.
function paginasPassaveis() {
  return (layout.pages || []).map((p, i) => ({ p, i }))
    .filter(({ p }) => p.enabled !== false && !p.offline);
}

function paginaOffline() {
  return (layout.pages || []).find(p => p.offline && p.enabled !== false) || null;
}

// O computador do painel parou de mandar dados há mais tempo que o combinado?
// Mede pelo relógio do server: o do celular pode estar adiantado.
function pcSumiu() {
  if (!state) return false;
  const agents = state.agents || [];
  const alvo = pickedAgent ? agents.filter(a => a.id === pickedAgent) : agents;
  if (!alvo.length || alvo.some(a => a.online)) return false;
  const visto = Math.max(0, ...alvo.map(a => a.lastSeen || 0));
  const espera = Number((state.tela || {}).offlineSegundos ?? 60);
  return !visto || (state.agora - visto) >= espera;
}

let ultimoToque = Date.now();
const CHAVE_PAGINA = 'jarvis.pagina';

function irParaPagina(i, direcao) {
  const pages = layout.pages || [];
  if (i < 0 || i >= pages.length) return;
  viewPage = i;
  ultimoToque = Date.now();
  try { localStorage.setItem(CHAVE_PAGINA, pages[i].id || String(i)); } catch { }
  $('page-pick').value = String(i);
  renderPanel(true);
  if (direcao) {
    const g = $('grid');
    g.classList.remove('entra-direita', 'entra-esquerda');
    void g.offsetWidth;   // reinicia a animação
    g.classList.add(direcao > 0 ? 'entra-direita' : 'entra-esquerda');
  }
}

function passarPagina(passo) {
  const lista = paginasPassaveis();
  if (lista.length < 2) return;
  let pos = lista.findIndex(x => x.i === viewPage);
  if (pos < 0) pos = 0;
  // dá a volta: da última vai para a primeira, como no PhoneBox
  const prox = lista[(pos + passo + lista.length) % lista.length];
  irParaPagina(prox.i, passo);
}

// a página onde a pessoa deixou volta depois de recarregar
function restaurarPagina() {
  let salva = null;
  try { salva = localStorage.getItem(CHAVE_PAGINA); } catch { }
  const pages = layout.pages || [];
  const i = pages.findIndex(p => (p.id || '') === salva);
  const lista = paginasPassaveis();
  if (i >= 0 && lista.some(x => x.i === i)) viewPage = i;
  else if (lista.length && !lista.some(x => x.i === viewPage)) viewPage = lista[0].i;
}

// sem mexer na tela por um tempo, volta para a página inicial (se configurado)
function voltarSeOcioso() {
  const lista = paginasPassaveis();
  if (!lista.length || viewPage === lista[0].i) return;
  const page = (layout.pages || [])[viewPage] || {};
  const padrao = Number((state && state.tela && state.tela.voltarSegundos) || 0);
  const segundos = page.voltar === undefined || page.voltar === null ? padrao : Number(page.voltar);
  if (segundos > 0 && Date.now() - ultimoToque >= segundos * 1000) irParaPagina(lista[0].i, -1);
}

function renderPontos(cobrindo) {
  const box = $('pontos');
  if (!box) return;
  const lista = paginasPassaveis();
  const mostrar = !cobrindo && lista.length > 1 && ((state && state.tela) || {}).pontos !== 'nao';
  box.classList.toggle('hidden', !mostrar);
  if (!mostrar) return;
  const chave = lista.map(x => x.i).join(',') + '|' + viewPage;
  if (box.dataset.chave === chave) return;
  box.dataset.chave = chave;
  box.innerHTML = '';
  for (const { p, i } of lista) {
    const b = el('button', 'ponto' + (i === viewPage ? ' on' : ''));
    b.title = p.name || '';
    b.onclick = () => irParaPagina(i, i > viewPage ? 1 : -1);
    box.append(b);
  }
}

function renderPanel(force) {
  // a página "PC desligado" cobre o painel enquanto o computador não responde
  const offline = view === 'painel' && pcSumiu() ? paginaOffline() : null;
  const page = offline || (layout.pages || [])[viewPage];
  document.body.classList.toggle('pc-desligado', !!offline);
  renderPontos(!!offline);
  const widgets = (page && page.widgets) || [];
  const key = JSON.stringify(widgets) + '|' + pickedAgent + '|' + (offline ? 'off' : viewPage);
  if (force || key !== panelKey) {
    panelKey = key;
    const grid = gridOf(page);
    $('grid').style.gridTemplateColumns = `repeat(${grid.cols}, 1fr)`;
    $('grid').innerHTML = '';
    panelUpdates = widgets.map(w => mount($('grid'), w, ctx));
    fitAppRow(grid);
    requestAnimationFrame(() => fitAppRow(grid));
  }
  for (const update of panelUpdates) {
    try { update(); } catch { /* um widget com defeito não derruba a tela */ }
  }
  $('vazio').classList.toggle('hidden', ((state && state.agents) || []).length > 0);
}

// ---------------------------------------------------------------- editor
function currentPage() {
  if (!layout.pages || !layout.pages.length) {
    layout.pages = [{ id: 'home', name: 'Casa', orientation: 'landscape', widgets: [] }];
  }
  if (editPage >= layout.pages.length) editPage = 0;
  return layout.pages[editPage];
}

function markDirty() {
  dirty = true;
  aviso('alterações não salvas', true);
}

function renderPageList() {
  const box = $('page-list');
  box.innerHTML = '';
  (layout.pages || []).forEach((page, i) => {
    const item = el('div', 'ptab' + (i === editPage ? ' on' : ''));
    item.append(el('span', 'n', String(i + 1)));
    item.append(el('span', 'ico', orientationOf(page) === 'portrait' ? '▯' : '▭'));
    item.append(el('span', 'nome', page.name || `Página ${i + 1}`));
    if (page.offline) item.append(el('span', 'marca', '🌙'));
    item.append(el('span', 'conta', String((page.widgets || []).length)));
    item.classList.toggle('escondida', page.enabled === false);
    item.onclick = () => { editPage = i; editWidget = null; renderEditor(); };
    box.append(item);
  });
}

function specFor(widget) {
  if (!catalog) return null;
  // layouts antigos não gravavam o type: cai para o primeiro do mesmo desenho
  return catalog.widgets.find(s => s.type === widget.type)
    || catalog.widgets.find(s => s.primitive === widget.primitive)
    || null;
}

function renderCanvas() {
  const canvas = $('canvas');
  canvas.innerHTML = '';
  const page = currentPage();
  const grid = gridOf(page);
  const rows = Math.max(grid.rows, ...(page.widgets || []).map(w => (w.y || 0) + (w.h || 2)));
  canvas.style.gridTemplateColumns = `repeat(${grid.cols}, 1fr)`;
  canvas.style.gridTemplateRows = `repeat(${rows}, 52px)`;

  for (const widget of page.widgets || []) {
    const spec = specFor(widget);
    const slot = el('div', 'slot' + (editWidget === widget.id ? ' on' : ''));
    slot.style.gridColumn = `${(widget.x || 0) + 1} / span ${widget.w || 3}`;
    slot.style.gridRow = `${(widget.y || 0) + 1} / span ${widget.h || 2}`;
    slot.append(el('div', 'ico', (spec && spec.icon) || '🔹'));
    slot.append(el('div', 'nm', widget.title || (spec && spec.name) || widget.type));
    const grip = el('div', 'grip');
    slot.append(grip);
    makeDraggable(slot, widget.id, grip, canvas);
    canvas.append(slot);
  }
}

// ---- arrastar e redimensionar ------------------------------------------
function cellSize(host) {
  const s = getComputedStyle(host);
  const gap = parseFloat(s.gap) || 8;
  const padX = parseFloat(s.paddingLeft) || 0;
  const rowH = parseFloat(s.gridAutoRows) || 52;
  const n = s.gridTemplateColumns.split(' ').filter(Boolean).length || gridOf(currentPage()).cols;
  const usable = host.clientWidth - padX * 2;
  return { cw: (usable - gap * (n - 1)) / n + gap, ch: rowH + gap, cols: n };
}

function occupied(page, skipId) {
  const taken = new Set();
  for (const w of page.widgets || []) {
    if (w.id === skipId) continue;
    for (let x = w.x; x < w.x + w.w; x++) {
      for (let y = w.y; y < w.y + w.h; y++) taken.add(`${x},${y}`);
    }
  }
  return taken;
}

function fits(page, widget, x, y, w, h, limit) {
  const max = limit || gridOf(page).cols;
  if (x < 0 || y < 0 || x + w > max) return false;
  const taken = occupied(page, widget.id);
  for (let i = x; i < x + w; i++) {
    for (let j = y; j < y + h; j++) if (taken.has(`${i},${j}`)) return false;
  }
  return true;
}

// O arrasto escuta no documento, não no elemento: o container é redesenhado
// durante a edição, e um listener preso a ele morreria junto. O widget é
// procurado pelo id a cada uso, porque o objeto do layout é trocado quando o
// estado chega do server. Serve ao canvas e à prévia: muda só o container.
function makeDraggable(node, widgetId, grip, host) {
  const find = () => (currentPage().widgets || []).find(w => w.id === widgetId);

  const begin = (ev, mode) => {
    ev.preventDefault();
    ev.stopPropagation();
    const widget = find();
    if (!widget) return;
    const startX = ev.clientX, startY = ev.clientY;
    const base = { x: widget.x || 0, y: widget.y || 0, w: widget.w || 3, h: widget.h || 2 };
    const limit = cellSize(host).cols;
    let target = null;
    let moved = false;

    node.classList.add('dragging');
    const ghost = el('div', 'ghost-slot');
    ghost.style.gridColumn = `${base.x + 1} / span ${base.w}`;
    ghost.style.gridRow = `${base.y + 1} / span ${base.h}`;
    host.append(ghost);

    const move = (e) => {
      const { cw, ch } = cellSize(host);
      const dx = Math.round((e.clientX - startX) / cw);
      const dy = Math.round((e.clientY - startY) / ch);
      if (dx || dy) moved = true;
      const next = mode === 'move'
        ? { x: Math.max(0, Math.min(limit - base.w, base.x + dx)),
            y: Math.max(0, base.y + dy), w: base.w, h: base.h }
        : { x: base.x, y: base.y,
            w: Math.max(1, Math.min(limit - base.x, base.w + dx)),
            h: Math.max(1, base.h + dy) };
      // só aceita o alvo quando ele cabe: nunca solta um widget sobre outro
      if (fits(currentPage(), { id: widgetId }, next.x, next.y, next.w, next.h, limit)) {
        target = next;
        ghost.style.gridColumn = `${next.x + 1} / span ${next.w}`;
        ghost.style.gridRow = `${next.y + 1} / span ${next.h}`;
      }
    };

    const end = () => {
      document.removeEventListener('pointermove', move);
      document.removeEventListener('pointerup', end);
      document.removeEventListener('pointercancel', end);
      node.classList.remove('dragging');
      ghost.remove();
      const changed = target && (target.x !== base.x || target.y !== base.y
        || target.w !== base.w || target.h !== base.h);
      if (changed) {
        const live = find();   // o objeto pode ter sido trocado durante o arrasto
        if (live) Object.assign(live, target);
        markDirty();
        editWidget = widgetId;
        redrawEditor();
      } else if (!moved) {
        editWidget = widgetId;   // clique parado abre as opções
        redrawEditor();
      }
    };

    document.addEventListener('pointermove', move);
    document.addEventListener('pointerup', end);
    document.addEventListener('pointercancel', end);
  };

  node.addEventListener('pointerdown', (ev) => begin(ev, 'move'));
  if (grip) grip.addEventListener('pointerdown', (ev) => begin(ev, 'resize'));
}

function redrawEditor() {
  if (editMode === 'preview') renderPreview(); else renderCanvas();
  renderInspector();
}

// ---- inspetor -----------------------------------------------------------
function renderInspector() {
  const box = $('inspector');
  box.innerHTML = '';
  box.append(el('h3', null, 'Widget'));
  const page = currentPage();
  const widget = (page.widgets || []).find(w => w.id === editWidget);
  if (!widget) {
    const p = el('p', 'hint', 'Clique num widget para editá-lo, ou adicione um da lista.');
    p.style.color = 'var(--muted)';
    box.append(p);
    return;
  }
  const spec = specFor(widget);
  if (spec && spec.desc) {
    const d = el('p', 'hint', spec.desc);
    d.style.color = 'var(--muted)';
    box.append(d);
  }

  box.append(campo('Título', 'text', widget.title, (v) => {
    widget.title = v; markDirty(); renderCanvas();
  }));

  for (const opcao of (spec && spec.options) || []) {
    widget.options = widget.options || {};
    box.append(campo(opcao.label, opcao.type, widget.options[opcao.key], (v) => {
      widget.options[opcao.key] = v;
      markDirty();
      // reconstrói para o texto ser remedido com a escala nova
      if (editMode === 'preview') { previewKey = ''; renderPreview(); } else renderCanvas();
    }, opcao));
  }

  const linha = el('div', 'linha');
  const dup = el('button', 'btn ghost sm', 'Duplicar');
  dup.onclick = () => {
    const copia = JSON.parse(JSON.stringify(widget));
    copia.id = nextId();
    Object.assign(copia, findSpot(page, copia.w, copia.h));
    page.widgets.push(copia);
    editWidget = copia.id;
    markDirty(); redrawEditor(); renderPageList();
  };
  const del = el('button', 'btn danger sm', 'Remover');
  del.onclick = () => {
    page.widgets = page.widgets.filter(w => w.id !== widget.id);
    editWidget = null;
    markDirty();
    previewKey = '';
    redrawEditor(); renderPageList();
  };
  linha.append(dup, del);
  box.append(linha);
}

function campo(rotulo, tipo, valor, aoMudar, opcao) {
  // campos que leem o Home Assistant: escolher numa lista evita errar o nome
  if (tipo === 'ha-entity' || tipo === 'ha-lista') {
    return campoHa(rotulo, tipo, valor, aoMudar, opcao);
  }
  if (tipo === 'escala') return campoEscala(rotulo, valor, aoMudar, opcao);
  if (tipo === 'pasta') return campoPasta(rotulo, valor, aoMudar, opcao);
  if (tipo === 'album') {
    // um campo de texto comum, mais a situação da última leitura do álbum
    const wrap = campo(rotulo, 'text', valor, aoMudar, { ...opcao, help: '' });
    const input = wrap.querySelector('input');
    input.placeholder = 'https://photos.app.goo.gl/...';
    const a = (state && state.server && state.server.album) || {};
    let situacao = '';
    if (a.erro) situacao = `⚠️ ${a.erro}`;
    else if (a.link) situacao = `${a.fotos} foto(s) do álbum guardada(s) no server.`;
    if (situacao) wrap.append(el('div', 'dim small', situacao));
    if (opcao && opcao.help) wrap.append(el('div', 'ajuda', opcao.help));
    return wrap;
  }
  const wrap = el('div', 'campo-linha' + (tipo === 'bool' ? ' check' : ''));
  let input;
  if (tipo === 'textarea') {
    input = document.createElement('textarea');
    input.value = valor || '';
  } else if (tipo === 'select') {
    input = document.createElement('select');
    for (const [v, texto] of (opcao && opcao.choices) || []) input.append(new Option(texto, v));
    input.value = valor ?? '';
  } else if (tipo === 'bool') {
    input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = !!valor;
  } else {
    input = document.createElement('input');
    input.type = tipo === 'number' ? 'number' : tipo === 'password' ? 'password'
      : tipo === 'color' ? 'color' : 'text';
    input.value = valor ?? '';
  }
  const tag = el('label', null, rotulo);
  if (tipo === 'bool') wrap.append(input, tag); else wrap.append(tag, input);
  if (opcao && opcao.help) wrap.append(el('div', 'ajuda', opcao.help));
  const ler = () => tipo === 'bool' ? input.checked
    : tipo === 'number' ? Number(input.value) : input.value;
  input.addEventListener('change', () => aoMudar(ler()));
  if (tipo !== 'bool' && tipo !== 'select') input.addEventListener('input', () => aoMudar(ler()));
  return wrap;
}

// Controle deslizante de tamanho, como o do Home Assistant: arrasta e vê o
// resultado na hora, com um botão para voltar ao padrão.
function campoEscala(rotulo, valor, aoMudar, opcao) {
  const padrao = opcao.default ?? 100;
  const atual = typeof valor === 'number' ? valor : padrao;
  const wrap = el('div', 'campo-linha escala-linha');

  const topo = el('div', 'escala-topo');
  topo.append(el('label', null, rotulo));
  const numero = el('span', 'escala-num', atual === padrao ? 'padrão' : atual + '%');
  topo.append(numero);
  wrap.append(topo);

  const linha = el('div', 'linha');
  const faixa = document.createElement('input');
  faixa.type = 'range';
  faixa.min = String(opcao.min ?? 40);
  faixa.max = String(opcao.max ?? 220);
  faixa.step = String(opcao.step ?? 5);
  faixa.value = String(atual);
  faixa.className = 'escala-faixa';

  const voltar = el('button', 'btn ghost sm', 'Padrão');
  const mostrar = (v) => {
    numero.textContent = Number(v) === padrao ? 'padrão' : v + '%';
    voltar.classList.toggle('hidden', Number(v) === padrao);
  };
  mostrar(atual);

  faixa.addEventListener('input', () => { mostrar(faixa.value); aoMudar(Number(faixa.value)); });
  voltar.onclick = () => { faixa.value = String(padrao); mostrar(padrao); aoMudar(padrao); };

  linha.append(faixa, voltar);
  wrap.append(linha);
  if (opcao.help) wrap.append(el('div', 'ajuda', opcao.help));
  return wrap;
}

// Pasta do porta-retrato: digitada, ou escolhida entre as que o agent achou
// no PC (Imagens, OneDrive, Google Drive). O caminho é do computador, não do
// server: é o agent quem lê as fotos.
function campoPasta(rotulo, valor, aoMudar, opcao) {
  const wrap = el('div', 'campo-linha');
  wrap.append(el('label', null, rotulo));
  const input = document.createElement('input');
  input.type = 'text';
  input.placeholder = 'C:\\Users\\voce\\OneDrive\\Imagens';
  input.value = valor || '';
  input.addEventListener('input', () => aoMudar(input.value));
  wrap.append(input);

  const sugestoes = el('div', 'pastas-sugeridas');
  const vistas = new Set();
  for (const a of (state && state.agents) || []) {
    for (const p of a.pastasFotos || []) {
      if (vistas.has(p.caminho)) continue;
      vistas.add(p.caminho);
      const b = el('button', 'btn ghost sm pasta-sugerida');
      b.type = 'button';
      b.append(el('b', null, p.nome || p.caminho),
        el('span', 'dim', ` ${p.fotos >= 5000 ? '5000+' : p.fotos} foto(s)`));
      b.title = p.caminho;
      b.onclick = () => { input.value = p.caminho; aoMudar(p.caminho); };
      sugestoes.append(b);
    }
  }
  if (sugestoes.children.length) {
    wrap.append(el('div', 'dim small', 'Achadas no computador — toque para usar:'), sugestoes);
  }
  const noServer = ((state && state.server && state.server.fotos) || []).length;
  wrap.append(el('div', 'dim small', `${noServer} foto(s) guardada(s) no server agora.`));
  if (opcao && opcao.help) wrap.append(el('div', 'ajuda', opcao.help));
  return wrap;
}

// Lê as entidades do Home Assistant e deixa escolher: uma lista para o clima,
// caixas de seleção para as agendas. Digitar "weather.forecast_home" à mão é
// o tipo de coisa que dá errado por um caractere.
function campoHa(rotulo, tipo, valor, aoMudar, opcao) {
  const wrap = el('div', 'campo-linha');
  wrap.append(el('label', null, rotulo));
  const caixa = el('div');
  caixa.append(el('div', 'dim small', 'lendo o Home Assistant…'));
  wrap.append(caixa);
  if (opcao && opcao.help) wrap.append(el('div', 'ajuda', opcao.help));

  api('/api/panel/ha/escolhas?prefix=' + encodeURIComponent(opcao.prefix || ''))
    .then((res) => {
      const itens = res.itens || [];
      caixa.innerHTML = '';
      if (!itens.length) {
        caixa.append(el('div', 'dim small',
          'nada encontrado — configure o Home Assistant acima e salve'));
        return;
      }
      if (tipo === 'ha-entity') {
        const sel = document.createElement('select');
        sel.append(new Option('(nenhum)', ''));
        for (const i of itens) sel.append(new Option(`${i.nome}  ·  ${i.id}`, i.id));
        sel.value = valor || '';
        sel.addEventListener('change', () => aoMudar(sel.value));
        caixa.append(sel);
        return;
      }
      // ha-lista: várias, guardadas uma por linha
      const marcados = new Set(String(valor || '').split('\n').map(s => s.trim()).filter(Boolean));
      const lista = el('div', 'escolhas');
      for (const i of itens) {
        const linha = el('label', 'escolha');
        const chk = document.createElement('input');
        chk.type = 'checkbox';
        chk.checked = marcados.has(i.id);
        chk.addEventListener('change', () => {
          if (chk.checked) marcados.add(i.id); else marcados.delete(i.id);
          aoMudar([...marcados].join('\n'));
        });
        linha.append(chk, el('span', null, i.nome));
        lista.append(linha);
      }
      caixa.append(lista);
    })
    .catch(() => {
      caixa.innerHTML = '';
      caixa.append(el('div', 'dim small', 'não consegui ler o Home Assistant'));
    });
  return wrap;
}

function nextId() {
  const usados = new Set((layout.pages || []).flatMap(p => (p.widgets || []).map(w => w.id)));
  let n = 1;
  while (usados.has(`w-${n}`)) n++;
  return `w-${n}`;
}

function findSpot(page, w, h) {
  const limit = gridOf(page).cols;
  for (let y = 0; y < 80; y++) {
    for (let x = 0; x <= limit - w; x++) {
      if (fits(page, { id: null }, x, y, w, h)) return { x, y };
    }
  }
  return { x: 0, y: 0 };
}

// ---- catálogo -----------------------------------------------------------
function renderCatalogo(filtro) {
  const box = $('catalogo');
  box.innerHTML = '';
  if (!catalog) return;
  const termo = (filtro || '').trim().toLowerCase();
  for (const categoria of catalog.categories) {
    const itens = catalog.widgets.filter(w => w.category === categoria && (!termo ||
      w.name.toLowerCase().includes(termo) || w.desc.toLowerCase().includes(termo)));
    if (!itens.length) continue;
    box.append(el('div', 'cat-head', categoria));
    for (const spec of itens) {
      const item = el('div', 'cat-item');
      item.append(el('div', 'ico', spec.icon || '🔹'));
      const texto = el('div');
      texto.append(el('div', 'nm', spec.name), el('div', 'ds', spec.desc));
      item.append(texto);
      item.onclick = () => addWidget(spec.type);
      box.append(item);
    }
  }
  if (!box.children.length) box.append(el('div', 'dim small', 'nada encontrado'));
}

async function addWidget(type) {
  const page = currentPage();
  const widget = await post('/api/panel/widget/new', { type });
  widget.id = nextId();
  Object.assign(widget, findSpot(page, widget.w, widget.h));
  page.widgets = page.widgets || [];
  page.widgets.push(widget);
  editWidget = widget.id;
  markDirty();
  previewKey = '';
  redrawEditor();
  renderPageList();
}

$('widget-search').addEventListener('input', (ev) => renderCatalogo(ev.target.value));

// ---- prévia -------------------------------------------------------------
let previewUpdates = [];
let previewKey = '';

// A altura da linha sai da tela, não de um número fixo: as linhas da orientação
// têm de caber na altura do aparelho, para a prévia mostrar a proporção real.
function fitPreviewRow(grid) {
  const tela = document.querySelector('.phone-screen');
  const host = $('preview');
  const s = getComputedStyle(host);
  const gap = parseFloat(s.gap) || 7;
  const padY = (parseFloat(s.paddingTop) || 0) + (parseFloat(s.paddingBottom) || 0);
  const util = tela.clientHeight - padY - gap * (grid.rows - 1);
  const linha = Math.max(16, util / grid.rows);
  host.style.setProperty('--preview-row', linha.toFixed(2) + 'px');
  host.style.setProperty('--preview-scale', (linha / 52).toFixed(3));
}

// A prévia é editável: os mesmos cartões do painel, arrastáveis.
function renderPreview() {
  if (editMode !== 'preview') return;
  const page = currentPage();
  const grid = gridOf(page);
  const host = $('preview');
  // a seleção não entra na chave: destacar um widget não pode reconstruir a
  // prévia, senão o arrasto perde o elemento no meio do caminho
  const key = JSON.stringify(page.widgets) + '|' + pickedAgent + '|' + orientationOf(page);

  $('phone').classList.toggle('deitado', orientationOf(page) === 'landscape');

  if (key !== previewKey) {
    previewKey = key;
    host.innerHTML = '';
    const usadas = Math.max(grid.rows, ...(page.widgets || []).map(w => (w.y || 0) + (w.h || 2)));
    host.style.gridTemplateColumns = `repeat(${grid.cols}, 1fr)`;
    host.style.gridTemplateRows = `repeat(${usadas}, var(--preview-row))`;
    fitPreviewRow(grid);
    previewUpdates = (page.widgets || []).map(w => {
      const update = mount(host, w, ctx);
      // achado pelo id: lastElementChild não serve, porque a alça que anexamos
      // entra na contagem de filhos
      const card = host.querySelector(`.widget[data-id="${w.id}"]`);
      if (!card) return update;
      card.classList.add('editable');
      const grip = el('div', 'grip');
      card.append(grip);
      makeDraggable(card, w.id, grip, host);
      return update;
    });
  }
  for (const update of previewUpdates) {
    try { update(); } catch { /* ignora */ }
  }
  // o destaque e as escalas são aplicados por fora, sem redesenhar nada
  for (const card of host.querySelectorAll('.widget[data-id]')) {
    card.classList.toggle('on', card.dataset.id === editWidget);
    const w = (page.widgets || []).find(x => x.id === card.dataset.id);
    if (w) aplicarEscalas(card, w);
  }
}

for (const aba of document.querySelectorAll('.aba')) {
  aba.onclick = () => {
    editMode = aba.dataset.mode;
    for (const t of document.querySelectorAll('.aba')) t.classList.toggle('on', t === aba);
    $('mode-layout').classList.toggle('hidden', editMode !== 'layout');
    $('mode-preview').classList.toggle('hidden', editMode !== 'preview');
    previewKey = '';
    renderPreview();
  };
}

function renderEditor() {
  renderPageList();
  const page = currentPage();
  $('page-name').value = page.name || '';
  $('page-exibida').checked = page.enabled !== false;
  $('page-offline').checked = !!page.offline;
  $('page-voltar').value = page.voltar === undefined || page.voltar === null ? '' : String(page.voltar);
  $('btn-inicial').disabled = editPage === 0;
  $('orientation-pick').value = orientationOf(page);
  renderCanvas();
  renderInspector();
  renderCatalogo($('widget-search').value);
  previewKey = '';
  renderPreview();
}

$('page-exibida').onchange = (ev) => {
  currentPage().enabled = ev.target.checked;
  markDirty();
  renderPageList();
};

// só uma página pode ser a "PC desligado": marcar esta desmarca as outras
$('page-offline').onchange = (ev) => {
  for (const p of layout.pages || []) delete p.offline;
  if (ev.target.checked) currentPage().offline = true;
  markDirty();
  renderPageList();
};

$('page-voltar').onchange = (ev) => {
  const v = ev.target.value;
  if (v === '') delete currentPage().voltar; else currentPage().voltar = Number(v);
  markDirty();
};

// a primeira da lista é a inicial: é para ela que o painel volta
$('btn-inicial').onclick = () => {
  const [page] = layout.pages.splice(editPage, 1);
  layout.pages.unshift(page);
  editPage = 0;
  markDirty();
  renderEditor();
};

$('page-name').addEventListener('input', (ev) => {
  currentPage().name = ev.target.value;
  markDirty();
  renderPageList();
});

// Ao virar a tela, os widgets são reencaixados na grade nova.
$('orientation-pick').onchange = (ev) => {
  const page = currentPage();
  page.orientation = ev.target.value;
  reflow(page);
  markDirty();
  renderEditor();
};

$('btn-encaixar').onclick = () => {
  reflow(currentPage());
  markDirty();
  renderEditor();
};

// Encaixa os widgets na grade atual. Mantém a ordem de leitura; se não couber,
// encolhe todos na mesma proporção; se sobrar, estica os de baixo.
function reflow(page) {
  const { cols: limit, rows } = gridOf(page);
  const ordenados = [...(page.widgets || [])].sort((a, b) => (a.y - b.y) || (a.x - b.x));
  for (const w of ordenados) { w.w0 = w.w0 ?? w.w; w.h0 = w.h0 ?? w.h; }

  const tentar = (escala) => {
    const postos = [];
    for (const w of ordenados) {
      const largura = Math.max(1, Math.min(limit, Math.round((w.w0 ?? 3) * escala)));
      const altura = Math.max(1, Math.min(rows, Math.round((w.h0 ?? 2) * escala)));
      const spot = findSpotAmong(postos, largura, altura, limit);
      postos.push({ id: w.id, x: spot.x, y: spot.y, w: largura, h: altura });
    }
    return { postos, fundo: Math.max(0, ...postos.map(p => p.y + p.h)) };
  };

  let melhor = null;
  for (let escala = 1; escala >= 0.3; escala -= 0.05) {
    const r = tentar(escala);
    melhor = r;
    if (r.fundo <= rows) break;
  }

  const folga = rows - melhor.fundo;
  if (folga > 0 && melhor.postos.length) {
    const fundo = melhor.fundo;
    for (const p of melhor.postos) if (p.y + p.h === fundo) p.h += folga;
  }
  for (const p of melhor.postos) {
    Object.assign(ordenados.find(x => x.id === p.id), { x: p.x, y: p.y, w: p.w, h: p.h });
  }
}

function colide(postos, r) {
  return postos.some(o => r.x < o.x + o.w && r.x + r.w > o.x
    && r.y < o.y + o.h && r.y + r.h > o.y);
}

function findSpotAmong(postos, w, h, limit) {
  for (let y = 0; y < 80; y++) {
    for (let x = 0; x <= limit - w; x++) {
      if (!colide(postos, { x, y, w, h })) return { x, y };
    }
  }
  return { x: 0, y: 0 };
}

// Nova página começa pela escolha de um modelo: a folha em branco afasta.
$('btn-nova-pagina').onclick = () => {
  const card = $('modelos-card');
  card.classList.remove('hidden');
  const box = $('modelos');
  box.innerHTML = '';
  for (const t of (catalog && catalog.templates) || []) {
    const b = el('button', 'modelo');
    b.append(el('div', 'ico', t.icon || '▢'));
    b.append(el('div', 'nm', t.name));
    b.append(el('div', 'ds', t.desc));
    b.onclick = () => criarPagina(t.id);
    box.append(b);
  }
  card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
};

$('btn-cancelar-modelo').onclick = () => $('modelos-card').classList.add('hidden');

async function criarPagina(templateId) {
  const pagina = await post('/api/panel/page/new', { template: templateId });
  const nomes = new Set((layout.pages || []).map(p => p.name));
  if (nomes.has(pagina.name)) pagina.name = `${pagina.name} ${(layout.pages || []).length + 1}`;
  layout.pages.push(pagina);
  editPage = layout.pages.length - 1;
  editWidget = null;
  $('modelos-card').classList.add('hidden');
  markDirty();
  renderEditor();
}

$('btn-excluir-pagina').onclick = () => {
  if ((layout.pages || []).length <= 1) return;
  layout.pages.splice(editPage, 1);
  editPage = Math.max(0, editPage - 1);
  editWidget = null;
  markDirty();
  renderEditor();
};

// ---------------------------------------------------------------- agents
function renderAgents() {
  const box = $('agent-cards');
  box.innerHTML = '';
  for (const agent of (state && state.agents) || []) {
    const card = el('div', 'pc-card');
    const head = el('h4');
    head.append(el('span', 'dot' + (agent.online ? ' on' : '')), document.createTextNode(agent.name));
    card.append(head);
    card.append(el('div', 'dim small', `${agent.os || ''} ${agent.arch || ''}`.trim()));
    card.append(el('div', 'dim small', agent.online ? 'online agora'
      : agent.lastSeen ? 'visto há pouco' : 'nunca conectou'));
    const caps = el('div', 'caps');
    for (const cap of agent.capabilities || []) caps.append(el('span', 'cap', cap));
    card.append(caps);
    box.append(card);
  }
  if (!box.children.length) box.append(el('div', 'dim', 'Nenhum computador conectado ainda.'));
  if (state && state.agentKey) $('agent-key').value = state.agentKey;
  loadPedidos();
}

// Computadores que acharam o painel na rede e esperam permissão.
async function loadPedidos() {
  try {
    const res = await api('/api/panel/pedidos');
    const lista = res.pedidos || [];
    $('pedidos-card').classList.toggle('hidden', !lista.length);
    const box = $('pedidos');
    box.innerHTML = '';
    for (const p of lista) {
      const row = el('div', 'row');
      const esq = el('span', 'label');
      esq.append(document.createTextNode(p.name));
      if (p.os) esq.append(el('span', 'dim small', '  ' + p.os));
      const btns = el('div', 'btns');
      const sim = el('button', 'btn primary sm', 'Aprovar');
      sim.onclick = async () => {
        sim.disabled = true;
        await post('/api/panel/pedido/aprovar', { id: p.id });
        loadPedidos();
      };
      const nao = el('button', 'btn danger sm', 'Recusar');
      nao.onclick = async () => {
        nao.disabled = true;
        await post('/api/panel/pedido/recusar', { id: p.id });
        loadPedidos();
      };
      btns.append(sim, nao);
      row.append(esq, btns);
      box.append(row);
    }
  } catch { /* sem pedidos é o caso normal */ }
}

$('btn-copiar-chave').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('agent-key').value);
    $('btn-copiar-chave').textContent = 'Copiado';
    setTimeout(() => { $('btn-copiar-chave').textContent = 'Copiar chave'; }, 1500);
  } catch { /* sem permissão de área de transferência */ }
};

function renderPills() {
  const agents = (state && state.agents) || [];
  const online = agents.filter(a => a.online).length;
  const pa = $('pill-agents');
  pa.querySelector('.dot').className = 'dot ' + (online ? 'on' : 'off');
  pa.querySelector('span:last-child').textContent = online
    ? `${online} computador${online > 1 ? 'es' : ''}`
    : agents.length ? 'nenhum online' : 'nenhum computador';

  const ph = $('pill-ha');
  const ok = state && state.haReady;
  ph.querySelector('.dot').className = 'dot ' + (ok ? 'on' : 'off');
  ph.querySelector('span:last-child').textContent = ok ? 'Home Assistant' : 'HA não configurado';
}

// ---------------------------------------------------------------- celulares
let pairTimer = null;

$('btn-parear').onclick = async () => {
  try {
    const res = await post('/api/panel/pair/start', {});
    $('pair-box').classList.remove('hidden');
    $('pair-link').value = res.link;
    drawQr($('qr'), res.link);
    let resta = 300;
    clearInterval(pairTimer);
    pairTimer = setInterval(() => {
      resta--;
      $('pair-ttl').textContent = `${Math.floor(resta / 60)}:${String(resta % 60).padStart(2, '0')}`;
      if (resta <= 0) { clearInterval(pairTimer); $('pair-box').classList.add('hidden'); }
      if (resta % 3 === 0) loadPhones();
    }, 1000);
  } catch (ex) {
    aviso(String(ex.message || ex), true);
  }
};

async function loadPhones() {
  try {
    const res = await api('/api/panel/phones');
    const box = $('phone-list');
    box.innerHTML = '';
    for (const phone of res.phones || []) {
      const row = el('div', 'row');
      row.append(el('span', 'label', phone.name));
      const del = el('button', 'btn danger sm', 'Remover');
      del.onclick = async () => { await post('/api/panel/phone/remove', { id: phone.id }); loadPhones(); };
      row.append(del);
      box.append(row);
    }
    if (!box.children.length) box.append(el('div', 'dim small', 'nenhum celular pareado'));

    const info = $('app-info');
    info.innerHTML = '';
    const app = res.app || {};
    if (app.available) {
      const linha = el('div', 'row');
      linha.append(el('span', 'label', `versão ${app.versionName} (código ${app.versionCode})`));
      linha.append(el('span', 'value', `${(app.size / 1048576).toFixed(1)} MB`));
      info.append(linha);
    } else {
      info.append(el('div', 'dim small', 'nenhum APK publicado ainda'));
    }
    if (res.apkDir) $('apk-dir').value = res.apkDir;
  } catch { /* o painel continua utilizável sem isso */ }
}

// ---------------------------------------------------------------- geral
async function loadSettings() {
  const res = await api('/api/panel/settings');
  settingsValues = { ...res.values };
  const box = $('settings');
  box.innerHTML = '';
  for (const secao of res.sections) {
    const card = el('div', 'card');
    card.append(el('h3', null, `${secao.icon || ''} ${secao.name}`.trim()));
    for (const f of secao.fields) {
      card.append(campo(f.label, f.type, settingsValues[f.key],
        (v) => { settingsValues[f.key] = v; }, f));
    }
    box.append(card);
  }
}

async function salvarSettings() {
  try {
    const res = await post('/api/panel/settings', { values: settingsValues });
    aviso(res.restartNeeded ? 'salvo — reinicie o container'
      : `salvo (${res.changed.length} campo(s))`);
    loadSettings();
  } catch (ex) {
    aviso(String(ex.message || ex), true);
  }
}

// ---------------------------------------------------------------- avançado
function renderAvancado() {
  const box = $('info');
  box.innerHTML = '';
  const linhas = [
    ['Computadores', String(((state && state.agents) || []).length)],
    ['Páginas', String((layout.pages || []).length)],
    ['Widgets no catálogo', String(catalog ? catalog.widgets.length : 0)],
    ['Home Assistant', (state && state.haReady) ? 'configurado' : 'não configurado'],
    ['Atualização a cada', `${state ? state.intervalSeconds : '?'} s`],
  ];
  for (const [k, v] of linhas) {
    const row = el('div', 'row');
    row.append(el('span', 'label', k), el('span', 'value', v));
    box.append(row);
  }
  $('json').value = JSON.stringify(layout, null, 2);
  $('json-erro').textContent = '';
}

$('btn-aplicar-json').onclick = () => {
  try {
    const novo = JSON.parse($('json').value);
    if (!Array.isArray(novo.pages)) throw new Error('falta a lista "pages"');
    layout = novo;
    markDirty();
    $('json-erro').textContent = '';
    aviso('aplicado — use Salvar para gravar');
  } catch (ex) {
    $('json-erro').textContent = String(ex.message || ex);
  }
};

$('btn-baixar-json').onclick = () => {
  const blob = new Blob([JSON.stringify(layout, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'layout.json';
  a.click();
  URL.revokeObjectURL(a.href);
};

// ---------------------------------------------------------------- ciclo
async function loadHa() {
  // só busca o que algum widget realmente pede, para não varrer o HA inteiro
  const querem = new Set();
  for (const page of layout.pages || []) {
    for (const w of page.widgets || []) {
      const o = w.options || {};
      for (const chave of ['entity', 'entities']) {
        for (const id of String(o[chave] || '').split('\n').map(s => s.trim()).filter(Boolean)) {
          querem.add(id);
        }
      }
    }
  }
  if (!querem.size) return;
  try {
    const prefixos = [...new Set([...querem].map(id => id.split('.')[0] + '.'))];
    const res = await api('/api/panel/ha/states?' +
      prefixos.map(p => 'prefix=' + encodeURIComponent(p)).join('&'));
    haStates = new Map((res.states || []).map(s => [s.entity_id, s]));
  } catch { /* o HA pode estar fora: os widgets mostram travessão */ }
}

async function tick() {
  try {
    const next = await api('/api/panel/state');
    state = next;
    document.title = next.title;
    $('nome-painel').textContent = next.title;
    // o layout do server entra quando não há nada por salvar, inclusive no
    // editor: assim uma aba aberta há horas não fica com a versão velha (e não
    // a grava por cima depois). Com mudanças por salvar, ou no meio de um
    // arrasto, fica como está.
    const arrastando = !!document.querySelector('.dragging');
    if (!dirty && !arrastando && next.layoutVersao !== versaoBase) {
      const antes = JSON.stringify(layout);
      const primeira = !layout.pages || !layout.pages.length;
      layout = next.layout;
      versaoBase = next.layoutVersao;
      if (JSON.stringify(layout) !== antes) {
        panelKey = '';
        if (view === 'paginas') {
          editPage = Math.min(editPage, Math.max(0, layout.pages.length - 1));
          renderEditor();
        }
        if (primeira) restaurarPagina();
        // a página aberta foi escondida ou virou "PC desligado": vai para a primeira
        const lista = paginasPassaveis();
        if (lista.length && !lista.some(x => x.i === viewPage)) viewPage = lista[0].i;
      }
    }
    if (view === 'painel') voltarSeOcioso();
    montarMicFlutuante();
    configurarPalavra(next.voz);
    mostrarAvisos(next.avisos);
    const mic = document.getElementById('mic-flutuante');
    if (mic) mic.classList.toggle('hidden', !(next.voz && next.voz.botao) || view !== 'painel');
    renderPills();
    fillPicks();
    if (view === 'painel') renderPanel(false);
    if (view === 'paginas') renderPreview();
    if (view === 'agents') renderAgents();
    semConexao(false);
  } catch {
    const pa = $('pill-agents');
    pa.querySelector('.dot').className = 'dot off';
    pa.querySelector('span:last-child').textContent = 'sem conexão';
    semConexao(true);
  }
}

// No aplicativo não há barra de estado para mostrar a falha. Sem um aviso, a
// tela só congela e parece defeito — quando é o server que ainda não subiu.
let avisoQueda = null;
function semConexao(perdeu) {
  if (!NO_APP) return;
  if (!perdeu) {
    if (avisoQueda) { avisoQueda.remove(); avisoQueda = null; }
    return;
  }
  if (avisoQueda) return;
  avisoQueda = el('div', 'sem-conexao');
  avisoQueda.append(el('div', 'sem-conexao-tit', 'Sem conexão com o painel'));
  avisoQueda.append(el('div', 'sem-conexao-sub',
    'Tentando de novo… os dados continuam na tela até o server voltar.'));
  document.body.append(avisoQueda);
}

// a tela muda de tamanho ao girar o aparelho: as linhas recalculam junto
window.addEventListener('resize', () => {
  if (view === 'paginas' && editMode === 'preview') fitPreviewRow(gridOf(currentPage()));
  if (view === 'painel') fitAppRow(gridOf(pageAtual()));
});

// ======================================================= primeira execução
// Três passos: nome e senha, casa, e um modelo de página. Tudo é opcional —
// quem quiser pode pular e configurar depois.
let setupPasso = 1;
let setupModelo = 'essencial';

function mostrarSetup() {
  $('setup').classList.remove('hidden');
  const box = $('setup-modelos');
  box.innerHTML = '';
  for (const t of (catalog && catalog.templates) || []) {
    const b = el('button', 'modelo' + (t.id === setupModelo ? ' on' : ''));
    b.append(el('div', 'ico', t.icon || '▢'));
    b.append(el('div', 'nm', t.name));
    b.append(el('div', 'ds', t.desc));
    b.onclick = () => {
      setupModelo = t.id;
      for (const outro of box.children) outro.classList.remove('on');
      b.classList.add('on');
    };
    box.append(b);
  }
  irParaPasso(1);
}

function irParaPasso(n) {
  setupPasso = n;
  for (const p of document.querySelectorAll('.passo')) {
    const i = Number(p.dataset.passo);
    p.classList.toggle('on', i === n);
    p.classList.toggle('feito', i < n);
  }
  for (const c of document.querySelectorAll('.setup-conteudo')) {
    c.classList.toggle('hidden', Number(c.dataset.passo) !== n);
  }
  $('setup-voltar').classList.toggle('hidden', n === 1);
  $('setup-avancar').textContent = n === 3 ? 'Começar' : 'Continuar';
}

$('setup-voltar').onclick = () => irParaPasso(Math.max(1, setupPasso - 1));

$('setup-avancar').onclick = async () => {
  if (setupPasso < 3) { irParaPasso(setupPasso + 1); return; }
  const btn = $('setup-avancar');
  btn.disabled = true;
  btn.textContent = 'preparando…';
  const valores = {
    title: $('setup-titulo').value.trim() || 'jarvisAnakin',
    panelPassword: $('setup-senha').value,
    'homeAssistant.url': $('setup-ha-url').value.trim(),
    'homeAssistant.token': $('setup-ha-token').value.trim(),
  };
  const agente = $('setup-agente').value;
  if (agente) valores['homeAssistant.conversationAgent'] = agente;
  // campo vazio não sobrescreve o que já existe
  for (const k of Object.keys(valores)) if (valores[k] === '') delete valores[k];
  try {
    await post('/api/panel/setup', { values: valores, template: setupModelo });
    $('setup').classList.add('hidden');
    layout = await api('/api/panel/layout');
    panelKey = '';
    await tick();
    go('painel');
  } catch (ex) {
    btn.disabled = false;
    btn.textContent = 'Começar';
    aviso(String(ex.message || ex), true);
  }
};

$('setup-pular').onclick = async () => {
  try { await post('/api/panel/setup', { values: {}, template: 'essencial' }); } catch { /* segue */ }
  $('setup').classList.add('hidden');
  layout = await api('/api/panel/layout');
  panelKey = '';
  await tick();
  go('painel');
};

$('setup-testar').onclick = async () => {
  const btn = $('setup-testar');
  const av = $('setup-ha-aviso');
  btn.disabled = true;
  av.textContent = 'testando…';
  av.className = 'hint';
  try {
    const res = await post('/api/panel/setup/testar-ha', {
      url: $('setup-ha-url').value.trim(),
      token: $('setup-ha-token').value.trim(),
    });
    if (!res.ok) {
      av.textContent = res.erro || 'não consegui conectar';
      av.className = 'hint err';
    } else {
      av.textContent = 'conectado';
      av.className = 'hint';
      const sel = $('setup-agente');
      sel.innerHTML = '';
      for (const a of res.agentes || []) sel.append(new Option(a, a));
      // o do Gemini costuma ser o que a pessoa quer; deixa escolhido
      const gemini = (res.agentes || []).find(a => a.includes('google') || a.includes('ai'));
      if (gemini) sel.value = gemini;
      $('setup-agente-linha').classList.toggle('hidden', !(res.agentes || []).length);
    }
  } catch (ex) {
    av.textContent = String(ex.message || ex);
    av.className = 'hint err';
  }
  btn.disabled = false;
};

async function boot() {
  catalog = await api('/api/panel/catalog');
  await tick();
  await loadHa();
  go('painel');
  // primeira vez: o assistente cobre a tela até a pessoa terminar ou pular
  if (state && state.setup && !NO_APP) mostrarSetup();
  setInterval(tick, 2000);
  setInterval(loadHa, 10000);
}

boot();
