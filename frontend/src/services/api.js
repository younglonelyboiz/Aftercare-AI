// Lớp ADAPTER giữa giao diện cũ (tên hàm + hình dạng dữ liệu cũ) và backend mới `backend/src` (/api/v1).
// Backend mới dùng tên trường tiếng Việt (ma, ma_dot, ten_hien_thi, ...): mọi chuyển đổi nằm ở file này
// để component gần như không phải thay đổi.
import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const MEDICATION_UPDATED_EVENT = 'aftercare-medication-updated';

apiClient.interceptors.response.use(response => {
  if (['post', 'patch'].includes(response.config.method) && /\/(medications|checkins?)(?:\/|$)/.test(response.config.url)) {
    window.dispatchEvent(new Event(MEDICATION_UPDATED_EVENT));
  }
  return response;
}, error => {
  if (error.response?.status === 401 && !error.config?.url?.startsWith('/auth/')) {
    window.dispatchEvent(new Event('aftercare-session-expired'));
  }
  // Backend trả { error, detail }: đưa detail lên err.message để các component hiện đúng thông báo.
  const detail = error.response?.data?.detail;
  if (typeof detail === 'string') error.message = detail;
  return Promise.reject(error);
});

export const errorMessage = error => typeof error.response?.data?.detail === 'string'
  ? error.response.data.detail : (error.unsupported ? error.message : 'Không thể thực hiện. Vui lòng thử lại.');

// -------------------------------------------------------------
// TIỆN ÍCH
// -------------------------------------------------------------
const unsupported = (message = 'Chức năng này chưa được hỗ trợ ở phiên bản hiện tại.') => {
  const err = new Error(message);
  err.unsupported = true;
  err.response = { data: { detail: message } };
  return Promise.reject(err);
};

const data = r => r.data;
const get = (url, config) => apiClient.get(url, config).then(data);
const post = (url, body, config) => apiClient.post(url, body, config).then(data);

const vnDateFmt = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric', month: '2-digit', day: '2-digit' });
const vnTimeFmt = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', hour12: false });
const vnVisitFmt = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit',
  day: '2-digit', month: '2-digit', year: 'numeric', hour12: false });
// Lịch tái khám (ISO có múi giờ) -> "08:30 14/12/2026" theo giờ VN.
export const formatVisit = iso => vnVisitFmt.format(new Date(iso)).replace(',', '');
const todayVN = () => vnDateFmt.format(new Date());
const nowHHMM = () => vnTimeFmt.format(new Date());

const ageOf = dob => {
  if (!dob) return null;
  const d = new Date(dob);
  if (Number.isNaN(d.getTime())) return null;
  return Math.max(0, Math.floor((Date.now() - d.getTime()) / (365.25 * 24 * 3600 * 1000)));
};

// -------------------------------------------------------------
// PHIÊN ĐĂNG NHẬP (cache trong bộ nhớ để các hàm khác biết vai trò / đợt theo dõi)
// -------------------------------------------------------------
const ROLE_MAP = { benh_nhan: 'patient', dieu_duong: 'nurse', bac_si: 'doctor', quan_tri_vien: 'admin' };
const session = { rawRole: null, userId: null, patientId: null, maDot: null };

const mapUser = u => {
  session.rawRole = u.vai_tro;
  session.userId = u.ma || null;
  session.patientId = u.patient_id || null;
  session.maDot = u.ma_dot || null;
  if (session.patientId && session.maDot) { episodeByPatient.set(session.patientId, session.maDot); }
  return {
    id: u.ma,
    username: u.ten_dang_nhap,
    full_name: u.ten_hien_thi,
    role: ROLE_MAP[u.vai_tro] || 'patient',
    patient_id: u.patient_id || null,
    ma_dot: u.ma_dot || null,
  };
};

export const getCurrentUser = () => get('/auth/me').then(mapUser);

// Phạm vi demo: mỗi vai trò nhân viên chỉ hiện một tài khoản mẫu.
const DEMO_STAFF = { dieu_duong: 'dd_ha', bac_si: 'bs_huy' };

export const getDemoAccounts = () => get('/auth/demo-accounts').then(d => ({
  enabled: Boolean(d.enabled),
  // Phạm vi demo: bệnh nhân + 1 bác sĩ (xuất viện) + 1 điều dưỡng + quản trị viên.
  accounts: (d.accounts || [])
    .filter(a => !(a.vai_tro in DEMO_STAFF) || a.ten_dang_nhap === DEMO_STAFF[a.vai_tro])
    .map(a => ({
    id: a.ma,
    username: a.ten_dang_nhap,
    full_name: a.ten_hien_thi,
    role: ROLE_MAP[a.vai_tro] || 'patient',
    patient_id: a.patient_id || null,
    is_active: true,
    assigned_patient_ids: [],
  })),
}));

export const login = (username, password) =>
  post('/auth/login', { ten_dang_nhap: username, mat_khau: password }).then(d => mapUser(d.user));

export const demoLogin = userId => post('/auth/demo-login', { ma: userId }).then(d => mapUser(d.user));

export const logout = () => apiClient.post('/auth/logout').finally(() => {
  session.rawRole = null; session.userId = null; session.patientId = null; session.maDot = null;
  episodeByPatient.clear(); ticketFirstSeen.clear();
});

// -------------------------------------------------------------
// QUẢN TRỊ NGƯỜI DÙNG
// -------------------------------------------------------------
const ROLE_TO_BACKEND = { patient: 'benh_nhan', nurse: 'dieu_duong', doctor: 'bac_si', admin: 'quan_tri_vien' };

