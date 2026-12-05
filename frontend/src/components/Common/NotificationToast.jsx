import React, { useEffect, useState } from 'react';

export default function NotificationToast({ toast, onClose }) {
  const [isExiting, setIsExiting] = useState(false);

  useEffect(() => {
    if (!toast || !toast.show) {
      setIsExiting(false);
      return;
    }

    setIsExiting(false);
    const duration = toast.duration || 3000;

    // Ẩn dần 280ms trước khi gỡ khỏi màn hình
    const exitTimer = setTimeout(() => {
      setIsExiting(true);
    }, Math.max(duration - 280, 200));

    // Finish close
    const closeTimer = setTimeout(() => {
      onClose();
    }, duration);

    return () => {
      clearTimeout(exitTimer);
      clearTimeout(closeTimer);
    };
  }, [toast, onClose]);

  if (!toast || !toast.show) return null;

  const tone = { success: 'ok', error: 'danger', warning: 'warn' }[toast.type] || 'info';
  const isAlert = tone === 'danger' || tone === 'warn';

  const handleManualClose = () => {
    setIsExiting(true);
    setTimeout(() => {
      onClose();
    }, 280);
  };

  return (
    <div
      className={`ui-toast toast-${tone}${isExiting ? ' toast-exiting' : ''}`}
      role={isAlert ? 'alert' : 'status'}
    >
      <div className="toast-content-wrap">
        <div className="toast-title">{toast.title}</div>
        {toast.message && <div className="toast-message">{toast.message}</div>}

        {toast.stats && (
          <dl className="ui-kv toast-stats">
            <dt>Nhắc 20 phút vùng vàng</dt>
            <dd className={toast.stats.yellow_followup_triggered > 0 ? 'toast-warn-val' : ''}>
              {toast.stats.yellow_followup_triggered} ca
            </dd>
            <dt>Mất liên lạc 24 giờ</dt>
            <dd className={toast.stats.non_response_24h_triggered > 0 ? 'toast-danger-val' : ''}>
              {toast.stats.non_response_24h_triggered} ca
            </dd>
            <dt>Quá hạn 12 giờ</dt>
            <dd>{toast.stats.non_response_12h_triggered} ca</dd>
          </dl>
        )}
      </div>

      <button type="button" className="ui-btn ui-btn-ghost ui-btn-sm toast-close-btn" onClick={handleManualClose}>
        Đóng
      </button>
    </div>
  );
}
