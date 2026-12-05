import React from 'react';
import { formatAge, minutesSince } from './nurseModel';
import { PriorityStatus } from './StatusBadges';

// Một tab theo dõi riêng (Ca mới / Đang xử lý / Chờ bác sĩ / Cần ký đóng): ưu tiên cao và cũ lên trước.
const RANK = { P0_CRITICAL: 3, P1_HIGH: 2, P2_MEDIUM: 1 };

export default function CaseQueue({ tab, cases, selectedCaseId, onSelect }) {
  const sorted = [...cases].sort((a, b) => (RANK[b.priority] || 0) - (RANK[a.priority] || 0)
    || String(a.created_at).localeCompare(String(b.created_at)));
  if (!sorted.length) return <p className="ui-empty">Không có hồ sơ nào: {tab.hint.toLowerCase()}.</p>;
  return (
    <ul className="ui-list" aria-label={tab.label}>
      {sorted.map(t => (
        <li key={t.id}>
          <button type="button" className="ui-list-row nc-queue-item" aria-pressed={selectedCaseId === t.id} onClick={() => onSelect(t)}>
            <PriorityStatus priority={t.priority} />
            <span className="nc-queue-main">
              <strong>{t.patient_name || 'Bệnh nhân'}</strong>
              <span className="nc-queue-reason">{t.trigger_reason}</span>
            </span>
            <span className="ui-small ui-muted nc-nowrap">{formatAge(minutesSince(t.created_at))}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
