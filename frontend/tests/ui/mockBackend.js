// Fake backend dùng chung cho các spec UI: mock các endpoint MỚI (/api/v1, tên trường tiếng Việt) mà
// `src/services/api.js` thực sự gọi. Spec truyền fixture theo hình dạng "cũ, dễ đọc" (history, carePlan items,
// reminders) và helper này đổi sang hình dạng mới của backend.
export const PATIENT_ID = '11111111-1111-4111-8111-111111111111';
export const MA_DOT = '22222222-2222-4222-8222-222222222222';
const USER_ID = '33333333-3333-4333-8333-333333333333';

const ZONE_TO_KETQUA = { GREEN: 'XANH', YELLOW: 'VANG', RED: 'DO' };

export function vnDate(daysAgo = 0) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit' })
    .format(new Date(Date.now() - daysAgo * 86400000));
}

const co = (v, nguon = 'benh_nhan_khai') => (v === null || v === undefined ? { trang_thai: 'chua_tra_loi' } : { trang_thai: 'co_du_lieu', gia_tri: v, nguon });

// history item cũ -> observation mới
export function toObservation(h) {
  const s = h.symptoms || {};
  return {
    ma_observation: String(h.id),
    loai: 'checkin',
    ngay_lich: h.date,
    du_lieu: {
      pef: co(h.pef_value),
      spo2: h.spo2_value ? co(h.spo2_value) : { trang_thai: 'khong_co_thiet_bi' },
      thuc_giac_dem: co(Boolean(s.nightWaking)),
      hoat_dong: co(s.activityLimited ? 'han_che_mot_phan' : 'binh_thuong'),
      kho_tho: co(s.dangerSign ? 'kho_noi_kho_di' : 'khong'),
      so_nhat_cat_con: co(Number(h.reliever_puffs) || 0),
    },
  };
}

// care plan cũ ({personal_best_pef, items}) -> noi_dung của CarePlanContent
export function toPlanContent(cp, doctorNotes) {
  const thuoc = []; let theo_doi;
  (cp.items || []).forEach((it, i) => {
    if (it.item_type === 'PEF_MEASURE') { theo_doi = { gio: (it.schedule_times || ['07:30'])[0], moi_n_ngay: 1, nguong_mat_phan_hoi_ngay: 2 }; return; }
    const lich = it.item_type === 'CONTROLLER_MED';
    thuoc.push({
      med_key: it.id || `med-${i}`, ten: it.title, lieu: it.dosage || '',
      cach_dung: lich ? 'theo_lich' : 'khi_can',
      gio: lich ? (it.schedule_times?.length ? it.schedule_times : ['08:00']) : [],
      dieu_kien: it.instructions || null,
    });
  });
  return {
    mui_gio: 'Asia/Ho_Chi_Minh',
    chi_so_nen: { pef: cp.personal_best_pef ?? 500, spo2: 98 },
    thuoc, theo_doi,
    huong_dan_hanh_dong: { xanh: 'Duy trì thuốc hằng ngày', vang: 'Dùng thuốc cắt cơn và theo dõi 20 phút', do: 'Xịt cắt cơn khẩn cấp và gọi 115' },
    huong_dan_khac: doctorNotes ? [doctorNotes] : [],
  };
}

export const DEFAULT_CARE_PLAN = {
  personal_best_pef: 500,
  items: [
    { id: 'cp-1', item_type: 'CONTROLLER_MED', title: 'Symbicort 160/4.5mcg', dosage: '1 nhát x 2 lần/ngày', instructions: 'Súc miệng sạch sau khi xịt thuốc', schedule_times: ['07:00', '19:00'] },
    { id: 'cp-2', item_type: 'PEF_MEASURE', title: 'Đo lưu lượng đỉnh (PEF) buổi sáng', dosage: 'Trước khi dùng thuốc', instructions: 'Thổi mạnh 3 lần, chọn mức cao nhất', schedule_times: ['07:30'] },
  ],
};

// reminder cũ -> notification mới (nhac_thuoc / nhac_theo_doi). Quá hạn = du_kien_gui cách đây > 30 phút.
export function toNotification(r) {
  const overdue = r.is_overdue || r.status === 'OVERDUE';
  const ago = overdue ? 3 * 3600 * 1000 : 5 * 60 * 1000;
  return {
    ma: String(r.id), ma_dot: MA_DOT,
    loai: (r.reminder_type || 'MEDICATION') === 'MEDICATION' ? 'nhac_thuoc' : 'nhac_theo_doi',
    noi_dung: r.message_content || r.title,
    du_kien_gui: new Date(Date.now() - ago).toISOString(),
    trang_thai: 'cho_gui',
  };
}

export const DEFAULT_REMINDERS = [{
  id: 'rem-1', title: 'Đến giờ xịt Symbicort buổi sáng',
  message_content: 'Hãy hít 1 nhát duy trì và súc miệng sạch sau khi dùng.',
  status: 'PENDING', is_overdue: false, reminder_type: 'MEDICATION',
}];

/**
 * Dựng backend giả. Tùy chọn (đều có mặc định):
 *  patientName, role ('patient' | 'nurse'), history (item cũ), carePlan (cũ | null = chưa có kế hoạch),
 *  reminders (cũ), conversations, checkinZone ('GREEN'|'YELLOW'|'RED'), onCheckin(body), onRead(id), cases.
 * Trả về { state } để spec đọc/ghi trạng thái (state.notifications, state.checkins ...).
 */
