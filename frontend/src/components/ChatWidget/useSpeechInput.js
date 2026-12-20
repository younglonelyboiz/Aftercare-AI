import { useEffect, useRef, useState } from 'react';

// Nhập bằng giọng nói: Web Speech API của trình duyệt (Chrome/Edge/Safari), nhận dạng tiếng Việt.
// Lời nói chỉ được điền vào ô nhập, bệnh nhân đọc lại rồi tự bấm Gửi (không tự gửi).
const SpeechRecognitionApi = typeof window !== 'undefined'
  ? (window.SpeechRecognition || window.webkitSpeechRecognition)
  : null;

const VOICE_ERRORS = {
  'not-allowed': 'Trình duyệt chưa được cấp quyền dùng micro.',
  'service-not-allowed': 'Trình duyệt chưa được cấp quyền dùng micro.',
  'audio-capture': 'Không tìm thấy micro trên thiết bị.',
  'network': 'Mất kết nối mạng, không nhận dạng được giọng nói.',
};

// getText/setText: nội dung ô nhập; onError: báo lỗi; onEnd: khi micro tắt (trả focus về ô nhập).
export default function useSpeechInput({ active, getText, setText, onError, onEnd, maxLength }) {
  const recognitionRef = useRef(null);
  const [isListening, setIsListening] = useState(false);

  const stop = () => recognitionRef.current?.stop();

  const toggle = () => {
    if (!SpeechRecognitionApi) return;
    if (isListening) { stop(); return; }
    const rec = new SpeechRecognitionApi();
    rec.lang = 'vi-VN';
    rec.interimResults = true;
    rec.continuous = false;
    const base = getText().trim();
    rec.onresult = e => {
      const spoken = Array.from(e.results).map(r => r[0].transcript).join('').trim();
      setText([base, spoken].filter(Boolean).join(' ').slice(0, maxLength));
    };
    rec.onerror = e => {
      if (e.error !== 'no-speech' && e.error !== 'aborted') {
        onError(VOICE_ERRORS[e.error] || 'Không nhận dạng được giọng nói, vui lòng thử lại.');
      }
    };
    rec.onend = () => { setIsListening(false); recognitionRef.current = null; onEnd?.(); };
    recognitionRef.current = rec;
    onError('');
    try { rec.start(); setIsListening(true); }
    catch { recognitionRef.current = null; onError('Không bật được micro, vui lòng thử lại.'); }
  };

  // Đóng khung chat hoặc rời trang thì tắt micro.
  useEffect(() => { if (!active) recognitionRef.current?.abort(); }, [active]);
  useEffect(() => () => recognitionRef.current?.abort(), []);

  return { supported: !!SpeechRecognitionApi, isListening, toggle, stop };
}
