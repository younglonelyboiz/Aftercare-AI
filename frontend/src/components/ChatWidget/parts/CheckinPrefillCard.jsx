import { useEffect } from 'react';
import { ClipboardCheck } from 'lucide-react';
import { prefillCheckin, runAutoOnce } from '../chatUtils';

// type "dien_checkin" ({prefill: {pef?, spo2?, symptoms?}, label, auto}): mở tab Check-in và điền sẵn các ô
// bệnh nhân vừa nói trong chat. Không gửi gì: bệnh nhân kiểm tra rồi tự bấm Gửi trên form.
export default function CheckinPrefillCard({ card }) {
  useEffect(() => { runAutoOnce(card, () => prefillCheckin(card.prefill)); }, [card]);
  return (
    <div className="chat-card chat-card-row">
      <p className="chat-card-text">Form <strong>Check-in</strong> đã điền sẵn, bạn kiểm tra rồi bấm Gửi.</p>
      <button type="button" className="ui-btn ui-btn-sm ui-btn-primary" onClick={() => prefillCheckin(card.prefill)}>
        <ClipboardCheck size={14} aria-hidden="true" />
        {card.label || 'Mở form check-in'}
      </button>
    </div>
  );
}
