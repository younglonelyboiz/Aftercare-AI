// Ghi nhớ dài hạn (lời kể của bệnh nhân, chưa xác minh).
export default function MemoryPanel({ notes, onForget }) {
  return (
    <section className="chat-memory-panel" aria-label="Ghi nhớ dài hạn">
      <h3 className="ui-section-title">Những điều bạn đã chia sẻ</h3>
      <p className="chat-memory-note">
        Lời kể chưa xác minh, không thay thế hồ sơ điều trị. Xóa ghi nhớ không xóa tin nhắn gốc; muốn xóa cả lịch sử, hãy xóa cuộc trò chuyện.
      </p>
      {!notes.length && <p className="chat-memory-note">Chưa có ghi nhớ.</p>}
      {notes.length > 0 && (
        <ul className="chat-memory-list">
          {notes.map(note => (
            <li key={note.id}>
              <p>{note.content}</p>
              <small>{new Date(note.created_at + 'Z').toLocaleString('vi-VN')}</small>
              <button type="button" className="ui-btn ui-btn-sm" onClick={() => onForget(note.id)}>Xóa ghi nhớ</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
