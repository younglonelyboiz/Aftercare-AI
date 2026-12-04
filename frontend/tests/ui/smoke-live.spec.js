// Smoke test trên hệ thống THẬT (backend + DB dev, không mock): đăng nhập từng vai trò, đi qua các màn hình,
// ghi lại request lỗi (>=400), lỗi JS và chụp màn hình. Chỉ chạy khi SMOKE_LIVE=1.
//   cd backend && uvicorn src.main:app --port 8000
//   cd frontend && npx vite --port 5173 & SMOKE_LIVE=1 BASE=http://localhost:5173 npx playwright test smoke-live
import { test, expect } from '@playwright/test';

test.skip(process.env.SMOKE_LIVE !== '1', 'cần hệ thống thật (SMOKE_LIVE=1)');
test.use({ baseURL: process.env.BASE || 'http://localhost:5173' });
const OUT = process.env.SMOKE_OUT || 'test-results/smoke';

function watch(page, problems) {
  page.on('pageerror', e => problems.push(`JS: ${e.message}`));
  page.on('console', m => { if (m.type() === 'error' && !m.text().includes('status of 401')) problems.push(`console: ${m.text()}`); });
  page.on('response', r => {
    // 401 /auth/me lúc mở trang khi chưa đăng nhập là bình thường.
    if (r.url().endsWith('/auth/me') && r.status() === 401) return;
    if (r.url().includes('/api/v1/') && r.status() >= 400) problems.push(`${r.status()} ${r.request().method()} ${r.url().replace(/^.*\/api\/v1/, '')}`);
  });
}

async function demoLogin(page, role, who) {
  await page.goto('/');
  await page.getByRole('button', { name: role, exact: true }).click();
  await page.getByRole('button', { name: who }).first().click();
  await expect(page.getByLabel('Mật khẩu', { exact: true })).toBeHidden({ timeout: 15000 });
  await page.waitForLoadState('networkidle');
}

async function clickAll(page, names, tag, problems) {
  for (const name of names) {
    const el = page.getByRole('button', { name }).or(page.getByRole('tab', { name })).first();
    if (await el.count()) {
      await el.click().catch(e => problems.push(`click ${name}: ${e.message.split('\n')[0]}`));
      await page.waitForLoadState('networkidle');
      await page.screenshot({ path: `${OUT}/${tag}-${name.replace(/\W+/g, '_')}.png`, fullPage: true });
    } else problems.push(`không thấy nút/tab: ${name}`);
  }
}

for (const [role, who, tabs] of [
  ['Bệnh nhân', /Trần Thị Mai/, ['Tổng quan', 'Kế hoạch', 'Lịch sử', 'Check-in']],
  ['Điều dưỡng', /Hà/, []],
  ['Bác sĩ', /Nguyễn Quang Huy/, ['Bệnh nhân tôi phụ trách', 'Hồ sơ chờ quyết định', 'Xuất viện']],
  ['Quản trị viên', /Quản trị hệ thống/, []],
]) {
  test(`smoke ${role}`, async ({ page }) => {
    const problems = [];
    watch(page, problems);
    await demoLogin(page, role, who);
    await page.screenshot({ path: `${OUT}/${role}-home.png`, fullPage: true });
    await clickAll(page, tabs, role, problems);
    console.log(`\n=== ${role}: ${problems.length} vấn đề`);
    [...new Set(problems)].forEach(p => console.log('  -', p));
  });
}
