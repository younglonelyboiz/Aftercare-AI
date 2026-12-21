import { Mic, MicOff, Send } from 'lucide-react';

export const MAX_MESSAGE_LENGTH = 6000;

// Ô nhập + nút giọng nói + nút gửi. Là <form>: Enter hoặc bấm Gửi đều gửi.
export default function Composer({ value, onChange, onSubmit, disabled, withStaff, speech, inputRef }) {
  const placeholder = speech.isListening
    ? 'Đang nghe… hãy nói câu hỏi của bạn'
    : withStaff ? 'Trả lời nhân viên y tế…' : 'Nhập câu hỏi hoặc triệu chứng…';
  return (
    <form className="chat-input-area" onSubmit={e => { e.preventDefault(); onSubmit(); }}>
      <input
        ref={inputRef}
        type="text"
        className="ui-input chat-input-field"
        placeholder={placeholder}
        value={value}
        maxLength={MAX_MESSAGE_LENGTH}
        aria-label="Tin nhắn cho trợ lý"
        enterKeyHint="send"
        autoComplete="off"
        onChange={e => onChange(e.target.value)}
        disabled={disabled}
      />
      {speech.supported && (
        <button
          type="button"
          className={`ui-btn ui-btn-icon chat-voice-btn ${speech.isListening ? 'is-listening' : ''}`}
          onClick={speech.toggle}
          disabled={disabled}
          aria-pressed={speech.isListening}
          aria-label={speech.isListening ? 'Dừng nhập bằng giọng nói' : 'Nhập bằng giọng nói'}
          title={speech.isListening ? 'Dừng ghi âm' : 'Nói để nhập tin nhắn'}
        >
          {speech.isListening ? <MicOff size={18} aria-hidden="true" /> : <Mic size={18} aria-hidden="true" />}
        </button>
      )}
      <button
        type="submit"
        className="ui-btn ui-btn-primary ui-btn-icon chat-submit-btn"
        disabled={disabled || !value.trim()}
        aria-label="Gửi tin nhắn"
        title="Gửi"
      >
        <Send size={18} aria-hidden="true" />
      </button>
    </form>
  );
}
