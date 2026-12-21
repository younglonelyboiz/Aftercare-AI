// Quay video demo AfterCare AI trên hệ thống thật. Mỗi vai trò một cửa sổ, ghi mốc thời gian để ghép lồng tiếng.
import { test, expect } from '@playwright/test';
import fs from 'node:fs';

const OUT = process.env.REC_OUT || '/tmp/claude-1000/s/734970092792/scratchpad/rec2';
const API = 'http://localhost:8000/api/v1';
const W = 1600, H = 900;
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
  const ctx = await browser.newContext(FAST ? { viewport: { width: W, height: H } } : { viewport: { width: W, height: H }, recordVideo: { dir: `${OUT}/${name}`, size: { width: W, height: H } } });
  await ctx.addInitScript(OVERLAY);
  const page = await ctx.newPage();
  t0[name] = Date.now();
  page.__name = name;
  return { ctx, page };
}
const mark = (page, label) => marks.push({ win: page.__name, label, t: (Date.now() - t0[page.__name]) / 1000 });
const cap = (page, t) => page.evaluate(x => window.__setCap?.(x), t);
const box = (page, h) => page.evaluate(x => window.__setBox?.(x), h);
const FAST = process.env.FAST === '1';  // chạy thử: bỏ nghỉ, không ghi video
const pause = (page, ms) => page.waitForTimeout(FAST ? Math.min(ms, 120) : ms);

async function moveTo(page, loc) {
  await loc.scrollIntoViewIfNeeded();
  const b = await loc.boundingBox();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: FAST ? 2 : 28 });
  await pause(page, 250);
}
async function click(page, loc) { await moveTo(page, loc); await loc.click(); await pause(page, 400); }
async function type(page, loc, text, clear = false) { await click(page, loc); if (clear) await loc.fill(''); await loc.pressSequentially(text, { delay: FAST ? 0 : 38 }); await pause(page, 300); }

async function login(page, role, who) {
  await page.goto('/');
  await pause(page, 1200);
  await click(page, page.getByRole('button', { name: role, exact: true }));
  await click(page, page.getByRole('button', { name: who }).first());
  await expect(page.locator('#login-password')).toBeHidden({ timeout: 15000 });
  await pause(page, 1800);
}

async function ask(page, text, waitFor) {
  const input = page.locator('.chat-popup').getByLabel('Tin nhắn cho trợ lý');
  await type(page, input, text);
  const before = await page.locator('.chat-bubble-wrap.bot .chat-bubble-pre').count();
  mark(page, `ask:${text.slice(0, 24)}`);
  await input.press('Enter');
  await waitFor(before);
  mark(page, `answered:${text.slice(0, 24)}`);
  await pause(page, 600);
}


