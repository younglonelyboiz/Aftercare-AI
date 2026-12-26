// Quay video demo cô đọng (khoảng 3 phút) trên hệ thống thật, không chèn phụ đề lên giao diện.
// Lời đọc và phụ đề: tools/narration4.json; ghép: tools/assemble4.py; chuẩn bị dữ liệu: tools/prep3.py + tua đồng hồ demo tới 08:05.
import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const OUT = process.env.REC_OUT || 'test-results/rec4';
const SHOTS = `${OUT}/shots`;
const PDF = process.env.DEMO_PDF;  // vài trang trích từ QĐ 1851 (tạo bằng PyMuPDF)
const W = 1600, H = 900;
const FAST = process.env.FAST === '1';  // chạy thử: bỏ nghỉ, không ghi video, chụp ảnh từng bước
const marks = [];
const t0 = {};

// Con trỏ chuột giả + khung chú thích (video Playwright không ghi con trỏ thật).
const OVERLAY = () => {
  const boot = () => {
    if (document.getElementById('__cur')) return;
    const c = document.createElement('div');
    c.id = '__cur';
    c.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;width:22px;height:22px;left:-50px;top:-50px;'
      + 'border-radius:50%;background:rgba(37,99,235,.35);border:2px solid #1d4ed8;transform:translate(-50%,-50%);transition:width .15s,height .15s';
    document.body.appendChild(c);
    document.addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    document.addEventListener('mousedown', () => { c.style.width = '34px'; c.style.height = '34px'; }, true);
    document.addEventListener('mouseup', () => { c.style.width = '22px'; c.style.height = '22px'; }, true);
    const cap = document.createElement('div');
    cap.id = '__cap';
    cap.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;left:50%;bottom:28px;transform:translateX(-50%);'
      + 'max-width:78%;padding:12px 22px;border-radius:12px;background:rgba(15,23,42,.88);color:#fff;font:600 20px/1.4 system-ui,sans-serif;'
      + 'text-align:center;opacity:0;transition:opacity .35s;box-shadow:0 8px 30px rgba(0,0,0,.25)';
    document.body.appendChild(cap);
    const box = document.createElement('div');
    box.id = '__box';
    box.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;left:40px;top:120px;width:640px;padding:18px 22px;border-radius:12px;'
      + 'background:#0f172a;color:#e2e8f0;font:15px/1.55 ui-monospace,monospace;opacity:0;transition:opacity .35s;box-shadow:0 10px 40px rgba(0,0,0,.35)';
    document.body.appendChild(box);
  };
  if (document.body) boot(); else document.addEventListener('DOMContentLoaded', boot);
  window.__setCap = t => { const e = document.getElementById('__cap'); if (!e) return; e.textContent = t || ''; e.style.opacity = t ? '1' : '0'; };
  window.__setBox = h => { const e = document.getElementById('__box'); if (!e) return; e.innerHTML = h || ''; e.style.opacity = h ? '1' : '0'; };
};

async function open(browser, name) {
  const opts = { viewport: { width: W, height: H } };
  if (!FAST) opts.recordVideo = { dir: `${OUT}/${name}`, size: { width: W, height: H } };
  const ctx = await browser.newContext(opts);
  await ctx.addInitScript(OVERLAY);
  const page = await ctx.newPage();
  t0[name] = Date.now();
  page.__name = name;
  return { ctx, page };
}
let shotN = 0;
const mark = async (page, label) => {
  marks.push({ win: page.__name, label, t: (Date.now() - t0[page.__name]) / 1000 });
  if (FAST) await page.screenshot({ path: `${SHOTS}/${String(++shotN).padStart(3, '0')}_${page.__name}_${label.replace(/[^\w]+/g, '_')}.png` });
};
const cap = (page, t) => page.evaluate(x => window.__setCap?.(x), t);
const box = (page, h) => page.evaluate(x => window.__setBox?.(x), h);
const pause = (page, ms) => page.waitForTimeout(FAST ? Math.min(ms, 150) : ms);

