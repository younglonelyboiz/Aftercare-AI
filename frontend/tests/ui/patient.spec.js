import { test, expect } from '@playwright/test';
import { mockBackend, vnDate } from './mockBackend.js';

const mockCarePlan = {
  personal_best_pef: 520,
  items: [
    { id: 'item-1', item_type: 'CONTROLLER_MED', title: 'Xịt Symbicort 160/4.5mcg', dosage: '2 nhát/lần', instructions: 'Hít sâu qua buồng đệm, súc miệng nước ấm sạch', schedule_times: ['08:00', '20:00'] },
    { id: 'item-2', item_type: 'PEF_MEASURE', title: 'Đo lưu lượng đỉnh (PEF) buổi sáng', dosage: 'Thổi 3 lần', instructions: 'Đo lúc mới thức dậy trước khi vận động', schedule_times: ['07:30'] },
  ],
};

async function setupPatientMock(page, extra = {}) {
  return mockBackend(page, {
    carePlan: mockCarePlan,
    reminders: [],
    history: [
      { id: 'h1', date: vnDate(1), pef_value: 480, spo2_value: 98, action_zone: 'GREEN', reliever_puffs: 0 },
      { id: 'h2', date: vnDate(2), pef_value: 390, spo2_value: 96, action_zone: 'YELLOW', reliever_puffs: 2 },
    ],
    ...extra,
  });
}

test.describe('Patient Portal P052 Style', () => {
  test('Renders desktop patient portal with 3 clinical cards and retains input across tab switch', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await setupPatientMock(page);

    await page.goto('/');

    // Verify welcome greeting on default Overview tab
    await expect(page.getByText('Chào Nguyễn Văn An')).toBeVisible();

    // Navigate to Check-in tab where the 3 clinical cards live
    await page.locator('.pw-sidebar').getByRole('button', { name: 'Check-in', exact: true }).click();
    await expect(page.getByText('Khảo Sát Kiểm Soát Hen Hằng Ngày')).toBeVisible();

    // Verify 3 distinct cards are present in Check-in tab
    await expect(page.getByText('1. Sinh Hiệu Hô Hấp Buổi Sáng')).toBeVisible();
    await expect(page.getByText('2. Triệu Chứng Trong 24 Giờ Qua')).toBeVisible();
    await expect(page.getByText('3. Đánh Giá Phân Tầng An Toàn')).toBeVisible();

    // Fill PEF input to 410
    const pefInput = page.locator('#pef-number-input');
    await pefInput.fill('410');
    await expect(pefInput).toHaveValue('410');

    // Switch to History tab
    await page.locator('.pw-sidebar').getByRole('button', { name: 'Lịch sử', exact: true }).click();
    await expect(page.getByText('Nhật Ký & Xu Hướng Kiểm Soát Hen (14 Ngày)')).toBeVisible();

    // Switch back to Check-in tab
    await page.locator('.pw-sidebar').getByRole('button', { name: 'Check-in', exact: true }).click();

    // Verify PEF value was NOT lost
    await expect(pefInput).toHaveValue('410');
  });

  test('Submitting check-in sends POST request with correct payload', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await setupPatientMock(page, { onCheckin: body => { checkinPayload = body; } });

    // Accept window.alert automatically
    page.on('dialog', dialog => dialog.accept());

    let checkinPayload = null;
    await page.goto('/');

    // Open Check-in tab
    await page.locator('.pw-sidebar').getByRole('button', { name: 'Check-in', exact: true }).click();

    // Change PEF to 450
    const pefInput = page.locator('#pef-number-input');
    await pefInput.fill('450');

    // Toggle symptom "Tỉnh giấc ban đêm"
    await page.getByRole('button', { name: /Tỉnh giấc ban đêm/i }).click();

    // Click "Lưu đánh giá hôm nay"
    await page.getByRole('button', { name: 'Lưu đánh giá hôm nay' }).click();

    // Wait until payload is captured
    await expect.poll(() => checkinPayload).not.toBeNull();
    expect(checkinPayload.du_lieu.pef.gia_tri).toBe(450);
    expect(checkinPayload.du_lieu.thuc_giac_dem.gia_tri).toBe(true);

    // Verify success banner appears
    await expect(page.getByText('Đã lưu đánh giá sức khỏe hôm nay thành công!')).toBeVisible();
  });

  test('Renders mobile layout without horizontal overflow at 390px', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await setupPatientMock(page);

    await page.goto('/');

    // Verify bottom nav (4 tabs) is visible on mobile and HOPI stays in mobile header
    const bottomNav = page.locator('.p052-bottom-nav');
    await expect(bottomNav).toBeVisible();
    await expect(bottomNav.locator('button')).toHaveCount(4);
    await expect(page.locator('.pw-mobile-bar').getByRole('button', { name: 'Hỏi trợ lý HOPI' })).toBeVisible();

    // Verify document does not have horizontal overflow
    const isOverflowing = await page.evaluate(() => {
      return document.documentElement.scrollWidth > document.documentElement.clientWidth;
    });
    expect(isOverflowing).toBe(false);
  });
});