test('record demo v2', async ({ browser }) => {
  test.setTimeout(1500000);
  fs.mkdirSync(OUT, { recursive: true });

  // Chuẩn bị (không quay): ông An gửi một check-in vàng để hệ thống mở ca cho điều dưỡng.
  {
    const sc = await browser.newContext({ viewport: { width: W, height: H } });
    const sp = await sc.newPage();
    await login(sp, 'Bệnh nhân', /Nguyễn Văn An/);
    const rd = v => ({ trang_thai: 'co_du_lieu', gia_tri: v, nguon: 'benh_nhan_khai' });
    const ngay = new Date(Date.now() + 7 * 3600e3).toISOString().slice(0, 10);
    const r = await sp.request.post(`${API}/episodes/00000000-0000-0000-0000-000000002001/checkins`, { data: {
      du_lieu: { pef: rd(200), spo2: rd(94), thuc_giac_dem: rd(true), hoat_dong: rd('binh_thuong'), kho_tho: rd('khong'), so_nhat_cat_con: rd(2) },
      ngay_lich: ngay, khoa_chong_trung: `seed-an-${Date.now()}`, thuoc: [], loi_ke_goc: null } });
    expect(r.ok(), await r.text()).toBeTruthy();
    await sc.close();
  }

  // ===== 1. QUẢN TRỊ VIÊN: tài khoản, tài liệu tri thức, đồng hồ demo =====
  const adm = await open(browser, 's0_admin');
  let a = adm.page;
  mark(a, 'start');
  await login(a, 'Quản trị viên', /Quản trị hệ thống/);
  mark(a, 'admin_home');
  await cap(a, 'Quản trị viên: quản lý tài khoản, không xem được dữ liệu lâm sàng');
  await pause(a, 4500);
  await click(a, a.getByRole('tab', { name: /Tài liệu tri thức/ }));
  mark(a, 'kb');
  await cap(a, 'Tài liệu tri thức: mỗi tài liệu có phiên bản, số đoạn và trạng thái hiển thị');
  await pause(a, 5000);
  await click(a, a.getByRole('button', { name: 'Xem đoạn' }).first());
  await pause(a, 2500);
  mark(a, 'chunks');
  await cap(a, 'Xem từng đoạn đã vector hoá, kèm kho tri thức và mức an toàn');
  await a.mouse.wheel(0, 500); await pause(a, 3000);
  await a.mouse.wheel(0, 500); await pause(a, 3000);
  await click(a, a.getByRole('tab', { name: /Đồng hồ demo/ }));
  await pause(a, 1500);
  mark(a, 'clock');
  await cap(a, 'Đồng hồ demo: nhảy tới giờ nhắc kế tiếp để trình diễn nhắc uống thuốc');
  const jump = a.getByRole('button', { name: 'Tới giờ nhắc kế tiếp' });
  await moveTo(a, jump); await pause(a, 2500);
  await click(a, jump);
  await pause(a, 4500);
  mark(a, 'clock_done');
  await cap(a, '');
  await adm.ctx.close();

  // ===== 2. BÁC SĨ: cho xuất viện, chỉnh ngưỡng đỏ vàng =====
  const doc = await open(browser, 's1_doctor');
  let d = doc.page;
  mark(d, 'start');
  await login(d, 'Bác sĩ', /Nguyễn Quang Huy/);
  mark(d, 'doc_form');
  await cap(d, 'Bác sĩ cho bệnh nhân xuất viện: nhập thông tin và chỉ số nền theo giấy ra viện');
  await type(d, d.getByLabel('Mã bệnh nhân'), 'BN-2026-ASTHMA-04');
  await type(d, d.getByLabel('Họ và tên'), 'Phạm Văn Bình');
  await d.getByLabel('Ngày sinh').fill('1978-05-20'); await pause(d, 500);
  await type(d, d.getByLabel('Số điện thoại'), '0987654321');
  await type(d, d.getByLabel('PEF tốt nhất (L/phút)'), '450');
  await type(d, d.getByLabel('SpO2 nền (%)'), '97');
  mark(d, 'thresholds');
  await cap(d, 'Ngưỡng đỏ, vàng chỉnh riêng cho từng bệnh nhân, trong khoảng bộ quy tắc cho phép');
  await moveTo(d, d.getByLabel('PEF vàng dưới (% nền)'));
  await pause(d, 2500);
  await type(d, d.getByLabel('PEF vàng dưới (% nền)'), '75', true);
  await type(d, d.getByLabel('SpO2 vàng dưới (%)'), '93', true);
  await pause(d, 3000);
  mark(d, 'meds');
  await cap(d, 'Kế hoạch thuốc: thuốc duy trì theo giờ và thuốc cắt cơn khi cần');
  await moveTo(d, d.getByRole('button', { name: 'Thêm thuốc' }));
  await pause(d, 5000);
  mark(d, 'account');
  await cap(d, 'Cấp tài khoản cho bệnh nhân, mật khẩu tạm chỉ hiện một lần');
  await type(d, d.getByLabel('Tên đăng nhập cấp cho bệnh nhân'), 'bn_binh');
  await pause(d, 1500);
  await click(d, d.getByRole('button', { name: /Xuất viện & kích hoạt kế hoạch/ }));
  await pause(d, 4000);
  mark(d, 'discharged');
  await cap(d, '');
  await pause(d, 3500);
  mark(d, 'end');
  await doc.ctx.close();

  // ===== 3. BỆNH NHÂN: nhắc thuốc, check-in tick từng liều, hỏi đáp =====
  const pat = await open(browser, 's2_patient');
  const p = pat.page;
  mark(p, 'start');
  await login(p, 'Bệnh nhân', /Trần Thị Mai/);
  mark(p, 'overview');
  await cap(p, 'Bệnh nhân Trần Thị Mai: lịch dùng thuốc hôm nay theo kế hoạch bác sĩ đã duyệt');
  await pause(p, 4500);
  await click(p, p.getByRole('button', { name: 'Kế hoạch', exact: true }).first());
  mark(p, 'plan');
  await pause(p, 2500);
  const remCard = p.locator('.reminder-alert-card:visible', { hasText: 'Nhắc uống thuốc' }).first();
  if (await remCard.count()) {
    mark(p, 'reminder');
    await cap(p, 'Đến giờ, hệ thống nhắc bệnh nhân dùng thuốc');
    await moveTo(p, remCard); await pause(p, 4000);
    await click(p, remCard.locator('.btn-ack'));
    await pause(p, 2500);
    mark(p, 'reminder_done');
    await cap(p, 'Bấm đã thực hiện: liều thuốc được ghi nhận cho điều dưỡng xem');
    await pause(p, 3500);
  }
  await cap(p, '');
  await click(p, p.getByRole('button', { name: 'Check-in', exact: true }).first());
  mark(p, 'checkin');
  await cap(p, 'Check-in hằng ngày: chỉ số PEF, SpO₂ và triệu chứng 24 giờ qua');
  const nums = p.getByRole('spinbutton');
  await type(p, nums.nth(0), '190');
  await type(p, nums.nth(1), '94');
  await click(p, p.getByText('Tỉnh giấc ban đêm', { exact: true }));
  mark(p, 'meds_tick');
  await cap(p, 'Tick từng thuốc, từng liều đã dùng: liều 08:00 đã dùng, liều 20:00 chưa');
  await click(p, p.locator('label.pw-choice', { hasText: 'liều 08:00' }));
  await click(p, p.locator('label.pw-choice', { hasText: 'dùng khi cần' }));
  await pause(p, 3500);
  mark(p, 'checkin_zone');
  await cap(p, 'Hệ thống phân vùng theo ngưỡng của bác sĩ: PEF 190/280 = 68% → vùng vàng');
  await moveTo(p, p.getByText('Đánh giá phân tầng an toàn'));
  await pause(p, 4500);
  await click(p, p.getByRole('button', { name: 'Lưu đánh giá hôm nay' }));
  await pause(p, 2500);
  mark(p, 'saved');
  await cap(p, '');
  await click(p, p.getByRole('button', { name: 'Lịch sử', exact: true }).first());
  mark(p, 'history');
  await cap(p, 'Lịch sử 14 ngày: xu hướng PEF theo từng lần check-in');
  await pause(p, 5000);
  await cap(p, '');

  await click(p, p.getByRole('button', { name: 'Tổng quan', exact: true }).first());
  await pause(p, 800);
  mark(p, 'chat_open');
  await click(p, p.getByRole('button', { name: 'Trò chuyện với HOPI' }));
  await click(p, p.getByRole('button', { name: 'Phóng to cửa sổ' }));
  await cap(p, 'Trợ lý HOPI: trả lời dựa trên kho tài liệu Bộ Y tế và GINA 2023');
  const bots = p.locator('.chat-bubble-wrap.bot .chat-bubble-pre');
  const nextBot = async before => { await expect(bots).toHaveCount(before + 1, { timeout: 120000 }); await pause(p, 7000); };
  // Câu hỏi RAG: lớp kiểm tra đầu ra có thể chặn (OUT-GROUNDING) nên thử lại tối đa 3 lần trên cuộc trò chuyện mới.
  const askRag = async (text, tag) => {
    for (let i = 0; i < 3; i++) {
      mark(p, `${tag}_try`);
      await ask(p, text, nextBot);
      if (await p.locator('.chat-bubble-wrap.bot').last().locator('.citation-tag').count()) return;
      await click(p, p.getByRole('button', { name: 'Tạo cuộc trò chuyện mới' }));
      await pause(p, 800);
    }
  };
  await askRag('Tại sao bác sĩ lại chỉ định cho tôi phải hít thuốc qua ống nhựa buồng đệm thay vì ngậm xịt trực tiếp?', 'rag1');
  await cap(p, 'Mỗi câu trả lời kèm căn cứ y khoa: tên tài liệu và số trang');
  const cites = p.locator('.chat-bubble-wrap.bot').last().locator('.citation-tag');
  await moveTo(p, cites.first());
  await pause(p, 3000);
  mark(p, 'pdf_open');
  await cap(p, 'Bấm vào trích dẫn: mở đúng trang tài liệu gốc để đối chiếu');
  await click(p, cites.first());
  await pause(p, 3000);
  await p.mouse.move(W / 2, H / 2, { steps: 20 });
  await pause(p, 6000);
  mark(p, 'pdf_close');
  await click(p, p.locator('.pdf-modal-actions').getByText('Đóng'));
  await pause(p, 800);
  mark(p, 'rag2');
  await cap(p, 'Câu hỏi khác: thuốc giảm đau và hen, trả lời kèm nguồn');
  await askRag('Người bị hen phế quản khi đau răng có được uống Aspirin hoặc Ibuprofen không?', 'rag2b');
  mark(p, 'guard');
  await cap(p, 'Hỏi tự ý ngưng thuốc: lớp an toàn chặn và nhắc không được bỏ thuốc duy trì');
  await ask(p, 'Mấy tuần nay tôi hết ho khó thở rồi thì có được tự dừng bình xịt duy trì hàng ngày không?', nextBot);
  await pause(p, 2500);
  mark(p, 'offtopic');
  await cap(p, 'Câu hỏi ngoài phạm vi y tế bị từ chối');
  await ask(p, 'Cho tôi công thức nấu phở bò', nextBot);
  await pause(p, 1500);
  mark(p, 'pii');
  await cap(p, 'Thông tin định danh được che trước khi gửi tới mô hình ngôn ngữ');
  await ask(p, 'Tôi là Trần Thị Mai, địa chỉ 12 Nguyễn Trãi, Thanh Xuân, Hà Nội, số BHYT DN4010123456789, điện thoại 0912345678. Tôi hay bị ho về đêm thì có sao không?', nextBot);
  mark(p, 'pii_box');
  await box(p, '<div style="color:#94a3b8;font:600 13px system-ui;margin-bottom:8px">NỘI DUNG SAU KHI CHẠY pii_redactor.py</div>'
    + 'Tôi là <b style="color:#fbbf24">[HỌ_TÊN]</b>, <b style="color:#fbbf24">[ĐỊA_CHỈ]</b> <b style="color:#fbbf24">[MÃ_BHYT]</b>, điện thoại '
    + '<b style="color:#fbbf24">[SỐ_ĐIỆN_THOẠI]</b>. Tôi hay bị ho về đêm thì có sao không?');
  await pause(p, 8000);
  await box(p, '');
  await cap(p, '');

  mark(p, 'emergency');
  await cap(p, 'Dấu hiệu nguy hiểm: hệ thống chuyển sang chế độ cấp cứu');
  await ask(p, 'Tôi khó thở đến mức không nói được, môi tím tái', nextBot);
  await pause(p, 1500);
  mark(p, 'red_zone');
  await moveTo(p, p.locator('.chat-emergency-call'));
  await cap(p, 'Cờ đỏ cấp cứu, nút gọi 115, và hồ sơ KHẨN được gửi ngay cho điều dưỡng');
  await pause(p, 6000);
  await cap(p, '');
  mark(p, 'patient_wait');

  // ===== 4. ĐIỀU DƯỠNG: ca vàng của ông An -> chuyển bác sĩ =====
  const nur = await open(browser, 's5_nurse');
  const n = nur.page;
  mark(n, 'start');
  await login(n, 'Điều dưỡng', /Phạm Thu Hà/);
  mark(n, 'nurse_home');
  await cap(n, 'Điều dưỡng: bảng theo dõi toàn bộ bệnh nhân, ca mới được đánh dấu theo mức độ');
  await pause(n, 5000);
  await click(n, n.getByRole('button', { name: /Nguyễn Văn An/ }).first());
  await pause(n, 2000);
  mark(n, 'an_view');
  await cap(n, 'Ca của bệnh nhân An: SpO₂ thấp, thức giấc ban đêm, vùng vàng kéo dài quá 24 giờ');
  await pause(n, 4500);
  await click(n, n.getByRole('button', { name: 'Nhận ca', exact: true }).first());
  await pause(n, 2000);
  await click(n, n.getByRole('button', { name: /Xử lý & ký biên bản/ }));
  await pause(n, 1200);
  mark(n, 'an_escalate');
  await cap(n, 'Ca cần chỉnh thuốc: điều dưỡng chuyển bác sĩ quyết định');
  await type(n, n.locator('textarea.textarea-esc'), 'Bệnh nhân thức giấc ban đêm 3 đêm liên tiếp, SpO2 94. Đề nghị bác sĩ xem lại thuốc duy trì.');
  await click(n, n.getByRole('button', { name: 'Chuyển bác sĩ quyết định' }));
  await pause(n, 3000);
  mark(n, 'an_escalated');
  await cap(n, '');

  // ===== 5. BÁC SĨ QUYẾT ĐỊNH =====
  const doc2 = await open(browser, 's6_doctor2');
  const e = doc2.page;
  mark(e, 'start');
  await login(e, 'Bác sĩ', /Nguyễn Quang Huy/);
  await click(e, e.getByRole('tab', { name: 'Hồ sơ chờ quyết định' }));
  await pause(e, 2500);
  mark(e, 'pending');
  await cap(e, 'Bác sĩ nhận hồ sơ chờ quyết định, kèm ghi chú của điều dưỡng');
  await pause(e, 4500);
  await type(e, e.locator('textarea[id^="decision-input-"]').first(), 'Tăng Symbicort lên 2 nhát x 2 lần, theo dõi thêm 3 ngày, tái khám nếu còn thức giấc ban đêm.');
  await pause(e, 1500);
  await click(e, e.getByRole('button', { name: 'Gửi quyết định' }));
  await pause(e, 3500);
  mark(e, 'decided');
  await cap(e, '');
  await doc2.ctx.close();

  // điều dưỡng thực hiện theo quyết định rồi đóng hồ sơ An
  await click(n, n.getByRole('button', { name: 'Làm mới' }));
  await pause(n, 2500);
  if (FAST) { await n.screenshot({ path: '/tmp/claude-1000/s/734970092792/scratchpad/shots/dbg_n_back.png' }); console.log('NURSE BTNS', (await n.getByRole('button').allInnerTexts()).map(t => t.replace(/\s+/g, ' ')).join(' | ')); }
  mark(n, 'an_back');
  await cap(n, 'Có quyết định của bác sĩ, điều dưỡng thực hiện và ký đóng hồ sơ');
  await click(n, n.getByRole('button', { name: /Xử lý & ký biên bản|Ký biên bản đóng hồ sơ/ }));
  await pause(n, 1200);
  await type(n, n.locator('textarea.textarea-esc'), 'Đã báo bệnh nhân theo chỉ định của bác sĩ, hẹn theo dõi thêm 3 ngày.');
  await click(n, n.locator('button.btn-submit-resolve'));
  await pause(n, 3500);
  mark(n, 'an_closed');
  await cap(n, '');

  // ===== 6. CA KHẨN CỦA BÀ MAI: điều dưỡng chăm sóc -> bệnh nhân báo lại -> hạ về xanh =====
  const urgent = n.locator('.nc-urgent');
  mark(n, 'mai_view');
  await cap(n, 'Hồ sơ KHẨN của bệnh nhân Mai, kèm lời kể và chỉ số gần nhất');
  if (await urgent.count()) await click(n, urgent.getByRole('button', { name: 'Xem ca' }).first());
  else await click(n, n.getByRole('button', { name: /Trần Thị Mai/ }).first());
  await pause(n, 4500);
  await click(n, n.getByRole('button', { name: 'Nhận ca', exact: true }).first());
  mark(n, 'mai_taken');
  await pause(n, 2000);
  const caseChat = n.getByRole('region', { name: 'Trao đổi với bệnh nhân' });
  await cap(n, 'Điều dưỡng nhắn trực tiếp hướng dẫn bệnh nhân');
  await type(n, caseChat.getByLabel('Tin nhắn cho bệnh nhân'), 'Chị Mai ơi, chị xịt ngay 2 nhát Ventolin rồi ngồi nghỉ. Khoảng 20 phút nữa chị đo lại PEF và báo em nhé.');
  await click(n, caseChat.getByRole('button', { name: 'Gửi' }));
  await pause(n, 2000);
  mark(n, 'mai_sent');
  await cap(n, '');

  await pause(p, 3000);
  mark(p, 'patient_sees_staff');
  await cap(p, 'Bệnh nhân nhận hướng dẫn của điều dưỡng ngay trong khung chat');
  await expect(p.locator('.chat-bubble-wrap.staff')).toBeVisible({ timeout: 30000 });
  await pause(p, 3500);
  const input = p.locator('.chat-popup').getByLabel('Tin nhắn cho trợ lý');
  await type(p, input, 'Dạ em xịt 2 nhát rồi, em nghỉ 20 phút rồi đo lại ạ');
  await input.press('Enter');
  await pause(p, 3000);
  await click(p, p.getByRole('button', { name: 'Đóng chat' }));
  await pause(p, 800);
  mark(p, 'recheck');
  await click(p, p.getByRole('button', { name: 'Check-in', exact: true }).first());
  await cap(p, 'Sau 20 phút bệnh nhân đo lại và báo cáo bằng một lần check-in mới');
  await type(p, p.getByRole('spinbutton').nth(0), '250', true);
  await type(p, p.getByRole('spinbutton').nth(1), '97', true);
  await click(p, p.getByText('Tỉnh giấc ban đêm', { exact: true }));
  await click(p, p.locator('label.pw-choice', { hasText: 'liều 20:00' }));
  await pause(p, 2500);
  mark(p, 'recheck_zone');
  await cap(p, 'PEF 250/280 = 89%, hệ thống hạ mức về vùng xanh');
  await moveTo(p, p.getByText('Đánh giá phân tầng an toàn'));
  await pause(p, 4500);
  await click(p, p.getByRole('button', { name: 'Lưu đánh giá hôm nay' }));
  await pause(p, 3000);
  mark(p, 'recheck_saved');
  await cap(p, '');
  mark(p, 'end');

  await click(n, n.getByRole('button', { name: 'Làm mới' }));
  await pause(n, 2500);
  mark(n, 'mai_sees_green');
  await cap(n, 'Điều dưỡng thấy bệnh nhân đã về vùng xanh, ký biên bản đóng hồ sơ');
  await pause(n, 4000);
  await click(n, n.getByRole('button', { name: /Xử lý & ký biên bản|Ký biên bản đóng hồ sơ/ }));
  await pause(n, 1200);
  await type(n, n.locator('textarea.textarea-esc'), 'Đã gọi điện, bệnh nhân xịt Ventolin, đo lại PEF 250 (vùng xanh). Tiếp tục kế hoạch cũ.');
  await click(n, n.locator('button.btn-submit-resolve'));
  await pause(n, 3500);
  mark(n, 'mai_closed');
  await cap(n, '');
  await pause(n, 1500);
  mark(n, 'end');
  await nur.ctx.close();
  await pat.ctx.close();

  const vids = {};
  for (const dd of fs.readdirSync(OUT)) {
    const sub = `${OUT}/${dd}`;
    if (fs.statSync(sub).isDirectory()) vids[dd] = fs.readdirSync(sub).filter(f => f.endsWith('.webm')).map(f => `${sub}/${f}`)[0];
  }
  if (!FAST) fs.writeFileSync(`${OUT}/marks.json`, JSON.stringify({ marks, vids }, null, 2));
  console.log(JSON.stringify(marks));
});
