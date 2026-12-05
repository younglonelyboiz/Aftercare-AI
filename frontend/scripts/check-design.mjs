#!/usr/bin/env node
// Kiểm tra code giao diện theo design system (docs-rebuild/DESIGN_SYSTEM.md).
// Lỗi (ERROR) làm lệnh thoát mã 1; cảnh báo (WARN) chỉ in ra. --strict: cảnh báo cũng tính là lỗi.
// Chạy: npm run lint:design   (hoặc node scripts/check-design.mjs [--strict] [--quiet])
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

const ROOT = new URL('../src/', import.meta.url).pathname;
const TOKEN_FILE = 'styles/tokens.css';
const strict = process.argv.includes('--strict');
const quiet = process.argv.includes('--quiet');

// [id, mức, áp dụng cho, regex, giải thích]
const RULES = [
  ['raw-color', 'ERROR', 'css', /#[0-9a-fA-F]{3,8}\b|\brgba?\(/, 'màu viết thẳng: dùng token --ds-*'],
  ['raw-font-size', 'ERROR', 'css', /font-size:\s*[\d.]+(px|rem)/, 'cỡ chữ ngoài thang: dùng --ds-text-*'],
  ['raw-radius', 'ERROR', 'css', /border-radius:(?!\s*(?:0\b|50%|var\())\s*[\d.]+(px|rem)/, 'bo góc lẻ: dùng --ds-radius / --ds-radius-lg / --ds-radius-pill'],
  ['raw-shadow', 'ERROR', 'css', /box-shadow:(?!\s*(?:none|var\(--ds-))/, 'bóng đổ chỉ cho vật nổi: --ds-shadow-overlay'],
  ['raw-font-family', 'ERROR', 'css', /font-family:(?!\s*(?:var\(--ds-font|inherit))/, 'font: dùng --ds-font-sans / --ds-font-mono'],
  ['font-weight', 'ERROR', 'css', /font-weight:(?!\s*(?:var\(--ds-weight|inherit|normal\b))/, 'chỉ 2 độ đậm: --ds-weight-regular / --ds-weight-strong'],
  ['transition-all', 'ERROR', 'css', /transition:\s*all\b|transition-property:\s*all/, 'chỉ chuyển động thuộc tính cần thiết'],
  ['tracked-caps', 'ERROR', 'css', /text-transform:\s*uppercase|letter-spacing:(?!\s*(?:0\b|normal))/, 'không chữ in hoa giãn cách: dùng chữ thường, đậm'],
  ['gradient', 'ERROR', 'css', /(linear|radial|conic)-gradient\(/, 'không gradient trang trí'],
  ['glass', 'ERROR', 'css', /backdrop-filter/, 'không hiệu ứng kính'],
  ['hover-motion', 'ERROR', 'css', /:hover[^{]*\{[^}]*transform:/, 'không phóng to / nhấc lên khi rê chuột'],
  ['decorative-anim', 'ERROR', 'css', /@keyframes\s+(?!ui-spin)|animation:(?![^;]*ui-spin)[^;]*infinite/, 'không hiệu ứng lặp vô hạn (trừ biểu tượng đang tải)'],
  ['legacy-token', 'WARN', 'css', /var\(--(?!ds-|tw-)[a-z0-9-]+\)/, 'token cũ: thay bằng --ds-*'],
  ['tw-arbitrary', 'ERROR', 'jsx', /\b(?:text|bg|border|rounded|shadow|tracking|leading|font)-\[[^\]]+\]/, 'giá trị Tailwind tùy ý: dùng class theo token'],
  ['tw-decor', 'ERROR', 'jsx', /\b(?:uppercase|tracking-(?:wide|wider|widest)|animate-(?:pulse|bounce|ping)|bg-gradient-|backdrop-blur|shadow-(?:md|lg|xl|2xl)|hover:scale-|hover:-translate-)/, 'trang trí kiểu AI (in hoa giãn cách, nhấp nháy, gradient, kính, nhấc khi rê chuột)'],
  ['inline-color', 'ERROR', 'jsx', /style=\{\{[^}]*(?:#[0-9a-fA-F]{3,8}|rgba?\()/, 'màu trong style inline: dùng class/token'],
  ['clickable-div', 'ERROR', 'jsx', /<(?:div|span|li|tr|td)\b[^>]*\bonClick=/, 'phần tử bấm được phải là <button> hoặc <a> (hàng bảng: đặt nút trong ô)'],
];

const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(css|jsx)$/.test(name)) files.push(p);
  }
})(ROOT);

const hits = [];
for (const file of files) {
  const rel = relative(ROOT, file);
  if (rel === TOKEN_FILE) continue;
  const kind = file.endsWith('.css') ? 'css' : 'jsx';
  const text = readFileSync(file, 'utf8');
  // Luật nhiều dòng (hover-motion) chạy trên cả file; còn lại theo dòng.
  for (const [id, level, applies, re, why] of RULES) {
    if (applies !== kind) continue;
    if (id === 'hover-motion') {
      for (const m of text.matchAll(new RegExp(re.source, 'g'))) {
        hits.push({ id, level, why, rel, line: text.slice(0, m.index).split('\n').length, src: m[0].split('\n')[0] });
      }
      continue;
    }
    text.split('\n').forEach((line, i) => {
      if (line.includes('design-allow')) return; // ngoại lệ có chủ đích: ghi lý do cạnh dòng
      if (re.test(line)) hits.push({ id, level, why, rel, line: i + 1, src: line.trim().slice(0, 110) });
    });
  }
}

const isError = h => h.level === 'ERROR' || strict;
const byRule = {};
for (const h of hits) (byRule[h.id] ??= []).push(h);
const byFile = {};
for (const h of hits) byFile[h.rel] = (byFile[h.rel] || 0) + 1;

if (!quiet) {
  for (const [id, list] of Object.entries(byRule)) {
    console.log(`\n${list[0].level} ${id} (${list.length}) — ${list[0].why}`);
    for (const h of list.slice(0, 8)) console.log(`  ${h.rel}:${h.line}  ${h.src}`);
    if (list.length > 8) console.log(`  … và ${list.length - 8} chỗ khác`);
  }
}
console.log('\nTheo file:');
for (const [f, n] of Object.entries(byFile).sort((a, b) => b[1] - a[1])) console.log(`  ${String(n).padStart(4)}  ${f}`);
const errors = hits.filter(isError).length;
console.log(`\nTổng: ${errors} lỗi, ${hits.length - errors} cảnh báo.`);
process.exit(errors ? 1 : 0);