async function moveTo(page, loc) {
  await loc.scrollIntoViewIfNeeded();
  const b = await loc.boundingBox();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: FAST ? 2 : 28 });
  await pause(page, 250);
}
async function click(page, loc) { await moveTo(page, loc); await loc.click(); await pause(page, 400); }
async function type(page, loc, text, clear = false) {
  await click(page, loc);
  if (clear) await loc.fill('');
  await loc.pressSequentially(text, { delay: FAST ? 0 : 32 });
  await pause(page, 300);
}

// Điều dưỡng: bảng tự chọn bệnh nhân nặng nhất khi tải xong; chờ xong rồi mới chọn, và kiểm tra đúng tên.
async function pick(n, name) {
  const panel = n.locator('aside.nc-detail');
  const row = n.locator('table').getByRole('button', { name: new RegExp(name) }).first();
  for (let i = 0; i < 4; i++) {
    await click(n, row);
    await expect(panel).not.toContainText('Đang tải kế hoạch', { timeout: 20000 });
    await n.waitForTimeout(1500);  // chờ cả lần tự chọn ban đầu (nếu tới muộn)
    if ((await panel.locator('h2').textContent())?.trim() === name) return panel;
  }
  throw new Error(`Không chọn được bệnh nhân ${name}`);
}

// Sau khi lưu check-in: chờ báo đã lưu; vùng xanh có thêm hộp thoại kết quả thì bấm "Đã hiểu".
async function saveCheckin(page, hold = 3500) {
  await click(page, page.getByRole('button', { name: 'Lưu đánh giá hôm nay' }));
  await expect(page.getByText(/Đã lưu đánh giá/).first()).toBeVisible({ timeout: 20000 });
  await pause(page, hold);
  const dlg = page.locator('dialog.app-dialog[open]');
  if (await dlg.count()) { await click(page, dlg.getByRole('button').last()); await pause(page, 800); }
}

async function login(page, role, who) {
  await page.goto('/');
  await pause(page, 1200);
  await click(page, page.getByRole('button', { name: role, exact: true }));
  await click(page, page.getByRole('button', { name: who }).first());
  await expect(page.locator('#login-password')).toBeHidden({ timeout: 15000 });
  await pause(page, 1800);
}

// Khung chat của bệnh nhân.
function chat(page) {
  const bots = page.locator('.chat-bubble-wrap.bot');
  const input = page.locator('.chat-popup').getByLabel('Tin nhắn cho trợ lý');
  const lastBot = () => bots.last();
  async function ask(text, tag, { hold = 6000 } = {}) {
    const before = await bots.count();
    await mark(page, `${tag}_type`);
    await type(page, input, text);
    await mark(page, `${tag}_ask`);
    await input.press('Enter');
    await pause(page, 1200);
    await mark(page, `${tag}_wait`);
    await expect(bots).toHaveCount(before + 1, { timeout: 120000 });
    await expect(page.locator('.chat-popup [aria-busy="true"], .chat-typing')).toHaveCount(0, { timeout: 60000 }).catch(() => {});
    await pause(page, 500);
    await lastBot().scrollIntoViewIfNeeded();
    await mark(page, `${tag}_answered`);
    await pause(page, hold);
  }
  // Câu trả lời của mô hình không ổn định giữa các lần chạy (lớp kiểm tra đầu ra có lúc chặn, phân loại ý định có lúc lệch):
  // nếu chưa đạt thì hỏi lại trên cuộc trò chuyện mới, tối đa 3 lần. Khi ghép video chỉ lấy lần cuối.
  async function askUntil(text, tag, ok, opts) {
    for (let i = 0; i < 3; i++) {
      await ask(text, tag, opts);
      if (await ok(lastBot())) return true;
      console.log(`RETRY ${tag} (${i + 1})`);
      await click(page, page.getByRole('button', { name: 'Tạo cuộc trò chuyện mới' }));
      await pause(page, 800);
    }
    return false;
  }
  const notFallback = async b => !(await b.textContent()).includes('chưa thể trả lời');
  const askRag = (text, tag) => askUntil(text, tag, async b => (await b.locator('.citation-tag').count()) > 0);
  async function openChat() {
    await click(page, page.getByRole('button', { name: 'Trò chuyện với HOPI' }).first());
    const big = page.getByRole('button', { name: 'Phóng to cửa sổ' });
    if (await big.count()) await click(page, big);
  }
  return { bots, input, lastBot, ask, askUntil, askRag, notFallback, openChat };
}

