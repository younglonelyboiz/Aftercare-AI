import React from 'react';
import { PRIORITY_LABEL, ZONE_LABEL, caseStatusLabel, formatAge, minutesSince } from './nurseModel';

// Nhãn trạng thái dùng chung: màu luôn đi kèm chữ (design system, mục "Màu có nghĩa").
const ZONE_TONE = { RED: 'danger', YELLOW: 'warn', GREEN: 'ok' };
const PRIORITY_TONE = { P0_CRITICAL: 'solid-danger', P1_HIGH: 'warn' };

export function ZoneStatus({ zone }) {
  const tone = ZONE_TONE[zone];
  return <span className={`ui-status ${tone ? `ui-status-${tone}` : ''}`}>{ZONE_LABEL[zone] || ZONE_LABEL.UNKNOWN}</span>;
}

export function PriorityStatus({ priority }) {
  const tone = PRIORITY_TONE[priority];
  return <span className={`ui-status ${tone ? `ui-status-${tone}` : ''}`}>{PRIORITY_LABEL[priority]}</span>;
}

export function CaseStatus({ kase, withAge = false }) {
  const urgentNew = kase.status === 'OPEN' && kase.priority === 'P0_CRITICAL';
  const tone = urgentNew ? 'solid-danger' : kase.status === 'OPEN' ? 'info' : '';
  return (
    <span className="nc-nowrap">
      <span className={`ui-status ${tone ? `ui-status-${tone}` : ''}`}>{urgentNew ? 'Khẩn, chưa nhận' : caseStatusLabel(kase)}</span>
      {withAge && <span className="ui-small ui-muted"> {formatAge(minutesSince(kase.created_at))}</span>}
    </span>
  );
}
