import React, { useCallback, useEffect, useRef, useState } from 'react';
import { caseRealtimePath, errorMessage, getCaseMessages, sendCaseMessage } from '../../services/api';
import useRealtime from '../../hooks/useRealtime';
import { fmtTimeDayMonth } from '../../utils/format';

// Trao đổi với bệnh nhân theo hồ sơ ca. Hiện cả phần bệnh nhân hỏi trợ lý trước đó để nhân viên có ngữ cảnh.
// Quyền nhắn do backend quyết định (co_the_nhan): điều dưỡng đang giữ ca, hoặc bác sĩ phụ trách khi ca chờ bác sĩ.
// Tin mới: WebSocket /ws/cases/{ma} báo thì tải lại; WS lỗi/đóng thì poll định kỳ như cũ.
const POLL_MS = 15000;
const RECENT = 3;          // mặc định chỉ hiện vài tin gần nhất
const LONG_TEXT = 240;     // tin dài hơn thì rút gọn, bấm để xem hết

function ChatMessage({ m }) {
  const [open, setOpen] = useState(false);
  const long = (m.content || '').length > LONG_TEXT;
  return (
    <li className={`case-chat-msg is-${m.role}`}>
      <span className="case-chat-sender">
        {m.role === 'benh_nhan' ? 'Bệnh nhân' : m.sender.label}
        <span className="ui-muted"> · {fmtTimeDayMonth(m.created_at)}</span>
      </span>
      <p className={`case-chat-text${long && !open ? ' is-clamped' : ''}`}>{m.content}</p>
      {long && (
        <button type="button" className="case-chat-more" onClick={() => setOpen(o => !o)}>{open ? 'Thu gọn' : 'Xem thêm'}</button>
      )}
    </li>
  );
}

export default function CaseChat({ caseId, caseStatus }) {
  const [state, setState] = useState({ canSend: false, messages: [] });
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const endRef = useRef(null);

  const load = useCallback(async () => {
    try {
      setState(await getCaseMessages(caseId));
      setError('');
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [caseId]);

  // Nối được (cả nối lại) cũng tải lại để bù tin có thể đã lỡ khi mất kết nối.
  const live = useRealtime(caseId ? caseRealtimePath(caseId) : null, { onEvent: load, onOpen: load });

  useEffect(() => {
    setState({ canSend: false, messages: [] });
    load();
  }, [load, caseStatus]);

  useEffect(() => {
    if (live) return undefined;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [live, load]);

  // Chỉ cuộn trong khung khi đang xem cả hội thoại (không kéo cả trang).
  useEffect(() => {
    const el = endRef.current?.parentElement;
    if (showAll && el) el.scrollTop = el.scrollHeight;
  }, [state.messages.length, showAll]);

  const send = async e => {
    e.preventDefault();
    const body = text.trim();
    if (!body || sending) return;
    setSending(true);
    try {
      await sendCaseMessage(caseId, body);
      setText('');
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="ui-section case-chat" aria-label="Trao đổi với bệnh nhân">
      <h3 className="ui-section-title nc-h">Trao đổi với bệnh nhân</h3>
      {state.messages.length === 0 ? (
        <p className="ui-muted">Chưa có tin nhắn. Bệnh nhân sẽ thấy tin của bạn trong khung trò chuyện, kèm tên và vai trò của bạn.</p>
      ) : (
        <>
          {state.messages.length > RECENT && (
            <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost case-chat-toggle" onClick={() => setShowAll(v => !v)}>
              {showAll ? 'Chỉ xem tin gần nhất' : `Xem cả hội thoại (${state.messages.length} tin)`}
            </button>
          )}
          <ol className={`case-chat-list${showAll ? ' is-all' : ''}`}>
            {(showAll ? state.messages : state.messages.slice(-RECENT)).map(m => <ChatMessage key={m.id} m={m} />)}
            <li ref={endRef} aria-hidden="true" />
          </ol>
        </>
      )}
      {error && <p className="ui-error" role="alert">{error}</p>}
      {state.canSend ? (
        <form className="case-chat-form" onSubmit={send}>
          <label className="ui-visually-hidden" htmlFor={`case-chat-${caseId}`}>Tin nhắn cho bệnh nhân</label>
          <textarea id={`case-chat-${caseId}`} className="ui-textarea case-chat-input" rows={2} maxLength={2000}
                    value={text} onChange={e => setText(e.target.value)} placeholder="Nhắn cho bệnh nhân…" />
          <button type="submit" className="ui-btn ui-btn-primary" disabled={sending || !text.trim()}>
            {sending ? 'Đang gửi…' : 'Gửi'}
          </button>
        </form>
      ) : (
        <p className="ui-small">Nhận ca để nhắn cho bệnh nhân (khi ca chờ bác sĩ, chỉ bác sĩ phụ trách nhắn được).</p>
      )}
    </section>
  );
}
