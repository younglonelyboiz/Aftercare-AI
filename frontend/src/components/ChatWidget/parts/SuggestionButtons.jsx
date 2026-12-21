// Nút gợi ý dưới câu trả lời: nút có `text` gửi câu, nút có `action_type` gửi thao tác.
export default function SuggestionButtons({ suggestions, onPick, disabled }) {
  if (!suggestions?.length) return null;
  return (
    <div className="chat-chip-row chat-suggestions" role="group" aria-label="Gợi ý thao tác">
      {suggestions.map(sg => (
        <button
          key={sg.action_type || sg.text || sg.label}
          type="button"
          className="ui-btn ui-btn-sm chat-chip"
          onClick={() => onPick(sg)}
          disabled={disabled}
        >
          {sg.label}
        </button>
      ))}
    </div>
  );
}
