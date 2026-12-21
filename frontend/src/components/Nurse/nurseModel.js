// Logic thuần của cổng điều dưỡng (không React): phân nhóm hồ sơ theo tab và xếp bệnh nhân theo mức độ.

// Tab theo dõi riêng. `match` nhận một hồ sơ (ticket do api.js mapCase trả về).
export const CASE_TABS = [
  { id: 'new', label: 'Ca mới', hint: 'Chưa ai nhận', match: t => t.status === 'OPEN' },
  { id: 'mine', label: 'Đang xử lý', hint: 'Bạn đang giữ, chưa chuyển bác sĩ',
    match: t => t.status === 'ACKNOWLEDGED' && !t.doctor_decision },
  { id: 'waiting', label: 'Chờ bác sĩ', hint: 'Đã chuyển, chờ bác sĩ quyết định', match: t => t.status === 'WAITING_DOCTOR' },
  { id: 'close', label: 'Cần ký đóng', hint: 'Bác sĩ đã quyết định, cần ký biên bản',
    match: t => t.status === 'ACKNOWLEDGED' && Boolean(t.doctor_decision) },
];

export const ZONE_LABEL = { RED: 'Vùng đỏ', YELLOW: 'Vùng vàng', GREEN: 'Vùng xanh', UNKNOWN: 'Chưa xác định', NONE: 'Chưa check-in' };
export const PRIORITY_LABEL = { P0_CRITICAL: 'Khẩn', P1_HIGH: 'Cao', P2_MEDIUM: 'Thường' };

export function caseStatusLabel(t) {
  if (!t) return '';
  if (t.status === 'OPEN') return 'Ca mới';
  if (t.status === 'TAKEN') return 'ĐD khác đang xử lý';
  if (t.status === 'WAITING_DOCTOR') return 'Chờ bác sĩ';
  return t.doctor_decision ? 'Cần ký đóng' : 'Bạn đang xử lý';
}

const ZONE_RANK = { RED: 3, YELLOW: 2, GREEN: 1, UNKNOWN: 0 };
const PRIORITY_RANK = { P0_CRITICAL: 3, P1_HIGH: 2, P2_MEDIUM: 1 };

/** Hồ sơ "nặng nhất" của một bệnh nhân (ưu tiên cao trước, rồi cũ trước). */
export function topCase(cases) {
  return [...cases].sort((a, b) => (PRIORITY_RANK[b.priority] || 0) - (PRIORITY_RANK[a.priority] || 0)
    || String(a.created_at).localeCompare(String(b.created_at)))[0] || null;
}

/** Mức độ để xếp tab chính: lấy cái nặng hơn giữa vùng sàng lọc gần nhất và hồ sơ đang mở. */
export function severity(zone, kase) {
  return Math.max(ZONE_RANK[zone] ?? 0, kase ? PRIORITY_RANK[kase.priority] || 0 : 0);
}

/** Gộp tổng quan bệnh nhân với hồ sơ đang mở, xếp: nặng trước; cùng mức thì có ca mới chưa nhận trước, PEF % thấp trước. */
export function buildPatientRows(overview, tickets) {
  const rows = overview.map(p => {
    const zone = p.latest_checkin?.action_zone || 'UNKNOWN';
    const cases = tickets.filter(t => t.patient_id === p.patient_id);
    const kase = topCase(cases);
    const pef = p.latest_checkin?.pef_value ?? null;
    const pefPct = pef && p.personal_best_pef ? Math.round((pef / p.personal_best_pef) * 100) : null;
    return { ...p, zone, kase, caseCount: cases.length, pef, pefPct, rank: severity(zone, kase) };
  });
  return rows.sort((a, b) => b.rank - a.rank
    || Number(b.kase?.status === 'OPEN') - Number(a.kase?.status === 'OPEN')
    || (a.pefPct ?? 999) - (b.pefPct ?? 999)
    || String(a.patient_name).localeCompare(String(b.patient_name), 'vi'));
}

export function minutesSince(iso, now = Date.now()) {
  const t = new Date(iso).getTime();
  return Number.isFinite(t) ? Math.max(0, Math.floor((now - t) / 60000)) : null;
}

export function formatAge(mins) {
  if (mins == null) return '';
  if (mins < 1) return 'vừa xong';
  if (mins < 60) return `${mins} phút`;
  if (mins < 24 * 60) return `${Math.floor(mins / 60)} giờ`;
  return `${Math.floor(mins / 1440)} ngày`;
}
