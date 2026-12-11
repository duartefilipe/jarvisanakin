// As primitivas de desenho. O server descreve o widget; aqui so desenhamos.
// Widget novo no catalogo do server aparece sem tocar neste arquivo, desde que
// use uma primitiva que ja exista.

export function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

/**
 * Aplica as escalas escolhidas no widget como variáveis CSS.
 *
 * Cada opção que começa com "esc" vira `--esc-<nome>` em porcentagem, e o CSS
 * multiplica o tamanho natural por ela. Assim o usuário controla cada parte do
 * cartão sem que nenhuma medida fique fixa no código.
 */
/** A escala escolhida para uma parte, como fator (1 = padrão). */
export function escalaDe(widget, chave) {
  const v = (widget.options || {})[chave];
  return typeof v === 'number' ? v / 100 : 1;
}

/**
 * Faz um bloco inteiro crescer até preencher o cartão.
 *
 * Serve para desenhos sem um texto único dominante — o tocador tem capa,
 * título, barra e botões, e nenhum deles isolado define o tamanho. Aqui
 * multiplicamos todas as escalas do cartão de uma vez, por busca binária.
 */
export function preencher(card, variaveis, base = {}, limite = 2.6) {
  if (!card || !card.isConnected || !card.clientHeight) return;
  const cs = getComputedStyle(card);
  const padV = parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
  const disponivel = card.clientHeight - padV;

  const por = (f) => {
    for (const v of variaveis) {
      card.style.setProperty(v, ((base[v] ?? 1) * f).toFixed(3));
    }
  };
  const cabe = () => alturaUsada(card) <= disponivel + 1
    && card.scrollWidth <= card.clientWidth + 1;

  por(0.3);
  if (!cabe()) { por(1); return; }     // nem encolhido cabe: deixa como estava

  let baixo = 0.3, cima = limite, melhor = 0.3;
  for (let i = 0; i < 11; i++) {
    const meio = (baixo + cima) / 2;
    por(meio);
    if (cabe()) { melhor = meio; baixo = meio; } else { cima = meio; }
  }
  por(melhor * 0.97);
}

export function aplicarEscalas(card, widget) {
  const o = widget.options || {};
  for (const [chave, valor] of Object.entries(o)) {
    if (!chave.startsWith('esc') || typeof valor !== 'number') continue;
    const nome = '--' + chave.replace(/([A-Z])/g, (m) => '-' + m.toLowerCase());
    card.style.setProperty(nome, (valor / 100).toFixed(3));
  }
  card.classList.toggle('sem-titulo', o.semTitulo === true);
}

/**
 * Faz o conteúdo caber no cartão usando a maior fonte possível.
 *
 * Só com CSS não dá: `30cqw` serve para "13.9%" e estoura em "Parcialmente
 * nublado". Aqui medimos o texto que está lá de verdade e crescemos até o
 * limite — por busca binária, que converge em poucos passos.
 */
/**
 * Mede quanto do cartão o conteúdo realmente ocupa, em altura.
 *
 * `scrollHeight` não serve: com `justify-content: center` o navegador centra o
 * bloco e o excedente vira margem, então o cartão nunca "transborda" e a busca
 * binária para cedo — deixando faixas vazias em cima e embaixo.
 */
function alturaUsada(widget) {
  let topo = null, base = null;
  const medir = (el) => {
    for (const f of el.children) {
      // elementos fora do fluxo não ocupam espaço de ninguém: o fundo do
      // tocador cobre o cartão inteiro e falsearia a medida
      const cs = getComputedStyle(f);
      if (cs.position === 'absolute' || cs.position === 'fixed') continue;
      const r = f.getBoundingClientRect();
      if (r.height === 0) continue;
      if (topo === null || r.top < topo) topo = r.top;
      if (base === null || r.bottom > base) base = r.bottom;
    }
  };
  medir(widget);
  const corpo = widget.querySelector('.relogio-clima, .media-caixa, .corpo, .rows');
  if (corpo) medir(corpo);
  return (topo === null) ? 0 : base - topo;
}

export function ajustar(caixa, maximo = 260, escala = 1) {
  if (!caixa || !caixa.isConnected) return;
  // mede contra o widget inteiro: o texto divide o cartão com o título, o
  // subtítulo e a barra, e crescer só até o pai deixaria tudo isso de fora
  const alvo = caixa.closest('.widget');
  if (!alvo) return;
  // O alvo é a altura livre do cartão, descontando só o espaçamento interno.
  // Medir pela altura real do conteúdo, e não por scrollHeight, é o que faz o
  // texto crescer até preencher em vez de parar no meio.
  const cs = getComputedStyle(alvo);
  const padV = parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
  const disponivel = alvo.clientHeight - padV;
  const cabe = () => alturaUsada(alvo) <= disponivel + 1
    && alvo.scrollWidth <= alvo.clientWidth + 1;

  caixa.style.fontSize = '6px';
  if (!cabe()) { caixa.style.fontSize = ''; return; }

  let baixo = 6, cima = maximo, melhor = 6;
  for (let i = 0; i < 11; i++) {       // 11 passos: menos de 0,2px de erro
    const meio = (baixo + cima) / 2;
    caixa.style.fontSize = meio + 'px';
    if (cabe()) { melhor = meio; baixo = meio; } else { cima = meio; }
  }
  // a escala escolhida pelo usuário vale sobre o tamanho medido: 100% usa o
  // máximo que cabe, menos abre espaço para o resto do cartão
  const folga = 0.97;
  caixa.style.fontSize = (melhor * folga * escala).toFixed(1) + 'px';
}

// numeros crus ficam ilegiveis: 11240 MB vira 11.0 GB
export function human(value, unit) {
  if (typeof value !== 'number' || Number.isNaN(value)) return { n: '—', u: '' };
  if (unit === 'MB' && value >= 1024) return { n: (value / 1024).toFixed(1), u: 'GB' };
  if (unit === 'Kbps' && value >= 1024) return { n: (value / 1024).toFixed(1), u: 'Mbps' };
  return { n: value.toFixed(Number.isInteger(value) ? 0 : 1), u: unit || '' };
}

function pick(data, field) {
  return (data && field) ? data[field] : undefined;
}

// as condições que o Home Assistant usa, com um símbolo que se lê de longe
const CLIMA_ICONE = {
  'clear-night': '🌙', cloudy: '☁️', fog: '🌫️', hail: '🌨️', lightning: '⛈️',
  'lightning-rainy': '⛈️', partlycloudy: '⛅', pouring: '🌧️', rainy: '🌦️',
  snowy: '❄️', 'snowy-rainy': '🌨️', sunny: '☀️', windy: '💨',
  'windy-variant': '💨', exceptional: '⚠️',
};
const CLIMA_TEXTO = {
  'clear-night': 'Noite limpa', cloudy: 'Nublado', fog: 'Neblina', hail: 'Granizo',
  lightning: 'Trovoadas', 'lightning-rainy': 'Chuva com trovoadas',
  partlycloudy: 'Parcialmente nublado', pouring: 'Chuva forte', rainy: 'Chuvoso',
  snowy: 'Neve', 'snowy-rainy': 'Neve com chuva', sunny: 'Ensolarado',
  windy: 'Ventando', 'windy-variant': 'Ventando', exceptional: 'Tempo severo',
};

function diaDoEvento(quando) {
  const d = new Date(quando.length === 10 ? quando + 'T00:00:00' : quando);
  const hoje = new Date();
  const amanha = new Date(hoje.getTime() + 86400000);
  const mesmoDia = (a, b) => a.toDateString() === b.toDateString();
  if (mesmoDia(d, hoje)) return 'HOJE';
  if (mesmoDia(d, amanha)) return 'AMANHÃ';
  return d.toLocaleDateString('pt-BR', { weekday: 'short', day: 'numeric', month: 'short' })
    .toUpperCase();
}

