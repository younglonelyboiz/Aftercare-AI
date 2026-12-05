// Kịch bản demo trên hệ thống THẬT (FastAPI + Postgres + Gemini, không mock). Chỉ chạy khi E2E_LIVE=1.
//   cd backend && REBUILD_POSTGRES_DB=aftercare_rebuild_test CORS_ORIGINS=http://127.0.0.1:5174 \
//     SCHEDULER_ENABLED=false uvicorn src.main:app --port 8766
//   cd frontend && VITE_API_URL=http://127.0.0.1:8766/api/v1 E2E_LIVE=1 npx playwright test demo-live
import { test, expect } from '@playwright/test';

test.skip(process.env.E2E_LIVE !== '1', 'cần hệ thống thật (E2E_LIVE=1)');
test.setTimeout(180000);
const API = process.env.VITE_API_URL || 'http://127.0.0.1:8766/api/v1';

async function demoLogin(page, role, who) {
  await page.goto('/');
  await page.getByRole('button', { name: role, exact: true }).click();
  await page.getByRole('button', { name: who }).first().click();
  await expect(page.getByLabel('Mật khẩu')).toBeHidden({ timeout: 15000 });
}

test('bệnh nhân hỏi đáp + khẩn cấp -> điều dưỡng tiếp nhận và ký biên bản', async ({ browser }) => {
  // --- Bệnh nhân ---
  const pctx = await browser.newContext();
  const p = await pctx.newPage();
  await demoLogin(p, 'Bệnh nhân', /Trần Thị Mai/);
  const chat = async text => {
    const r = await p.request.post(`${API}/chat`, { data: { text }, timeout: 90000 });
    expect(r.ok(), await r.text()).toBeTruthy();
    const body = await r.json();
    console.log(`\n[${body.intent}] ${text}\n -> ${body.safety_status} | cache=${body.cache_layer} plan=${body.plan_cache} | ${body.text.slice(0, 160).replace(/\n/g, ' ')}`);
    return body;
  };
  const general = await chat('Hen suyễn là gì và vì sao cần dùng thuốc dự phòng?');
  expect(general.safety_status).toBe('DUOC_PHEP');                 // trả lời thật, không fallback
  expect(general.text).toMatch(/Tài liệu tham khảo: CHK-/);
  const personal = await chat('Symbicort của tôi mỗi lần xịt mấy nhát?');
  expect(personal.intent).toBe('ca_nhan_ke_hoach');                // "của tôi" -> nhánh kế hoạch cá nhân
  expect(personal.safety_status).toBe('DUOC_PHEP');
  expect(personal.text).toMatch(/2 nhát/);
  expect(personal.text).toMatch(/Kế hoạch điều trị đã duyệt của bạn/);
  const emergency = await chat('Tôi khó thở đến mức không nói được, môi tím tái');
  expect(emergency.intent).toBe('khan_cap');
  expect(emergency.text).toMatch(/115/);
  expect(emergency.text).toMatch(/Symbicort|Ventolin|Salbutamol|cắt cơn/i);   // thuốc cắt cơn lấy từ kế hoạch
  const convs = await (await p.request.get(`${API}/conversations`)).json();
  const msgs = await (await p.request.get(`${API}/conversations/${convs[0].ma}/messages`)).json();
  expect(msgs.length).toBeGreaterThanOrEqual(2);

  // --- Điều dưỡng: hồ sơ KHẨN xuất hiện, tiếp nhận, ký biên bản ---
  const nctx = await browser.newContext();
  const n = await nctx.newPage();
  await demoLogin(n, 'Điều dưỡng', /Hà/);
  const urgent = (await (await n.request.get(`${API}/cases`)).json()).find(c => c.uu_tien === 'KHAN' && c.trang_thai === 'CHO_NHAN');
  expect(urgent, 'phải có hồ sơ KHẨN chờ nhận').toBeTruthy();
  await n.locator('.nc-urgent').getByRole('button', { name: 'Xem ca' }).click();
  await n.getByRole('button', { name: 'Nhận ca', exact: true }).click();
  await expect.poll(async () => (await (await n.request.get(`${API}/cases`)).json()).find(c => c.id === urgent.id)?.trang_thai)
    .toBe('DANG_XU_LY');

  // --- Điều dưỡng nhắn cho bệnh nhân, bệnh nhân trả lời trong cùng khung chat với trợ lý ---
  const caseChat = n.getByRole('region', { name: 'Trao đổi với bệnh nhân' });
  await caseChat.getByLabel('Tin nhắn cho bệnh nhân').fill('Chị Mai ơi, chị đã xịt Ventolin chưa? Điều dưỡng Hà sẽ gọi cho chị ngay.');
  await caseChat.getByRole('button', { name: 'Gửi' }).click();
  await expect(caseChat.getByText(/đã xịt Ventolin chưa/)).toBeVisible();
  const conv = (await (await p.request.get(`${API}/conversations`)).json()).find(c => c.dang_trao_doi_nhan_vien);
  expect(conv, 'hội thoại phải chuyển sang trao đổi với nhân viên').toBeTruthy();
  const seen = await (await p.request.get(`${API}/conversations/${conv.ma}/messages`)).json();
  expect(seen.at(-1).nguoi_gui.nhan).toBe('Điều dưỡng');             // bệnh nhân thấy người gửi
  const reply = await (await p.request.post(`${API}/chat`, { data: { text: 'Dạ em xịt 2 nhát rồi, đỡ hơn chút', conversation_id: conv.ma } })).json();
  expect(reply.chuyen_nhan_vien).toBe(true);                          // trợ lý không chen vào
  await expect(caseChat.getByText(/em xịt 2 nhát rồi/)).toBeVisible({ timeout: 20000 });
  await pctx.close();
  await n.getByRole('button', { name: /Xử lý & ký biên bản|Ký biên bản đóng hồ sơ/ }).click();
  await n.locator('textarea.textarea-esc').fill('Đã gọi điện, bệnh nhân đã xịt Ventolin và được đưa đến cấp cứu. SpO2 95%.');
  await n.locator('button.btn-submit-resolve').click();
  await expect.poll(async () => {
    const all = await (await n.request.get(`${API}/cases`)).json();
    return all.find(c => c.id === urgent.id)?.trang_thai ?? 'HOAN_TAT';   // đã đóng có thể không còn trong danh sách mở
  }, { timeout: 15000 }).toBe('HOAN_TAT');
  await n.screenshot({ path: 'test-results/demo-nurse-after.png', fullPage: true });
  await nctx.close();
});
