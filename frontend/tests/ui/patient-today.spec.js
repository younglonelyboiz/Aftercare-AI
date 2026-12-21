import { test, expect } from '@playwright/test';
import { mockBackend, closeAppDialog } from './mockBackend.js';
function getVnDateOffset(daysAgo = 0) {
  const now = new Date(Date.now() - daysAgo * 86400000);
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Ho_Chi_Minh',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(now);
}

async function setupAg011Portal(page, { onAck = null } = {}) {
  const history = [
    { id: 'h1', date: getVnDateOffset(4), checkin_time: `${getVnDateOffset(4)}T07:30:00+07:00`, pef_value: 430, pef_percent: 86, spo2_value: 98, action_zone: 'GREEN', reliever_puffs: 0 },
    { id: 'h2', date: getVnDateOffset(3), checkin_time: `${getVnDateOffset(3)}T07:40:00+07:00`, pef_value: 350, pef_percent: 70, spo2_value: 96, action_zone: 'YELLOW', reliever_puffs: 1 },
    { id: 'h3', date: getVnDateOffset(2), checkin_time: `${getVnDateOffset(2)}T07:20:00+07:00`, pef_value: 445, pef_percent: 89, spo2_value: 98, action_zone: 'GREEN', reliever_puffs: 0 },
    { id: 'h4', date: getVnDateOffset(1), checkin_time: `${getVnDateOffset(1)}T07:50:00+07:00`, pef_value: 465, pef_percent: 93, spo2_value: 99, action_zone: 'GREEN', reliever_puffs: 0 },
  ];

  const carePlan = {
    personal_best_pef: 500,
    items: [
      { id: 'cp-1', item_type: 'CONTROLLER_MED', title: 'Symbicort 160/4.5mcg', dosage: '1 nhát x 2 lần/ngày', instructions: 'Súc miệng sau khi xịt', schedule_times: ['07:00', '19:00'] },
      { id: 'cp-2', item_type: 'PEF_MEASURE', title: 'Đo lưu lượng đỉnh (PEF) buổi sáng', dosage: 'Trước khi dùng thuốc', instructions: 'Thổi 3 lần, chọn mức cao nhất', schedule_times: ['07:30'] },
    ],
  };

  const reminders = [
    {
      id: 'rem-1',
      title: 'Đến giờ xịt Symbicort buổi tối',
      message_content: 'Hãy hít 1 nhát duy trì và súc miệng sạch sau khi dùng.',
      status: 'PENDING',
      is_overdue: false,
      reminder_type: 'MEDICATION',
    },
  ];

  return mockBackend(page, { history, carePlan, reminders, onRead: onAck });
}


test('today owns actions, record owns reference, HOPI and checkin persist on mobile', async ({ page }) => {
 let actions = [];
 await setupAg011Portal(page, { onAck: id => actions.push(id) });
 await page.goto('/?tab=overview');
 await expect(page.locator('#patient-overview-section .btn-ack')).toBeVisible();
 // SNOOZE: backend mới chưa có endpoint hoãn; adapter chỉ gỡ nhắc nhở khỏi UI, không gửi request và không lưu qua reload.
 await page.locator('#patient-overview-section .btn-snooze').click();
 await closeAppDialog(page);
 await expect(page.locator('#patient-overview-section .btn-ack')).toHaveCount(0);
 expect(actions.length).toBe(0);
 await page.reload();
 // ACK gọi POST /notifications/{id}/read
 await page.locator('#patient-overview-section .btn-ack').click();
 await expect.poll(()=>actions.length).toBe(1);
 await closeAppDialog(page);
 await page.locator('.pw-nav-btn').filter({hasText:'Kế hoạch'}).click();
 await expect(page.locator('#patient-plan-section')).toBeVisible();
 await expect(page.locator('#patient-plan-section .reminder-alert-card')).toHaveCount(0);
 await expect(page.getByText('Hồ sơ xuất viện & kế hoạch cá nhân')).toBeVisible();
 await page.locator('.pw-nav-btn').filter({hasText:'Check-in'}).click();
 await page.locator('#pef-number-input').fill('430');
 await page.setViewportSize({width:390,height:844});
 await page.locator('.p052-bottom-nav button').filter({hasText:'Tổng quan'}).click();
 const fab=page.locator('.hopi-patient-launcher');
 await expect(fab).toBeVisible();
 const f=await fab.boundingBox(), n=await page.locator('.p052-bottom-nav').boundingBox();
 expect(f.y+f.height).toBeLessThan(n.y);
 await fab.click();
 await expect(page.locator('.chat-popup')).toBeVisible();
 await page.keyboard.press('Escape');
 await expect(page.locator('.chat-popup')).toHaveCount(0);
 await page.locator('.p052-bottom-nav button').filter({hasText:'Check-in'}).click();
 await expect(page.locator('#pef-number-input')).toHaveValue('430');
 for(const width of [320,390,768,1440,1920]){
   await page.setViewportSize({width,height:900});
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 }
 await page.goto('/?tab=overview');
 await page.screenshot({path:'/tmp/aftercare-today-1920.png'});
});

