import React, { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';

// Biên bản xử lý hồ sơ: ký đóng, hoặc chuyển bác sĩ quyết định khi cần thay đổi chuyên môn.
// Người ký = tài khoản đang đăng nhập (backend ghi nhận), nên không có ô nhập tên.
const ACTIONS = [
  'Đã gọi điện trực tiếp cho bệnh nhân',
  'Đã nhắn tin cho bệnh nhân',
  'Đã liên hệ người nhà',
  'Đã hướng dẫn xịt cắt cơn và theo dõi tiếp',
  'Đã hướng dẫn gọi 115 / chuyển viện',
  'Bệnh nhân báo nhầm, đã đo lại an toàn',
];

const TEMPLATES = [
  'Đã gọi bệnh nhân: hướng dẫn xịt thêm 2 nhát Ventolin qua buồng đệm, ngồi cúi người. Nhịp thở dịu, SpO2 95%.',
  'Đã liên hệ người nhà: bệnh nhân khó thở nhiều, đã hướng dẫn gọi 115 và đưa đến bệnh viện.',
  'Bệnh nhân dùng thuốc đủ, quên check-in. Đã đo lại PEF, vùng Xanh.',
];

export default function TicketResolveModal({ ticket, onClose, onResolve, onEscalate }) {
  const ref = useRef(null);
  const [action, setAction] = useState(ACTIONS[0]);
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);

  if (!ticket) return null;
  const canEscalate = onEscalate && !ticket.doctor_decision;

  const run = async (fn, missing) => {
    setError('');
    if (!notes.trim()) { setError(missing); return; }
    setSubmitting(true);
    try {
      await fn(`[${action}] ${notes.trim()}`);
      onClose();
    } catch (err) {
      setError(err.message || 'Không lưu được. Kiểm tra kết nối rồi thử lại.');
    } finally {
      setSubmitting(false);
    }
  };
  const resolve = e => {
    e.preventDefault();
    run(text => onResolve(ticket.id, undefined, text), 'Ghi kết quả xử lý trước khi ký đóng hồ sơ.');
  };
  const escalate = () => run(text => onEscalate(ticket.id, text), 'Ghi tình trạng và điều cần bác sĩ quyết định trước khi chuyển.');

  return (
    <dialog ref={ref} className="ui-dialog nc-dialog" aria-labelledby="resolve-title" onCancel={onClose}
            onClick={e => { if (e.target === ref.current) onClose(); }}>
      <form onSubmit={resolve} className="nc-dialog-form">
        <header className="ui-dialog-head">
          <div>
            <h2 id="resolve-title" className="ui-dialog-title">Biên bản xử lý hồ sơ</h2>
            <p className="ui-small ui-muted">{ticket.patient_name || 'Bệnh nhân'} · mở lúc {new Date(ticket.created_at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}</p>
          </div>
          <button type="button" className="ui-btn ui-btn-ghost ui-btn-icon" onClick={onClose} aria-label="Đóng">
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="ui-dialog-body">
          <dl className="ui-kv">
            <dt>Lý do</dt><dd className="nc-plain">{ticket.trigger_reason?.split(' — Bác sĩ quyết định:')[0]}</dd>
            {ticket.doctor_decision && <><dt>Bác sĩ quyết định</dt><dd className="nc-plain">{ticket.doctor_decision}</dd></>}
          </dl>

          <div className="ui-field">
            <label className="ui-label" htmlFor="resolve-action">Đã làm gì</label>
            <select id="resolve-action" className="ui-select" value={action} onChange={e => setAction(e.target.value)}>
              {ACTIONS.map(a => <option key={a}>{a}</option>)}
            </select>
          </div>

          <div className="ui-field">
            <label className="ui-label" htmlFor="resolve-notes">Kết quả xử lý</label>
            <textarea id="resolve-notes" className="ui-textarea textarea-esc" rows={4} value={notes}
                      aria-invalid={Boolean(error) || undefined} aria-describedby="resolve-help"
                      onChange={e => setNotes(e.target.value)} />
            <span id="resolve-help" className="ui-help">SpO2, nhịp thở, mức tỉnh táo; tiếp tục theo dõi hay chuyển viện.</span>
          </div>

          <div className="ui-field">
            <span className="ui-label">Chèn mẫu</span>
            <ul className="ui-list nc-templates">
              {TEMPLATES.map(t => (
                <li key={t}><button type="button" className="ui-list-row ui-small" onClick={() => setNotes(t)}>{t}</button></li>
              ))}
            </ul>
          </div>

          {error && <p className="ui-callout ui-callout-danger" role="alert">{error}</p>}
        </div>

        <footer className="ui-dialog-foot">
          <button type="button" className="ui-btn" onClick={onClose} disabled={submitting}>Đóng</button>
          {canEscalate && (
            <button type="button" className="ui-btn" onClick={escalate} disabled={submitting}>Chuyển bác sĩ quyết định</button>
          )}
          <button type="submit" className="ui-btn ui-btn-primary btn-submit-resolve" disabled={submitting}>
            {submitting ? 'Đang lưu…' : 'Ký biên bản & đóng hồ sơ'}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
