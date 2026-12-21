import { PhoneCall } from 'lucide-react';
import Citations from './Citations';
import SuggestionButtons from './SuggestionButtons';
import ActionCard from './ActionCard';
import HopiAvatar from './HopiAvatar';
import { MEDICAL_DISCLAIMER, SAFETY_LABELS } from '../chatUtils';

// Một tin nhắn. Bệnh nhân: bong bóng bên phải. Nhân viên: bong bóng có tên. Trợ lý: ảnh HOPI + nội dung,
// cờ đỏ / vàng thì nội dung nằm trong hộp cảnh báo (cờ đỏ kèm nút gọi 115).
export default function MessageBubble({ message, busy, onSuggestion, onOpenCitation }) {
  const m = message;
  if (m.sender === 'user') {
    return (
      <li className="chat-bubble-wrap user">
        <div className="chat-bubble chat-bubble-pre">{m.text}</div>
      </li>
    );
  }
  if (m.sender === 'staff') {
    return (
      <li className="chat-bubble-wrap staff">
        <span className="chat-sender chat-sender-staff">{m.senderLabel || 'Nhân viên y tế'}</span>
        <div className="chat-bubble chat-bubble-pre">{m.text}</div>
      </li>
    );
  }
  // Chỉ cờ đỏ / vàng có hộp cảnh báo; câu trả lời dự phòng (SAFETY_BLOCKED) hiện như tin thường.
  const safety = SAFETY_LABELS[m.safety_status] || null;
  const red = m.safety_status === 'RED_ZONE';
  return (
    <li className={`chat-bubble-wrap bot ${m.safety_status || ''}`}>
      <HopiAvatar />
      <div className="chat-bot-body">
        <div className={safety ? `chat-alert ${red ? 'is-red' : 'is-yellow'}` : 'chat-plain'}>
          {safety && <p className="chat-alert-title">{safety.text}</p>}
          <div className="chat-bubble chat-bubble-pre">{m.text}</div>
          {red && (
            <a href="tel:115" className="ui-btn ui-btn-danger chat-emergency-call">
              <PhoneCall size={16} aria-hidden="true" /> Gọi 115
            </a>
          )}
        </div>
        <ActionCard card={m.action_card} disabled={busy} />
        <SuggestionButtons suggestions={m.suggestions} onPick={onSuggestion} disabled={busy} />
        <Citations citations={m.citations} onOpen={onOpenCitation} />
        <p className="chat-disclaimer">{MEDICAL_DISCLAIMER}</p>
      </div>
    </li>
  );
}
