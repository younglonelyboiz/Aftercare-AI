// Tìm các dòng chữ trên trang PDF thuộc đoạn tài liệu (chunk) mà trợ lý đã dùng.
// Chunk lưu dạng markdown đã làm sạch nên không khớp nguyên văn: so theo từ, rồi gom thành cụm liền nhau.

const norm = s => (s || '')
  .normalize('NFC')
  .toLowerCase()
  .replace(/[#*_`>|\\[\](){}]/g, ' ')
  .replace(/[^\p{L}\p{N}]+/gu, ' ')
  .trim();

const words = s => norm(s).split(' ').filter(w => w.length > 1);

// items: chuỗi chữ của từng ô text trên trang (TextLayer.textContentItemsStr). Trả về chỉ số các ô cần tô.
export function matchChunk(items, chunkText) {
  const chunkWords = new Set(words(chunkText));
  const chunkCompact = norm(chunkText).replace(/ /g, '');
  if (!chunkWords.size) return [];

  const hit = items.map(t => {
    const w = words(t);
    if (!w.length) return null; // ô trống: không quyết định, để bước gom lấp
    const compact = norm(t).replace(/ /g, '');
    if (compact.length >= 12 && chunkCompact.includes(compact)) return 2; // khớp nguyên văn
    const inChunk = w.filter(x => chunkWords.has(x)).length;
    return w.length >= 3 && inChunk / w.length >= 0.8 ? 1 : 0; // chỉ trùng từ
  });

  // Lấp khoảng trống ngắn giữa hai ô khớp (dấu đầu dòng, số trang, ô trống).
  const idx = [];
  hit.forEach((h, i) => { if (h) idx.push(i); });
  const marked = new Set();
  const clusters = [];
  let cur = [];
  idx.forEach((i, k) => {
    if (k && i - idx[k - 1] > 4) { clusters.push(cur); cur = []; }
    cur.push(i);
  });
  if (cur.length) clusters.push(cur);

  // Bỏ cụm lẻ một ô (thường là trùng từ ngẫu nhiên), trừ khi cả trang chỉ có cụm như vậy.
  const keep = clusters.some(c => c.length >= 2) ? clusters.filter(c => c.length >= 2) : clusters;
  // Mép cụm phải là dòng khớp nguyên văn: dòng chỉ trùng từ ở đầu/cuối thường thuộc đoạn bên cạnh.
  const trimmed = keep.map(c => {
    const strong = c.filter(i => hit[i] === 2);
    return strong.length ? c.filter(i => i >= strong[0] && i <= strong[strong.length - 1]) : c;
  });
  trimmed.forEach(c => { for (let i = c[0]; i <= c[c.length - 1]; i += 1) marked.add(i); });
  return [...marked];
}
