import React, { useCallback, useEffect, useRef, useState } from 'react';
import { caseRealtimePath, errorMessage, getCaseMessages, sendCaseMessage } from '../../services/api';
import useRealtime from '../../hooks/useRealtime';

// Trao đổi với bệnh nhân theo hồ sơ ca. Hiện cả phần bệnh nhân hỏi trợ lý trước đó để nhân viên có ngữ cảnh.
// Quyền nhắn do backend quyết định (co_the_nhan): điều dưỡng đang giữ ca, hoặc bác sĩ phụ trách khi ca chờ bác sĩ.
// Tin mới: WebSocket /ws/cases/{ma} báo thì tải lại; WS lỗi/đóng thì poll định kỳ như cũ.
const POLL_MS = 15000;

export default function CaseChat({ caseId, caseStatus }) {
  const [state, setState] = useState({ canSend: false, messages: [] });
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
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

  useEffect(() => { endRef.current?.scrollIntoView({ block: 'nearest' }); }, [state.messages.length]);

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
        <ol className="case-chat-list">
          {state.messages.map(m => (
            <li key={m.id} className={`case-chat-msg is-${m.role}`}>
              <span className="case-chat-sender">
                {m.role === 'benh_nhan' ? 'Bệnh nhân' : m.sender.label}
                <span className="ui-muted"> · {new Date(m.created_at).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })}</span>
              </span>
              <p className="case-chat-text">{m.content}</p>
            </li>
          ))}
          <li ref={endRef} aria-hidden="true" />
        </ol>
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
