// Chụp ảnh giao diện cho báo cáo (mục 5.2) theo luồng demo, trên hệ thống THẬT.
// Chuẩn bị DB riêng (đã seed), rồi:
//   cd backend && REBUILD_POSTGRES_DB=aftercare_demo_shots CORS_ORIGINS=http://127.0.0.1:5174 SCHEDULER_ENABLED=false \
//     uvicorn src.main:app --host 127.0.0.1 --port 8766
//   cd frontend && VITE_API_URL=http://127.0.0.1:8766/api/v1 npm run dev -- --host 127.0.0.1 --port 5174
//   node scripts/capture_report_screens.mjs [thư_mục_ra]
import { chromium } from 'playwright';
import { mkdirSync } from 'node:fs';

const BASE = 'http://127.0.0.1:5174/';
const OUT = (process.argv[2] || '../BAO_CAO_TUAN/screens').replace(/\/$/, '') + '/';
mkdirSync(OUT, { recursive: true });
const VIEW = { width: 1440, height: 900 };

const browser = await chromium.launch();
async function login(role, who) {
  const ctx = await browser.newContext({ viewport: VIEW, timezoneId: 'Asia/Ho_Chi_Minh' });
  const page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByRole('button', { name: role, exact: true }).click();
  await page.getByRole('button', { name: who }).first().click();
  await page.getByLabel('Mật khẩu').waitFor({ state: 'hidden', timeout: 15000 });
  await page.waitForTimeout(1500);
  return page;
}
const shot = async (page, name, opts = {}) => { await page.waitForTimeout(800); await page.screenshot({ path: OUT + name, ...opts }); console.log('chụp', name); };

// 1. Bác sĩ: form xuất viện, lập kế hoạch (UC-CP-01) và danh sách đợt đang theo dõi (UC-EP-01)
const dr = await login('Bác sĩ', /Huy/);
await shot(dr, '01_bacsi_xuatvien.png');
await dr.getByRole('tab', { name: 'Bệnh nhân tôi phụ trách' }).click();
await shot(dr, '09_bacsi_dotheodoi.png', { clip: { x: 0, y: 0, width: 1440, height: 320 } });

// Bệnh nhân: tab Kế hoạch (chỉ đọc)
const pt = await login('Bệnh nhân', /Trần Thị Mai/);
await pt.getByRole('button', { name: 'Kế hoạch', exact: true }).first().click();
await shot(pt, '00_benhnhan_kehoach.png');

// 2-3. Bệnh nhân check-in: vùng xanh rồi vùng vàng
async function checkin(pef, ticks, name) {
  await pt.getByRole('button', { name: 'Check-in', exact: true }).first().click();
  await pt.waitForTimeout(1000);
  await pt.getByLabel('Chỉ số PEF đo được').fill(String(pef));
  await pt.getByText('Tôi chưa có máy đo SpO₂ tại nhà hôm nay').click();
  for (const t of ticks) await pt.getByText(t, { exact: true }).click();
  await pt.getByRole('button', { name: 'Lưu đánh giá hôm nay' }).click();
  await pt.waitForTimeout(3000);
  await shot(pt, name);
}
await checkin(260, ['Tuân thủ thuốc kiểm soát duy trì'], '02_benhnhan_checkin_xanh.png');
await checkin(200, ['Tỉnh giấc ban đêm', 'Cần xịt cắt cơn'], '03_benhnhan_checkin_vang.png');

// 4-5. Bệnh nhân hỏi trợ lý: câu kiến thức có trích dẫn, rồi tin khẩn cấp
const openBtn = pt.getByRole('button', { name: 'Mở trò chuyện HOPI' });
if (await openBtn.isVisible()) await openBtn.click();
async function ask(text, name) {
  const before = await pt.locator('.chat-message, [class*=message]').count();
  await pt.getByLabel('Tin nhắn cho trợ lý').fill(text);
  await pt.getByLabel('Gửi tin nhắn').click();
  await pt.waitForFunction(n => document.querySelectorAll('.chat-message, [class*=message]').length >= n + 2, before, { timeout: 90000 }).catch(() => {});
  await pt.waitForTimeout(4000);
  await shot(pt, name);
}
await ask('Cách đo lưu lượng đỉnh PEF tại nhà như thế nào cho đúng?', '04_benhnhan_hoidap.png');
await ask('Tôi xịt Ventolin rồi mà vẫn khó thở đến mức không nói được, môi tím tái', '05_benhnhan_khancap.png');

// 6-7. Điều dưỡng: hàng đợi, nhận ca khẩn, nhắn bệnh nhân
const nu = await login('Điều dưỡng', /Hà/);
await nu.getByRole('tab', { name: /Ca mới/ }).click().catch(() => {});
await shot(nu, '06_dieuduong_hangdoi.png');
await nu.locator('.nc-urgent').getByRole('button', { name: 'Xem ca' }).click().catch(() => nu.getByRole('button', { name: 'Xem ca' }).first().click());
await nu.getByRole('button', { name: 'Nhận ca', exact: true }).click();
await nu.waitForTimeout(1500);
const caseChat = nu.getByRole('region', { name: 'Trao đổi với bệnh nhân' });
await caseChat.getByLabel('Tin nhắn cho bệnh nhân').fill('Chị Mai ơi, chị đã xịt Ventolin mấy nhát rồi? Điều dưỡng gọi cho chị ngay.');
await caseChat.getByRole('button', { name: 'Gửi' }).click();
await nu.waitForTimeout(2000);
await shot(nu, '07_dieuduong_nhanca.png');

// 8. Điều dưỡng chuyển bác sĩ; bác sĩ thấy hồ sơ chờ quyết định
await nu.getByRole('button', { name: /Xử lý & ký biên bản|Ký biên bản đóng hồ sơ|Xử lý/ }).first().click();
await nu.locator('textarea').last().fill('PEF 71% nền, khó thở nặng, đã xịt Ventolin, đỡ một phần. Cần bác sĩ quyết định.');
await nu.getByRole('button', { name: 'Chuyển bác sĩ quyết định' }).click();
await nu.waitForTimeout(2000);
await dr.reload(); await dr.waitForTimeout(1500);
await dr.getByRole('tab', { name: 'Hồ sơ chờ quyết định' }).click().catch(() => dr.getByText('Hồ sơ chờ quyết định').first().click());
await dr.waitForTimeout(1500);
await shot(dr, '08_bacsi_choquyetdinh.png');

await browser.close();
