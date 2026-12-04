// E2E thật (không mock API): bác sĩ xuất viện -> bệnh nhân đăng nhập bằng mật khẩu tạm -> check-in vùng đỏ
// -> điều dưỡng thấy bệnh nhân. Cần backend chạy trên DB test; chỉ chạy khi E2E_LIVE=1.
//   cd backend && REBUILD_POSTGRES_DB=aftercare_rebuild_test CORS_ORIGINS=http://127.0.0.1:5174 uvicorn src.main:app --port 8766
//   cd frontend && VITE_API_URL=http://127.0.0.1:8766/api/v1 E2E_LIVE=1 npx playwright test discharge-live
import { test, expect } from '@playwright/test';

test.skip(process.env.E2E_LIVE !== '1', 'cần backend thật (E2E_LIVE=1)');

test('xuất viện end-to-end', async ({ page, browser }) => {
  const run = Date.now().toString(36);
  const name = `Bệnh Nhân E2E ${run}`;
  const username = `bn_${run}`;

  // 1. Bác sĩ (demo) xuất viện bệnh nhân mới
  await page.goto('/');
  await page.getByRole('button', { name: 'Bác sĩ' }).click();
  await page.getByRole('button', { name: /Nguyễn Quang Huy/ }).click();
  await expect(page.getByRole('heading', { name: 'Cổng bác sĩ' })).toBeVisible();
  await page.getByLabel('Mã bệnh nhân').fill(`E2E-${run}`);
  await page.getByLabel('Họ và tên').fill(name);
  await page.getByLabel('PEF tốt nhất (L/phút)').fill('400');
  await page.getByLabel('SpO2 nền (%)').fill('97');
  await page.getByLabel('Tên đăng nhập cấp cho bệnh nhân').fill(username);
  await page.getByRole('button', { name: 'Xuất viện & kích hoạt kế hoạch' }).click();
  await expect(page.getByRole('heading', { name: 'Đã xuất viện và kích hoạt kế hoạch' })).toBeVisible();
  const password = (await page.locator('.doctor-credentials dd code').nth(1).textContent()).trim();
  expect(password.length).toBeGreaterThan(5);

  await page.getByRole('tab', { name: 'Bệnh nhân tôi phụ trách' }).click();
  await expect(page.getByRole('cell', { name })).toBeVisible();

  // 2. Bệnh nhân đăng nhập bằng mật khẩu tạm (phiên trình duyệt mới)
  const ctx = await browser.newContext();
  const p = await ctx.newPage();
  await p.goto('/');
  await p.getByLabel('Tên đăng nhập').fill(username);
  await p.getByLabel('Mật khẩu').fill(password);
  const [loginRes] = await Promise.all([
    p.waitForResponse(r => r.url().endsWith('/auth/login')),
    p.getByRole('button', { name: 'Đăng nhập', exact: true }).click(),
  ]);
  expect(loginRes.status()).toBe(200);
  await expect(p.getByLabel('Mật khẩu')).toBeHidden({ timeout: 15000 });  // đã rời trang đăng nhập

  // 3. Check-in PEF 180/400 = 45% < ngưỡng đỏ 60% -> vùng ĐỎ (gọi API bằng cookie của bệnh nhân)
  const api = process.env.VITE_API_URL || 'http://127.0.0.1:8766/api/v1';
  const me = await (await p.request.get(`${api}/auth/me`)).json();
  const ck = await p.request.post(`${api}/episodes/${me.ma_dot}/checkins`, {
    data: { du_lieu: { pef: { trang_thai: 'co_du_lieu', gia_tri: 180, nguon: 'benh_nhan_khai' } },
            ngay_lich: new Date().toISOString().slice(0, 10), khoa_chong_trung: `e2e-${run}` },
  });
  expect(ck.ok(), await ck.text()).toBeTruthy();
  expect((await ck.json()).screening.ket_qua).toBe('DO');
  await ctx.close();

  // 4. Điều dưỡng thấy bệnh nhân có hồ sơ cảnh báo
  const nctx = await browser.newContext();
  const n = await nctx.newPage();
  await n.goto('/');
  await n.getByRole('button', { name: 'Điều dưỡng' }).click();
  await n.getByRole('button', { name: /Hà/ }).first().click();
  await expect(n.getByLabel('Mật khẩu')).toBeHidden({ timeout: 15000 });
  const cases = await (await n.request.get(`${api}/cases`)).json();
  expect(cases.some(c => c.ma_dot === me.ma_dot && c.uu_tien === 'KHAN')).toBeTruthy();
  await expect(n.getByText(name).first()).toBeVisible({ timeout: 15000 });
  await nctx.close();
});