function horaDoEvento(quando) {
  if (quando.length === 10) return '';
  return new Date(quando).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

// ---------------------------------------------------------------- primitivas
export const PRIMITIVES = {
  value(card, w, ctx) {
    const box = el('div', 'corpo');
    card.append(box);
    let visto = '';
    return () => {
      const d = ctx.data(w);
      const v = human(pick(d.data, w.map && w.map.value), w.map && w.map.unit);
      const nome = d.agent ? d.agent.name : '';
      const chave = `${v.n}|${v.u}|${nome}|${card.clientWidth}x${card.clientHeight}|${JSON.stringify(w.options)}`;
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      if (chave === visto) return;   // medir custa; só quando algo muda
      visto = chave;
      box.innerHTML = '';
      const big = el('div', 'big', v.n);
      if (v.u) big.append(el('span', 'unit', v.u));
      box.append(big);
      if (nome) box.append(el('div', 'sub', nome));
      // o número manda no tamanho; o texto de apoio acompanha depois
      ajustar(big, 260, escalaDe(w, 'escNumero'));
      requestAnimationFrame(() => preencher(card, ['--esc-sub'],
        { '--esc-sub': escalaDe(w, 'escSub') }, 2.2));
    };
  },

  gauge(card, w, ctx) {
    const box = el('div', 'corpo');
    const big = el('div', 'big');
    const numero = el('span');
    const unidade = el('span', 'unit');
    big.append(numero, unidade);
    const sub = el('div', 'sub');
    const meter = el('div', 'bar-meter');
    const fill = el('i');
    meter.append(fill);
    box.append(big, sub, meter);
    card.append(box);
    let visto = '';
    return () => {
      const d = ctx.data(w);
      const used = pick(d.data, w.map && w.map.value);
      const max = pick(d.data, w.map && w.map.max);
      const pct = (typeof used === 'number' && typeof max === 'number' && max > 0)
        ? Math.min(100, (used / max) * 100) : 0;
      const u = human(used, w.map && w.map.unit);
      const m = human(max, w.map && w.map.unit);
      numero.textContent = u.n;
      unidade.textContent = u.u || '';
      sub.textContent = typeof max === 'number' ? `de ${m.n} ${m.u} · ${pct.toFixed(0)}%` : '';
      fill.style.width = pct + '%';
      fill.className = pct > 90 ? 'err' : pct > 75 ? 'warn' : '';
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      const chave = `${u.n}|${u.u}|${sub.textContent}|${card.clientWidth}x${card.clientHeight}|${JSON.stringify(w.options)}`;
      if (chave === visto) return;
      visto = chave;
      ajustar(big, 260, escalaDe(w, 'escNumero'));
      requestAnimationFrame(() => preencher(card, ['--esc-sub'],
        { '--esc-sub': escalaDe(w, 'escSub') }, 2.2));
    };
  },

  // Gráfico no tempo, com o valor de agora em destaque e o nome da peça
  // (o processador, a placa). Pode ter mais de uma linha: a rede desenha o
  // download e o upload juntos. Ao abrir, busca o histórico no server, para
  // não começar vazio.
  chart(card, w, ctx) {
    const NS = 'http://www.w3.org/2000/svg';
    const map = w.map || {};
    const unit = map.unit;
    const series = Array.isArray(map.series) && map.series.length
      ? map.series
      : [{ field: (w.options && w.options.direction) || map.value, color: map.color }];

    const topo = el('div', 'grafico-topo');
    const valores = el('div', 'grafico-valores');
    const nome = el('div', 'grafico-nome');
    topo.append(valores, nome);
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'spark');
    svg.setAttribute('preserveAspectRatio', 'none');
    const linhas = series.map((sr) => {
      const cor = sr.color || 'var(--accent)';
      const area = document.createElementNS(NS, 'path');
      const line = document.createElementNS(NS, 'path');
      area.setAttribute('fill', cor);
      area.setAttribute('fill-opacity', series.length > 1 ? '.10' : '.16');
      line.setAttribute('fill', 'none');
      line.setAttribute('stroke', cor);
      line.setAttribute('stroke-width', '2');
      line.setAttribute('vector-effect', 'non-scaling-stroke');
      svg.append(area, line);
      const num = el('span', 'grafico-num');
      num.style.color = sr.color || '';
      valores.append(num);
      return { sr, area, line, num, pts: [] };
    });
    const label = el('div', 'sub');
    card.append(topo, svg, label);

    const MAX = 90;
    let semeado = false;
    const semear = async (agent) => {
      semeado = true;
      const grupo = (w.source && w.source.path) || '';
      for (const l of linhas) {
        try {
          const pts = await ctx.history(agent.id, `${grupo}.${l.sr.field}`);
          // o que chegou ao vivo enquanto o histórico vinha fica no fim
          l.pts = pts.map(p => p[1]).slice(-MAX).concat(l.pts).slice(-MAX);
        } catch { /* sem histórico: começa do zero, como antes */ }
      }
    };

    return () => {
      const d = ctx.data(w);
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      if (d.agent && !semeado) semear(d.agent);
      for (const l of linhas) {
        const raw = pick(d.data, l.sr.field);
        if (typeof raw === 'number') { l.pts.push(raw); if (l.pts.length > MAX) l.pts.shift(); }
      }
      const nomePeca = map.name ? pick(d.data, map.name) : '';
      nome.textContent = nomePeca || '';
      const todos = linhas.flatMap(l => l.pts);
      if (todos.length < 2) { label.textContent = 'coletando…'; return; }
      const top = Math.max(...todos, unit === '%' ? 100 : 1);
      const low = Math.min(...todos, 0);
      const span = top - low || 1;
      const W = 100, H = 40;
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      for (const l of linhas) {
        const atual = l.pts[l.pts.length - 1];
        const v = human(atual, unit);
        l.num.textContent = (l.sr.label ? l.sr.label + ' ' : '') + v.n;
        l.num.dataset.unidade = v.u;
        if (l.pts.length < 2) continue;
        const coords = l.pts.map((p, i) =>
          `${((i / (l.pts.length - 1)) * W).toFixed(2)},${(H - ((p - low) / span) * H).toFixed(2)}`);
        l.line.setAttribute('d', 'M' + coords.join(' L'));
        l.area.setAttribute('d', `M0,${H} L` + coords.join(' L') + ` L${W},${H} Z`);
      }
      const max = human(Math.max(...linhas[0].pts), unit);
      label.textContent = `máx ${max.n}${max.u}`;
    };
  },

  // Memória e discos em barras: a RAM, a memória de cada placa de vídeo e
  // cada disco, um embaixo do outro.
  meters(card, w, ctx) {
    const rows = el('div', 'medidores');
    card.append(rows);
    const barra = (rotulo, usado, total, unidade, cor) => {
      const linha = el('div', 'medidor');
      const topo = el('div', 'medidor-topo');
      topo.append(el('span', 'medidor-nome', rotulo));
      const u = human(usado, unidade), t = human(total, unidade);
      topo.append(el('span', 'medidor-valor', `${u.n} / ${t.n} ${t.u}`));
      const trilho = el('div', 'medidor-trilho');
      const cheio = el('i');
      cheio.style.width = Math.min(100, total ? (usado / total) * 100 : 0) + '%';
      if (cor) cheio.style.background = cor;
      trilho.append(cheio);
      linha.append(topo, trilho);
      return linha;
    };
    return () => {
      const d = ctx.data(w);
      const m = (d.agent && d.agent.metrics) || {};
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      rows.innerHTML = '';
      if (m.ram && m.ram.totalMb) rows.append(barra('RAM', m.ram.usedMb, m.ram.totalMb, 'MB', '#a78bfa'));
      for (const g of (m.gpu && m.gpu.placas) || (m.gpu && m.gpu.vramTotalMb ? [m.gpu] : [])) {
        if (!g.vramTotalMb) continue;
        rows.append(barra(`${g.integrada ? 'GPU' : 'VRAM'} · ${g.name}`, g.vramUsedMb,
          g.vramTotalMb, 'MB', g.integrada ? '#38bdf8' : '#a3e635'));
      }
      const discos = el('div', 'medidor-discos');
      for (const dk of m.disk || []) {
        discos.append(barra(dk.mount.replace(/\\$/, ''), dk.usedGb, dk.totalGb, 'GB', '#94a3b8'));
      }
      if (discos.children.length) rows.append(discos);
      if (!rows.children.length) rows.append(el('div', 'dim small', 'sem dados'));
    };
  },

  // Os programas abertos, em colunas, com ícone, barra e os dois números.
  // Tocar em CPU ou RAM troca a ordem na hora, sem abrir opção nenhuma.
  processes(card, w, ctx) {
    const topo = el('div', 'proc-topo');
    const resumo = el('div', 'proc-resumo');
    const botoes = el('div', 'proc-botoes');
    const bCpu = el('button', 'proc-bt', 'CPU');
    const bRam = el('button', 'proc-bt', 'RAM');
    botoes.append(bCpu, bRam);
    topo.append(resumo, botoes);
    const grade = el('div', 'proc-grade');
    card.append(topo, grade);
    let ordem = (w.options && w.options.ordem) || 'cpu';
    bCpu.onclick = () => { ordem = 'cpu'; desenhar(); };
    bRam.onclick = () => { ordem = 'ram'; desenhar(); };

    const letra = (nome) => {
      const span = el('span', 'proc-ico letra', (nome || '?').charAt(0).toUpperCase());
      let h = 0;
      for (const c of nome || '') h = (h * 31 + c.charCodeAt(0)) % 360;
      span.style.background = `hsl(${h} 55% 45%)`;
      return span;
    };
    const desenhar = () => {
      const d = ctx.data(w);
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      bCpu.classList.toggle('on', ordem === 'cpu');
      bRam.classList.toggle('on', ordem === 'ram');
      const lista = Array.isArray(d.data) ? d.data.slice() : [];
      const m = (d.agent && d.agent.metrics) || {};
      const cpu = m.cpu && typeof m.cpu.percent === 'number' ? `CPU total ${Math.round(m.cpu.percent)}%` : '';
      resumo.textContent = [cpu, lista.length ? `${lista.length} programas` : ''].filter(Boolean).join(' · ');
      grade.innerHTML = '';
      if (!lista.length) { grade.append(el('div', 'dim small', 'sem dados')); return; }
      lista.sort((a, b) => ordem === 'ram' ? b.ramMb - a.ramMb : (b.cpu - a.cpu) || (b.ramMb - a.ramMb));
      const o = w.options || {};
      const colunas = Math.max(1, Math.min(4, Number(o.colunas) || 2));
      grade.style.gridTemplateColumns = `repeat(${colunas}, minmax(0, 1fr))`;
      const maxCpu = Math.max(1, ...lista.map(p => p.cpu));
      const maxRam = Math.max(1, ...lista.map(p => p.ramMb));
      const icones = (d.agent && d.agent.icones) || {};
      for (const p of lista.slice(0, Math.max(1, Number(o.max) || 16))) {
        const linha = el('div', 'proc');
        let ico;
        if (icones[p.name]) { ico = el('img', 'proc-ico'); ico.src = icones[p.name]; ico.alt = ''; }
        else ico = letra(p.name);
        const meio = el('div', 'proc-meio');
        const nomeLinha = el('div', 'proc-nome');
        nomeLinha.append(document.createTextNode(p.name.replace(/\.exe$/i, '')));
        if (p.n > 1) nomeLinha.append(el('span', 'proc-n', `×${p.n}`));
        const trilho = el('div', 'proc-trilho');
        const cheio = el('i');
        cheio.style.width = (ordem === 'ram' ? p.ramMb / maxRam : p.cpu / maxCpu) * 100 + '%';
        trilho.append(cheio);
        meio.append(nomeLinha, trilho);
        const nums = el('div', 'proc-nums');
        nums.append(el('span', 'proc-cpu', `${p.cpu.toFixed(1)}%`));
        const r = human(p.ramMb, 'MB');
        nums.append(el('span', 'proc-ram', `${r.n} ${r.u}`));
        linha.append(ico, meio, nums);
        grade.append(linha);
      }
    };
    return desenhar;
  },

  list(card, w, ctx) {
    const rows = el('div', 'rows');
    card.append(rows);
    let ultimo = '';
    const crescer = (qtd) => {
      rows.classList.toggle('centraliza', qtd <= 2);
      const chave = `${card.clientWidth}x${card.clientHeight}|${qtd}|${JSON.stringify(w.options)}`;
      if (chave === ultimo) return;
      ultimo = chave;
      requestAnimationFrame(() => preencher(card, ['--esc-linhas'],
        { '--esc-linhas': escalaDe(w, 'escLinhas') }, 2.4));
    };
    return () => {
      const d = ctx.data(w);
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      rows.innerHTML = '';
      const items = Array.isArray(d.data) ? d.data : (d.data ? [d.data] : []);
      if (!items.length) {
        rows.append(el('div', 'dim small', 'sem dados'));
        crescer(1);
        return;
      }
      for (const item of items) {
        const row = el('div', 'row');
        row.append(el('span', 'label', String(pick(item, w.map && w.map.label) ?? '—')));
        const v = human(pick(item, w.map && w.map.value), w.map && w.map.unit);
        const maxRaw = pick(item, w.map && w.map.max);
        const extra = typeof maxRaw === 'number'
          ? ` / ${human(maxRaw, w.map && w.map.unit).n}` : '';
        row.append(el('span', 'value', `${v.n}${extra} ${v.u}`.trim()));
        rows.append(row);
      }
      crescer(items.length);
    };
  },

  button(card, w, ctx) {
    const box = el('div', 'btns');
    card.append(box);
    for (const action of w.actions || []) {
      const btn = el('button', 'btn ghost small', action.label || action.name);
      btn.onclick = () => ctx.run(w, action, btn);
      box.append(btn);
    }
    return () => {};
  },

  // Uma grade de teclas coloridas, como um Stream Deck. As colunas se acertam
  // pelo formato do cartão, para as teclas ficarem quase quadradas.
  shortcuts(card, w, ctx) {
    const grade = el('div', 'deck');
    card.append(grade);
    let desenhado = '';
    return () => {
      const d = ctx.data(w);
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      const list = (d.agent && d.agent.shortcuts) || [];
      const only = String((w.options && w.options.names) || '').split('\n')
        .map(s => s.trim()).filter(Boolean);
      const show = only.length ? list.filter(s => only.includes(s.name)) : list;
      const chave = JSON.stringify(show) + `|${card.clientWidth}x${card.clientHeight}|` +
        JSON.stringify(w.options);
      if (chave === desenhado) return;  // só redesenha se algo mudou
      desenhado = chave;
      grade.innerHTML = '';
      if (!show.length) { grade.append(el('div', 'dim small', 'nenhum atalho configurado')); return; }

      // colunas: a escolha do usuário, ou a que deixa as teclas mais quadradas
      const n = show.length;
      let cols = Number((w.options || {}).colunas) || 0;
      if (cols <= 0) {
        const W = card.clientWidth || 600, H = card.clientHeight || 300;
        let melhor = 1, erro = Infinity;
        for (let c = 1; c <= n; c++) {
          const linhas = Math.ceil(n / c);
          // tecla quase quadrada, e sem buraco na última linha
          const vazias = linhas * c - n;
          const e = Math.abs(Math.log((W / c) / (H / linhas))) + (vazias / n) * 2;
          if (e < erro) { erro = e; melhor = c; }
        }
        cols = melhor;
      }
      grade.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
      grade.style.gridTemplateRows = `repeat(${Math.ceil(n / cols)}, minmax(0, 1fr))`;
      for (const sc of show) {
        const tecla = el('button', 'tecla');
        const cor = sc.color || '#475569';
        tecla.style.setProperty('--cor', cor);
        tecla.append(el('span', 'tecla-ico', sc.icon || '⚡'));
        tecla.append(el('span', 'tecla-nome', sc.label || sc.name));
        tecla.onclick = () => {
          tecla.classList.add('apertada');
          setTimeout(() => tecla.classList.remove('apertada'), 220);
          ctx.run(w, { kind: 'shortcut', name: sc.name }, tecla.querySelector('.tecla-ico'));
        };
        grade.append(tecla);
      }
    };
  },

  // Os próximos dias, lado a lado: o dia, o tempo, a máxima e a mínima.
  forecast(card, w, ctx) {
    const box = el('div', 'previsao');
    card.append(box);
    let desenhado = '';
    return () => {
      const p = (ctx.data(w) || {}).data;
      const dias = (p && p.dias) || [];
      const qtd = Math.max(1, Math.min(7, Number((w.options || {}).dias) || 4));
      const chave = JSON.stringify(dias.slice(0, qtd));
      if (chave === desenhado) return;
      desenhado = chave;
      box.innerHTML = '';
      if (!p) { box.append(el('div', 'dim small', 'escolha o clima em Geral')); return; }
      if (!dias.length) { box.append(el('div', 'dim small', 'sem previsão')); return; }
      const hoje = new Date().toDateString();
      for (const dia of dias.slice(0, qtd)) {
        const data = new Date(dia.dia);
        const col = el('div', 'previsao-dia');
        const nome = data.toDateString() === hoje ? 'Hoje'
          : data.toLocaleDateString('pt-BR', { weekday: 'short' }).replace('.', '');
        col.append(el('div', 'previsao-nome', nome));
        const ico = el('div', 'previsao-ico', CLIMA_ICONE[dia.condicao] || '🌡️');
        ico.title = CLIMA_TEXTO[dia.condicao] || dia.condicao || '';
        col.append(ico);
        const temps = el('div', 'previsao-temps');
        temps.append(el('span', 'max', typeof dia.maxima === 'number' ? `${Math.round(dia.maxima)}°` : '—'));
        temps.append(el('span', 'min', typeof dia.minima === 'number' ? `${Math.round(dia.minima)}°` : ''));
        col.append(temps);
        if (typeof dia.chuva === 'number') col.append(el('div', 'previsao-chuva', `💧 ${dia.chuva}%`));
        box.append(col);
      }
    };
  },

  // Porta-retrato: as fotos guardadas no server, uma de cada vez, com uma
  // transição suave. Duas camadas se revezam para a troca não piscar.
  photos(card, w, ctx) {
    const slides = criarSlides(w, ctx);
    card.append(slides.palco);
    return slides.atualizar;
  },

  // Moldura digital: a foto e, ao lado ou por cima, hora, calendário do mês,
  // clima e previsão — como os porta-retratos de mesa. Serve de enfeite na
  // página "PC desligado": nada aqui depende do computador.
  moldura(card, w, ctx) {
    const o = () => w.options || {};
    const raiz = el('div', 'moldura');
    const slides = criarSlides(w, ctx);
    const painel = el('div', 'moldura-painel');
    raiz.append(slides.palco, painel);
    card.append(raiz);

    const topo = el('div', 'mold-topo');
    const lugar = el('span', 'mold-lugar');
    const dataCurta = el('span', 'mold-data');
    topo.append(lugar, dataCurta);
    const hora = el('div', 'mold-hora');
    const diaSemana = el('div', 'mold-semana');
    const cal = criarCalendario();
    const agora = el('div', 'mold-agora');
    const prev = el('div', 'mold-previsao');
    painel.append(topo, hora, diaSemana, cal.node, agora, prev);
    let vistoDia = '', vistoClima = '';

    return () => {
      const op = o();
      const estilo = op.estilo === 'sobre' ? 'sobre' : 'lado';
      raiz.className = `moldura estilo-${estilo} foto-${op.ladoFoto === 'direita' ? 'direita' : 'esquerda'}`
        + ` caixa-${op.caixa === 'esquerda' ? 'esquerda' : 'direita'}`;
      raiz.style.setProperty('--esc-texto', escalaDe(w, 'escTexto'));
      slides.atualizar();

      const d = new Date();
      hora.textContent = d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
      const dia = d.toDateString();
      if (dia !== vistoDia) {
        vistoDia = dia;
        dataCurta.textContent = d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
        diaSemana.textContent = maiuscula(d.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' }));
      }
      cal.node.classList.toggle('hidden', op.calendario === false || estilo === 'sobre');
      diaSemana.classList.toggle('hidden', estilo === 'lado' && op.calendario !== false);
      cal.atualizar(d);

      const c = (ctx.data({ source: { server: 'weather' } }) || {}).data;
      const p = (ctx.data({ source: { server: 'previsao' } }) || {}).data;
      const chave = JSON.stringify([c, p, op.clima, op.previsao, op.dias]);
      if (chave === vistoClima) return;
      vistoClima = chave;
      lugar.textContent = (c && c.lugar) || (p && p.lugar) || '';
      agora.innerHTML = '';
      agora.classList.toggle('hidden', op.clima === false || !c || typeof c.temp !== 'number');
      if (c && typeof c.temp === 'number') {
        agora.append(el('span', 'mold-ico', CLIMA_ICONE[c.condicao] || '🌡️'));
        const col = el('div', 'mold-agora-col');
        col.append(el('div', 'mold-graus', `${c.temp.toFixed(0)}°`));
        const partes = [CLIMA_TEXTO[c.condicao] || c.condicao];
        if (typeof c.umidade === 'number') partes.push(`💧 ${c.umidade.toFixed(0)}%`);
        col.append(el('div', 'mold-cond', partes.filter(Boolean).join(' · ')));
        agora.append(col);
      }
      prev.innerHTML = '';
      const dias = (p && p.dias) || [];
      prev.classList.toggle('hidden', op.previsao === false || !dias.length);
      const hoje = new Date().toDateString();
      for (const dia of dias.slice(0, Math.max(1, Number(op.dias) || 4))) {
        const data = new Date(dia.dia);
        const colDia = el('div', 'mold-dia');
        colDia.append(el('div', 'mold-dia-nome', data.toDateString() === hoje ? 'Hoje'
          : data.toLocaleDateString('pt-BR', { weekday: 'short' }).replace('.', '')));
        colDia.append(el('div', 'mold-dia-ico', CLIMA_ICONE[dia.condicao] || '🌡️'));
        const t = [dia.minima, dia.maxima].filter(v => typeof v === 'number').map(v => `${Math.round(v)}°`);
        colDia.append(el('div', 'mold-dia-temp', t.join(' – ')));
        prev.append(colDia);
      }
    };
  },

  // Calendário do mês, com hoje destacado.
  calendario(card, w) {
    const caixa = el('div', 'calendario-caixa');
    const titulo = el('div', 'cal-mes');
    const cal = criarCalendario();
    caixa.append(titulo, cal.node);
    card.append(caixa);
    return () => {
      const d = new Date();
      const mes = d.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
      titulo.textContent = maiuscula(mes);
      cal.atualizar(d);
    };
  },

  // Relógio de ponteiros, com a data e o tempo embaixo, se pedidos.
  'relogio-ponteiros'(card, w, ctx) {
    const caixa = el('div', 'ponteiros-caixa');
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '-100 -100 200 200');
    svg.classList.add('ponteiros');
    const mk = (tag, attrs) => {
      const n = document.createElementNS(ns, tag);
      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
      svg.append(n);
      return n;
    };
    mk('circle', { r: 96, class: 'pt-face' });
    for (let i = 0; i < 60; i++) {
      const ang = i * 6 * Math.PI / 180, grande = i % 5 === 0;
      const r1 = grande ? 80 : 86;
      mk('line', { x1: Math.sin(ang) * r1, y1: -Math.cos(ang) * r1,
        x2: Math.sin(ang) * 91, y2: -Math.cos(ang) * 91, class: grande ? 'pt-marca grande' : 'pt-marca' });
    }
    for (let h = 1; h <= 12; h++) {
      const ang = h * 30 * Math.PI / 180;
      const t = mk('text', { x: Math.sin(ang) * 66, y: -Math.cos(ang) * 66 + 7, class: 'pt-num' });
      t.textContent = String(h);
    }
    const pHora = mk('line', { x1: 0, y1: 10, x2: 0, y2: -45, class: 'pt-hora' });
    const pMin = mk('line', { x1: 0, y1: 14, x2: 0, y2: -70, class: 'pt-min' });
    const pSeg = mk('line', { x1: 0, y1: 18, x2: 0, y2: -80, class: 'pt-seg' });
    mk('circle', { r: 4, class: 'pt-centro' });
    const info = el('div', 'ponteiros-info');
    const data = el('div', 'ponteiros-data');
    const tempo = el('div', 'ponteiros-tempo');
    info.append(data, tempo);
    caixa.append(svg, info);
    card.append(caixa);
    return () => {
      const o = w.options || {};
      const d = new Date();
      const s = d.getSeconds(), m = d.getMinutes() + s / 60, h = (d.getHours() % 12) + m / 60;
      pHora.setAttribute('transform', `rotate(${h * 30})`);
      pMin.setAttribute('transform', `rotate(${m * 6})`);
      pSeg.setAttribute('transform', `rotate(${s * 6})`);
      pSeg.style.display = o.seconds === false ? 'none' : '';
      data.textContent = o.data === false ? '' : maiuscula(d.toLocaleDateString('pt-BR',
        { weekday: 'long', day: 'numeric', month: 'long' }));
      const c = (ctx.data({ source: { server: 'weather' } }) || {}).data;
      tempo.textContent = (o.clima !== false && c && typeof c.temp === 'number')
        ? `${CLIMA_ICONE[c.condicao] || ''} ${c.temp.toFixed(0)}° · ${CLIMA_TEXTO[c.condicao] || ''}` : '';
      info.classList.toggle('hidden', !data.textContent && !tempo.textContent);
      caixa.classList.toggle('com-info', !info.classList.contains('hidden'));
    };
  },

  // O dia por extenso, grande, para ler de longe: QUINTA-FEIRA / MANHÃ /
  // 8:17 / 11 de dezembro de 2026. A faixa colorida é opcional.
  'dia-extenso'(card, w) {
    const caixa = el('div', 'extenso');
    const semana = el('div', 'ext-semana');
    const periodo = el('div', 'ext-periodo');
    const hora = el('div', 'ext-hora');
    const data = el('div', 'ext-data');
    caixa.append(semana, periodo, hora, data);
    card.append(caixa);
    return () => {
      const o = w.options || {};
      const d = new Date();
      caixa.classList.toggle('com-faixa', o.faixa !== false);
      caixa.style.setProperty('--faixa', o.cor || '#dc2626');
      semana.textContent = d.toLocaleDateString('pt-BR', { weekday: 'long' }).toUpperCase();
      const h = d.getHours();
      periodo.textContent = h < 6 ? 'MADRUGADA' : h < 12 ? 'MANHÃ' : h < 18 ? 'TARDE' : 'NOITE';
      hora.textContent = d.toLocaleTimeString('pt-BR', { hour: 'numeric', minute: '2-digit' });
      data.textContent = d.toLocaleDateString('pt-BR', { day: 'numeric', month: 'long', year: 'numeric' });
    };
  },
  clock(card, w) {
    const box = el('div', 'corpo');
    const time = el('div', 'clock-time');
    const date = el('div', 'clock-date');
    box.append(time, date);
    card.append(box);
    let visto = '';
    return () => {
      const now = new Date();
      const o = w.options || {};
      time.textContent = now.toLocaleTimeString('pt-BR',
        { hour: '2-digit', minute: '2-digit', ...(o.seconds ? { second: '2-digit' } : {}) });
      date.textContent = o.date === false ? '' : now.toLocaleDateString('pt-BR',
        { weekday: 'long', day: 'numeric', month: 'long' });
      // o tamanho do texto só muda ao virar o minuto ou o cartão
      const chave = `${time.textContent.length}|${date.textContent}|${card.clientWidth}x${card.clientHeight}|${JSON.stringify(w.options)}`;
      if (chave === visto) return;
      visto = chave;
      ajustar(time, 260, escalaDe(w, 'escHora'));
    };
  },

  // Relógio grande com o tempo embaixo: é o que se olha de longe, na parede.
  // Segue o desenho do PhoneBox: linha de estado, hora com os segundos
  // pequenos ao lado, data e o clima centralizado.
  'clock-weather'(card, w, ctx) {
    const box = el('div', 'relogio-clima');
    const estado = el('div', 'relogio-estado');
    const hora = el('div', 'clock-time');
    const numero = el('span');
    const segundos = el('sup', 'clock-seg');
    hora.append(numero, segundos);
    const data = el('div', 'clock-date');
    const tempo = el('div', 'clima-linha');
    box.append(estado, hora, data, tempo);
    card.append(box);
    let ultimaMedida = '';

    return () => {
      const o = w.options || {};
      const d = ctx.data(w);
      const agora = new Date();

      // linha de estado: computador, se está online e o uso de CPU
      estado.innerHTML = '';
      const a = d.agent;
      if (a && o.estado !== false) {
        estado.append(el('span', 'dot' + (a.online ? ' on' : '')));
        estado.append(el('span', null, a.name));
        const cpu = a.metrics && a.metrics.cpu && a.metrics.cpu.percent;
        if (typeof cpu === 'number') {
          estado.append(el('span', 'relogio-sep', '·'));
          estado.append(el('span', null, `CPU ${cpu.toFixed(0)}%`));
        }
      }

      numero.textContent = agora.toLocaleTimeString('pt-BR',
        { hour: '2-digit', minute: '2-digit' });
      // os segundos ficam pequenos no canto, como no PhoneBox
      segundos.textContent = o.seconds === false ? ''
        : String(agora.getSeconds()).padStart(2, '0');
      data.textContent = agora.toLocaleDateString('pt-BR',
        { weekday: 'long', day: 'numeric', month: 'long' });
      // mede ao mudar o cartão: o relógio é o que mais ocupa espaço. O teto
      // segue a altura do cartão, senão em tela pequena ele estoura.
      const chave = `${card.clientWidth}x${card.clientHeight}|${data.textContent}|${JSON.stringify(w.options)}`;
      if (chave !== ultimaMedida && card.clientHeight > 0) {
        ultimaMedida = chave;
        // primeiro a hora, que é o elemento dominante. O teto é generoso: no
        // PhoneBox a hora chega a quase metade da altura do cartão, e é isso
        // que faz o relógio ser legível de longe.
        ajustar(hora, card.clientHeight * 0.95, escalaDe(w, 'escHora'));
        // depois o resto cresce junto até o cartão ficar cheio
        requestAnimationFrame(() => preencher(card,
          ['--esc-data', '--esc-clima', '--esc-estado'],
          { '--esc-data': escalaDe(w, 'escData'),
            '--esc-clima': escalaDe(w, 'escClima'),
            '--esc-estado': escalaDe(w, 'escEstado') }));
      }

      const c = d.data;
      tempo.innerHTML = '';
      if (!c || typeof c.temp !== 'number') return;
      tempo.append(el('span', 'clima-ico', CLIMA_ICONE[c.condicao] || '🌡️'));
      const direita = el('div', 'clima-col');
      const linha1 = el('div', 'clima-l1');
      linha1.append(el('span', 'clima-graus', `${c.temp.toFixed(0)}°`));
      const lugar = [CLIMA_TEXTO[c.condicao] || c.condicao, c.lugar].filter(Boolean).join(' · ');
      linha1.append(el('span', 'clima-lugar', lugar));
      direita.append(linha1);
      const partes = [];
      if (typeof c.maxima === 'number') partes.push(`↑${c.maxima.toFixed(0)}°`);
      if (typeof c.minima === 'number') partes.push(`↓${c.minima.toFixed(0)}°`);
      if (typeof c.sensacao === 'number') partes.push(`Sensação de ${c.sensacao.toFixed(0)}°`);
      if (partes.length) direita.append(el('div', 'clima-detalhe', partes.join(' · ')));
      tempo.append(direita);
    };
  },

  countdown(card, w) {
    const box = el('div', 'corpo');
    card.append(box);
    return () => {
      const o = w.options || {};
      box.innerHTML = '';
      const target = o.date ? new Date(o.date + 'T00:00:00') : null;
      if (!target || Number.isNaN(target.getTime())) {
        box.append(el('div', 'dim small', 'defina uma data nas opções'));
        return;
      }
      const days = Math.ceil((target - new Date()) / 86400000);
      const big = el('div', 'big', String(Math.max(0, days)));
      big.append(el('span', 'unit', days === 1 ? 'dia' : 'dias'));
      box.append(big, el('div', 'sub', o.label || ''));
    };
  },

  // Tocador no estilo do PhoneBox: capa, nome do aplicativo, título, barra de
  // progresso, controles e volume. A capa também serve de fundo, esmaecida.
  media(card, w, ctx) {
    const fundo = el('div', 'media-fundo');
    const caixa = el('div', 'media-caixa');
    const topo = el('div', 'media-topo');
    const capa = el('div', 'media-capa');
    const textos = el('div', 'media-textos');
    const appNome = el('div', 'media-app');
    const titulo = el('div', 'media-title');
    const artista = el('div', 'media-artist');
    textos.append(appNome, titulo, artista);
    topo.append(capa, textos);

    const barra = el('div', 'media-barra');
    const preenchido = el('i');
    barra.append(preenchido);
    const tempos = el('div', 'media-tempos');
    const agora = el('span');
    const total = el('span');
    tempos.append(agora, total);

    const controles = el('div', 'media-controles');
    const btn = (texto, classe, acao) => {
      const b = el('button', 'media-btn' + (classe ? ' ' + classe : ''), texto);
      b.onclick = () => ctx.run(w, { kind: 'media', name: acao }, b);
      return b;
    };
    const anterior = btn('⏮', '', 'prev');
    const tocar = btn('⏸', 'principal', 'playpause');
    const proximo = btn('⏭', '', 'next');

    const volCaixa = el('div', 'media-volume');
    const volIcone = el('button', 'media-btn pequeno', '🔊');
    const volBarra = el('div', 'media-vol-barra');
    const volPreenchido = el('i');
    volBarra.append(volPreenchido);
    const volNumero = el('span', 'media-vol-num');
    volIcone.onclick = () => ctx.run(w, { kind: 'volume', name: 'toggle' }, volIcone);
    volBarra.onclick = (ev) => {
      const r = volBarra.getBoundingClientRect();
      ctx.run(w, { kind: 'volume', name: 'set',
                   value: Math.round(((ev.clientX - r.left) / r.width) * 100) }, volIcone);
    };
    volCaixa.append(volIcone, volBarra, volNumero);
    controles.append(anterior, tocar, proximo, volCaixa);

    // sem nada tocando: um equalizador em repouso e a última faixa ouvida,
    // em vez de um cartão vazio
    const ocioso = el('div', 'media-ocioso');
    const eq = el('div', 'media-eq');
    for (let i = 0; i < 5; i++) eq.append(el('i'));
    const ociosoCapa = el('div', 'media-ocioso-capa');
    const ociosoTitulo = el('div', 'media-ocioso-titulo', 'nada tocando');
    const ociosoUltima = el('div', 'media-ocioso-ultima');
    ocioso.append(ociosoCapa, eq, ociosoTitulo, ociosoUltima);

    caixa.append(topo, barra, tempos, controles, ocioso);
    card.append(fundo, caixa);

    // a última faixa sobrevive a recarregar a página
    const CHAVE_ULTIMA = 'jarvis.ultimaFaixa';
    let ultima = null;
    try { ultima = JSON.parse(localStorage.getItem(CHAVE_ULTIMA) || 'null'); } catch { }
    const guardarUltima = (m) => {
      const nova = { title: m.title, artist: m.artist || '', app: m.app || '',
                     art: m.art || (ultima && ultima.title === m.title ? ultima.art : '') };
      if (ultima && ultima.title === nova.title && ultima.art === nova.art) return;
      ultima = nova;
      try { localStorage.setItem(CHAVE_ULTIMA, JSON.stringify(ultima)); } catch { }
    };

    const mmss = (s) => {
      if (typeof s !== 'number' || s < 0) return '';
      const h = Math.floor(s / 3600);
      const m = Math.floor((s % 3600) / 60);
      const r = Math.floor(s % 60);
      return h ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`
               : `${m}:${String(r).padStart(2, '0')}`;
    };

    // null, não '': a primeira faixa sem capa também precisa passar pelo
    // desenho, senão o quadrado fica vazio em vez de mostrar o substituto
    let capaVista = null;
    let ultimoAjuste = '';

    // sem capa (Netflix não manda nenhuma): um degradê com a cor do aplicativo,
    // sempre a mesma para o mesmo nome
    const corDoApp = (nome) => {
      let h = 0;
      for (const c of String(nome || '').toLowerCase()) h = (h * 31 + c.charCodeAt(0)) % 360;
      return h;
    };
    const capaGerada = (m) => {
      const h = corDoApp(m.app || m.title);
      return `linear-gradient(135deg, hsl(${h} 70% 42%), hsl(${(h + 50) % 360} 65% 22%))`;
    };
    return () => {
      const d = ctx.data(w);
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      const m = d.data;
      if (!m || !m.title) {
        caixa.classList.add('vazio');
        card.classList.add('media-parado');
        capa.style.backgroundImage = '';
        capaVista = null;
        const arteUltima = (ultima && ultima.art) || '';
        const o = w.options || {};
        fundo.style.backgroundImage = (arteUltima && o.fundo !== false) ? `url("${arteUltima}")` : '';
        ociosoCapa.style.backgroundImage = arteUltima ? `url("${arteUltima}")` : '';
        ociosoCapa.classList.toggle('hidden', !arteUltima || o.capa === false);
        eq.classList.toggle('hidden', !!arteUltima && o.capa !== false);
        ociosoUltima.textContent = ultima
          ? `última: ${ultima.title}${ultima.artist ? ' — ' + ultima.artist : ''}`
          : 'o som do computador aparece aqui';
        return;
      }
      caixa.classList.remove('vazio');
      card.classList.remove('media-parado');
      guardarUltima(m);
      appNome.textContent = m.app || '';
      titulo.textContent = m.title;
      artista.textContent = m.artist || '—';

      // o que aparece é escolha do usuário nas opções do widget
      const o = w.options || {};
      capa.classList.toggle('hidden', o.capa === false);
      controles.classList.toggle('hidden', o.controles === false);
      volCaixa.classList.toggle('hidden', o.volume === false);

      // trocar a imagem a cada ciclo faria o navegador piscar
      const arte = m.art || '';
      const chaveCapa = arte || `sem|${m.app}|${m.title}`;
      if (chaveCapa !== capaVista) {
        capaVista = chaveCapa;
        const imagem = arte ? `url("${arte}")` : capaGerada(m);
        capa.style.backgroundImage = imagem;
        capa.classList.toggle('sem-capa', !arte);
        capa.dataset.letra = arte ? '' : (m.app || m.title || '♪').trim().charAt(0).toUpperCase();
        fundo.style.backgroundImage = o.fundo !== false ? imagem : '';
        fundo.classList.toggle('gerado', !arte);
      }

      const temTempo = typeof m.duration === 'number' && m.duration > 0;
      barra.classList.toggle('hidden', !temTempo);
      tempos.classList.toggle('hidden', !temTempo);
      if (temTempo) {
        preenchido.style.width = Math.min(100, (m.position / m.duration) * 100) + '%';
        agora.textContent = mmss(m.position);
        total.textContent = mmss(m.duration);
      }

      tocar.textContent = m.playing ? '⏸' : '▶';
      anterior.classList.toggle('apagado', m.canPrev === false);
      proximo.classList.toggle('apagado', m.canNext === false);

      // o tocador não tem um texto único que mande no tamanho: cresce tudo
      // junto até preencher o cartão
      const chaveAjuste = `${card.clientWidth}x${card.clientHeight}|${m.title}|` +
        `${JSON.stringify(w.options)}|${temTempo}`;
      if (chaveAjuste !== ultimoAjuste) {
        ultimoAjuste = chaveAjuste;
        requestAnimationFrame(() => {
          preencher(card, ['--esc-capa', '--esc-texto', '--esc-controles'],
            { '--esc-capa': escalaDe(w, 'escCapa'),
              '--esc-texto': escalaDe(w, 'escTexto'),
              '--esc-controles': escalaDe(w, 'escControles') });
          // os botões não precisam ficar enormes: passado certo ponto viram
          // o elemento mais pesado da tela e desequilibram o cartão
          const atual = parseFloat(getComputedStyle(card)
            .getPropertyValue('--esc-controles')) || 1;
          const teto = 1.35 * escalaDe(w, 'escControles');
          if (atual > teto) card.style.setProperty('--esc-controles', teto.toFixed(3));
        });
      }

      const a = (d.agent && d.agent.metrics && d.agent.metrics.audio) || null;
      if (!a) volCaixa.classList.add('hidden');
      if (a) {
        const v = typeof a.volume === 'number' ? a.volume : 0;
        volPreenchido.style.width = (a.muted ? 0 : v) + '%';
        volNumero.textContent = a.muted ? '—' : String(v);
        volIcone.textContent = a.muted ? '🔇' : '🔊';
      }
    };
  },

  volume(card, w, ctx) {
    const box = el('div', 'corpo');
    const meter = el('div', 'bar-meter');
    const fill = el('i');
    meter.append(fill);
    const btns = el('div', 'btns');
    const menos = el('button', 'btn ghost small', '−');
    const mudo = el('button', 'btn ghost small', '🔊');
    const mais = el('button', 'btn ghost small', '+');
    btns.append(menos, mudo, mais);
    card.append(box, meter, btns);

    let atual = 0;
    const mandar = (name, value, btn) => ctx.run(w, { kind: 'volume', name, value }, btn);
    menos.onclick = () => mandar('set', Math.max(0, atual - 10), menos);
    mais.onclick = () => mandar('set', Math.min(100, atual + 10), mais);
    mudo.onclick = () => mandar('toggle', undefined, mudo);
    // tocar na barra leva o volume direto para onde o dedo encostou
    meter.style.cursor = 'pointer';
    meter.onclick = (ev) => {
      const r = meter.getBoundingClientRect();
      mandar('set', Math.round(((ev.clientX - r.left) / r.width) * 100), mudo);
    };

    return () => {
      const d = ctx.data(w);
      card.classList.toggle('offline', !d.agent || !d.agent.online);
      const a = d.data || {};
      atual = typeof a.volume === 'number' ? a.volume : 0;
      box.innerHTML = '';
      const big = el('div', 'big', a.muted ? 'mudo' : String(atual));
      if (!a.muted) big.append(el('span', 'unit', '%'));
      box.append(big);
      fill.style.width = (a.muted ? 0 : atual) + '%';
      mudo.textContent = a.muted ? '🔇' : '🔊';
    };
  },

  note(card, w) {
    const text = el('div', 'note-text');
    card.append(text);
    return () => { text.textContent = (w.options && w.options.text) || ''; };
  },

  label(card, w) {
    const text = el('div', 'label-text');
    card.append(text);
    return () => { text.textContent = (w.options && w.options.text) || ''; };
  },

  image(card, w) {
    const img = el('img', 'widget-img');
    img.alt = w.title || '';
    card.append(img);
    let last = 0;
    return () => {
      const o = w.options || {};
      if (!o.url) { img.removeAttribute('src'); return; }
      const every = Number(o.refresh || 0) * 1000;
      const now = Date.now();
      if (!img.src || (every > 0 && now - last > every)) {
        last = now;
        // o parametro quebra o cache quando a imagem muda no mesmo endereco
        img.src = every > 0 ? `${o.url}${o.url.includes('?') ? '&' : '?'}_=${now}` : o.url;
      }
    };
  },

  agents(card, w, ctx) {
    const rows = el('div', 'rows');
    card.append(rows);
    return () => {
      rows.innerHTML = '';
      for (const a of ctx.agents()) {
        const row = el('div', 'row');
        const left = el('span', 'label');
        left.append(el('span', 'dot' + (a.online ? ' on' : '')), document.createTextNode(' ' + a.name));
        row.append(left, el('span', 'value', a.online ? 'online' : 'offline'));
        rows.append(row);
      }
      if (!rows.children.length) rows.append(el('div', 'dim small', 'nenhum computador'));
    };
  },

  ha(card, w, ctx) {
    const rows = el('div', 'rows');
    card.append(rows);
    return () => {
      rows.innerHTML = '';
      const wanted = String((w.options && w.options.entities) || '')
        .split('\n').map(s => s.trim()).filter(Boolean);
      if (!wanted.length) {
        rows.append(el('div', 'dim small', 'liste as entidades nas opções'));
        return;
      }
      for (const id of wanted) {
        const st = ctx.haState(id);
        const row = el('div', 'row');
        row.append(el('span', 'label', (st && st.attributes && st.attributes.friendly_name) || id));
        const value = st ? st.state : '—';
        if (w.options.toggle !== false && st && ['on', 'off'].includes(value)) {
          const btn = el('button', 'btn ghost small', value === 'on' ? 'Ligado' : 'Desligado');
          btn.onclick = () => ctx.haToggle(id, value === 'on', btn);
          row.append(btn);
        } else {
          const unit = (st && st.attributes && st.attributes.unit_of_measurement) || '';
          row.append(el('span', 'value', `${value} ${unit}`.trim()));
        }
        rows.append(row);
      }
    };
  },

  'ha-value'(card, w, ctx) {
    const box = el('div', 'corpo');
    card.append(box);
    return () => {
      const st = ctx.haState((w.options && w.options.entity) || '');
      box.innerHTML = '';
      const unit = (w.options && w.options.unit)
        || (st && st.attributes && st.attributes.unit_of_measurement) || '';
      const num = st ? Number(st.state) : NaN;
      const shown = Number.isNaN(num) ? (st ? st.state : '—') : human(num, unit).n;
      const big = el('div', 'big', String(shown));
      if (unit) big.append(el('span', 'unit', unit));
      box.append(big);
      if (st && st.attributes && st.attributes.friendly_name) {
        box.append(el('div', 'sub', st.attributes.friendly_name));
      }
    };
  },

  'ha-button'(card, w, ctx) {
    const box = el('div', 'btns');
    card.append(box);
    let drawn = '';
    return () => {
      const list = String((w.options && w.options.entities) || '')
        .split('\n').map(s => s.trim()).filter(Boolean);
      const key = list.join('|');
      if (key === drawn) return;
      drawn = key;
      box.innerHTML = '';
      if (!list.length) { box.append(el('div', 'dim small', 'liste cenas nas opções')); return; }
      for (const id of list) {
        const st = ctx.haState(id);
        const btn = el('button', 'btn ghost small',
          (st && st.attributes && st.attributes.friendly_name) || id.split('.').pop());
        btn.onclick = () => ctx.haRun(id, btn);
        box.append(btn);
      }
    };
  },

  weather(card, w, ctx) {
    const box = el('div', 'clima');
    card.append(box);
    return () => {
      const c = (ctx.data(w) || {}).data;
      box.innerHTML = '';
      if (!c || typeof c.temp !== 'number') {
        box.append(el('div', 'dim small', 'escolha a entidade de clima em Geral'));
        return;
      }
      const topo = el('div', 'clima-topo');
      topo.append(el('span', 'clima-ico', CLIMA_ICONE[c.condicao] || '🌡️'));
      const graus = el('span', 'big', c.temp.toFixed(0));
      graus.append(el('span', 'unit', c.unidade || '°C'));
      topo.append(graus);
      box.append(topo);
      box.append(el('div', 'sub', CLIMA_TEXTO[c.condicao] || c.condicao || ''));
      const extras = [];
      if (typeof c.sensacao === 'number') extras.push(`sensação ${c.sensacao.toFixed(0)}°`);
      if (typeof c.umidade === 'number') extras.push(`${c.umidade}% umidade`);
      if (extras.length) box.append(el('div', 'sub', extras.join(' · ')));
    };
  },

  agenda(card, w, ctx) {
    const rows = el('div', 'rows');
    card.append(rows);
    let ultimo = '';
    return () => {
      const eventos = (ctx.data(w) || {}).data;
      const alexa = w.type === 'alexa-reminders';
      rows.innerHTML = '';
      if (!Array.isArray(eventos)) {
        rows.append(el('div', 'dim small',
          alexa ? 'aguardando o Home Assistant' : 'liste suas agendas em Geral'));
        return;
      }
      if (!eventos.length) {
        rows.append(el('div', 'dim small', alexa ? 'nenhum lembrete' : 'nada por enquanto'));
        return;
      }
      const comEcho = alexa && !(w.options && w.options.showDevice === false);
      const limite = Number((w.options && w.options.max) || 6);
      let ultimoDia = '';
      for (const ev of eventos.slice(0, limite)) {
        // cabeçalho de dia só quando muda, como numa agenda de papel
        const dia = diaDoEvento(ev.when);
        if (dia !== ultimoDia) {
          ultimoDia = dia;
          rows.append(el('div', 'agenda-dia', dia));
        }
        const row = el('div', 'row agenda-evento');
        row.append(el('span', 'label',
          comEcho && ev.device ? `${ev.title} · ${ev.device}` : ev.title));
        row.append(el('span', 'value', ev.diaInteiro ? 'dia todo' : horaDoEvento(ev.when)));
        rows.append(row);
      }
      // com poucos itens, centrar fica melhor que grudar no topo
      rows.classList.toggle('centraliza', rows.children.length <= 2);
      // o texto cresce até preencher, como na agenda do PhoneBox
      const chave = `${card.clientWidth}x${card.clientHeight}|${eventos.length}|` +
        `${JSON.stringify(w.options)}`;
      if (chave !== ultimo) {
        ultimo = chave;
        requestAnimationFrame(() => preencher(card, ['--esc-eventos', '--esc-dias'],
          { '--esc-eventos': escalaDe(w, 'escEventos'),
            '--esc-dias': escalaDe(w, 'escDias') }, 2.4));
      }
    };
  },

  jarvis(card, w, ctx) {
    const voz = ctx.voz;
    const box = el('div', 'jarvis');
    const log = el('div', 'rows');
    log.style.flex = '1';
    const form = document.createElement('form');
    form.style.cssText = 'display:flex;gap:8px;margin-top:10px';
    const input = el('input');
    input.type = 'text';
    input.placeholder = 'Pergunte ao Jarvis…';
    input.autocomplete = 'off';
    const send = el('button', 'btn primary', 'Enviar');
    send.type = 'submit';
    // o microfone só existe no app do celular
    const mic = el('button', 'btn jarvis-mic', '🎤');
    mic.type = 'button';
    mic.title = 'Falar com o Jarvis';
    mic.onclick = () => voz.ouvir();
    form.append(input);
    if (voz && voz.disponivel()) form.append(mic);
    form.append(send);
    box.append(log, form);
    box.style.cssText = 'display:flex;flex-direction:column;flex:1;min-height:0';
    card.append(box);

    const draw = () => {
      if (!card.isConnected) { voz.ouvintes.delete(draw); return; }
      log.innerHTML = '';
      for (const t of voz.conversa.slice(-8)) {
        log.append(el('div', 'dim small', t.q));
        const a = el('div', 'note-text', t.a);
        a.style.cssText = 'background:var(--card-2);padding:8px 11px;border-radius:9px';
        if (t.err) a.style.color = 'var(--err)';
        log.append(a);
      }
      log.scrollTop = log.scrollHeight;
      mic.dataset.estado = voz.estado;
      mic.textContent = { ouvindo: '● ouvindo', pensando: '…', falando: '🔊' }[voz.estado] || '🎤';
    };
    voz.ouvintes.add(draw);

    form.onsubmit = async (ev) => {
      ev.preventDefault();
      const text = input.value.trim();
      if (!text) return;
      input.value = '';
      send.disabled = true;
      // por escrito também responde falando, se a voz estiver ligada
      await voz.perguntar({ texto: text });
      send.disabled = false;
      input.focus();
    };
    draw();
    return () => {};
  },

  pagebuttons(card, w, ctx) {
    const box = el('div', 'btns');
    card.append(box);
    let drawn = '';
    return () => {
      const pages = ctx.pages();
      const key = pages.map(p => p.id).join('|') + '>' + ctx.currentPage();
      if (key === drawn) return;
      drawn = key;
      box.innerHTML = '';
      for (const page of pages) {
        const btn = el('button', 'btn ghost small', page.name);
        if (page.id === ctx.currentPage()) btn.classList.remove('ghost');
        btn.onclick = () => ctx.goPage(page.id);
        box.append(btn);
      }
    };
  },
};

// Desenha um widget num container. Devolve a funcao que atualiza os dados.
// O cartao vai na posicao exata do layout (x, y), para a tela ser igual em todo
// lugar: painel, previa e, depois, o aplicativo.
export function mount(container, widget, ctx) {
  const build = PRIMITIVES[widget.primitive];
  const card = el('section', 'widget');
  card.dataset.id = widget.id;
  card.style.gridColumn = `${(widget.x || 0) + 1} / span ${Math.min(12, widget.w || 3)}`;
  card.style.gridRow = `${(widget.y || 0) + 1} / span ${widget.h || 2}`;
  aplicarEscalas(card, widget);
  const semTitulo = (widget.options || {}).semTitulo === true;
  if (widget.title && widget.primitive !== 'label' && !semTitulo) {
    card.append(el('h2', null, widget.title));
  }
  if (!build) {
    card.append(el('div', 'dim small', `widget "${widget.primitive}" desconhecido`));
    container.append(card);
    return () => {};
  }
  const update = build(card, widget, ctx);
  container.append(card);
  return update;
}

// As fotos guardadas no server, uma de cada vez, com uma transição suave.
// Duas camadas se revezam para a troca não piscar.
function criarSlides(w, ctx) {
  const palco = el('div', 'fotos');
  const a = el('div', 'foto'), b = el('div', 'foto');
  const fundoA = el('div', 'foto-fundo'), fundoB = el('div', 'foto-fundo');
  a.append(fundoA, el('div', 'foto-img')); b.append(fundoB, el('div', 'foto-img'));
  const aviso = el('div', 'fotos-aviso dim small');
  palco.append(a, b, aviso);
  let camada = 0, fila = [], atual = null, ultimaTroca = 0, listaVista = '', trocando = false;

  const embaralhar = (lista) => {
    const l = lista.slice();
    for (let i = l.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [l[i], l[j]] = [l[j], l[i]];
    }
    return l;
  };
  const trocar = async (lista) => {
    if (trocando) return;
    trocando = true;
    try {
      if (!fila.length) {
        fila = (w.options || {}).aleatorio === false ? lista.slice() : embaralhar(lista);
        // a mesma foto não aparece duas vezes seguidas na virada da fila
        if (fila.length > 1 && fila[0] === atual) fila.push(fila.shift());
      }
      const h = fila.shift();
      const url = await ctx.foto(h);
      if (!url) return;
      const proxima = camada === 0 ? b : a;
      const anterior = camada === 0 ? a : b;
      const o = w.options || {};
      const { modo, ar } = await enquadramento(o.ajuste, url, palco);
      const img = proxima.querySelector('.foto-img');
      img.style.backgroundImage = `url("${url}")`;
      // cortando, puxa o corte para cima: os rostos costumam estar no alto
      img.style.backgroundPosition = modo === 'cover' ? 'center 30%' : 'center';
      // foto inteira vira um cartão com sombra, do formato da própria foto,
      // flutuando sobre ela mesma desfocada
      proxima.classList.toggle('encaixada', modo === 'contain');
      proxima.style.setProperty('--ar', String(ar || 1));
      proxima.querySelector('.foto-fundo').style.backgroundImage =
        modo === 'contain' ? `url("${url}")` : '';
      // movimento lento enquanto a foto está na tela, cada vez para um lado
      const intervalo = Math.max(5, Number(o.intervalo) || 30);
      proxima.style.animation = 'none';
      void proxima.offsetWidth;   // reinicia a animação na camada reaproveitada
      if (o.movimento !== false) {
        const lado = () => (Math.random() * 2 - 1).toFixed(2);
        const perto = Math.random() < 0.5;
        const zoom = modo === 'cover' ? 1.12 : 1.05;
        proxima.style.setProperty('--kb-de', perto ? 1 : zoom);
        proxima.style.setProperty('--kb-ate', perto ? zoom : 1);
        proxima.style.setProperty('--kb-x', modo === 'cover' ? `${lado() * 3}%` : '0%');
        proxima.style.setProperty('--kb-y', modo === 'cover' ? `${lado() * 2}%` : '0%');
        proxima.style.animation = `ken-burns ${intervalo + 3}s ease-in-out forwards`;
      } else {
        proxima.style.animation = '';
      }
      proxima.classList.add('visivel');
      anterior.classList.remove('visivel');
      camada = 1 - camada;
      atual = h;
      ultimaTroca = Date.now();
    } finally { trocando = false; }
  };
  const atualizar = () => {
    const lista = ((ctx.data({ source: { server: 'fotos' } }) || {}).data) || [];
    aviso.textContent = lista.length ? ''
      : 'nenhuma foto ainda — escolha a pasta em Geral › Porta-retrato';
    aviso.classList.toggle('hidden', lista.length > 0);
    if (!lista.length) return;
    const chave = lista.join(',');
    if (chave !== listaVista) {
      listaVista = chave;
      fila = fila.filter(h => lista.includes(h));
    }
    const intervalo = Math.max(5, Number((w.options || {}).intervalo) || 30) * 1000;
    if (!atual || Date.now() - ultimaTroca >= intervalo) trocar(lista);
  };
  return { palco, atualizar };
}

// Um mês em grade, de domingo a sábado, com hoje marcado.
function criarCalendario() {
  const node = el('div', 'calendario');
  let visto = '';
  const atualizar = (d) => {
    const chave = d.toDateString();
    if (chave === visto) return;
    visto = chave;
    node.innerHTML = '';
    for (const n of ['D', 'S', 'T', 'Q', 'Q', 'S', 'S']) node.append(el('span', 'cal-sem', n));
    const primeiro = new Date(d.getFullYear(), d.getMonth(), 1);
    const total = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    for (let i = 0; i < primeiro.getDay(); i++) node.append(el('span', 'cal-vazio'));
    for (let dia = 1; dia <= total; dia++) {
      const fds = new Date(d.getFullYear(), d.getMonth(), dia).getDay();
      node.append(el('span', 'cal-dia' + (dia === d.getDate() ? ' hoje' : '')
        + (fds === 0 || fds === 6 ? ' fds' : ''), String(dia)));
    }
  };
  return { node, atualizar };
}

// "sexta-feira, 11 de dezembro" -> "Sexta-feira, 11 de dezembro" (o CSS capitalize
// poria "De" maiúsculo também)
function maiuscula(t) { return t ? t[0].toUpperCase() + t.slice(1) : t; }

// Escolhe entre cortar a foto para preencher ("cover") e mostrá-la inteira
// ("contain"). No automático, corta só quando o formato da foto é parecido
// com o do espaço: uma foto em pé num cartão deitado perderia as cabeças.
async function enquadramento(escolha, url, palco) {
  const foto = await new Promise((ok) => {
    const im = new Image();
    im.onload = () => ok(im.naturalWidth / im.naturalHeight);
    im.onerror = () => ok(null);
    im.src = url;
  });
  if (escolha === 'cover' || escolha === 'contain') return { modo: escolha, ar: foto };
  if (!foto || !palco.clientHeight) return { modo: 'cover', ar: foto };
  // com o vidro por cima, o espaço que sobra para a foto é o lado livre
  const sobre = palco.closest('.moldura.estilo-sobre');
  const largura = palco.clientWidth * (sobre ? 0.6 : 1);
  const espaco = largura / palco.clientHeight;
  const razao = foto / espaco;
  return { modo: (razao > 0.8 && razao < 1.25) ? 'cover' : 'contain', ar: foto };
}

// ---------------------------------------------------------------- relógio de pixels
// Um relógio desenhado numa matriz de LEDs, como os relógios de pixel art de
// mesa: a hora em dígitos grandes, a data, a temperatura com um desenho do
// tempo, o próximo compromisso passando em letreiro e um jardinzinho embaixo.
// Trazido do PhoneBox; aqui o tempo vem do Home Assistant e o compromisso da
// agenda e dos lembretes da Alexa. A matriz se adapta ao tamanho do cartão.

// fonte 5x7: linhas de cima para baixo, o bit (l-1-x) acende a coluna x
const PX_G = {};
const pxDef = (chars, l, ...rows) => { for (const c of chars) PX_G[c] = [l, rows]; };
pxDef('0', 5, 0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E);
pxDef('1', 5, 0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E);
pxDef('2', 5, 0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F);
pxDef('3', 5, 0x1F, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0E);
pxDef('4', 5, 0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02);
pxDef('5', 5, 0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E);
pxDef('6', 5, 0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E);
pxDef('7', 5, 0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08);
pxDef('8', 5, 0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E);
pxDef('9', 5, 0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C);
pxDef('A', 5, 0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11);
pxDef('B', 5, 0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E);
pxDef('C', 5, 0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E);
pxDef('D', 5, 0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C);
pxDef('E', 5, 0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F);
pxDef('F', 5, 0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10);
pxDef('G', 5, 0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F);
pxDef('H', 5, 0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11);
pxDef('I', 3, 0x07, 0x02, 0x02, 0x02, 0x02, 0x02, 0x07);
pxDef('J', 5, 0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C);
pxDef('K', 5, 0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11);
pxDef('L', 5, 0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F);
pxDef('M', 5, 0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11);
pxDef('N', 5, 0x11, 0x11, 0x19, 0x15, 0x13, 0x11, 0x11);
pxDef('O', 5, 0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E);
pxDef('P', 5, 0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10);
pxDef('Q', 5, 0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D);
pxDef('R', 5, 0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11);
pxDef('S', 5, 0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E);
pxDef('T', 5, 0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04);
pxDef('U', 5, 0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E);
pxDef('V', 5, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04);
pxDef('W', 5, 0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0A);
pxDef('X', 5, 0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11);
pxDef('Y', 5, 0x11, 0x11, 0x11, 0x0A, 0x04, 0x04, 0x04);
pxDef('Z', 5, 0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F);
pxDef(':', 2, 0, 3, 3, 0, 3, 3, 0);
pxDef('.', 1, 0, 0, 0, 0, 0, 0, 1);
pxDef(',', 2, 0, 0, 0, 0, 0, 1, 2);
pxDef('-', 3, 0, 0, 0, 7, 0, 0, 0);
pxDef('+', 5, 0, 0x04, 0x04, 0x1F, 0x04, 0x04, 0);
pxDef('/', 5, 0x01, 0x01, 0x02, 0x04, 0x08, 0x10, 0x10);
pxDef('%', 5, 0x18, 0x19, 0x02, 0x04, 0x08, 0x13, 0x03);
pxDef('!', 1, 1, 1, 1, 1, 1, 0, 1);
pxDef('?', 5, 0x0E, 0x11, 0x01, 0x02, 0x04, 0x00, 0x04);
pxDef('&', 5, 0x0C, 0x12, 0x14, 0x08, 0x15, 0x12, 0x0D);
pxDef('(', 3, 1, 2, 4, 4, 4, 2, 1);
pxDef(')', 3, 4, 2, 1, 1, 1, 2, 4);
pxDef('°', 3, 2, 5, 2, 0, 0, 0, 0);
pxDef(' ', 3, 0, 0, 0, 0, 0, 0, 0);

/** Maiúsculas sem acento ("Terça" → "TERCA"); o que a fonte não tem vira espaço. */
const pxNorm = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase()
  .split('').map((c) => (PX_G[c] ? c : ' ')).join('').replace(/\s+/g, ' ').trim();
const pxLarg = (s) => { let l = 0; for (const c of s) l += PX_G[c][0] + 1; return Math.max(0, l - 1); };

// desenhos 11x11 do tempo; cada letra é uma cor da paleta
const PX_PAL = { Y: '#fbbf24', M: '#fde68a', W: '#e5e7eb', G: '#6b7280', B: '#60a5fa', S: '#f8fafc', '*': '#cbd5e1' };
const PX_NUVEM = ['....WWW....', '...WWWWW...', '.WWWWWWWWW.', 'WWWWWWWWWWW', 'WWWWWWWWWWW', '.GGGGGGGGG.'];
const PX_SPR = {
  sol: ['.....Y.....', '.Y.......Y.', '....YYY....', '...YYYYY...', '..YYYYYYY..', 'Y.YYYYYYY.Y', '..YYYYYYY..', '...YYYYY...', '....YYY....', '.Y.......Y.', '.....Y.....'],
  lua: ['....MMMM...', '..MMMMM..*.', '.MMMMM.....', '.MMMM......', 'MMMM.......', 'MMMM.....*.', 'MMMM.......', '.MMMM......', '.MMMMM.....', '..MMMMM....', '....MMMM...'],
  parcial: ['..Y........', 'Y.Y.Y......', '.YYY.......', 'YYYYYWWW...', '.YYYWWWWW..', 'Y.WWWWWWWWW', '..WWWWWWWWW', '..WWWWWWWWW', '...GGGGGGG.', '...........', '...........'],
  nuvem: ['...........', '...........', '...........', ...PX_NUVEM, '...........', '...........'],
  chuva: [...PX_NUVEM, '...........', '..B...B..B.', '.B...B..B..', '...........', '..B...B..B.'],
  neve: [...PX_NUVEM, '...........', '.S...S...S.', '...S...S...', '.S...S...S.', '...........'],
  raio: [...PX_NUVEM, '......Y....', '.....Y.....', '....YYY....', '.....Y.....', '....Y......'],
  neblina: ['...........', '...........', 'GGGGGGGG...', '...........', '..GGGGGGGGG', '...........', 'GGGGGGGGG..', '...........', '...GGGGGGGG', '...........', '...........'],
};
// as condições do Home Assistant viram um dos desenhos
function pxCeu(condicao, dia) {
  if (!condicao) return null;
  if (condicao === 'clear-night') return 'lua';
  if (condicao === 'sunny') return dia ? 'sol' : 'lua';
  if (condicao === 'partlycloudy') return dia ? 'parcial' : 'nuvem';
  if (condicao === 'fog') return 'neblina';
  if (/snow|hail/.test(condicao)) return 'neve';
  if (/lightning|exceptional/.test(condicao)) return 'raio';
  if (/rain|pouring/.test(condicao)) return 'chuva';
  return 'nuvem';
}

const PX_COLUNAS = { pequenos: 120, medios: 96, grandes: 72 };
const PX_FLORES = ['#f472b6', '#facc15', '#a78bfa', '#fb7185', '#38bdf8'];

function relogioPixel(card, w, ctx) {
  const o = () => w.options || {};
  const canvas = document.createElement('canvas');
  canvas.className = 'pixel-relogio';
  card.append(canvas);
  const g = canvas.getContext('2d');
  let C = 0, R = 0, fundo = null, chaveTam = '', letreiro = 0, rolagem = 0, chaveOpc = '';

  const pontos = (c, celulas, led) => {
    const sx = canvas.width / C, sy = canvas.height / R, s = Math.min(sx, sy);
    c.beginPath();
    for (let i = 0; i < celulas.length; i += 2) {
      const cx = (celulas[i] + 0.5) * sx, cy = (celulas[i + 1] + 0.5) * sy;
      if (led) { c.moveTo(cx + s * 0.4, cy); c.arc(cx, cy, s * 0.4, 0, Math.PI * 2); }
      else c.rect(cx - s * 0.45, cy - s * 0.45, s * 0.9, s * 0.9);
    }
    c.fill();
  };
  const medir = () => {
    const l = canvas.clientWidth, a = canvas.clientHeight;
    if (!l || !a) return false;
    const dpr = window.devicePixelRatio || 1;
    C = PX_COLUNAS[o().tamanho] || PX_COLUNAS.medios;
    R = Math.max(12, Math.floor(a / (l / C)));
    canvas.width = Math.round(l * dpr);
    canvas.height = Math.round(a * dpr);
    // a matriz apagada é desenhada uma vez por tamanho e copiada a cada quadro
    fundo = document.createElement('canvas');
    fundo.width = canvas.width; fundo.height = canvas.height;
    const b = fundo.getContext('2d');
    b.fillStyle = '#000'; b.fillRect(0, 0, fundo.width, fundo.height);
    if (o().apagados !== false) {
      const todas = [];
      for (let y = 0; y < R; y++) for (let x = 0; x < C; x++) todas.push(x, y);
      b.fillStyle = 'rgba(255,255,255,0.055)';
      pontos(b, todas, o().estilo !== 'pixel');
    }
    chaveTam = `${l}x${a}`;
    return true;
  };

  function proximoEvento() {
    const fonte = o().evento || 'ambos';
    if (fonte === 'nenhum') return '';
    const srv = (n) => ((ctx.data({ source: { server: n } }) || {}).data) || [];
    const lista = [
      ...(fonte !== 'alexa' ? srv('agenda') : []),
      ...(fonte !== 'agenda' ? srv('alexa') : []),
    ].filter(e => e && e.when && e.title);
    const agora = new Date();
    const hojeTxt = agora.toDateString();
    const futuros = lista.map(e => ({ ...e, d: new Date(e.when.length === 10 ? e.when + 'T00:00:00' : e.when) }))
      // o dia inteiro vale até o fim do dia; o com hora, até a hora passar
      .filter(e => e.when.length === 10 ? e.d >= new Date(hojeTxt) : e.d >= agora)
      .sort((a, b) => a.d - b.d);
    const e = futuros[0];
    if (!e) return '';
    const dif = Math.round((new Date(e.d.toDateString()) - new Date(hojeTxt)) / 864e5);
    const dia = dif <= 0 ? 'hoje' : dif === 1 ? 'amanha'
      : e.d.toLocaleDateString('pt-BR', { weekday: 'short' });
    const hora = e.when.length === 10 ? '' : ' ' + e.d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    return pxNorm(`${dia}${hora} ${e.title}`);
  }

  function desenhar() {
    if (!canvas.isConnected) { parar(); return; }
    if (!canvas.getClientRects().length) return;
    const op = o();
    const opc = JSON.stringify(op);
    if (opc !== chaveOpc) { chaveOpc = opc; chaveTam = ''; }
    if (`${canvas.clientWidth}x${canvas.clientHeight}` !== chaveTam && !medir()) return;
    const led = op.estilo !== 'pixel';
    const cor = {
      hora: op.corHora || '#ff5fa2', data: op.corData || '#7dd3fc',
      temp: op.corTemp || '#fbbf24', evento: op.corEvento || '#a7f3d0',
    };
    const quadro = new Map();
    const px = (x, y, c) => {
      if (x < 0 || y < 0 || x >= C || y >= R) return;
      let a = quadro.get(c); if (!a) quadro.set(c, (a = [])); a.push(x, y);
    };
    const texto = (s, x, y, c, sc = 1, corte = null) => {
      for (const ch of s) {
        const [l, linhas] = PX_G[ch];
        for (let ry = 0; ry < 7; ry++) for (let rx = 0; rx < l; rx++) {
          if (!(linhas[ry] >> (l - 1 - rx) & 1)) continue;
          for (let dy = 0; dy < sc; dy++) for (let dx = 0; dx < sc; dx++) {
            const X = x + rx * sc + dx;
            if (corte && (X < corte[0] || X > corte[1])) continue;
            px(X, y + ry * sc + dy, c);
          }
        }
        x += (l + 1) * sc;
      }
    };
    const desenho = (nome, x, y, sc = 1) => {
      (PX_SPR[nome] || []).forEach((r, ry) => [...r].forEach((k, rx) => {
        if (!PX_PAL[k]) return;
        for (let dy = 0; dy < sc; dy++) for (let dx = 0; dx < sc; dx++) px(x + rx * sc + dx, y + ry * sc + dy, PX_PAL[k]);
      }));
    };

    const agora = new Date();
    const H = agora.getHours();
    const pisca = agora.getSeconds() % 2 === 0;
    const hh = String(H).padStart(2, '0'), mm = String(agora.getMinutes()).padStart(2, '0');
    const p = 1;
    const c = op.clima === false ? null : (ctx.data({ source: { server: 'weather' } }) || {}).data;
    const ceu = c ? pxCeu(c.condicao, H >= 6 && H < 18) : null;
    const temp = c && typeof c.temp === 'number' ? pxNorm(`${Math.round(c.temp)}°C`) : '';
    const dataS = op.data === false ? '' : pxNorm(agora.toLocaleDateString('pt-BR',
      { weekday: 'short', day: 'numeric', month: 'short' }).replace(/[.,]/g, '').replace(/ de /gi, ' '));
    // o texto pequeno dobra numa matriz grande, se a data ainda couber ao lado do desenho
    const ss = R >= 60 && pxLarg(dataS) * 2 + (ceu ? 22 : 0) + 6 <= C ? 2 : 1, linhaA = 7 * ss + 2;
    const evento = proximoEvento();

    // o espaço sob a hora, de baixo para cima: cenário, letreiro, data e temperatura
    const cena = op.cena === 'nenhuma' ? '' : (op.cena || 'jardim');
    let evA = evento ? linhaA : 0;
    const linhasInfo = (dataS ? 1 : 0) + (temp ? 1 : 0);
    let spSc = ceu && C >= 80 && pxLarg(dataS) * ss + 22 * ss + 6 <= C ? 2 * ss : ss;
    let infoA = Math.max(linhasInfo * linhaA, ceu ? 11 * spSc + 1 : 0);
    const lh = pxLarg(`${hh}:${mm}`);
    // a hora fica do tamanho que a largura deixa; o resto cede só quando falta altura
    const scL = Math.floor((C - 2 * p) / lh);
    const minimo = Math.min(2, scL);
    // o cenário quer a sua altura, mas aceita menos (até 5 linhas) antes de sair
    const desejada = { jardim: 6, mar: 6, montanhas: Math.min(12, Math.round(R * 0.22)),
      cidade: Math.min(14, Math.round(R * 0.26)) }[cena] || 0;
    let cenaA = 0;
    const encaixarCena = () => {
      const sobra = R - 2 * p - evA - infoA - 2 - 7 * minimo;
      cenaA = cena && R >= 24 ? Math.min(desejada, sobra) : 0;
      if (cenaA < 5) cenaA = 0;
    };
    encaixarCena();
    const scA = () => Math.floor((R - 2 * p - cenaA - evA - infoA - 2) / 7);
    const curto = () => scA() < minimo || (cena && !cenaA);
    // quem cede primeiro: o desenho do tempo encolhe, depois sai o letreiro,
    // depois a data e o tempo; o cenário é o último
    if (curto() && spSc > ss) { spSc = ss; infoA = Math.max(linhasInfo * linhaA, ceu ? 11 * spSc + 1 : 0); encaixarCena(); }
    if (curto() && evA) { evA = 0; encaixarCena(); }
    if (curto() && infoA) { infoA = 0; encaixarCena(); }
    const sc = Math.max(1, Math.min(scL, scA()));

    // o fundo vai primeiro, para o texto ficar por cima dele
    const noite = H < 6 || H >= 18;
    if (op.estrelas) pxEstrelas(px, C, R - cenaA, agora.getSeconds());
    if (cenaA) pxCena(cena, px, C, R, cenaA, noite);

    const tx = op.alinhar === 'esquerda' ? p + 1 : Math.max(p, Math.floor((C - lh * sc) / 2));
    const ty = p + 1;
    texto(hh, tx, ty, cor.hora, sc);
    const xDois = tx + (pxLarg(hh) + 1) * sc;
    if (pisca) texto(':', xDois, ty, cor.hora, sc);   // os dois-pontos piscam a cada segundo
    texto(mm, xDois + 3 * sc, ty, cor.hora, sc);

    let y = ty + 7 * sc + Math.max(2, Math.floor((R - ty - 7 * sc - cenaA - evA - infoA) / 2));
    if (infoA) {
      const spL = ceu ? 11 * spSc : 0;
      const esq = p + 1, dir = C - p - 1 - spL;
      let ly = y + Math.max(0, Math.floor((infoA - linhasInfo * linhaA) / 2));
      if (dataS) { texto(dataS, esq, ly, cor.data, ss, [0, dir - 2]); ly += linhaA; }
      if (temp) texto(temp, esq, ly, cor.temp, ss);
      if (ceu) desenho(ceu, C - p - 1 - spL, y, spSc);
      y += infoA + 1;
    }

    // próximo compromisso: corre como letreiro quando não cabe
    const rola = evA && pxLarg(evento) * ss > C - 2 * p - 2;
    if (evA) {
      if (!rola) { texto(evento, p + 1, y, cor.evento, ss); rolagem = 0; }
      else {
        const vao = pxLarg(evento) * ss + 16, d = rolagem % vao;
        texto(evento, p + 1 - d, y, cor.evento, ss, [p + 1, C - p - 2]);
        texto(evento, p + 1 - d + vao, y, cor.evento, ss, [p + 1, C - p - 2]);
      }
    }

    g.drawImage(fundo, 0, 0);
    for (const [k, cel] of quadro) { g.fillStyle = k; pontos(g, cel, led); }

    if (rola && !letreiro) letreiro = setInterval(() => { rolagem++; desenhar(); }, 90);
    if (!rola && letreiro) { clearInterval(letreiro); letreiro = 0; }
  }

  // o painel atualiza a cada 2 s; os dois-pontos piscam a cada 1 s
  const relogio = setInterval(desenhar, 1000);
  function parar() {
    clearInterval(relogio);
    if (letreiro) clearInterval(letreiro);
    letreiro = 0;
  }
  requestAnimationFrame(desenhar);
  return desenhar;
}
PRIMITIVES['relogio-pixel'] = relogioPixel;

// número fixo por posição: o cenário não "treme" de um quadro para o outro
const pxSorte = (n) => { const x = Math.sin(n * 12.9898) * 43758.5453; return x - Math.floor(x); };

// estrelas espalhadas, algumas piscando devagar
function pxEstrelas(px, C, ate, seg) {
  const n = Math.round(C * ate / 70);
  for (let i = 0; i < n; i++) {
    const x = Math.floor(pxSorte(i + 1) * C), y = Math.floor(pxSorte(i + 101) * ate);
    const brilho = (i + seg) % 7 === 0 ? '#ffffff' : (i % 3 ? '#475569' : '#94a3b8');
    px(x, y, brilho);
  }
}

// os cenários da faixa de baixo; cada um com a sua altura `a`
function pxCena(cena, px, C, R, a, noite) {
  const base = R - a;
  if (cena === 'jardim') {
    const gy = R - 2;
    for (let x = 0; x < C; x++) {
      px(x, gy + 1, x % 3 === 0 ? '#15803d' : '#16a34a');
      if ((x * 7) % 5 !== 0) px(x, gy, (x * 13) % 4 === 0 ? '#15803d' : '#22c55e');
    }
    const n = Math.max(2, Math.floor(C / 14));
    for (let i = 0; i < n; i++) {
      const fx = Math.round(((i + 0.5) * C) / n + ((i * 37) % 5) - 2);
      const fc = PX_FLORES[i % PX_FLORES.length];
      px(fx, gy - 1, '#22c55e'); px(fx, gy - 2, '#22c55e'); px(fx - 1, gy - 2, '#16a34a');
      px(fx, gy - 4, fc); px(fx - 1, gy - 3, fc); px(fx + 1, gy - 3, fc); px(fx, gy - 3, '#fde047');
    }
    return;
  }
  if (cena === 'mar') {
    const ondas = noite ? ['#1e3a8a', '#1d4ed8', '#2563eb'] : ['#0369a1', '#0ea5e9', '#38bdf8'];
    for (let y = base; y < R; y++) {
      for (let x = 0; x < C; x++) {
        const crista = y === base && Math.sin((x + Date.now() / 900) / 3) > 0.55;
        const k = crista ? (noite ? '#93c5fd' : '#e0f2fe') : ondas[(x + y * 2) % 3 === 0 ? 0 : (y - base) % 2 + 1];
        if (y === base && !crista) continue;
        px(x, y, k);
      }
    }
    return;
  }
  if (cena === 'montanhas') {
    // duas cordilheiras: a de trás mais clara, a da frente mais escura
    const tras = noite ? '#334155' : '#64748b', frente = noite ? '#1e293b' : '#15803d';
    const neve = noite ? '#cbd5e1' : '#f8fafc';
    for (let x = 0; x < C; x++) {
      const h1 = Math.round(a * (0.55 + 0.45 * Math.abs(Math.sin(x / 9 + 1))));
      const h2 = Math.round(a * (0.3 + 0.3 * Math.abs(Math.sin(x / 6 + 4))));
      // neve só no alto dos picos mais altos
      for (let y = R - h1; y < R; y++) px(x, y, y < R - h1 + 2 && h1 >= a * 0.96 ? neve : tras);
      for (let y = R - h2; y < R; y++) px(x, y, frente);
    }
    return;
  }
  if (cena === 'cidade') {
    // prédios de alturas sorteadas, com janelas acesas à noite
    let x = 0, i = 0;
    while (x < C) {
      const larg = 4 + Math.floor(pxSorte(i + 7) * 6);
      const alt = Math.max(3, Math.round(a * (0.35 + 0.65 * pxSorte(i + 31))));
      const parede = noite ? (i % 2 ? '#1e293b' : '#273449') : (i % 2 ? '#64748b' : '#78869a');
      for (let bx = x; bx < Math.min(C, x + larg); bx++) {
        for (let by = R - alt; by < R; by++) {
          const janela = bx > x && bx < x + larg - 1 && by > R - alt && (bx - x) % 2 === 1 && (by - (R - alt)) % 2 === 1;
          const acesa = janela && pxSorte(bx * 31 + by * 17) > (noite ? 0.45 : 0.85);
          px(bx, by, acesa ? (noite ? '#fde68a' : '#bae6fd') : parede);
        }
      }
      x += larg + (pxSorte(i + 53) > 0.7 ? 1 : 0);
      i++;
    }
  }
}
