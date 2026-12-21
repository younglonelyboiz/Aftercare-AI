import { History, Maximize2, Minimize2, Plus, X } from 'lucide-react';
import HopiAvatar from './HopiAvatar';

export default function ChatHeader({
  titleId, isExpanded, onToggleExpand, onClose, closeBtnRef,
  onNew, showHistory, onToggleHistory, disabled,
}) {
  const expandLabel = isExpanded ? 'Thu nhỏ cửa sổ' : 'Phóng to cửa sổ';
  return (
    <header className="chat-popup-header">
      <HopiAvatar size={36} />
      <div className="chat-header-text">
        <h2 id={titleId} className="chat-header-title">Trợ lý HOPI</h2>
        <p className="chat-header-sub">Hỏi đáp về hen phế quản</p>
      </div>
      <div className="chat-header-actions">
        <button type="button" className="ui-btn ui-btn-ghost ui-btn-icon" onClick={onNew} disabled={disabled}
          aria-label="Tạo cuộc trò chuyện mới" title="Cuộc trò chuyện mới">
          <Plus size={18} aria-hidden="true" />
        </button>
        <button type="button" className={`ui-btn ui-btn-ghost ui-btn-icon ${showHistory ? 'is-active' : ''}`}
          onClick={onToggleHistory} aria-expanded={showHistory}
          aria-label="Lịch sử trò chuyện và ghi nhớ" title="Lịch sử và ghi nhớ">
          <History size={18} aria-hidden="true" />
        </button>
        <button type="button" className="ui-btn ui-btn-ghost ui-btn-icon chat-expand-btn" onClick={onToggleExpand}
          aria-label={expandLabel} title={expandLabel}>
          {isExpanded ? <Minimize2 size={18} aria-hidden="true" /> : <Maximize2 size={18} aria-hidden="true" />}
        </button>
        <button ref={closeBtnRef} type="button" className="ui-btn ui-btn-ghost ui-btn-icon close-chat-btn" onClick={onClose}
          aria-label="Đóng chat" title="Đóng chat">
          <X size={20} aria-hidden="true" />
        </button>
      </div>
    </header>
  );
}