export const getUsers = async () => (await get('/admin/users')).map(u => ({
  id: u.ma,
  username: u.ten_dang_nhap,
  full_name: u.ten_hien_thi,
  role: ROLE_MAP[u.vai_tro] || 'patient',
  is_active: u.dang_hoat_dong,
  patient_id: u.patient_id || null,
  assigned_patient_ids: [],
}));

export const createUser = data => post('/admin/users', {
  ten_dang_nhap: data.username,
  mat_khau: data.password,
  ten_hien_thi: data.full_name,
  vai_tro: ROLE_TO_BACKEND[data.role] || data.role,
  patient_id: data.patient_id || null,
});

// Chỉ hỗ trợ khóa/mở khóa; đổi vai trò không có trong phạm vi.
export const updateUser = (id, data) => ('is_active' in data
  ? apiClient.patch(`/admin/users/${id}`, { dang_hoat_dong: data.is_active }).then(r => r.data)
  : unsupported('Không hỗ trợ đổi vai trò; hãy tạo tài khoản mới.'));

// Phạm vi demo chỉ có 1 điều dưỡng nên không có phân công.
// Tài liệu tri thức (quản trị viên): tải PDF -> tự ra vector, phiên bản, ẩn/hiện, sửa nhãn kho.
export const getKnowledgeDocuments = () => get('/admin/knowledge/documents');
export const uploadKnowledgeDocument = ({ file, khoa_tai_lieu, nhan_phien_ban, ten_tai_lieu, trang_cap_cuu, trang_canh_bao }) => {
  const form = new FormData();
  form.append('file', file);
  form.append('khoa_tai_lieu', khoa_tai_lieu);
  form.append('nhan_phien_ban', nhan_phien_ban);
  form.append('ten_tai_lieu', ten_tai_lieu || '');
  form.append('trang_cap_cuu', trang_cap_cuu || '');
  form.append('trang_canh_bao', trang_canh_bao || '');
  return apiClient.post('/admin/knowledge/documents', form, { headers: { 'Content-Type': 'multipart/form-data' } }).then(data);
};
export const setKnowledgeDocumentVisible = (id, hien) => apiClient.patch(`/admin/knowledge/documents/${id}`, { hien }).then(data);
export const setKnowledgeChunkQuestions = (chunkId, questions) =>
  apiClient.put(`/admin/knowledge/chunks/${encodeURIComponent(chunkId)}/questions`, { questions }).then(data);
export const approveKnowledgeDocument = id => apiClient.post(`/admin/knowledge/documents/${id}/approve`).then(data);
export const rollbackKnowledgeDocument = khoa_tai_lieu => apiClient.post('/admin/knowledge/rollback', { khoa_tai_lieu }).then(data);
export const editKnowledgeChunkContent = (chunkId, content) =>
  apiClient.put(`/admin/knowledge/chunks/${encodeURIComponent(chunkId)}/content`, { content }).then(data);
export const deleteKnowledgeDocument = id => apiClient.delete(`/admin/knowledge/documents/${id}`);
export const knowledgeDocumentPdfUrl = id => `${API_BASE_URL}/admin/knowledge/documents/${id}/pdf`;
export const getKnowledgeChunks = id => get(`/admin/knowledge/documents/${id}/chunks`);
export const relabelKnowledgeChunk = (chunkId, knowledge_store, safety_tier) =>
  apiClient.patch(`/admin/knowledge/chunks/${encodeURIComponent(chunkId)}`, { knowledge_store, safety_tier }).then(data);

export const updateAssignments = () => unsupported('Phạm vi hiện tại không có phân công điều dưỡng.');

// -------------------------------------------------------------
// ĐỢT THEO DÕI (episode) <-> BỆNH NHÂN
// Frontend định danh bệnh nhân bằng patient_id (= patients.ma). Backend thao tác theo ma_dot.
// -------------------------------------------------------------
const episodeByPatient = new Map();

const refreshEpisodes = async () => {
  if (session.rawRole === 'benh_nhan' || session.rawRole === 'quan_tri_vien') return;
  const [cases, notes] = await Promise.allSettled([get('/cases'), get('/notifications', { params: { limit: 100 } })]);
  const dots = new Set();
  [cases, notes].forEach(r => { if (r.status === 'fulfilled') r.value.forEach(x => x.ma_dot && dots.add(x.ma_dot)); });
  const known = new Set(episodeByPatient.values());
  await Promise.allSettled([...dots].filter(d => !known.has(d)).map(async d => {
    const ep = await get(`/episodes/${d}`);
    episodeByPatient.set(ep.ma_benh_nhan, ep.ma);
  }));
};

const episodeOf = async (patientId, { refresh = true } = {}) => {
  if (patientId && patientId === session.patientId && session.maDot) return session.maDot;
  if (!episodeByPatient.has(patientId) && refresh) await refreshEpisodes();
  return episodeByPatient.get(patientId) || null;
};

const patientOfEpisode = maDot => {
  for (const [pid, d] of episodeByPatient) if (d === maDot) return pid;
  return null;
};

// -------------------------------------------------------------
// BỆNH NHÂN
// -------------------------------------------------------------
const patientNames = new Map();

const mapPatientBrief = p => {
  patientNames.set(p.ma, p.ho_ten);
  if (p.ma_dot_dang_mo) episodeByPatient.set(p.ma, p.ma_dot_dang_mo);
  return { patient_id: p.ma, code: p.ma_benh_nhan, full_name: p.ho_ten, age: ageOf(p.ngay_sinh) ?? '--', phone: p.so_dien_thoai || null };
};

