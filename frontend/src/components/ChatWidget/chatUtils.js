// Hàm thuần dùng chung cho khung chat bệnh nhân (không gọi API, không giữ state).

export const DEFAULT_STATUS = 'Đang tìm hiểu câu hỏi…';

// Lưu ý y tế cố định dưới mỗi tin của trợ lý (backend không còn chèn vào nội dung câu trả lời).
export const MEDICAL_DISCLAIMER =
  'Lưu ý y tế: Thông tin chỉ mang tính hỗ trợ giáo dục sức khỏe, không thay thế chẩn đoán hoặc chỉ định của bác sĩ điều trị.';

// Dùng khi GET /chat/faq lỗi hoặc rỗng.
export const FALLBACK_FAQ = [
  'Sau khi hít thuốc chứa corticoid có cần súc miệng không?',
  'Sự khác biệt giữa thuốc duy trì hàng ngày và thuốc cắt cơn nhanh là gì?',
].map(q => ({ label: q, text: q }));

// Tin nhắn từ getConversation -> dạng hiển thị.
export const asMessage = m => ({
  id: m.id,
  sender: m.role === 'user' ? 'user' : m.role === 'staff' ? 'staff' : 'bot',
  senderLabel: m.sender?.label,
  text: m.content,
  safety_status: m.safety_status,
  citations: m.citations || [],
  sequence: m.sequence,
});

// Câu trả lời của sendChatMessageStream -> tin nhắn của trợ lý (hiện ngay, không hiệu ứng gõ chữ).
export const asBotReply = data => ({
  id: data.message_id,
  sender: 'bot',
  senderLabel: 'Trợ lý AI',
  text: data.response,
  safety_status: data.safety_status,
  citations: data.citations || [],
  suggestions: data.suggestions || [],
  action_card: data.action_card,
});

// Gộp danh sách tin từ server (sau khi WS báo hoặc polling) vào state hiện tại.
// Server là nguồn chuẩn cho danh sách và thứ tự, nhưng `suggestions` / `action_card` không lưu DB, chỉ có ở câu trả
// lời vừa nhận qua SSE: giữ lại các trường đó (và id để bong bóng không dựng lại) cho tin đã có trong state.
// Khớp theo id, rồi theo số thứ tự; tin chưa có số thứ tự (vừa gửi/nhận, id tạm) thì theo người gửi + nội dung,
// ưu tiên tin gần cuối nhất.
export const mergeMessages = (prev, incoming) => {
  const byId = new Map(prev.map(m => [m.id, m]));
  const bySeq = new Map(prev.filter(m => m.sequence != null).map(m => [m.sequence, m]));
  const unsaved = prev.filter(m => m.sequence == null).reverse(); // gần cuối trước
  const used = new Set();
  return incoming.map(m => {
    let old = byId.get(m.id) || bySeq.get(m.sequence);
    if (!old || used.has(old) || old.sender !== m.sender) {
      old = unsaved.find(p => !used.has(p) && p.sender === m.sender && p.text === m.text);
    }
    if (!old) return m;
    used.add(old);
    return {
      ...m,
      id: old.id,
      ...(old.suggestions ? { suggestions: old.suggestions } : {}),
      ...(old.action_card ? { action_card: old.action_card } : {}),
    };
  });
};

export const SAFETY_LABELS = {
  RED_ZONE: { text: 'Dấu hiệu cấp cứu', tone: 'ui-status-danger' },
  YELLOW_ZONE: { text: 'Cảnh báo vùng vàng', tone: 'ui-status-warn' },
};

const isByt = c => c.document_tag?.includes('byt') || c.citation?.includes('1851');
export const citationLabel = c => c.label || `${isByt(c) ? 'BYT QĐ 1851' : 'GINA 2023'} • Tr. ${c.pdf_page || 1}`;
export const citationPdf = c => ({
  documentTag: c.document_tag || (c.citation?.includes('1851') ? 'byt_1851' : 'gina_2023'),
  documentName: c.document_name || c.citation || 'Tài liệu y khoa',
  pdfPage: c.pdf_page || 1,
  chunkId: c.chunk_id || null,
});

// Chuyển tab cổng bệnh nhân (PatientDashboard đọc ?tab= và nghe popstate). Chỉ nhận 4 tab cố định.
export const PATIENT_TABS = { overview: 'Tổng quan', checkin: 'Check-in', plan: 'Kế hoạch', history: 'Lịch sử' };
export const openPatientTab = tab => {
  if (!Object.hasOwn(PATIENT_TABS, tab)) return false;
  const url = new URL(window.location.href);
  url.searchParams.set('tab', tab);
  window.history.pushState({ tab }, '', url.toString());
  window.dispatchEvent(new PopStateEvent('popstate', { state: { tab } }));
  return true;
};

// Thẻ thao tác web có "auto": chạy một lần khi câu trả lời vừa tới (mở trang / điền sẵn form, không ghi dữ liệu).
// Đánh dấu theo object thẻ: mở lại khung chat hay render lại không chạy lần hai; tải lại trang thì thẻ không còn.
export const PREFILL_CHECKIN_EVENT = 'aftercare:prefill-checkin';
const autoRan = new WeakSet();
export const runAutoOnce = (card, fn) => {
  if (!card?.auto || autoRan.has(card)) return;
  autoRan.add(card);
  fn();
};
export const prefillCheckin = prefill => {
  window.dispatchEvent(new CustomEvent(PREFILL_CHECKIN_EVENT, { detail: prefill || {} }));
  openPatientTab('checkin');
};

// Chỉ gợi ý vài câu khi mở khung chat lần đầu: ưu tiên các câu có đoạn tài liệu nói đúng ý câu trả lời
// (súc miệng sau ICS - GINA tr.45; duy trì/cắt cơn - BYT tr.18; vắc xin cúm - BYT tr.23; Aspirin/NSAID - GINA tr.36).
const FAQ_PRIORITY = [/súc miệng/i, /duy trì.*cắt cơn/i, /vắc xin cúm/i, /Aspirin/i];
export const pickFaq = (faq, n = 4) => {
  const list = faq || [];
  const picked = [];
  FAQ_PRIORITY.forEach(re => {
    const q = list.find(x => re.test(x.label) && !picked.includes(x));
    if (q) picked.push(q);
  });
  list.forEach(x => { if (picked.length < n && !picked.includes(x)) picked.push(x); });
  return picked.slice(0, n);
};
