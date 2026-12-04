import React, { useEffect, useState } from 'react';
import { X, CheckCircle, ShieldAlert } from 'lucide-react';

export default function TicketResolveModal({ ticket, onClose, onResolve, onEscalate }) {
  const [nurseName, setNurseName] = useState('ĐD. Nguyễn Thu Hà (Kíp trực Hô Hấp)');
  const [actionCategory, setActionCategory] = useState('Đã gọi điện thoại trực tiếp cho bệnh nhân');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  useEffect(() => {
    if (!ticket) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [ticket, onClose]);

  if (!ticket) return null;

  const quickTemplates = [
    'Đã gọi điện cho bệnh nhân: Hướng dẫn xịt thêm 2 nhát Ventolin qua buồng đệm, tư thế ngồi cúi người. Nhịp thở đã dịu, SpO2 lên 95%.',
    'Đã liên hệ người nhà: Bệnh nhân khó thở nhiều, đã hướng dẫn gọi 115 và đang trên đường di chuyển tới Bệnh viện Phổi.',
    'Bệnh nhân xác nhận đã uống thuốc đầy đủ, do đi làm về trễ nên quên check-in. Đã đo lại PEF đạt Vùng Xanh an toàn.'
  ];

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMessage('');
    if (!notes.trim()) {
      setErrorMessage('Vui lòng nhập biên bản can thiệp lâm sàng chi tiết trước khi đóng vé.');
      return;
    }

    setSubmitting(true);
    try {
      const fullNotes = `[${actionCategory}] ${notes.trim()}`;
      await onResolve(ticket.id, nurseName, fullNotes);
      onClose();
    } catch (err) {
      setErrorMessage('Lỗi giải quyết vé: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  };

  // Cần quyết định chuyên môn (đổi thuốc, đổi kế hoạch...): chuyển bác sĩ phụ trách, hồ sơ chưa đóng.
  const handleEscalate = async () => {
    setErrorMessage('');
    if (!notes.trim()) {
      setErrorMessage('Ghi rõ tình trạng và điều cần bác sĩ quyết định trước khi chuyển.');
      return;
    }
    setSubmitting(true);
    try {
      await onEscalate(ticket.id, `[${actionCategory}] ${notes.trim()}`);
      onClose();
    } catch (err) {
      setErrorMessage('Lỗi chuyển bác sĩ: ' + err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop-escalation" onClick={onClose}>
      <div
        className="modal-card-escalation"
        role="dialog"
        aria-modal="true"
        aria-labelledby="resolve-modal-title"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header-escalation">
          <div className="modal-title-group">
            <span className="badge-p0-modal" aria-hidden="true">
              <ShieldAlert size={20} />
            </span>
            <div>
              <h3 id="resolve-modal-title">Biên Bản Xử Lý Cảnh Báo Lâm Sàng</h3>
              <span className="modal-ticket-meta">
                Mã vé: <strong>{ticket.id}</strong> • Bệnh nhân:{' '}
                <strong className="patient-highlight">{ticket.patient_name || ticket.patient_id}</strong>
              </span>
            </div>
          </div>
          <button
            type="button"
            className="btn-close-modal"
            onClick={onClose}
            aria-label="Đóng biên bản"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="modal-body-escalation">
          {/* Thông tin lâm sàng tóm tắt */}
          <div className="clinical-alert-summary">
            <div className="clinical-summary-top">
              <span className="clinical-summary-label">Lý do kích hoạt cảnh báo</span>
              <span className="clinical-summary-time">
                {new Date(ticket.created_at).toLocaleTimeString('vi-VN')}
              </span>
            </div>
            <p className="clinical-summary-reason">{ticket.trigger_reason}</p>
          </div>

          <div className="form-group-esc">
            <label htmlFor="esc-nurse-name">Điều dưỡng / Bác sĩ trực phụ trách</label>
            <input
              id="esc-nurse-name"
              type="text"
              value={nurseName}
              onChange={(e) => setNurseName(e.target.value)}
              required
              className="input-esc"
            />
          </div>

          <div className="form-group-esc">
            <label htmlFor="esc-action-category">Hình thức can thiệp y tế</label>
            <select
              id="esc-action-category"
              value={actionCategory}
              onChange={(e) => setActionCategory(e.target.value)}
              className="input-esc"
            >
              <option value="Đã gọi điện thoại trực tiếp cho bệnh nhân">Đã gọi điện thoại trực tiếp cho bệnh nhân</option>
              <option value="Đã liên hệ số điện thoại người nhà khẩn cấp">Đã liên hệ số điện thoại người nhà khẩn cấp</option>
              <option value="Đã hướng dẫn sơ cứu xịt cắt cơn & theo dõi tiếp">Đã hướng dẫn sơ cứu xịt cắt cơn &amp; theo dõi tiếp</option>
              <option value="Đã kích hoạt điều động Cấp cứu 115 / Chuyển viện khẩn cấp">Đã kích hoạt điều động Cấp cứu 115 / Chuyển viện khẩn cấp</option>
              <option value="Bệnh nhân phản hồi do nhầm lẫn / Đã đo lại an toàn">Bệnh nhân phản hồi do nhầm lẫn / Đã đo lại an toàn</option>
            </select>
          </div>

          <div className="form-group-esc">
            <label htmlFor="esc-notes-textarea">Biên bản can thiệp &amp; Kết quả lâm sàng (Bắt buộc)</label>
            <textarea
              id="esc-notes-textarea"
              rows={4}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Ghi nhận diễn biến sau can thiệp: SpO2, nhịp thở, tình trạng tỉnh táo, có cần nhập viện cấp cứu hay tiếp tục theo dõi..."
              required
              className="textarea-esc"
            />
          </div>

          {/* Mẫu gợi ý nhanh */}
          <div className="quick-templates-box">
            <span className="quick-templates-label">Gợi ý mẫu biên bản nhanh</span>
            <div className="quick-templates-list">
              {quickTemplates.map((tmpl, idx) => (
                <button
                  type="button"
                  key={idx}
                  className="btn-template-chip"
                  onClick={() => setNotes(tmpl)}
                >
                  {tmpl}
                </button>
              ))}
            </div>
          </div>

          {errorMessage && (
            <div className="modal-error-box" role="alert">
              {errorMessage}
            </div>
          )}

          <div className="modal-footer-escalation">
            <button type="button" className="btn-cancel-esc" onClick={onClose} disabled={submitting}>
              Đóng
            </button>
            {onEscalate && !ticket.doctor_decision && (
              <button type="button" className="btn-cancel-esc" onClick={handleEscalate} disabled={submitting}>
                Chuyển bác sĩ quyết định
              </button>
            )}
            <button type="submit" className="btn-submit-resolve" disabled={submitting}>
              <CheckCircle size={15} aria-hidden="true" />
              <span>{submitting ? 'Đang lưu biên bản...' : 'Ký Biên Bản & Hoàn Tất Xử Lý'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
