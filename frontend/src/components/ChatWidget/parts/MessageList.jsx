import { useEffect, useRef } from 'react';
import MessageBubble from './MessageBubble';
import FaqChips from './FaqChips';
import HopiAvatar from './HopiAvatar';
import { DEFAULT_STATUS } from '../chatUtils';

// Vùng cuộn tin nhắn: lời chào + câu gợi ý (khi chưa có tin), cảnh báo ban đầu, các tin, dòng trạng thái khi trợ lý đang trả lời.
// Không hiệu ứng: tin hiện ngay, cuộn thẳng xuống cuối, trạng thái chờ là chữ tĩnh.
export default function MessageList({
  messages, patientName, initialAlertMessage, historyLoading, hasOlder, onLoadOlder,
  isLoading, loadingStatus, withStaff, busy, isOpen, onSuggestion, onOpenCitation, faq, onPickFaq,
}) {
  const endRef = useRef(null);
  useEffect(() => { endRef.current?.scrollIntoView({ block: 'end' }); }, [messages, isOpen, isLoading]);
  const empty = !messages.length && !historyLoading;

  return (
    <div className="chat-messages-container">
      {historyLoading && <p className="chat-status-line" role="status">Đang tải lịch sử…</p>}
      {hasOlder && (
        <button type="button" className="ui-btn ui-btn-sm chat-load-older" onClick={onLoadOlder} disabled={historyLoading}>
          Xem tin nhắn cũ hơn
        </button>
      )}
      {empty && !initialAlertMessage && (
        <>
          <div className="chat-welcome">
            <p className="chat-welcome-title">Xin chào {patientName || 'bạn'}.</p>
            <p>HOPI trả lời theo phác đồ của Bộ Y tế và GINA, kèm trang tài liệu để bạn đối chiếu.</p>
          </div>
          <FaqChips faq={faq} onPick={onPickFaq} disabled={busy} />
        </>
      )}

      <ol className="chat-message-list" aria-label="Tin nhắn">
        {initialAlertMessage && (
          <MessageBubble message={{ ...initialAlertMessage, id: 'alert', sender: 'bot', citations: [] }} busy={busy} />
        )}
        {messages.map(m => (
          <MessageBubble
            key={m.id}
            message={m}
            busy={busy}
            onSuggestion={onSuggestion}
            onOpenCitation={onOpenCitation}
          />
        ))}
      </ol>

      {withStaff && (
        <p className="chat-staff-note" role="note">Bạn đang trao đổi với nhân viên y tế. Tin nhắn của bạn sẽ được gửi cho họ.</p>
      )}
      {isLoading && !withStaff && (
        <div className="chat-pending">
          <HopiAvatar />
          <p className="chat-status-line" role="status">{loadingStatus || DEFAULT_STATUS}</p>
        </div>
      )}
      <div ref={endRef} />
    </div>
  );
}
