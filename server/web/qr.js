// Gerador de QR code minimo, sem biblioteca externa.
// Modo byte, correcao de erro nivel L, versoes 1 a 10 (ate ~270 caracteres),
// que e de sobra para o link de pareamento.

const EC_BYTES = [7, 10, 15, 20, 26, 18, 20, 24, 30, 18];           // nivel L, por versao
const EC_BLOCKS = [1, 1, 1, 1, 1, 2, 2, 2, 2, 4];
const ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34],
               [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];

let EXP = null, LOG = null;
function initGf() {
  if (EXP) return;
  EXP = new Uint8Array(512);
  LOG = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) {
    EXP[i] = x;
    LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) EXP[i] = EXP[i - 255];
}

const mul = (a, b) => (a === 0 || b === 0) ? 0 : EXP[LOG[a] + LOG[b]];

function rsPoly(degree) {
  let poly = [1];
  for (let i = 0; i < degree; i++) {
    const next = new Array(poly.length + 1).fill(0);
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= mul(poly[j], EXP[i]);
      next[j + 1] ^= poly[j];
    }
    poly = next;
  }
  return poly;
}

function rsEncode(data, ecLen) {
  const gen = rsPoly(ecLen);
  const out = new Array(ecLen).fill(0);
  for (const byte of data) {
    const factor = byte ^ out[0];
    out.shift();
    out.push(0);
    for (let i = 0; i < ecLen; i++) out[i] ^= mul(gen[i + 1], factor);
  }
  return out;
}

const CAPACITY_L = [17, 32, 53, 78, 106, 134, 154, 192, 230, 271];  // modo byte

