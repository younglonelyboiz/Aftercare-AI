// Trích dẫn + lưu ý y tế trên hệ thống THẬT (backend + DB dev + LLM). Chỉ chạy khi SMOKE_LIVE=1.
//   cd backend && uvicorn src.main:app --port 8000
//   cd frontend && npx vite --port 5173 & SMOKE_LIVE=1 npx playwright test citations-live
import { test, expect } from '@playwright/test';

test.skip(process.env.SMOKE_LIVE !== '1', 'cần hệ thống thật (SMOKE_LIVE=1)');
test.use({ baseURL: process.env.BASE || 'http://localhost:5173' });
test.setTimeout(240000);
const OUT = process.env.SMOKE_OUT || 'test-results/citations';
const DISCLAIMER = /Lưu ý y tế: Thông tin chỉ mang tính hỗ trợ giáo dục sức khỏe/;

test('trích dẫn mở đúng PDF/trang, lưu ý y tế cố định, LLM không tự ghi nguồn', async ({ page }) => {
  const problems = [];
  page.on('pageerror', e => problems.push(`JS: ${e.message}`));
  // Chat đi qua SSE /chat/stream: đọc kết quả từ DOM (mỗi tin bot có đúng một dòng lưu ý y tế).
  const bots = page.locator('.chat-disclaimer');

  await page.goto('/');
  await page.getByRole('button', { name: 'Bệnh nhân', exact: true }).click();
  await page.getByRole('button', { name: /Trần Thị Mai/ }).first().click();
  await expect(page.getByLabel('Mật khẩu', { exact: true })).toBeHidden({ timeout: 15000 });
  await page.getByRole('button', { name: 'Hỏi trợ lý HOPI' }).first().click();

  const ask = async (q, tag) => {
    const before = await bots.count();
    await page.getByLabel('Tin nhắn cho trợ lý').fill(q);
    await page.getByLabel('Gửi tin nhắn').click();
    await expect.poll(() => bots.count(), { timeout: 120000 }).toBeGreaterThan(before);
    await page.waitForTimeout(800);
    await page.screenshot({ path: `${OUT}/${tag}.png`, fullPage: true });
    // khối tin bot cuối: phần tử cha của dòng lưu ý
    const bubble = bots.last().locator('xpath=..');
    return { text: await bubble.innerText(), tags: await bubble.locator('.citation-tag').allInnerTexts() };
  };

  // Câu từ cache seed (0 LLM) và câu qua RAG (LLM).
  for (const [q, tag] of [['Cách vệ sinh buồng đệm như thế nào?', 'cache'],
                          ['Tác dụng phụ của corticoid dạng hít là gì?', 'rag']]) {
    const r = await ask(q, tag);
    console.log(`\n=== ${tag}: ${q}`);
    console.log(`  text: ${r.text.slice(0, 400).replace(/\n/g, ' / ')}`);
    console.log(`  nút trích dẫn: ${JSON.stringify(r.tags)}`);
    expect(r.text).not.toMatch(/Tài liệu tham khảo/);  // LLM / seed không tự ghi nguồn
    expect(r.text.match(/Lưu ý y tế/g) || []).toHaveLength(1);  // chỉ dòng do frontend thêm
  }

  // Lưu ý y tế hiện dưới mỗi tin của bot (do frontend), không lặp trong nội dung.
  const disclaimers = await page.locator('.chat-disclaimer').count();
  console.log(`\n  số dòng lưu ý y tế: ${disclaimers}`);
  await expect(page.locator('.chat-disclaimer').last()).toHaveText(DISCLAIMER);

  // Bấm nút trích dẫn đầu tiên có trang -> modal + URL PDF đúng tag/trang -> PDF tải được.
  const tags = page.locator('.citation-tag');
  console.log(`  số nút trích dẫn: ${await tags.count()}; nhãn: ${JSON.stringify(await tags.allInnerTexts())}`);
  const btn = tags.filter({ hasText: /Tr\. \d+/ }).last();
  await expect(btn).toBeVisible();
  const label = await btn.innerText();
  await btn.click();
  const dlg = page.locator('.pdf-modal-container');
  await expect(dlg).toBeVisible();
  const href = await dlg.getByRole('link', { name: 'Mở tab mới' }).getAttribute('href');
  console.log(`  bấm "${label}" -> ${href}`);
  const page_no = /Tr\. (\d+)/.exec(label)[1];
  expect(href).toMatch(new RegExp(`/documents/view/[a-z0-9_]+#page=${page_no}$`));
  await page.screenshot({ path: `${OUT}/pdf-modal.png`, fullPage: true });
  const pdf = await page.request.get(href.split('#')[0]);
  console.log(`  PDF: ${pdf.status()} ${pdf.headers()['content-type']} ${(await pdf.body()).length} bytes`);
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()['content-type']).toContain('application/pdf');

  console.log(`  lỗi JS: ${problems.length ? problems.join('; ') : 'không'}`);
  expect(problems).toEqual([]);
});
