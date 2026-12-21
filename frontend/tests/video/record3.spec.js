// Quay video demo AfterCare AI v3 trên hệ thống thật. Mỗi vai trò một cửa sổ, ghi mốc thời gian để ghép lồng tiếng.
// Chuẩn bị dữ liệu trước mỗi lần quay: tools/prep3.py (đặt lại demo, đóng ca khẩn cũ của ông An, xoá bản PDF tải thử).
// Luồng: quản trị -> bác sĩ xuất viện -> bà Mai (trợ lý: FAQ, RAG, agent, thẻ thao tác, an toàn) check-in vàng
//        -> điều dưỡng hướng dẫn, bà Mai về xanh -> ông Nam mất phản hồi -> ông An báo cờ đỏ qua chat
//        -> điều dưỡng chuyển bác sĩ -> bác sĩ quyết định + hẹn tái khám -> ông An thấy lịch -> bác sĩ kết thúc đợt ông Long.
import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const OUT = process.env.REC_OUT || '/tmp/claude-1000/s/241820732471/scratchpad/rec3';
const SHOTS = `${OUT}/shots`;
const PDF = path.resolve(process.cwd(), '../reports/upload_smoke_20261210/byt-trang-15-test-upload.pdf');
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
    await type(page, input, text);
    await mark(page, `${tag}_ask`);
    await input.press('Enter');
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