export function drawQr(canvas, text) {
  initGf();
  const bytes = new TextEncoder().encode(text);
  let version = CAPACITY_L.findIndex(cap => bytes.length <= cap) + 1;
  if (version < 1) version = 10;

  const size = 17 + version * 4;
  const ecLen = EC_BYTES[version - 1];
  const blocks = EC_BLOCKS[version - 1];
  const totalCodewords = Math.floor((size * size - countFunctionModules(version, size)) / 8);
  const dataCodewords = totalCodewords - ecLen * blocks;

  // ---- bits: modo byte + tamanho + dados + preenchimento
  const bits = [];
  const push = (value, len) => { for (let i = len - 1; i >= 0; i--) bits.push((value >> i) & 1); };
  push(0b0100, 4);
  push(bytes.length, version < 10 ? 8 : 16);
  for (const b of bytes) push(b, 8);
  const capacityBits = dataCodewords * 8;
  for (let i = 0; i < 4 && bits.length < capacityBits; i++) bits.push(0);
  while (bits.length % 8) bits.push(0);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) {
    data.push(bits.slice(i, i + 8).reduce((acc, bit) => (acc << 1) | bit, 0));
  }
  const PAD = [0xec, 0x11];
  while (data.length < dataCodewords) data.push(PAD[data.length % 2]);

  // ---- blocos e correcao de erro
  const perBlock = Math.floor(dataCodewords / blocks);
  const longFrom = blocks - (dataCodewords % blocks);
  const dataBlocks = [], ecBlocks = [];
  let at = 0;
  for (let b = 0; b < blocks; b++) {
    const len = perBlock + (b >= longFrom ? 1 : 0);
    const chunk = data.slice(at, at + len);
    at += len;
    dataBlocks.push(chunk);
    ecBlocks.push(rsEncode(chunk, ecLen));
  }
  const final = [];
  const maxData = Math.max(...dataBlocks.map(b => b.length));
  for (let i = 0; i < maxData; i++) {
    for (const block of dataBlocks) if (i < block.length) final.push(block[i]);
  }
  for (let i = 0; i < ecLen; i++) {
    for (const block of ecBlocks) final.push(block[i]);
  }

  // ---- matriz
  const modules = Array.from({ length: size }, () => new Array(size).fill(null));
  const reserved = Array.from({ length: size }, () => new Array(size).fill(false));

  const finder = (row, col) => {
    for (let r = -1; r <= 7; r++) {
      for (let c = -1; c <= 7; c++) {
        const y = row + r, x = col + c;
        if (y < 0 || y >= size || x < 0 || x >= size) continue;
        const on = (r >= 0 && r <= 6 && (c === 0 || c === 6))
          || (c >= 0 && c <= 6 && (r === 0 || r === 6))
          || (r >= 2 && r <= 4 && c >= 2 && c <= 4);
        modules[y][x] = on ? 1 : 0;
        reserved[y][x] = true;
      }
    }
  };
  finder(0, 0); finder(0, size - 7); finder(size - 7, 0);

  for (let i = 8; i < size - 8; i++) {
    const on = i % 2 === 0 ? 1 : 0;
    modules[6][i] = on; reserved[6][i] = true;
    modules[i][6] = on; reserved[i][6] = true;
  }

  for (const r of ALIGN[version - 1]) {
    for (const c of ALIGN[version - 1]) {
      if (reserved[r][c]) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          modules[r + dr][c + dc] =
            (Math.abs(dr) === 2 || Math.abs(dc) === 2 || (dr === 0 && dc === 0)) ? 1 : 0;
          reserved[r + dr][c + dc] = true;
        }
      }
    }
  }

  // area da informacao de formato, preenchida depois
  for (let i = 0; i < 9; i++) {
    if (!reserved[8][i]) { reserved[8][i] = true; modules[8][i] = 0; }
    if (!reserved[i][8]) { reserved[i][8] = true; modules[i][8] = 0; }
  }
  for (let i = 0; i < 8; i++) {
    reserved[8][size - 1 - i] = true; modules[8][size - 1 - i] = 0;
    reserved[size - 1 - i][8] = true; modules[size - 1 - i][8] = 0;
  }
  modules[size - 8][8] = 1; reserved[size - 8][8] = true;

  if (version >= 7) {
    const value = versionBits(version);
    for (let i = 0; i < 18; i++) {
      const bit = (value >> i) & 1;
      const r = Math.floor(i / 3), c = i % 3;
      modules[size - 11 + c][r] = bit; reserved[size - 11 + c][r] = true;
      modules[r][size - 11 + c] = bit; reserved[r][size - 11 + c] = true;
    }
  }

  // ---- dados em zigue-zague, com a mascara 0
  let bitAt = 0;
  const stream = [];
  for (const byte of final) for (let i = 7; i >= 0; i--) stream.push((byte >> i) & 1);
  let upward = true;
  for (let col = size - 1; col > 0; col -= 2) {
    if (col === 6) col--;  // a coluna de tempo nao recebe dados
    for (let step = 0; step < size; step++) {
      const row = upward ? size - 1 - step : step;
      for (const c of [col, col - 1]) {
        if (reserved[row][c]) continue;
        let bit = bitAt < stream.length ? stream[bitAt++] : 0;
        if ((row + c) % 2 === 0) bit ^= 1;  // mascara 0
        modules[row][c] = bit;
      }
    }
    upward = !upward;
  }

  // ---- informacao de formato (nivel L, mascara 0)
  const format = formatBits(0b01, 0);
  for (let i = 0; i <= 5; i++) modules[8][i] = (format >> i) & 1;
  modules[8][7] = (format >> 6) & 1;
  modules[8][8] = (format >> 7) & 1;
  modules[7][8] = (format >> 8) & 1;
  for (let i = 9; i < 15; i++) modules[14 - i][8] = (format >> i) & 1;
  for (let i = 0; i < 8; i++) modules[size - 1 - i][8] = (format >> i) & 1;
  for (let i = 8; i < 15; i++) modules[8][size - 15 + i] = (format >> i) & 1;

  // ---- desenho
  const ctx = canvas.getContext('2d');
  const quiet = 2;
  const scale = Math.floor(canvas.width / (size + quiet * 2)) || 1;
  const px = scale * (size + quiet * 2);
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const offset = Math.floor((canvas.width - px) / 2);
  ctx.fillStyle = '#000';
  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      if (modules[r][c]) {
        ctx.fillRect(offset + (c + quiet) * scale, offset + (r + quiet) * scale, scale, scale);
      }
    }
  }
}

function countFunctionModules(version, size) {
  let count = 192 + (size - 16) * 2;                     // localizadores + separadores + tempo
  const aligns = ALIGN[version - 1].length;
  if (aligns) count += (aligns * aligns - 3) * 25 - (aligns - 2) * 2 * 5;
  count += 31;                                           // informacao de formato + modulo escuro
  if (version >= 7) count += 36;
  return count;
}

function formatBits(ec, mask) {
  let value = (ec << 3) | mask;
  let rem = value << 10;
  for (let i = 14; i >= 10; i--) {
    if ((rem >> i) & 1) rem ^= 0b10100110111 << (i - 10);
  }
  return ((value << 10) | rem) ^ 0b101010000010010;
}

function versionBits(version) {
  let rem = version << 12;
  for (let i = 17; i >= 12; i--) {
    if ((rem >> i) & 1) rem ^= 0b1111100100101 << (i - 12);
  }
  return (version << 12) | rem;
}
