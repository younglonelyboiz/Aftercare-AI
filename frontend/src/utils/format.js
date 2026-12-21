// Định dạng ngày giờ thống nhất toàn web (giờ Việt Nam): 06/12/2026, 06/12, 14:05 06/12/2026.
const TZ = 'Asia/Ho_Chi_Minh';
const partsFmt = new Intl.DateTimeFormat('en-GB', {
  timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
});

const parts = v => {
  if (v === null || v === undefined || v === '') return null;
  // "2026-09-15" (chỉ ngày) giữ nguyên ngày, không lệch múi giờ.
  if (typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)) {
    const [y, m, d] = v.split('-');
    return { year: y, month: m, day: d, hour: '00', minute: '00', dateOnly: true };
  }
  const dt = v instanceof Date ? v : new Date(v);
  if (Number.isNaN(dt.getTime())) return null;
  return Object.fromEntries(partsFmt.formatToParts(dt).map(x => [x.type, x.value]));
};

export const fmtDate = (v, fallback = '—') => {
  const p = parts(v);
  return p ? `${p.day}/${p.month}/${p.year}` : fallback;
};

export const fmtDayMonth = (v, fallback = '—') => {
  const p = parts(v);
  return p ? `${p.day}/${p.month}` : fallback;
};

export const fmtDateTime = (v, fallback = '—') => {
  const p = parts(v);
  if (!p) return fallback;
  return p.dateOnly ? `${p.day}/${p.month}/${p.year}` : `${p.hour}:${p.minute} ${p.day}/${p.month}/${p.year}`;
};

export const fmtTimeDayMonth = (v, fallback = '') => {
  const p = parts(v);
  return p ? `${p.hour}:${p.minute} ${p.day}/${p.month}` : fallback;
};