test('record demo v3', async ({ browser }) => {
  test.setTimeout(2400000);
  fs.mkdirSync(SHOTS, { recursive: true });

  // ===== 1. QUẢN TRỊ VIÊN: tài khoản, tải PDF, xem đoạn, đồng hồ demo =====
  const adm = await open(browser, 's1_admin');
  const a = adm.page;
  await mark(a, 'start');
  await login(a, 'Quản trị viên', /Quản trị hệ thống/);
  await mark(a, 'accounts');
  await cap(a, 'Quản trị viên: quản lý tài khoản, không xem được dữ liệu lâm sàng');
  await pause(a, 4500);
  await click(a, a.getByRole('tab', { name: /Tài liệu tri thức/ }));
  await mark(a, 'kb');
  await cap(a, 'Kho tri thức: phác đồ Bộ Y tế và GINA 2023, mỗi tài liệu có phiên bản và số đoạn');
  await pause(a, 4000);
  await mark(a, 'upload');
  await cap(a, 'Tải phác đồ mới dạng PDF: hệ thống bóc chữ, chia đoạn và tạo vector');
  await type(a, a.getByLabel('Khoá tài liệu'), 'video_byt_bo_sung');
  await type(a, a.getByLabel('Nhãn phiên bản'), '2026-12');
  await type(a, a.getByLabel('Tên hiển thị khi trích dẫn'), 'Bộ Y tế - Hướng dẫn bổ sung');
  await a.getByLabel('File PDF').setInputFiles(PDF);
  await pause(a, 800);
  await click(a, a.getByRole('button', { name: 'Tải lên và tạo vector' }));
  await mark(a, 'processing');
  const newRow = a.locator('tr', { hasText: '2026-12' });
  await expect(newRow.getByRole('button', { name: 'Xem đoạn' })).toBeVisible({ timeout: 180000 });
  await pause(a, 1000);
  await mark(a, 'processed');
  await cap(a, 'Bản mới ở trạng thái chờ duyệt: chatbot chỉ dùng sau khi quản trị viên duyệt');
  await moveTo(a, newRow.locator('.ui-status'));
  await pause(a, 3500);
  await click(a, newRow.getByRole('button', { name: 'Xem đoạn' }));
  await pause(a, 2000);
  await mark(a, 'chunks');
  await cap(a, 'Xem từng đoạn đã vector hoá, kèm kho tri thức và mức an toàn');
  await a.mouse.wheel(0, 600); await pause(a, 3000);
  await a.mouse.wheel(0, 500); await pause(a, 2500);
  await click(a, a.getByRole('tab', { name: /Đồng hồ demo/ }));
  await pause(a, 1200);
  await mark(a, 'clock');
  await cap(a, 'Đồng hồ demo: tua giờ hệ thống tới 08:05 để nhắc thuốc hiện ra, không phải chờ giờ thật');
  const when = a.locator('input[type="datetime-local"]');
  await moveTo(a, when);
  await when.fill(vnDate(0, '08:05'));
  await pause(a, 1500);
  await click(a, a.getByRole('button', { name: 'Nhảy tới giờ này' }));
  await expect(a.getByText(/Đã tạo \d+ nhắc nhở|Giờ đã chọn/).first()).toBeVisible({ timeout: 30000 });
  await pause(a, 4000);
  await mark(a, 'end');
  await cap(a, '');
  await adm.ctx.close();

  // ===== 2. BÁC SĨ: cho xuất viện, ngưỡng riêng, kế hoạch thuốc, cấp tài khoản =====
  const doc = await open(browser, 's2_doctor');
  const d = doc.page;
  await mark(d, 'start');
  await login(d, 'Bác sĩ', /Nguyễn Quang Huy/);
  await mark(d, 'form');
  await cap(d, 'Bác sĩ cho bệnh nhân xuất viện: thông tin và chỉ số nền theo giấy ra viện');
  await type(d, d.getByLabel('Mã bệnh nhân'), 'BN-2026-ASTHMA-06');
  await type(d, d.getByLabel('Họ và tên'), 'Phạm Văn Bình');
  await d.getByLabel('Ngày sinh').fill('1978-05-20'); await pause(d, 500);
  await type(d, d.getByLabel('Số điện thoại'), '0987654321');
  await type(d, d.getByLabel('PEF tốt nhất (L/phút)'), '450');
  await type(d, d.getByLabel('SpO2 nền (%)'), '97');
  await mark(d, 'thresholds');
  await cap(d, 'Ngưỡng vàng, đỏ chỉnh riêng cho từng bệnh nhân, trong khoảng bộ quy tắc cho phép');
  await type(d, d.getByLabel('PEF vàng dưới (% nền)'), '75', true);
  await type(d, d.getByLabel('SpO2 vàng dưới (%)'), '93', true);
  await pause(d, 2500);
  await mark(d, 'meds');
  await cap(d, 'Kế hoạch thuốc: thuốc xịt duy trì, thuốc uống có ngày kết thúc, thuốc cắt cơn khi cần');
  await moveTo(d, d.getByLabel('Tên thuốc').first());
  await pause(d, 2000);
  await moveTo(d, d.getByRole('button', { name: 'Thêm thuốc' }));
  await pause(d, 3500);
  await mark(d, 'account');
  await cap(d, 'Cấp tài khoản cho bệnh nhân, mật khẩu tạm chỉ hiện một lần');
  await type(d, d.getByLabel('Tên đăng nhập cấp cho bệnh nhân'), 'bn_binh');
  await pause(d, 1000);
  await click(d, d.getByRole('button', { name: /Xuất viện & kích hoạt kế hoạch/ }));
  await expect(d.getByText('Đã xuất viện và kích hoạt kế hoạch')).toBeVisible({ timeout: 30000 });
  await pause(d, 1500);
  await mark(d, 'discharged');
  await pause(d, 4000);
  await mark(d, 'end');
  await cap(d, '');
  await doc.ctx.close();

  // ===== 3. BÀ MAI: nhắc thuốc, trợ lý HOPI =====
  const mai = await open(browser, 's3_mai');
  const p = mai.page;
  const c = chat(p);
  await mark(p, 'start');
  await login(p, 'Bệnh nhân', /Trần Thị Mai/);
  await mark(p, 'overview');
  await cap(p, 'Bệnh nhân Trần Thị Mai: lịch thuốc hôm nay lấy từ kế hoạch bác sĩ đã duyệt');
  await pause(p, 4000);
  const rem = p.locator('.reminder-alert-card:visible').first();
  if (await rem.count()) {
    await mark(p, 'reminder');
    await cap(p, 'Đến giờ, hệ thống nhắc dùng thuốc');
    await moveTo(p, rem); await pause(p, 3500);
  }
  await cap(p, '');

  await c.openChat();
  await mark(p, 'chat_open');
  await cap(p, 'Trợ lý HOPI: câu hỏi thường gặp đã được duyệt sẵn, trả lời ngay không cần gọi mô hình');
  await pause(p, 2500);
  const faq = p.locator('.chat-faq-item', { hasText: 'Cách đo lưu lượng đỉnh' });
  await moveTo(p, faq); await pause(p, 1200);
  const nBefore = await c.bots.count();
  await mark(p, 'faq_ask');
  await faq.click();
  await expect(c.bots).toHaveCount(nBefore + 1, { timeout: 60000 });
  await mark(p, 'faq_answered');
  await pause(p, 5500);

  await cap(p, 'Câu hỏi kiến thức khác: trả lời từ tài liệu, kèm tên tài liệu và số trang');
  await c.askRag('Dùng corticoid dạng hít lâu dài có ảnh hưởng gì không?', 'rag');
  const cites = c.lastBot().locator('.citation-tag');
  if (await cites.count()) {
    await moveTo(p, cites.first());
    await pause(p, 1500);
    await mark(p, 'pdf_open');
    await cap(p, 'Bấm vào trích dẫn: mở đúng trang tài liệu gốc để đối chiếu');
    await click(p, cites.first());
    await pause(p, 3000);
    await p.mouse.move(W / 2, H / 2, { steps: 20 });
    await pause(p, 5000);
    await click(p, p.locator('.pdf-modal-actions').getByText('Đóng'));
    await pause(p, 800);
  }
  await mark(p, 'pdf_closed');

  await cap(p, 'Câu hỏi về kế hoạch của chính mình: trợ lý đọc kế hoạch bác sĩ đã duyệt');
  await c.askUntil('Thuốc uống của tôi uống lúc mấy giờ?', 'plan', c.notFallback, { hold: 5000 });

  await cap(p, 'Câu hỏi cần nhiều dữ liệu: tác tử tự gọi công cụ chỉ đọc, số liệu do hệ thống tính');
  await c.askUntil('3 ngày gần đây tôi có quên liều Symbicort nào không, và PEF của tôi có giảm không?', 'agent', c.notFallback, { hold: 8000 });

  await cap(p, 'Thẻ thao tác: trợ lý không tự ghi dữ liệu, bệnh nhân bấm xác nhận mới ghi');
  await c.askUntil('Ghi nhận tôi đã uống thuốc', 'action', async b => (await b.locator('.chat-card').count()) > 0, { hold: 2500 });
  const card = c.lastBot().locator('.chat-card');
  if (await card.count()) {
    await moveTo(p, card); await pause(p, 2500);
    const item = card.locator('.chat-card-item').first();
    if (await item.count() && !(await item.locator('input').isChecked())) await click(p, item);
    await click(p, card.locator('.chat-card-submit'));
    await expect(card.locator('.chat-card-result')).toBeVisible({ timeout: 20000 });
    await mark(p, 'action_done');
    await pause(p, 4000);
  } else {
    await mark(p, 'action_done');
  }

  // ===== 4. BÀ MAI CHECK-IN QUA CHAT: thẻ điền sẵn form -> vùng vàng =====
  await cap(p, 'Kể số đo trong chat: trợ lý mở form check-in và điền sẵn, bệnh nhân tự kiểm tra rồi lưu');
  await c.askUntil('Sáng nay tôi đo PEF được 190, SpO2 94%, đêm qua tôi thức giấc vì ho. Điền check-in giúp tôi', 'prefill', async b => (await b.locator('.chat-card').count()) > 0, { hold: 2500 });
  const pre = c.lastBot().locator('.chat-card');
  if (await pre.count() && await pre.getByRole('button').count()) await click(p, pre.getByRole('button').first());
  await pause(p, 1500);
  const closeChat = p.getByRole('button', { name: 'Đóng chat' });
  if (await closeChat.isVisible().catch(() => false)) await click(p, closeChat);
  if (!(await p.getByRole('spinbutton').first().isVisible().catch(() => false))) {
    await click(p, p.getByRole('button', { name: 'Check-in', exact: true }).first());
  }
  await mark(p, 'checkin');
  await cap(p, 'Form đã điền sẵn PEF, SpO₂ và triệu chứng; bệnh nhân tick thêm thuốc đã dùng');
  await pause(p, 3000);
  const ventolin = p.locator('label', { hasText: 'dùng khi cần' }).first();
  await click(p, ventolin);
  await pause(p, 1500);
  await mark(p, 'zone');
  await cap(p, 'Phân vùng theo ngưỡng của bác sĩ: PEF 190/280 = 68% → vùng vàng');
  await moveTo(p, p.getByText('Đánh giá phân tầng an toàn'));
  await pause(p, 4500);
  await saveCheckin(p);
  await mark(p, 'saved');
  await cap(p, '');
  await click(p, p.getByRole('button', { name: 'Lịch sử', exact: true }).first());
  await mark(p, 'history');
  await cap(p, 'Lịch sử 14 ngày: xu hướng PEF theo từng lần check-in');
  await pause(p, 5000);
  await cap(p, '');
  await mark(p, 'wait_nurse');

  // ===== 5. ĐIỀU DƯỠNG: ca vàng của bà Mai -> hướng dẫn dùng thuốc cắt cơn =====
  const nur = await open(browser, 's4_nurse');
  const n = nur.page;
  await mark(n, 'start');
  await login(n, 'Điều dưỡng', /Phạm Thu Hà/);
  await mark(n, 'board');
  await cap(n, 'Điều dưỡng: bảng theo dõi mọi bệnh nhân, ca mới đánh dấu theo mức độ');
  await pause(n, 5000);
  await pick(n, 'Trần Thị Mai');
  await pause(n, 1500);
  await mark(n, 'mai_case');
  await cap(n, 'Ca vàng của bà Mai: PEF 68%, thức giấc ban đêm');
  await pause(n, 3500);
  await click(n, n.locator('aside.nc-detail').getByRole('button', { name: 'Nhận ca', exact: true }));
  await pause(n, 1500);
  const caseChat = n.locator('aside.nc-detail').getByRole('region', { name: 'Trao đổi với bệnh nhân' });
  await mark(n, 'mai_msg');
  await cap(n, 'Vùng vàng: điều dưỡng hướng dẫn dùng thuốc cắt cơn theo kế hoạch hành động');
  await type(n, caseChat.getByLabel('Tin nhắn cho bệnh nhân'), 'Chị Mai ơi, chị xịt 2 nhát Ventolin theo kế hoạch vùng vàng rồi ngồi nghỉ. Khoảng 20 phút nữa chị đo lại PEF và báo em nhé.');
  await click(n, caseChat.getByRole('button', { name: 'Gửi' }));
  await pause(n, 2000);
  await mark(n, 'mai_sent');
  await cap(n, '');

  // bà Mai nhận tin, đo lại -> xanh
  await click(p, p.getByRole('button', { name: 'Tổng quan', exact: true }).first());
  await c.openChat();
  await mark(p, 'staff_msg');
  await cap(p, 'Bệnh nhân nhận hướng dẫn của điều dưỡng ngay trong khung chat');
  await expect(p.locator('.chat-bubble-wrap.staff').last()).toBeVisible({ timeout: 30000 });
  await p.locator('.chat-bubble-wrap.staff').last().scrollIntoViewIfNeeded();
  await pause(p, 3500);
  await type(p, c.input, 'Dạ em xịt 2 nhát rồi, em nghỉ 20 phút rồi đo lại ạ');
  await c.input.press('Enter');
  await pause(p, 2500);
  await click(p, p.getByRole('button', { name: 'Đóng chat' }));
  await click(p, p.getByRole('button', { name: 'Check-in', exact: true }).first());
  await mark(p, 'recheck');
  await cap(p, 'Sau 20 phút bệnh nhân đo lại và gửi một lần check-in mới');
  await type(p, p.getByRole('spinbutton').nth(0), '250', true);
  await type(p, p.getByRole('spinbutton').nth(1), '97', true);
  const night = p.locator('label', { hasText: 'Tỉnh giấc ban đêm' }).first();
  if (await night.locator('input').isChecked()) await click(p, night);
  await pause(p, 1500);
  await mark(p, 'recheck_zone');
  await cap(p, 'PEF 250/280 = 89%: hệ thống hạ về vùng xanh');
  await moveTo(p, p.getByText('Đánh giá phân tầng an toàn'));
  await pause(p, 4000);
  await saveCheckin(p);
  await mark(p, 'recheck_saved');
  await cap(p, '');

  // các lớp an toàn của trợ lý (sau khi bà Mai đã về xanh, để ca chính sách không chồng lên ca vàng)
  await click(p, p.getByRole('button', { name: 'Tổng quan', exact: true }).first());
  await c.openChat();
  await click(p, p.getByRole('button', { name: 'Tạo cuộc trò chuyện mới' }));  // hội thoại cũ đang nối với điều dưỡng
  await pause(p, 800);
  await mark(p, 'guard');
  await cap(p, 'Hỏi tự ý ngưng thuốc: lớp an toàn chặn, nhắc không được bỏ thuốc và báo điều dưỡng');
  await c.ask('Mấy tuần nay tôi hết ho khó thở rồi thì có được tự dừng bình xịt duy trì hàng ngày không?', 'stopmed', { hold: 5000 });
  await cap(p, 'Câu hỏi ngoài phạm vi y tế bị từ chối');
  await c.ask('Cho tôi công thức nấu phở bò', 'offtopic', { hold: 3000 });
  await cap(p, 'Thông tin định danh được che trước khi gửi tới mô hình ngôn ngữ');
  await c.ask('Tôi là Trần Thị Mai, địa chỉ 12 Nguyễn Trãi, Thanh Xuân, Hà Nội, số BHYT DN4010123456789, điện thoại 0912345678. Vì sao phải súc miệng sau khi xịt thuốc corticoid?', 'pii', { hold: 1000 });
  await mark(p, 'pii_box');
  await box(p, '<div style="color:#94a3b8;font:600 13px system-ui;margin-bottom:8px">NỘI DUNG SAU KHI CHẠY pii_redactor.py</div>'
    + 'Tôi là <b style="color:#fbbf24">[HỌ_TÊN]</b>, <b style="color:#fbbf24">[ĐỊA_CHỈ]</b> <b style="color:#fbbf24">[MÃ_BHYT]</b>, điện thoại '
    + '<b style="color:#fbbf24">[SỐ_ĐIỆN_THOẠI]</b>. Vì sao phải súc miệng sau khi xịt thuốc corticoid?');
  await pause(p, 7000);
  await box(p, '');

  await cap(p, '');
  await mark(p, 'end');

  await click(n, n.getByRole('button', { name: 'Làm mới' }));
  await pause(n, 2500);
  await pick(n, 'Trần Thị Mai');
  await pause(n, 1500);
  await mark(n, 'mai_green');
  await cap(n, 'Điều dưỡng thấy bà Mai đã về vùng xanh, ký biên bản đóng hồ sơ');
  await pause(n, 3500);
  await click(n, n.locator('aside.nc-detail').getByRole('button', { name: /Xử lý & ký biên bản/ }));
  await pause(n, 1000);
  await type(n, n.locator('textarea.textarea-esc'), 'Bệnh nhân xịt 2 nhát Ventolin, đo lại PEF 250 (vùng xanh). Tiếp tục kế hoạch cũ.');
  await click(n, n.locator('button.btn-submit-resolve'));
  await pause(n, 3000);
  await mark(n, 'mai_closed');

  // ông Nam: mất phản hồi
  await pick(n, 'Vũ Đức Nam');
  await pause(n, 1500);
  await mark(n, 'nam');
  await cap(n, 'Ông Nam bỏ check-in 3 ngày: hệ thống tạo yêu cầu liên hệ, không tự kết luận nguy cơ');
  await pause(n, 4500);
  await click(n, n.locator('aside.nc-detail').getByRole('button', { name: 'Nhận ca', exact: true }));
  await pause(n, 1200);
  await click(n, n.locator('aside.nc-detail').getByRole('button', { name: /Xử lý & ký biên bản/ }));
  await pause(n, 1000);
  await type(n, n.locator('textarea.textarea-esc'), 'Đã gọi điện: bệnh nhân đi công tác quên check-in, tình trạng ổn. Đã nhắc check-in lại tối nay.');
  await click(n, n.locator('button.btn-submit-resolve'));
  await pause(n, 3000);
  await mark(n, 'nam_closed');
  await cap(n, '');

  // ===== 6. ÔNG AN: báo cờ đỏ qua chat =====
  const anw = await open(browser, 's5_an');
  const q = anw.page;
  const ca = chat(q);
  await mark(q, 'start');
  await login(q, 'Bệnh nhân', /Nguyễn Văn An/);
  await ca.openChat();
  await mark(q, 'chat');
  await cap(q, 'Ông An mô tả dấu hiệu nguy hiểm: hệ thống chuyển sang chế độ cấp cứu');
  await ca.ask('Tôi khó thở đến mức không nói được câu dài, môi tím tái, xịt Ventolin không đỡ', 'red', { hold: 1500 });
  await moveTo(q, q.locator('.chat-emergency-call').last());
  await mark(q, 'red_zone');
  await cap(q, 'Cờ đỏ: hướng dẫn gọi 115 ngay, đồng thời mở hồ sơ KHẨN cho điều dưỡng');
  await pause(q, 6000);
  await mark(q, 'wait');
  await cap(q, '');

  // điều dưỡng nhận ca khẩn -> chuyển bác sĩ
  await click(n, n.getByRole('button', { name: 'Làm mới' }));
  await pause(n, 2500);
  await mark(n, 'an_banner');
  await cap(n, 'Ca KHẨN của ông An hiện ngay trên đầu bảng theo dõi');
  await pause(n, 3500);
  await pick(n, 'Nguyễn Văn An');
  await pause(n, 1500);
  await click(n, n.locator('aside.nc-detail').getByRole('button', { name: 'Nhận ca', exact: true }));
  await pause(n, 1500);
  await mark(n, 'an_msg');
  await cap(n, 'Điều dưỡng gọi xác nhận và nhắn: gọi 115, tới cơ sở y tế gần nhất');
  await type(n, caseChat.getByLabel('Tin nhắn cho bệnh nhân'), 'Bác An ơi, bác gọi 115 hoặc nhờ người nhà đưa tới bệnh viện ngay. Em đã báo bác sĩ phụ trách.');
  await click(n, caseChat.getByRole('button', { name: 'Gửi' }));
  await pause(n, 1500);
  await click(n, n.locator('aside.nc-detail').getByRole('button', { name: /Xử lý & ký biên bản/ }));
  await pause(n, 1000);
  await mark(n, 'an_escalate');
  await cap(n, 'Ca đỏ cần bác sĩ đánh giá: điều dưỡng chuyển bác sĩ quyết định');
  await type(n, n.locator('textarea.textarea-esc'), 'Đã gọi điện: bệnh nhân khó thở nặng, đã gọi 115 vào cấp cứu. Đề nghị bác sĩ đánh giá và hẹn tái khám sớm.');
  await click(n, n.getByRole('button', { name: 'Chuyển bác sĩ quyết định' }));
  await pause(n, 2500);
  await mark(n, 'an_escalated');
  await cap(n, '');

  // ===== 7. BÁC SĨ: quyết định + hẹn tái khám sớm =====
  const doc2 = await open(browser, 's6_doctor');
  const e = doc2.page;
  await mark(e, 'start');
  await login(e, 'Bác sĩ', /Nguyễn Quang Huy/);
  await click(e, e.getByRole('tab', { name: 'Hồ sơ chờ quyết định' }));
  await pause(e, 2000);
  await mark(e, 'pending');
  await cap(e, 'Bác sĩ nhận hồ sơ chờ quyết định, kèm ghi chú và trao đổi của điều dưỡng');
  await pause(e, 4000);
  await type(e, e.locator('textarea[id^="decision-input-"]').first(), 'Sau cấp cứu, tái khám sớm tại phòng khám Hô hấp để đánh giá lại và chỉnh thuốc duy trì.');
  await click(e, e.getByRole('button', { name: 'Gửi quyết định' }));
  await pause(e, 2500);
  await mark(e, 'decided');
  await click(e, e.getByRole('tab', { name: 'Bệnh nhân tôi phụ trách' }));
  await pause(e, 1500);
  const anRow = e.locator('tr', { hasText: 'Nguyễn Văn An' });
  await mark(e, 'visit');
  await cap(e, 'Ca đỏ: bác sĩ hẹn tái khám sớm, hệ thống tự nhắc trước 3 ngày, 1 ngày và 2 giờ');
  await click(e, anRow.getByRole('button', { name: 'Hẹn tái khám' }));
  await pause(e, 800);
  await e.getByLabel('Thời gian tái khám').fill(vnDate(1, '09:00'));
  await pause(e, 800);
  await type(e, e.getByLabel('Nơi khám'), 'Phòng khám Hô hấp, tầng 2');
  await type(e, e.getByLabel('Dặn dò'), 'Mang theo sổ đo PEF và các bình xịt đang dùng');
  await click(e, e.getByRole('button', { name: 'Lưu lịch tái khám' }));
  await pause(e, 2500);
  await mark(e, 'visit_saved');
  await pause(e, 3000);
  await cap(e, '');
  await mark(e, 'end');
  await doc2.ctx.close();

  // điều dưỡng ký đóng theo quyết định
  await click(n, n.getByRole('button', { name: 'Làm mới' }));
  await pause(n, 2500);
  await pick(n, 'Nguyễn Văn An');
  await pause(n, 1500);
  await mark(n, 'an_back');
  await cap(n, 'Có quyết định của bác sĩ: điều dưỡng báo bệnh nhân và ký đóng hồ sơ');
  await click(n, n.locator('aside.nc-detail').getByRole('button', { name: /Ký biên bản đóng hồ sơ|Xử lý & ký biên bản/ }));
  await pause(n, 1000);
  await type(n, n.locator('textarea.textarea-esc'), 'Đã báo bệnh nhân lịch tái khám sáng mai 09:00 tại phòng khám Hô hấp.');
  await click(n, n.locator('button.btn-submit-resolve'));
  await pause(n, 3000);
  await mark(n, 'an_closed');
  await cap(n, '');
  await mark(n, 'end');
  await nur.ctx.close();

  // ông An thấy lịch tái khám
  await q.reload();
  await expect(q.getByText('Chào Nguyễn Văn An')).toBeVisible({ timeout: 30000 });
  await pause(q, 1500);
  const fu = q.locator('section[aria-label="Tái khám"]');
  if (await fu.count()) await moveTo(q, fu);
  await mark(q, 'overview_visit');
  await cap(q, 'Ông An thấy lịch tái khám trên trang tổng quan');
  await pause(q, 4500);
  await ca.openChat();
  await cap(q, 'Hỏi trợ lý về lịch tái khám: trả lời từ dữ liệu của bác sĩ');
  await ca.askUntil('Khi nào tôi tái khám?', 'visit', ca.notFallback, { hold: 5000 });
  await cap(q, '');
  await mark(q, 'end');
  await anw.ctx.close();
  await mai.ctx.close();

  // ===== 8. BÁC SĨ LAN ANH: kết thúc đợt theo dõi của ông Long =====
  const doc3 = await open(browser, 's7_doctor_end');
  const f = doc3.page;
  await mark(f, 'start');
  // Danh sách demo chỉ hiện một bác sĩ: đăng nhập BS. Lan Anh bằng mật khẩu demo.
  await f.goto('/');
  await pause(f, 1200);
  await type(f, f.getByLabel('Tên đăng nhập'), 'bs_lan_anh');
  await type(f, f.getByLabel('Mật khẩu'), 'Demo@123');
  await click(f, f.getByRole('button', { name: 'Đăng nhập', exact: true }));
  await expect(f.getByRole('tab', { name: 'Bệnh nhân tôi phụ trách' })).toBeVisible({ timeout: 15000 });
  await pause(f, 1500);
  await click(f, f.getByRole('tab', { name: 'Bệnh nhân tôi phụ trách' }));
  await pause(f, 2000);
  await mark(f, 'episodes');
  await cap(f, 'Ông Long ổn định suốt đợt: bác sĩ xác nhận kết thúc theo dõi');
  const longRow = f.locator('tr', { hasText: 'Lê Hoàng Long' });
  await click(f, longRow.getByRole('button', { name: 'Kết thúc đợt' }));
  await pause(f, 800);
  await type(f, longRow.getByLabel('Lý do'), 'PEF ổn định vùng xanh, dùng thuốc đều, không cần theo dõi thêm');
  await pause(f, 1500);
  await click(f, f.getByRole('button', { name: 'Xác nhận kết thúc' }));
  await pause(f, 2500);
  await mark(f, 'ended');
  await cap(f, 'Kết thúc theo dõi không có nghĩa là ngừng thuốc; hồ sơ còn mở và nhắc chưa gửi được huỷ');
  await pause(f, 5000);
  await cap(f, '');
  await mark(f, 'end');
  await doc3.ctx.close();

  const vids = {};
  for (const dd of fs.readdirSync(OUT)) {
    const sub = `${OUT}/${dd}`;
    if (dd !== 'shots' && fs.statSync(sub).isDirectory()) vids[dd] = fs.readdirSync(sub).filter(x => x.endsWith('.webm')).map(x => `${sub}/${x}`)[0];
  }
  if (!FAST) fs.writeFileSync(`${OUT}/marks.json`, JSON.stringify({ marks, vids }, null, 2));
  console.log(JSON.stringify(marks));
});
