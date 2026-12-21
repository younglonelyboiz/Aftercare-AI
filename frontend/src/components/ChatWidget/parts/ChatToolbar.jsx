import { Trash2 } from 'lucide-react';

// Bảng "Lịch sử" mở từ nút ở đầu khung: chọn hội thoại cũ, xem ghi nhớ, xoá hội thoại đang mở.
export default function ChatToolbar({
  conversations, conversationId, disabled, showMemory, onSelect, onToggleMemory, onDelete,
}) {
  return (
    <div className="chat-history-panel">
      <p className="chat-panel-title">Cuộc trò chuyện</p>
      {conversations.length ? (
        <ul className="chat-history-list" aria-label="Lịch sử trò chuyện">
          {conversations.map(c => (
            <li key={c.id}>
              <button type="button" className={`chat-history-item ${c.id === conversationId ? 'is-current' : ''}`}
                aria-current={c.id === conversationId ? 'true' : undefined}
                onClick={() => onSelect(c.id)} disabled={disabled}>
                {c.title}
              </button>
            </li>
          ))}
        </ul>
      ) : <p className="ui-muted chat-panel-empty">Chưa có cuộc trò chuyện nào.</p>}
      <div className="chat-history-actions">
        <button type="button" className="ui-btn ui-btn-sm" onClick={onToggleMemory} disabled={disabled} aria-pressed={showMemory}>
          Ghi nhớ của HOPI
        </button>
        <button type="button" className="ui-btn ui-btn-sm" onClick={onDelete} disabled={disabled || !conversationId}>
          <Trash2 size={14} aria-hidden="true" /> Xoá cuộc đang mở
        </button>
      </div>
    </div>
  );
}