export async function mockBackend(page, opts = {}) {
  const {
    patientName = 'Nguyễn Văn An', role = 'patient', history = [], carePlan = DEFAULT_CARE_PLAN,
    reminders = DEFAULT_REMINDERS, conversations = [], checkinZone = 'GREEN', onCheckin = null, onRead = null, cases = [],
  } = opts;
  const state = {
    notifications: reminders.map(toNotification), read: [], checkins: [],
    observations: history.map(toObservation), zones: Object.fromEntries(history.map(h => [String(h.id), h.action_zone])),
  };
  const plan = carePlan === null ? null : {
    id: '44444444-4444-4444-8444-444444444444', ma_dot: MA_DOT, phien_ban: 1, trang_thai: 'da_duyet',
    noi_dung: toPlanContent(carePlan), duyet_luc: new Date().toISOString(),
  };
  // `*` = một đoạn đường dẫn; query string luôn được chấp nhận.
  const api = (p, handler) => page.route(new RegExp(`/api/v1${p.replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '[^/?]+')}(\\?.*)?$`), handler);
  const json = (route, body, status = 200) => route.fulfill({ status, json: body });

  await page.addInitScript(() => { localStorage.setItem('aftercare_token', 'mock-jwt-token'); });
  await page.route('https://fonts.googleapis.com/**', r => r.abort());

  const isPatient = role === 'patient';
  await api('/auth/me', r => json(r, {
    ma: USER_ID, ten_dang_nhap: isPatient ? 'bn001' : 'dd_ha', ten_hien_thi: patientName,
    vai_tro: isPatient ? 'benh_nhan' : 'dieu_duong', quyen_bo_sung: [],
    patient_id: isPatient ? PATIENT_ID : null, ma_dot: isPatient ? MA_DOT : null,
  }));
  const patient = {
    ma: PATIENT_ID, ma_benh_nhan: 'BN001', ho_ten: patientName, ngay_sinh: '1968-05-01',
    so_dien_thoai: '0901234567', ma_dot_dang_mo: MA_DOT,
  };
  await api(`/patients/${PATIENT_ID}`, r => json(r, patient));
  await api('/patients', r => json(r, [patient]));
  await api('/cases', r => json(r, cases));
  await api(`/episodes/${MA_DOT}`, r => json(r, {
    ma: MA_DOT, ma_benh_nhan: PATIENT_ID, ma_bac_si_phu_trach: USER_ID, ly_do_bat_dau: 'SAU_XUAT_VIEN',
    trang_thai: 'dang_theo_doi', bat_dau_luc: '2026-10-01T00:00:00Z', ket_thuc_du_kien: '2026-12-01',
    tai_kham_luc: '2026-12-01T01:30:00Z', noi_tai_kham: 'Phòng khám Hô hấp', ghi_chu_tai_kham: null,
  }));
  await api(`/episodes/${MA_DOT}/plan`, r => json(r, plan));
  await api(`/episodes/${MA_DOT}/medications`, r => json(r, []));
  await api(`/episodes/${MA_DOT}/observations`, r => json(r, state.observations));
  await api('/observations/*/screening', r => {
    const id = r.request().url().split('/observations/')[1].split('/')[0];
    return json(r, { ket_qua: ZONE_TO_KETQUA[state.zones[id]] || 'XANH' });
  });
  await api(`/episodes/${MA_DOT}/checkins`, async r => {
    const body = r.request().postDataJSON();
    state.checkins.push(body);
    if (onCheckin) onCheckin(body);
    return json(r, { ma_observation: `new-${state.checkins.length}`, screening: { ket_qua: ZONE_TO_KETQUA[checkinZone] } });
  });
  await api('/notifications', r => {
    const unread = new URL(r.request().url()).searchParams.get('chi_chua_doc') === 'true';
    return json(r, state.notifications.filter(n => !unread || !state.read.includes(n.ma)));
  });
  await api('/notifications/*/read', r => {
    const id = r.request().url().split('/notifications/')[1].split('/')[0];
    state.read.push(id);
    if (onRead) onRead(id);
    return json(r, { ma: id });
  });
  await api('/conversations', r => json(r, conversations));
  await api('/conversations/*/messages', r => json(r, []));
  await api('/chat/stream', r => r.fulfill({
    status: 200, contentType: 'text/event-stream',
    body: ['classify_input', 'retrieve', 'generate_answer'].map(n => `event: step\ndata: {"node": "${n}"}\n\n`).join('')
      + `event: final\ndata: ${JSON.stringify({
        conversation_id: 'conv-1', ai_trace_id: 'trace-1', text: 'Hãy ngồi thẳng và xịt thuốc cắt cơn theo phác đồ.',
        intent: 'hoi_dap', safety_status: 'OK', citations: [],
      })}\n\n`,
  }));
  await api('/chat', r => json(r, {
    conversation_id: 'conv-1', ai_trace_id: 'trace-1', text: 'Hãy ngồi thẳng và xịt thuốc cắt cơn theo phác đồ.',
    intent: 'hoi_dap', safety_status: 'OK', citations: [],
  }));
  return { state };
}

// Hộp thoại của app (AppDialog, thay alert/confirm): bấm nút chính để đóng, chờ nó biến mất.
export async function closeAppDialog(page) {
  const dlg = page.locator('dialog.app-dialog[open]');
  await dlg.getByRole('button').last().click();
  await dlg.waitFor({ state: 'detached' });
}