export const getPatients = async () => {
  if (session.rawRole === 'benh_nhan') {
    return session.patientId ? [mapPatientBrief(await get(`/patients/${session.patientId}`))] : [];
  }
  if (session.rawRole === 'quan_tri_vien') {
    // Chỉ tên + mã + đã có tài khoản (để gắn tài khoản), không dữ liệu lâm sàng.
    return (await get('/admin/patients')).map(p => ({
      patient_id: p.ma, code: p.ma_benh_nhan, full_name: p.ho_ten, has_account: p.co_tai_khoan,
    }));
  }
  return (await get('/patients', { params: { limit: 200 } })).map(mapPatientBrief);
};

const getActivePlan = async maDot => (maDot ? get(`/episodes/${maDot}/plan`) : null);

const medsOf = plan => plan?.noi_dung?.thuoc || [];

export const getPatientDetail = async patientId => {
  const maDot = await episodeOf(patientId);
  const [p, plan, ep] = await Promise.all([
    get(`/patients/${patientId}`),
    getActivePlan(maDot).catch(() => null),
    maDot ? get(`/episodes/${maDot}`).catch(() => null) : null,
  ]);
  const brief = mapPatientBrief(p);
  const nd = plan?.noi_dung || {};
  const guide = nd.huong_dan_hanh_dong || {};
  const describe = m => `${m.ten} ${m.lieu}`.trim();
  return {
    patient_info: {
      patient_id: p.ma_benh_nhan,
      full_name: brief.full_name,
      age: brief.age,
      gender: '--',
      discharge_date: ep?.bat_dau_luc ? String(ep.bat_dau_luc).slice(0, 10) : '--',
    },
    clinical_status: {
      personal_best_pef: nd.chi_so_nen?.pef ?? null,
      baseline_spo2: nd.chi_so_nen?.spo2 ?? null,
      diagnosis: 'Hen phế quản ngoại trú',
      asthma_severity: '--',
      known_triggers: [],
    },
    current_medications: {
      controller_med: medsOf(plan).filter(m => m.cach_dung === 'theo_lich').map(describe).join('; ') || null,
      reliever_med: medsOf(plan).filter(m => m.cach_dung === 'khi_can').map(describe).join('; ') || null,
    },
    follow_up: {
      next_appointment: ep?.tai_kham_luc ? formatVisit(ep.tai_kham_luc) : null,
      hospital: ep?.noi_tai_kham || null,
      note: ep?.ghi_chu_tai_kham || null,
      doctor_in_charge: null,
    },
    action_plan_rules: { green_zone: guide.xanh || null, yellow_zone: guide.vang || null, red_zone: guide.do || null },
  };
};

// -------------------------------------------------------------
// CHAT (assistant)
// -------------------------------------------------------------
// Backend trả document_tag / document_name / pdf_page tra từ bảng chunk (mọi tài liệu đã duyệt, kể cả tài liệu tải lên).
// Dữ liệu cũ chỉ có ref_id dạng CHK-BYT_1851-P13-01 -> tách tag và trang từ ref_id.
const CITED_DOCS = {
  byt_1851: { name: 'Bộ Y tế - Quyết định 1851/QĐ-BYT', short: 'BYT QĐ 1851' },
  gina_2023: { name: 'GINA 2023 - Hướng dẫn bỏ túi Quản lý và Dự phòng Hen', short: 'GINA 2023' },
};
const mapCitation = c => {
  const plan = c.kind === 'ke_hoach';
  const m = /^CHK-([A-Z]+_\d+)-P(\d+)-/.exec(c.ref_id || '');
  const tag = c.document_tag || (m ? m[1].toLowerCase() : null);
  const page = Number(c.pdf_page || (m ? m[2] : 0)) || null;
  const known = tag && CITED_DOCS[tag];
  const name = known?.name || c.document_name || null;
  if (plan || !tag || !page || !name) {
    return { chunk_id: c.ref_id, citation: c.ref_id, document_tag: c.kind,
      document_name: plan ? 'Kế hoạch chăm sóc cá nhân' : (name || 'Tài liệu y khoa'), section_title: c.snippet || '',
      label: plan ? 'Kế hoạch cá nhân' : (name || 'Tài liệu y khoa'), snippet: c.snippet || '', no_pdf: true };
  }
  const short = known?.short || (name.length > 28 ? `${name.slice(0, 27)}…` : name);
  return { chunk_id: c.ref_id, citation: c.ref_id, document_tag: tag, document_name: name,
    section_title: c.snippet || '', label: `${short} • Tr. ${page}`, snippet: c.snippet || '',
    pdf_page: page, no_pdf: false };
};

// Nội dung chunk được trích dẫn, để trình xem PDF tô sáng đúng đoạn.
export const getChunkText = async chunkId => (await apiClient.get(`/documents/chunks/${encodeURIComponent(chunkId)}`)).data;
export const documentPdfUrl = tag => `${API_BASE_URL}/documents/view/${tag}`;
export const documentViewUrl = (tag, page) => `${API_BASE_URL}/documents/view/${tag}#page=${page || 1}`;

const safetyOf = (intent, status) => {
  if (intent === 'khan_cap') return 'RED_ZONE';
  if (status === 'BI_CHAN' || status === 'LOI_KIEM_TRA') return 'SAFETY_BLOCKED';
  return null;
};

// Người gửi hiển thị cho bệnh nhân: "Trợ lý AI" hoặc "Điều dưỡng · Tên".
const senderOf = m => {
  if (m.vai_tro === 'tro_ly') return { kind: 'bot', label: 'Trợ lý AI' };
  if (m.vai_tro === 'nhan_vien') return { kind: 'staff', label: `${m.nguoi_gui?.nhan || 'Nhân viên y tế'} · ${m.nguoi_gui?.ten || ''}`.replace(/ · $/, '') };
  return { kind: 'patient', label: 'Bạn' };
};

