import { ChevronRight } from 'lucide-react';
import { pickFaq } from '../chatUtils';

// Vài câu hỏi gợi ý (câu seed đã duyệt, bấm = gửi nguyên văn). Chỉ hiện khi hội thoại chưa có tin nhắn.
export default function FaqChips({ faq, onPick, disabled }) {
  const items = pickFaq(faq);
  if (!items.length) return null;
  return (
    <section className="chat-faq" aria-label="Gợi ý câu hỏi">
      <p className="chat-panel-title">Gợi ý câu hỏi</p>
      <ul className="chat-faq-list">
        {items.map(q => (
          <li key={q.text}>
            <button type="button" className="chat-faq-item" onClick={() => onPick(q)} disabled={disabled}>
              <span>{q.label}</span>
              <ChevronRight size={16} aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
