import React from 'react';

export default function MedicationReminderBanner({ reminders = [], onAcknowledge, onSnooze, onMeasure }) {
  if (!reminders || reminders.length === 0) return null;

  return (
    <div className="medication-reminder-container">
      {reminders.map((rem) => {
        const isOverdue = rem.status === 'OVERDUE' || Boolean(rem.is_overdue);
        const isMed = rem.reminder_type === 'MEDICATION';

        return (
          <div
            key={rem.id}
            className={`ui-callout ${isOverdue ? 'ui-callout-warn' : 'ui-callout-info'} reminder-alert-card ${isOverdue ? 'overdue' : 'pending'}`}
          >
            <div className="reminder-body">
              <div className="reminder-header-row">
                <span className={`ui-status ${isOverdue ? 'ui-status-warn' : 'ui-status-info'} reminder-badge ${isOverdue ? 'overdue' : 'pending'}`}>
                  {isOverdue ? 'Đã quá hạn' : 'Đến giờ nhắc'}
                </span>
                {rem.scheduled_time && (
                  <span className="reminder-time">
                    Giờ hẹn: {String(rem.scheduled_time).slice(0, 5)}
                  </span>
                )}
              </div>
              <h4 className="reminder-title">{rem.title}</h4>
              <p className="reminder-message">{rem.message_content}</p>
            </div>

            <div className="reminder-actions">
              <button
                type="button"
                className="ui-btn ui-btn-primary ui-btn-sm btn-ack"
                onClick={() => !isMed && onMeasure ? onMeasure() : onAcknowledge?.(rem.id)}
                title="Xác nhận đã dùng thuốc hoặc đã đo"
              >
                <span>{!isMed && onMeasure ? 'Nhập chỉ số' : 'Đã thực hiện'}</span>
              </button>
              <button
                type="button"
                className="ui-btn ui-btn-sm btn-snooze"
                onClick={() => onSnooze?.(rem.id)}
                title="Nhắc lại sau 15 phút nữa"
              >
                <span>Nhắc sau 15p</span>
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