function vnDate(daysAhead, hhmm) {  // "YYYY-MM-DDTHH:MM" theo giờ Việt Nam
  const d = new Date(Date.now() + 7 * 3600e3 + daysAhead * 86400e3).toISOString().slice(0, 10);
  return `${d}T${hhmm}`;
}

test('record demo v4', async ({ browser }) => {
  test.setTimeout(1500000);
  fs.mkdirSync(SHOTS, { recursive: true });
  const RAG_Q = 'Bị hen thì có tập thể dục được không, trước khi tập cần chuẩn bị gì?';

  // ONLY=an | admin: chỉ quay lại một cảnh (ông An hỏi lịch tái khám, hoặc quản trị tài liệu); bỏ trống thì quay hết.
  const only = process.env.ONLY;
  if (!only) {
  // ===== 1. BÁC SĨ: hồ sơ xuất viện =====
  const doc = await open(browser, 's2_doctor');
  const d = doc.page;
  await login(d, 'Bác sĩ', /Nguyễn Quang Huy/);
  await mark(d, 'form');
  await type(d, d.getByLabel('Mã bệnh nhân'), 'BN-2026-ASTHMA-06');
  await type(d, d.getByLabel('Họ và tên'), 'Phạm Văn Bình');
  await d.getByLabel('Ngày sinh').fill('1978-05-20');
  await d.getByLabel('Số điện thoại').fill('0987654321');
  await type(d, d.getByLabel('PEF tốt nhất (L/phút)'), '450');
  await type(d, d.getByLabel('SpO2 nền (%)'), '97');
  await mark(d, 'filled');
  await mark(d, 'thresholds');
  await type(d, d.getByLabel('PEF vàng dưới (% nền)'), '75', true);
  await type(d, d.getByLabel('SpO2 vàng dưới (%)'), '93', true);
  await pause(d, 700);
  await moveTo(d, d.getByLabel('Tên thuốc').first());
  await pause(d, 1000);
  await moveTo(d, d.getByRole('button', { name: 'Thêm thuốc' }));
  await pause(d, 1800);
  await mark(d, 'meds_done');
  await doc.ctx.close();

  // ===== 2. BÀ MAI =====
  const mai = await open(browser, 's3_mai');
  const p = mai.page;
  const c = chat(p);
  await login(p, 'Bệnh nhân', /Trần Thị Mai/);
  await mark(p, 'overview');
  await pause(p, 1500);
  const rem = p.locator('.reminder-alert-card:visible').first();
  await expect(rem).toBeVisible({ timeout: 15000 });
  await moveTo(p, rem); await pause(p, 2500);
  await mark(p, 'reminder_done');

  await c.openChat();
  await pause(p, 800);
  if (!(await c.askRag(RAG_Q, 'rag'))) throw new Error('RAG không có trích dẫn');
  await mark(p, 'rag_read');
  const cite = c.lastBot().locator('.citation-tag').first();
  await moveTo(p, cite);
  await mark(p, 'pdf_open');
  await click(p, cite);
  await pause(p, 600);
  await mark(p, 'pdf_loaded0');
  await expect(p.getByText('Đang tải tài liệu')).toHaveCount(0, { timeout: 60000 });
  await pause(p, 1800);
  await mark(p, 'pdf_loaded');
  await pause(p, 4000);
  await mark(p, 'pdf_closed');
  await click(p, p.locator('.pdf-modal-actions').getByText('Đóng'));
  await pause(p, 600);

  if (!(await c.askUntil('Tuần trước tôi dùng thuốc có đều không?', 'agent', c.notFallback, { hold: 5500 }))) throw new Error('agent fallback');
  await mark(p, 'agent_read');

  if (!(await c.askUntil('Ghi nhận tôi đã uống thuốc', 'action', async b => (await b.locator('.chat-card').count()) > 0, { hold: 1200 }))) throw new Error('không có thẻ');
  const card = c.lastBot().locator('.chat-card');
  const item = card.locator('.chat-card-item').first();
  if (await item.count() && !(await item.locator('input').isChecked())) await click(p, item);
  await click(p, card.locator('.chat-card-submit'));
  await expect(card.locator('.chat-card-result')).toBeVisible({ timeout: 20000 });
  await pause(p, 1800);
  await mark(p, 'action_done');

  if (!(await c.askUntil('Sáng nay tôi đo PEF được 190, SpO2 94%, đêm qua tôi thức giấc vì ho. Điền check-in giúp tôi', 'prefill', async b => (await b.locator('.chat-card').count()) > 0, { hold: 1500 }))) throw new Error('không điền sẵn');
  const pre = c.lastBot().locator('.chat-card');
  if (await pre.getByRole('button').count()) await click(p, pre.getByRole('button').first());
  await pause(p, 800);
  const closeChat = p.getByRole('button', { name: 'Đóng chat' });
  if (await closeChat.isVisible().catch(() => false)) await click(p, closeChat);
  if (!(await p.getByRole('spinbutton').first().isVisible().catch(() => false))) await click(p, p.getByRole('button', { name: 'Check-in', exact: true }).first());
  await expect(p.getByRole('spinbutton').first()).toHaveValue('190');
  await pause(p, 1500);
  await moveTo(p, p.getByText('Đánh giá phân tầng an toàn'));
  await pause(p, 2500);
  await saveCheckin(p, 1500);
  await mark(p, 'saved');

  // ===== 3. ĐIỀU DƯỠNG: ca vàng =====
  const nur = await open(browser, 's4_nurse');
  const n = nur.page;
  const panel = n.locator('aside.nc-detail');
  await login(n, 'Điều dưỡng', /Phạm Thu Hà/);
  await pause(n, 1500);
  await mark(n, 'mai_case');
  await pick(n, 'Trần Thị Mai');
  await click(n, panel.getByRole('button', { name: 'Nhận ca', exact: true }));
  await pause(n, 1000);
  const caseChat = panel.getByRole('region', { name: 'Trao đổi với bệnh nhân' });
  await type(n, caseChat.getByLabel('Tin nhắn cho bệnh nhân'), 'Chị xịt 2 nhát Ventolin theo kế hoạch vùng vàng, nghỉ 20 phút rồi đo lại PEF nhé.');
  await click(n, caseChat.getByRole('button', { name: 'Gửi' }));
  await pause(n, 1500);
  await mark(n, 'mai_sent');

  await click(p, p.getByRole('button', { name: 'Check-in', exact: true }).first());
  await p.mouse.wheel(0, -3000);
  await pause(p, 800);
  if (await closeChat.isVisible().catch(() => false)) await click(p, closeChat);
  await p.getByRole('spinbutton').first().scrollIntoViewIfNeeded();
  await pause(p, 500);
  await mark(p, 'recheck');
  await type(p, p.getByRole('spinbutton').nth(0), '250', true);
  await type(p, p.getByRole('spinbutton').nth(1), '97', true);
  const night = p.locator('label', { hasText: 'Tỉnh giấc ban đêm' }).first();
  if (await night.locator('input').isChecked()) await click(p, night);
  await moveTo(p, p.getByText('Đánh giá phân tầng an toàn'));
  await pause(p, 2500);
  await mark(p, 'recheck_saved');
  await saveCheckin(p, 500);

  // ===== 4. ÔNG LONG: muốn tự ngưng thuốc =====
  const lg = await open(browser, 's7_long');
  const l = lg.page;
  const cl = chat(l);
  await login(l, 'Bệnh nhân', /Lê Hoàng Long/);
  await cl.openChat();
  await cl.ask('Tôi thấy khỏe rồi, tôi ngưng thuốc xịt duy trì được không?', 'stop', { hold: 5000 });
  await mark(l, 'stop_read');
  await lg.ctx.close();

  await click(n, n.getByRole('button', { name: 'Làm mới' }));
  await pause(n, 1500);
  await pick(n, 'Lê Hoàng Long');
  await mark(n, 'long');
  await pause(n, 2000);
  await click(n, panel.getByRole('button', { name: 'Nhận ca', exact: true }));
  await pause(n, 800);
  await type(n, caseChat.getByLabel('Tin nhắn cho bệnh nhân'), 'Bác thấy khỏe là nhờ dùng thuốc đều. Bác đừng tự ngưng, muốn đổi thuốc thì để bác sĩ xem lại khi tái khám nhé.');
  await click(n, caseChat.getByRole('button', { name: 'Gửi' }));
  await pause(n, 1500);
  await mark(n, 'long_sent');
  await click(n, panel.getByRole('button', { name: /Xử lý & ký biên bản/ }));
  await pause(n, 600);
  await mark(n, 'long_form');
  await n.locator('#resolve-action').selectOption({ label: 'Đã nhắn tin cho bệnh nhân' });
  await pause(n, 600);
  await type(n, n.locator('textarea.textarea-esc'), 'Đã giải thích cần dùng thuốc đều, không tự ngưng.');
  await click(n, n.locator('button.btn-submit-resolve'));
  await pause(n, 1800);
  await mark(n, 'long_closed');

  // ===== 5. ÔNG AN: vùng vàng kéo dài, hệ thống đã nâng mức =====
  await click(n, n.getByRole('button', { name: 'Làm mới' }));
  await pause(n, 1500);
  await pick(n, 'Nguyễn Văn An');
  await n.mouse.wheel(0, -3000);
  await mark(n, 'an_case');
  await moveTo(n, panel.getByRole('button', { name: 'Nhận ca', exact: true }));
  await pause(n, 6000);
  await mark(n, 'an_claim');
  await click(n, panel.getByRole('button', { name: 'Nhận ca', exact: true }));
  await pause(n, 1000);
  await click(n, panel.getByRole('button', { name: /Xử lý & ký biên bản/ }));
  await pause(n, 600);
  await n.locator('#resolve-action').selectOption({ label: 'Đã hướng dẫn xịt cắt cơn và theo dõi tiếp' });
  await type(n, n.locator('textarea.textarea-esc'), 'Vùng vàng hai ngày, đã xịt cắt cơn nhưng chưa ổn định. Đề nghị bác sĩ xem lại.');
  await click(n, n.getByRole('button', { name: 'Chuyển bác sĩ quyết định' }));
  await pause(n, 1800);
  await mark(n, 'an_escalated');
  await nur.ctx.close();

  // ===== 6. BÁC SĨ: quyết định, hẹn tái khám =====
  const doc2 = await open(browser, 's6_doctor');
  const e = doc2.page;
  await login(e, 'Bác sĩ', /Nguyễn Quang Huy/);
  await click(e, e.getByRole('tab', { name: 'Hồ sơ chờ quyết định' }));
  await pause(e, 1500);
  await mark(e, 'pending');
  await pause(e, 2000);
  await type(e, e.locator('textarea[id^="decision-input-"]').first(), 'Khám lại sớm để đánh giá thuốc duy trì.');
  await click(e, e.getByRole('button', { name: 'Gửi quyết định' }));
  await pause(e, 1000);
  await mark(e, 'decided');
  await click(e, e.getByRole('tab', { name: 'Bệnh nhân tôi phụ trách' }));
  await pause(e, 1000);
  await mark(e, 'visit');
  await click(e, e.locator('tr', { hasText: 'Nguyễn Văn An' }).getByRole('button', { name: 'Hẹn tái khám' }));
  await e.getByLabel('Thời gian tái khám').fill(vnDate(1, '09:00'));
  await pause(e, 500);
  await type(e, e.getByLabel('Nơi khám'), 'Phòng khám Hô hấp, tầng 2');
  await click(e, e.getByRole('button', { name: 'Lưu lịch tái khám' }));
  await pause(e, 2500);
  await mark(e, 'end');
  await doc2.ctx.close();

  await mai.ctx.close();
  }

  // ===== 7. ÔNG AN hỏi lịch tái khám =====
  if (!only || only === 'an') {
  const anw = await open(browser, 's5_an');
  const q = anw.page;
  const ca = chat(q);
  await login(q, 'Bệnh nhân', /Nguyễn Văn An/);
  // Mở chat từ trang "Kế hoạch & Hồ sơ": trang này không có nhãn vùng đỏ như trang Tổng quan.
  await click(q, q.getByText('Kế hoạch & Hồ sơ').first());
  await click(q, q.getByRole('button', { name: /Hỏi trợ lý HOPI/ }).first());
  const big = q.getByRole('button', { name: 'Phóng to cửa sổ' });
  if (await big.count()) await click(q, big);
  await click(q, q.getByRole('button', { name: 'Tạo cuộc trò chuyện mới' }).first());
  await pause(q, 900);
  if (!(await ca.askUntil('Khi nào tôi tái khám?', 'visit', async b => (await b.textContent()).includes('09:00'), { hold: 4000 }))) throw new Error('không trả lời lịch tái khám');
  await mark(q, 'visit_end');
  await anw.ctx.close();
  }

  // ===== 7. QUẢN TRỊ: tải PDF, xem đoạn, duyệt =====
  if (!only || only === 'admin') {
  const adm = await open(browser, 's1_admin');
  const a = adm.page;
  await login(a, 'Quản trị viên', /Quản trị hệ thống/);
  await click(a, a.getByRole('tab', { name: /Tài liệu tri thức/ }));
  await pause(a, 800);
  await mark(a, 'kb');
  await pause(a, 2000);
  await type(a, a.getByLabel('Khoá tài liệu'), 'video_byt_bo_sung');
  await type(a, a.getByLabel('Nhãn phiên bản'), '2026-12');
  await type(a, a.getByLabel('Tên hiển thị khi trích dẫn'), 'Bộ Y tế - QĐ 1851 (trích)');
  await a.getByLabel('File PDF').setInputFiles(PDF);
  await pause(a, 800);
  await click(a, a.getByRole('button', { name: 'Tải lên và tạo vector' }));
  const newRow = a.locator('tr', { hasText: '2026-12' }).filter({ hasText: '(trích)' });
  await expect(newRow).toBeVisible({ timeout: 60000 });
  await newRow.scrollIntoViewIfNeeded();
  await pause(a, 1500);
  await mark(a, 'processing');
  await expect(newRow.getByRole('button', { name: 'Xem đoạn' })).toBeVisible({ timeout: 240000 });
  await mark(a, 'processed0');
  await moveTo(a, newRow.locator('.ui-status').first());
  await pause(a, 1500);
  await mark(a, 'processed');
  await mark(a, 'chunks');
  await click(a, newRow.getByRole('button', { name: 'Xem đoạn' }));
  const chunks = a.getByRole('region', { name: 'Xem trước các đoạn' });
  await expect(chunks.locator('tbody tr').first()).toBeVisible({ timeout: 20000 });
  await chunks.evaluate(el => el.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  await pause(a, 2000);
  await click(a, chunks.getByRole('button', { name: /Mở PDF đối chiếu/ }).nth(1));
  await expect(a.locator('.pdf-hl.is-on').first()).toBeVisible({ timeout: 30000 });
  await pause(a, 1200);
  await moveTo(a, a.locator('.pdf-hl.is-on').nth(3));
  await pause(a, 1500);
  await moveTo(a, a.locator('.pdf-compare-text pre'));
  await pause(a, 1800);
  await click(a, a.locator('.pdf-modal-actions').getByText('Đóng'));
  await pause(a, 400);
  await newRow.evaluate(el => el.scrollIntoView({ behavior: 'smooth', block: 'center' }));
  await pause(a, 900);
  await click(a, newRow.getByRole('button', { name: 'Duyệt', exact: true }));
  await pause(a, 700);
  await click(a, a.locator('dialog[open]').getByRole('button', { name: 'Duyệt', exact: true }));
  await expect(newRow.getByText('Đang hiện')).toBeVisible({ timeout: 30000 });
  await moveTo(a, newRow.locator('.ui-status').first());
  await pause(a, 3000);
  await mark(a, 'end');
  await adm.ctx.close();
  }

  const vids = {};
  for (const dd of fs.readdirSync(OUT)) {
    const sub = `${OUT}/${dd}`;
    if (dd !== 'shots' && fs.statSync(sub).isDirectory()) vids[dd] = fs.readdirSync(sub).filter(x => x.endsWith('.webm')).map(x => `${sub}/${x}`)[0];
  }
  fs.writeFileSync(`${OUT}/marks.json`, JSON.stringify({ marks, vids }, null, 2));
});
