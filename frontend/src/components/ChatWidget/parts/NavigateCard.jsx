import { useEffect } from 'react';
import { ArrowRight } from 'lucide-react';
import { openPatientTab, PATIENT_TABS, runAutoOnce } from '../chatUtils';

// type "navigate" ({tab, label, auto?}): chuyển tab cổng bệnh nhân qua ?tab= + popstate.
// auto (agent đề xuất từ câu "mở trang ..."): tự mở một lần; nút vẫn còn để mở lại.
export default function NavigateCard({ card }) {
  const tabName = PATIENT_TABS[card.tab];
  useEffect(() => { if (tabName) runAutoOnce(card, () => openPatientTab(card.tab)); }, [card, tabName]);
  if (!tabName) return null;
  return (
    <div className="chat-card chat-card-row">
      <p className="chat-card-text">Xem chi tiết ở mục <strong>{tabName}</strong></p>
      <button type="button" className="ui-btn ui-btn-sm ui-btn-primary" onClick={() => openPatientTab(card.tab)}>
        {card.label || 'Mở trang'}
        <ArrowRight size={14} aria-hidden="true" />
      </button>
    </div>
  );
}