// Trao đổi theo hồ sơ ca (điều dưỡng / bác sĩ <-> bệnh nhân), cùng hội thoại với trợ lý.
export const getCaseMessages = async caseId => {
  const r = await get(`/cases/${caseId}/messages`);
  return {
    canSend: r.co_the_nhan,
    messages: r.messages.map(m => ({ id: m.ma, role: m.vai_tro, sender: senderOf(m), content: m.noi_dung,
                                     created_at: m.tao_luc, case_id: m.ma_ho_so })),
  };
};
export const sendCaseMessage = (caseId, text) => post(`/cases/${caseId}/messages`, { text });

// URL WebSocket cùng gốc với API: API_BASE_URL tuyệt đối (dev: http://localhost:8000/api/v1) thì đổi http->ws,
// https->wss; tương đối (bản build sau nginx: /api/v1) thì lấy host + ws/wss theo trang hiện tại.
// Trình duyệt tự gửi cookie phiên khi bắt tay WebSocket nên không cần token trong URL.
export const realtimeUrl = path => {
  const base = new URL(API_BASE_URL, window.location.href);
  base.protocol = base.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${base.toString().replace(/\/$/, '')}${path}`;
};
export const conversationRealtimePath = id => `/ws/conversations/${id}`;
export const caseRealtimePath = caseId => `/ws/cases/${caseId}`;

const mapChatReply = r => {
  if (r.chuyen_nhan_vien) {
    // Đang trao đổi với điều dưỡng/bác sĩ: tin đã gửi cho nhân viên, trợ lý không trả lời.
    return { conversation_id: r.conversation_id, forwarded_to_staff: true, response: '', citations: [] };
  }
  return {
    conversation_id: r.conversation_id,
    message_id: r.ai_trace_id || crypto.randomUUID(),
    response: r.text,
    safety_status: safetyOf(r.intent, r.safety_status),
    is_emergency: r.intent === 'khan_cap',
    intent: r.intent,
    citations: (r.citations || []).map(mapCitation),
    // Trường có cấu trúc (không có ở phản hồi cũ): nút gợi ý {label, text | action_type} và thẻ thao tác.
    suggestions: r.suggestions || [],
    action_card: r.action_card || null,
  };
};

export const sendChatMessage = async (_patientId, message, conversationId, actionType) =>
  mapChatReply(await post('/chat', { text: message, conversation_id: conversationId || null, action_type: actionType || null }));

// Chip "Câu hỏi thường gặp" (câu seed, bấm = gửi nguyên văn) và menu thao tác được hỗ trợ.
export const getChatFaq = () => get('/chat/faq');

// Bệnh nhân bấm thẻ xác nhận uống thuốc: gọi REST API sẵn có cho từng liều đã tick, kèm idempotency key
// do executor trả (trợ lý không tự ghi). API tick đã idempotent theo liều; header dùng để truy vết.
export const confirmMedicationDoses = async (card, items) => {
  for (const it of items) {
    await apiClient.post(card.endpoint, it.payload, { headers: { 'Idempotency-Key': it.idempotency_key } });
  }
};

// Bước của đồ thị chat -> dòng trạng thái cho người bệnh (POST /chat/stream phát `step` sau mỗi node).
const CHAT_STEP_LABELS = {
  classify_input: 'Đang tra cứu thông tin…',
  query_cache_lookup: 'Đang tìm trong tài liệu hướng dẫn…',
  run_task: 'Đang đọc kế hoạch của bạn…',
  plan_tools: 'Đang đọc dữ liệu kế hoạch của bạn…',
  retrieve: 'Đang soạn câu trả lời từ tài liệu…',
  generate_answer: 'Đang kiểm tra nguồn trích dẫn…',
};

// Như sendChatMessage nhưng nhận tiến trình qua SSE: onStatus(dòng trạng thái) mỗi khi một bước xong.
// Câu trả lời chỉ về một lần ở sự kiện `final`, sau khi đã qua Output Guard.
export const sendChatMessageStream = async (_patientId, message, conversationId, onStatus, actionType) => {
  const res = await fetch(`${API_BASE_URL}/chat/stream`, {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ text: message, conversation_id: conversationId || null, action_type: actionType || null }),
  });
  if (!res.ok) {
    if (res.status === 401) window.dispatchEvent(new Event('aftercare-session-expired'));
    const detail = (await res.json().catch(() => ({}))).detail;
    const err = new Error(typeof detail === 'string' ? detail : 'Không thể thực hiện. Vui lòng thử lại.');
    err.response = { status: res.status, data: { detail: err.message } };
    throw err;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, cut); buffer = buffer.slice(cut + 2);
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const payload = JSON.parse(/^data: (.*)$/m.exec(block)?.[1] || '{}');
      if (event === 'step') { const label = CHAT_STEP_LABELS[payload.node]; if (label) onStatus?.(label); }
      else if (event === 'final') { reader.cancel().catch(() => {}); return mapChatReply(payload); }
      else if (event === 'error') {
        const err = new Error(payload.detail); err.response = { data: { detail: payload.detail } }; throw err;
      }
    }
  }
  throw Object.assign(new Error('Mất kết nối với trợ lý.'), { response: { data: { detail: 'Mất kết nối với trợ lý. Vui lòng thử lại.' } } });
};

export const getConversations = async () => {
  if (session.rawRole !== 'benh_nhan') return [];
  return (await get('/conversations')).map(c => ({
    id: c.ma, title: c.tieu_de || 'Cuộc trò chuyện', created_at: c.tao_luc, with_staff: !!c.dang_trao_doi_nhan_vien,
  }));
};

// TODO(backend): chưa có endpoint (hội thoại được tạo ngầm khi gửi tin nhắn đầu tiên qua POST /chat)
export const createConversation = () => Promise.resolve({});

export const getConversation = async (id, before) => {
  if (before !== undefined && before !== null) return { id, messages: [], has_older: false }; // backend trả toàn bộ, không phân trang
  const rows = await get(`/conversations/${id}/messages`);
  return {
    id,
    has_older: false,
    messages: rows.map(m => ({
      id: `${id}:${m.thu_tu}`,
      sequence: m.thu_tu,
      role: m.vai_tro === 'benh_nhan' ? 'user' : m.vai_tro === 'nhan_vien' ? 'staff' : 'assistant',
      sender: senderOf(m),
      content: m.noi_dung,
      safety_status: m.vai_tro === 'tro_ly' ? safetyOf(m.intent, null) : null,
      citations: (m.citations || []).map(mapCitation),
      created_at: m.tao_luc,
    })),
  };
};

// TODO(backend): chưa có endpoint
export const deleteConversation = () => unsupported('Backend mới chưa hỗ trợ xóa cuộc trò chuyện.');
// TODO(backend): chưa có endpoint
export const getMemory = () => Promise.resolve([]);
// TODO(backend): chưa có endpoint
export const deleteMemory = () => Promise.resolve();

// TODO(backend): chưa có endpoint xem PDF tài liệu
export const getDocumentPdfUrl = () => null;

// -------------------------------------------------------------
// KẾ HOẠCH CHĂM SÓC (care plan)
// -------------------------------------------------------------
// Thuốc có hiệu lực vào ngày `ngay` (YYYY-MM-DD) theo tu_ngay/den_ngay của kế hoạch.
const medActiveOn = (m, ngay) => (!m.tu_ngay || ngay >= m.tu_ngay) && (!m.den_ngay || ngay <= m.den_ngay);

const mapPlan = (patientId, plan) => {
  if (!plan) return null;
  const nd = plan.noi_dung || {};
  const today = todayVN();
  const items = medsOf(plan).map(m => ({
    id: m.med_key,
    item_type: m.cach_dung === 'theo_lich' ? 'CONTROLLER_MED' : 'RELIEVER_MED',
    title: m.ten,
    dosage: m.lieu,
    instructions: m.dieu_kien || '',
    schedule_times: m.gio || [],
    start_date: m.tu_ngay || null,
    end_date: m.den_ngay || null,
    active_today: medActiveOn(m, today),
    date_status: m.tu_ngay && today < m.tu_ngay ? 'chua_bat_dau' : m.den_ngay && today > m.den_ngay ? 'da_ket_thuc' : null,
  }));
  if (nd.theo_doi) {
    items.push({
      id: 'theo_doi',
      item_type: 'PEF_MEASURE',
      title: 'Đo PEF & kiểm tra triệu chứng',
      dosage: '',
      instructions: 'Đo lưu lượng đỉnh và ghi nhận triệu chứng.',
      schedule_times: [nd.theo_doi.gio],
    });
  }
  return {
    id: plan.id,
    patient_id: patientId,
    pef_red_pct: nd.nguong?.pef_do_pct ?? 60,
    pef_yellow_pct: nd.nguong?.pef_vang_pct ?? 80,
    status: plan.trang_thai,
    version: plan.phien_ban,
    personal_best_pef: nd.chi_so_nen?.pef ?? null, // không bịa chỉ số nền: bệnh nhân có thể chỉ theo dõi SpO2
    baseline_spo2: nd.chi_so_nen?.spo2 ?? 98,
    doctor_notes: (nd.huong_dan_khac || []).join('\n'),
    items,
    raw: plan,
  };
};

export const getCarePlan = async patientId => {
  const maDot = await episodeOf(patientId);
  if (!maDot) return null;
  return mapPlan(patientId, await getActivePlan(maDot));
};

export const getMedicationHistory = async patientId => {
  const maDot = await episodeOf(patientId);
  return maDot ? get(`/episodes/${maDot}/medications`) : [];
};

// Ngưỡng và kế hoạch do bác sĩ chốt lúc xuất viện (POST /discharge); điều dưỡng không sửa.
export const updateCarePlan = () => unsupported('Chỉ bác sĩ phụ trách được thay đổi kế hoạch và ngưỡng.');

// -------------------------------------------------------------
// CHECK-IN / LỊCH SỬ
// -------------------------------------------------------------
const reading = (value, nguon = 'benh_nhan_khai') => (value === null || value === undefined
  ? { trang_thai: 'chua_tra_loi' }
  : { trang_thai: 'co_du_lieu', gia_tri: value, nguon });

const ZONE_MAP = { XANH: 'GREEN', VANG: 'YELLOW', DO: 'RED' };
const zoneOf = ketQua => ZONE_MAP[ketQua] || null;

export const submitCheckin = async checkin => {
  const maDot = await episodeOf(checkin.patient_id);
  if (!maDot) return unsupported('Bạn chưa có đợt theo dõi đang mở nên chưa thể check-in.');
  const s = checkin.symptoms || {};
  const du_lieu = {
    pef: reading(checkin.pef_value),
    spo2: checkin.spo2_no_device ? { trang_thai: 'khong_co_thiet_bi' } : reading(checkin.spo2_value),
    thuc_giac_dem: reading(Boolean(s.nightWaking)),
    hoat_dong: reading(s.activityLimited ? 'han_che_mot_phan' : 'binh_thuong'),
    kho_tho: reading(s.dangerSign ? 'kho_noi_kho_di' : 'khong'),
    so_nhat_cat_con: reading(Number(checkin.reliever_puffs) || 0),
  };
  const ngay = todayVN();
  // meds_taken: 'med_key@HH:MM' = một liều theo lịch; 'med_key' = thuốc dùng khi cần (một lần dùng).
  const thuoc = (checkin.meds_taken || []).map(k => {
    const [med_key, gio] = k.split('@');
    return gio ? { med_key, ngay_du_kien: ngay, gio_du_kien: gio } : { med_key };
  });
  const r = await post(`/episodes/${maDot}/checkins`, {
    du_lieu,
    ngay_lich: ngay,
    khoa_chong_trung: `web:${maDot}:${ngay}:${crypto.randomUUID()}`,
    thuoc,
    loi_ke_goc: checkin.notes || null,
  });
  const zone = zoneOf(r.screening?.ket_qua);
  return { ...r, id: r.ma_observation, action_zone: zone, risk_level: r.screening?.ket_qua };
};

export const getCheckinHistory = async (patientId, days = 30) => {
  const maDot = await episodeOf(patientId);
  if (!maDot) return [];
  const rows = await get(`/episodes/${maDot}/observations`, { params: { limit: Math.max(50, days * 4) } });
  const since = vnDateFmt.format(new Date(Date.now() - days * 24 * 3600 * 1000));
  const checkins = rows.filter(o => o.loai === 'checkin' && o.ngay_lich && o.ngay_lich >= since);
  const zones = await Promise.allSettled(checkins.map(o => get(`/observations/${o.ma_observation}/screening`)));
  const val = (d, k) => (d?.[k]?.trang_thai === 'co_du_lieu' ? d[k].gia_tri : null);
  return checkins.map((o, i) => ({
    id: o.ma_observation,
    patient_id: patientId,
    date: o.ngay_lich,
    created_at: o.tao_luc, // phân thứ tự các lần check-in trong cùng ngày
    pef_value: val(o.du_lieu, 'pef'),
    spo2_value: val(o.du_lieu, 'spo2'),
    reliever_puffs: val(o.du_lieu, 'so_nhat_cat_con') ?? 0,
    symptoms: {
      nightWaking: Boolean(val(o.du_lieu, 'thuc_giac_dem')),
      relieverUsed: (val(o.du_lieu, 'so_nhat_cat_con') ?? 0) > 0,
      activityLimited: val(o.du_lieu, 'hoat_dong') === 'han_che_mot_phan' || val(o.du_lieu, 'hoat_dong') === 'khong_lam_duoc',
      dangerSign: val(o.du_lieu, 'kho_tho') === 'kho_noi_kho_di',
    },
    action_zone: zones[i].status === 'fulfilled' ? zoneOf(zones[i].value.ket_qua) : null,
    // Bản ghi cũ lưu "Check-in ngày …" vào loi_ke_goc: không phải lời bệnh nhân, bỏ qua.
    notes: o.loi_ke_goc && !/^Check-in ngày/.test(o.loi_ke_goc) ? o.loi_ke_goc : '',
  }));
};

// -------------------------------------------------------------
// NHẮC NHỞ (map từ notifications: nhac_thuoc / nhac_theo_doi / nhac_tai_kham)
// -------------------------------------------------------------
// Đồng hồ demo (DEMO_MODE): quản trị viên đặt giờ giả cho toàn hệ thống; backend tạo nhắc theo giờ đó.
// Trả { now, offset_giay, dang_gia, label?, created? }.
export const getDemoClock = () => get('/demo/clock');
export const setDemoClock = body => apiClient.put('/demo/clock', body).then(data);
// Đặt lại dữ liệu demo: xoá dữ liệu phát sinh, nạp lại seed và lịch sử mẫu. Trả { history, counts }.
export const resetDemoData = () => apiClient.post('/demo/reset').then(data);
// Giờ hiện tại theo đồng hồ demo; không có API (tắt DEMO_MODE / lỗi mạng) thì dùng giờ thật.
const clockNow = async () => {
  try { return Date.now() + ((await getDemoClock())?.offset_giay || 0) * 1000; } catch { return Date.now(); }
};

const REMINDER_META = {
  nhac_thuoc: { type: 'MEDICATION', title: 'Nhắc uống thuốc' },
  nhac_theo_doi: { type: 'PEF_MEASURE', title: 'Nhắc đo PEF và theo dõi' },
  nhac_tai_kham: { type: 'FOLLOW_UP', title: 'Nhắc lịch tái khám' },
};

const reminderLabel = (at, now) => {
  const time = vnTimeFmt.format(at);
  const day = vnDateFmt.format(at);
  if (day === vnDateFmt.format(new Date(now))) return time;
  const [, m, d] = day.split('-');
  return `${time} ngày ${d}/${m}`;
};

// Nhắc thuốc -> liều cần ghi vào nhật ký dùng thuốc khi bệnh nhân bấm "Đã thực hiện".
const reminderSlots = new Map();

export const getActiveReminders = async patientId => {
  if (session.rawRole !== 'benh_nhan') return [];
  const [rows, now] = await Promise.all([get('/notifications', { params: { chi_chua_doc: true, limit: 50 } }), clockNow()]);
  return rows
    .filter(n => REMINDER_META[n.loai] && new Date(n.du_kien_gui).getTime() <= now)
    .map(n => {
      // Nhắc tái khám chỉ để biết trước, không có "quá hạn" như nhắc thuốc.
      const overdue = n.loai !== 'nhac_tai_kham' && now - new Date(n.du_kien_gui).getTime() > 30 * 60 * 1000;
      if (n.thuoc && n.ma_dot) reminderSlots.set(n.ma, { ma_dot: n.ma_dot, ...n.thuoc });
      return {
        id: n.ma,
        patient_id: patientId,
        reminder_type: REMINDER_META[n.loai].type,
        title: REMINDER_META[n.loai].title,
        message_content: n.noi_dung,
        scheduled_time: n.du_kien_gui ? vnTimeFmt.format(new Date(n.du_kien_gui)) : null, // HH:MM giờ VN
        // Nhắc của ngày khác hôm nay thì ghi kèm ngày, tránh trông như hai nhắc trùng giờ.
        scheduled_label: n.du_kien_gui ? reminderLabel(new Date(n.du_kien_gui), now) : null,
        status: overdue ? 'OVERDUE' : 'PENDING',
        is_overdue: overdue,
      };
    });
};

export const actOnReminder = async (reminderId, action) => {
  if (action === 'ACKNOWLEDGE') {
    // Ghi lần dùng thuốc trước (idempotent theo liều), rồi mới tắt nhắc: điều dưỡng thấy được tuân thủ.
    const slot = reminderSlots.get(reminderId);
    if (slot) {
      const { ma_dot, ...tick } = slot;
      await post(`/episodes/${ma_dot}/medications`, tick);
    }
    const r = await post(`/notifications/${reminderId}/read`);
    reminderSlots.delete(reminderId);
    return r;
  }
  // TODO(backend): chưa có endpoint hoãn nhắc nhở (SNOOZE)
  return {};
};

// -------------------------------------------------------------
// ĐIỀU DƯỠNG: TỔNG QUAN BỆNH NHÂN
// -------------------------------------------------------------
export const getNurseOverview = async () => {
  const patients = await getPatients();
  await refreshEpisodes();
  return Promise.all(patients.map(async p => {
    const maDot = episodeByPatient.get(p.patient_id);
    const base = { patient_id: p.patient_id, patient_name: p.full_name, personal_best_pef: 500, latest_checkin: null, adherence_rate_7d: 0, has_overdue_reminders: false };
    if (!maDot) return base;
    const [plan, hist, logs] = await Promise.allSettled([
      getActivePlan(maDot), getCheckinHistory(p.patient_id, 14), get(`/episodes/${maDot}/medications`),
    ]);
    const planV = plan.status === 'fulfilled' ? plan.value : null;
    const histV = hist.status === 'fulfilled' ? hist.value : [];
    const latest = [...histV].sort((a, b) => String(b.date).localeCompare(String(a.date)))[0] || null;
    // Số liều theo lịch trong 7 ngày qua, chỉ tính ngày thuốc còn hiệu lực (tu_ngay/den_ngay).
    const days = Array.from({ length: 7 }, (_, i) => vnDateFmt.format(new Date(Date.now() - (i + 1) * 24 * 3600 * 1000)));
    const expected7d = medsOf(planV).filter(m => m.cach_dung === 'theo_lich')
      .reduce((n, m) => n + (m.gio || []).length * days.filter(d => medActiveOn(m, d)).length, 0);
    const since = days[days.length - 1];
    const taken = logs.status === 'fulfilled' ? logs.value.filter(l => l.ngay_du_kien && l.ngay_du_kien >= since).length : 0;
    return {
      ...base,
      personal_best_pef: planV?.noi_dung?.chi_so_nen?.pef ?? null,
      latest_checkin: latest && { pef_value: latest.pef_value, spo2_value: latest.spo2_value, action_zone: latest.action_zone, date: latest.date },
      adherence_rate_7d: expected7d ? Math.min(100, Math.round((taken / expected7d) * 100)) : 0,
    };
  }));
};

// -------------------------------------------------------------
// SÀNG LỌC / RESET DEMO
// -------------------------------------------------------------
// TODO(backend): chưa có endpoint đánh giá sàng lọc tức thời (engine chạy khi lưu check-in); null => UI giữ kết quả mặc định
export const evaluateScreener = () => Promise.resolve(null);

// -------------------------------------------------------------
// CẢNH BÁO / HỒ SƠ XỬ LÝ (escalations -> cases)
// -------------------------------------------------------------
const ticketFirstSeen = new Map();
const PRIORITY_MAP = { KHAN: 'P0_CRITICAL', CAO: 'P1_HIGH', THUONG: 'P2_MEDIUM' };
const LOAI_LABEL = { canh_bao: 'Cảnh báo sàng lọc', yeu_cau_lien_he: 'Bệnh nhân yêu cầu liên hệ', ho_tro_cham_soc: 'Hỗ trợ chăm sóc' };

const mapCase = c => {
  if (!ticketFirstSeen.has(c.id)) ticketFirstSeen.set(c.id, new Date().toISOString());
  const pid = patientOfEpisode(c.ma_dot);
  const open = session.rawRole === 'bac_si' ? c.trang_thai === 'CHO_BAC_SI' : c.trang_thai === 'CHO_NHAN';
  // Với điều dưỡng: CHO_BAC_SI = đã chuyển, đang chờ bác sĩ (không ký đóng được cho tới khi bác sĩ quyết định).
  const waiting = session.rawRole !== 'bac_si' && c.trang_thai === 'CHO_BAC_SI';
  // Hồ sơ do điều dưỡng khác đang giữ: hiện trong danh sách nhưng không phải việc của mình.
  const taken = session.rawRole === 'dieu_duong' && !open && c.nguoi_xu_ly_id && c.nguoi_xu_ly_id !== session.userId;
  // Lý do lâm sàng (quy tắc sàng lọc đã khớp / tin nhắn bệnh nhân) do backend ghép sẵn.
  // Không dùng huong_dan_tiep_theo ở đây: đó là hướng dẫn gửi bệnh nhân hoặc ghi chú chuyển bác sĩ.
  const clinical = c.ly_do_lam_sang || [];
  const reason = clinical.length ? clinical.join('; ') : (LOAI_LABEL[c.loai_viec] || c.loai_viec);
  return {
    id: c.id,
    ma_dot: c.ma_dot,
    patient_id: pid || c.ma_dot,
    patient_name: pid ? patientNames.get(pid) : undefined,
    priority: PRIORITY_MAP[c.uu_tien] || 'P2_MEDIUM',
    status: open ? 'OPEN' : taken ? 'TAKEN' : waiting ? 'WAITING_DOCTOR' : 'ACKNOWLEDGED',
    case_status: c.trang_thai,
    alert_type: c.loai_viec,
    source_channel: 'CASE',
    trigger_reason: c.quyet_dinh_bac_si ? `${reason} — Bác sĩ quyết định: ${c.quyet_dinh_bac_si}` : reason,
    clinical_reasons: clinical,
    doctor_decision: c.quyet_dinh_bac_si || null,
    created_at: c.tao_luc || ticketFirstSeen.get(c.id),
  };
};

export const getActiveAlertTickets = async () => {
  if (session.rawRole !== 'dieu_duong' && session.rawRole !== 'bac_si') return [];
  const rows = await get('/cases');
  await refreshEpisodes();
  return rows.map(mapCase);
};

// TODO(backend): chưa có endpoint lịch sử hồ sơ đã đóng
export const getAlertTicketsHistory = () => Promise.resolve([]);

export const acknowledgeAlertTicket = async ticketId => {
  if (session.rawRole === 'bac_si') return {}; // bác sĩ không nhận việc; quyết định ghi ở bước xử lý
  return post(`/cases/${ticketId}/claim`);
};

export const resolveAlertTicket = async (ticketId, _resolvedBy, resolutionNotes) => {
  if (session.rawRole === 'bac_si') return post(`/cases/${ticketId}/decision`, { quyet_dinh: resolutionNotes });
  return post(`/cases/${ticketId}/close`, { ket_qua_dong: resolutionNotes });
};

// Điều dưỡng chuyển hồ sơ đang xử lý lên bác sĩ phụ trách (CHO_BAC_SI); ghi chú thành hướng dẫn cho bác sĩ.
export const escalateAlertTicket = (ticketId, notes) => post(`/cases/${ticketId}/escalate`, { huong_dan_tiep_theo: notes });

// TODO(backend): chưa có endpoint
export const confirmPatientSafety20m = () => unsupported('Backend mới chưa có chức năng xác nhận an toàn sau 20 phút.');

// TODO(backend): chưa có endpoint (quét mất phản hồi chạy ngầm ở worker)
export const triggerNonResponseScan = () => Promise.resolve({ scan_results: {} });

// -------------------------------------------------------------
// NHẬT KÝ KIỂM TOÁN (admin)
// -------------------------------------------------------------
// TODO(backend): chưa có endpoint
export const getAuditEvents = () => unsupported('Backend mới chưa có API nhật ký kiểm toán.');
// TODO(backend): chưa có endpoint
export const getAuditTrace = () => unsupported('Backend mới chưa có API nhật ký kiểm toán.');
// TODO(backend): chưa có endpoint
export const verifyAuditChain = () => unsupported('Backend mới chưa có API nhật ký kiểm toán.');
// TODO(backend): chưa có endpoint
export const getAuditMetrics = () => unsupported('Backend mới chưa có API nhật ký kiểm toán.');


// -------------------------------------------------------------
// BÁC SĨ: XUẤT VIỆN + HỒ SƠ CHỜ QUYẾT ĐỊNH
// -------------------------------------------------------------
// Hồ sơ bệnh nhân (kèm đợt đang mở nếu có) để chọn khi xuất viện.
export const getPatientRecords = async () => (await get('/patients', { params: { limit: 200 } })).map(p => ({
  id: p.ma, code: p.ma_benh_nhan, full_name: p.ho_ten, open_episode: p.ma_dot_dang_mo || null,
}));

// payload theo DischargeIn của backend (care/schemas.py); trả {episode, plan, tai_khoan:{ten_dang_nhap, mat_khau_tam}|null}
export const dischargePatient = payload => post('/discharge', payload);

export const getMyEpisodes = () => get('/my-episodes');

export const getDoctorCases = async () => (await get('/cases')).filter(c => c.trang_thai === 'CHO_BAC_SI')
  .map(c => ({ ...c, loai_label: LOAI_LABEL[c.loai_viec] || c.loai_viec }));

// Vòng đời đợt (UC-EP-01): chỉ bác sĩ phụ trách; hết hạn dự kiến không tự đóng.
export const extendEpisode = (maDot, ketThucDuKien, lyDo) => post(`/episodes/${maDot}/extend`, { ket_thuc_du_kien: ketThucDuKien, ly_do: lyDo });
export const endEpisode = (maDot, lyDo) => post(`/episodes/${maDot}/end`, { ly_do: lyDo });
// Lịch tái khám: taiKhamLuc dạng "YYYY-MM-DDTHH:MM" (giờ VN, backend hiểu giờ không múi giờ là giờ VN).
export const setFollowUp = (maDot, { taiKhamLuc, noiTaiKham, ghiChu, lyDo }) =>
  apiClient.put(`/episodes/${maDot}/follow-up`, { tai_kham_luc: taiKhamLuc, noi_tai_kham: noiTaiKham || null,
    ghi_chu: ghiChu || null, ly_do: lyDo || null }).then(data);
export const cancelFollowUp = (maDot, lyDo) => post(`/episodes/${maDot}/follow-up/cancel`, { ly_do: lyDo });

export const decideCase = (id, quyetDinh) => post(`/cases/${id}/decision`, { quyet_dinh: quyetDinh });
