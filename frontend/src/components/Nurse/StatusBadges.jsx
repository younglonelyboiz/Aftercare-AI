import React from 'react';
import { PRIORITY_LABEL, ZONE_LABEL, caseStatusLabel, formatAge, minutesSince } from './nurseModel';

// Nhãn trạng thái dùng chung: màu luôn đi kèm chữ (design system, mục "Màu có nghĩa").
const ZONE_TONE = { RED: 'danger', YELLOW: 'warn', GREEN: 'ok' };
const PRIORITY_TONE = { P0_CRITICAL: 'solid-danger', P1_HIGH: 'warn' };

// zone NONE = chưa có lần check-in nào; UNKNOWN = có số đo nhưng chưa xếp được vùng (thiếu PEF nền...).
export function ZoneStatus({ zone }) {
  const tone = ZONE_TONE[zone];
  return <span className={`ui-status nc-nowrap ${tone ? `ui-status-${tone}` : ''}`}>{ZONE_LABEL[zone] || ZONE_LABEL.UNKNOWN}</span>;
}

export function formatDay(iso) {
  const [y, m, d] = String(iso || '').split('-');
  return d ? `${d}/${m}/${y}` : '';
}

export function PriorityStatus({ priority }) {
  const tone = PRIORITY_TONE[priority];
  return <span className={`ui-status ${tone ? `ui-status-${tone}` : ''}`}>{PRIORITY_LABEL[priority]}</span>;
}

export function CaseStatus({ kase, withAge = false }) {
  const open = kase.status === 'OPEN';
  const urgentNew = open && kase.priority === 'P0_CRITICAL';
  const high = open && kase.priority === 'P1_HIGH';
  const tone = urgentNew ? 'solid-danger' : high ? 'warn' : open ? 'info' : '';
  const label = urgentNew ? 'Khẩn, chưa nhận' : high ? `${caseStatusLabel(kase)} · Cao` : caseStatusLabel(kase);
  return (
    <>
      <span className={`ui-status nc-nowrap ${tone ? `ui-status-${tone}` : ''}`}>{label}</span>
      {withAge && <span className="nc-sub">mở {formatAge(minutesSince(kase.created_at))}</span>}
    </>
  );
}
