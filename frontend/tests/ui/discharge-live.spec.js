// E2E thật (không mock API): bác sĩ xuất viện -> bệnh nhân đăng nhập bằng mật khẩu tạm -> check-in vùng đỏ
// -> điều dưỡng nhận ca, chuyển bác sĩ -> bác sĩ quyết định -> điều dưỡng ký đóng -> bác sĩ gia hạn rồi kết thúc đợt. Cần backend chạy trên DB test; chỉ chạy khi E2E_LIVE=1.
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
  const mine = cases.find(c => c.ma_dot === me.ma_dot && c.uu_tien === 'KHAN');
  expect(mine).toBeTruthy();
  await expect(n.getByText(name).first()).toBeVisible({ timeout: 15000 });

  // DB test còn hồ sơ của các lần chạy trước: hủy để banner chỉ còn hồ sơ của bệnh nhân này.
  for (const c of cases.filter(c => c.id !== mine.id && ['CHO_NHAN', 'DANG_XU_LY'].includes(c.trang_thai))) {
    await n.request.post(`${api}/cases/${c.id}/cancel`, { data: { ly_do: 'dọn dữ liệu E2E' } });
  }
  await n.reload();
  // Dải khẩn: "Xem ca" chọn bệnh nhân; thẻ hồ sơ ở ngăn chi tiết có lý do + thao tác.
  await expect(n.locator('.nc-urgent')).toContainText(name, { timeout: 15000 });
  await n.locator('.nc-urgent').getByRole('button', { name: 'Xem ca' }).click();
  const card = n.locator('.nurse-case-card');
  await expect(card).toContainText('Ca mới');

  // 5. Điều dưỡng nhận ca rồi chuyển bác sĩ quyết định
  await card.getByRole('button', { name: 'Nhận ca', exact: true }).click();
  await expect(card).toContainText('Bạn đang xử lý');
  await card.getByRole('button', { name: /Xử lý & ký biên bản|Ký biên bản đóng hồ sơ/ }).click();
  await n.locator('textarea.textarea-esc').fill('PEF 45% dù đã xịt cắt cơn 2 lần, cần bác sĩ quyết định có tăng thuốc dự phòng không.');
  await n.getByRole('button', { name: 'Chuyển bác sĩ quyết định' }).click();
  await expect(card).toContainText('Chờ bác sĩ');

  // 6. Bác sĩ thấy hồ sơ (kèm tên bệnh nhân) và gửi quyết định
  await page.getByRole('tab', { name: 'Hồ sơ chờ quyết định' }).click();
  const row = page.locator('article', { hasText: name });
  await expect(row).toContainText('tăng thuốc dự phòng');
  await row.getByLabel('Quyết định').fill('Tăng Symbicort lên 2 nhát x 3 lần/ngày trong 3 ngày, tái khám nếu không cải thiện.');
  await row.getByRole('button', { name: 'Gửi quyết định' }).click();
  await expect(page.getByText('Đã gửi quyết định cho điều dưỡng.')).toBeVisible();

  // 7. Điều dưỡng mở tab "Cần ký đóng", thấy quyết định và ký đóng hồ sơ
  await n.reload();
  await n.getByRole('tab', { name: /Cần ký đóng/ }).click();
  await n.locator('.nc-queue-item', { hasText: name }).click({ timeout: 15000 });
  await expect(card).toContainText('Bác sĩ quyết định: Tăng Symbicort');
  await card.getByRole('button', { name: /Xử lý & ký biên bản|Ký biên bản đóng hồ sơ/ }).click();
  await expect(n.getByRole('button', { name: 'Chuyển bác sĩ quyết định' })).toHaveCount(0);
  await n.locator('textarea.textarea-esc').fill('Đã gọi bệnh nhân, hướng dẫn tăng liều theo chỉ định bác sĩ.');
  await n.getByRole('button', { name: /Ký biên bản & đóng hồ sơ/ }).click();
  await expect(n.locator('.nc-queue-item', { hasText: name })).toHaveCount(0, { timeout: 15000 });
  await nctx.close();

  // 8. Bác sĩ gia hạn rồi kết thúc đợt theo dõi (UC-EP-01)
  await page.getByRole('tab', { name: 'Bệnh nhân tôi phụ trách' }).click();
  const ep = page.getByRole('row', { name: new RegExp(name) });
  await ep.getByRole('button', { name: 'Gia hạn' }).click();
  const until = new Date(Date.now() + 60 * 86400000).toISOString().slice(0, 10);
  await ep.getByLabel('Đến ngày').fill(until);
  await ep.getByLabel('Lý do').fill('PEF chưa ổn định');
  await ep.getByRole('button', { name: 'Xác nhận gia hạn' }).click();
  await expect(page.getByText('Đã gia hạn đợt theo dõi.')).toBeVisible();
  await expect(ep).toContainText(new Date(until).toLocaleDateString('vi-VN'));
  await ep.getByRole('button', { name: 'Kết thúc đợt' }).click();
  await ep.getByLabel('Lý do').fill('Ổn định sau tái khám');
  await ep.getByRole('button', { name: 'Xác nhận kết thúc' }).click();
  await expect(ep).toContainText('Đã kết thúc');
});
