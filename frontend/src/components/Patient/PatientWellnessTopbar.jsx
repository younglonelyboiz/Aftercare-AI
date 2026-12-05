import React, { useState } from 'react';
import { Bell, Bot, LogOut } from 'lucide-react';
import { formatHeaderTodayVN } from '../../utils/patientDate';

const TAB_TITLES = {
  overview: 'Hôm nay',
  checkin: 'Check-in hằng ngày',
  plan: 'Hồ sơ & Kế hoạch',
  history: 'Lịch sử theo dõi',
};

export default function PatientWellnessTopbar({
  activeTab = 'overview',
  reminders = [],
  showNotifications = false,
  onToggleNotifications,
  patients = [],
  selectedPatientId = '',
  onSelectPatient,
  user,
  patientName = '',
  onOpenChat,
  onSwitchPortal,
  onLogout,
}) {
  const displayName = patientName || user?.full_name || 'Bệnh nhân';
  const [todayLabel] = useState(() => formatHeaderTodayVN());
  const tabTitle = TAB_TITLES[activeTab] || 'Hôm nay';
  const roleSubtitle =
    user?.role === 'admin'
      ? 'Xem cổng BN (Quản trị)'
      : user?.role === 'nurse'
      ? 'Xem cổng BN (Điều dưỡng)'
      : 'Hồ sơ bệnh nhân';

  return (
    <>
      {/* Mobile Header Strip (<= 900px where sidebar collapses to bottom nav) */}
      <div className="pw-mobile-bar">
        <div className="pw-mobile-brand">
          <img
            src="/pictures/hopi-mascot-clean.png"
            alt="AfterCare AI"
            width={24}
            height={24}
            className="pw-brand-logo"
          />
          <span className="pw-brand-title">AfterCare AI</span>
        </div>

        <div className="pw-mobile-actions">
          {user && user.role !== 'patient' && onSwitchPortal && (
            <button
              type="button"
              className="pw-staff-pill ui-btn ui-btn-sm"
              onClick={() => onSwitchPortal('nurse')}
            >
              Điều dưỡng
            </button>
          )}
          <button
            type="button"
            className="pw-icon-btn ui-btn ui-btn-ghost ui-btn-icon"
            onClick={onOpenChat}
            aria-label="Hỏi trợ lý HOPI"
            title="Hỏi trợ lý HOPI"
          >
            <Bot size={18} aria-hidden="true" />
          </button>
          {onLogout && (
            <button
              type="button"
              className="pw-icon-btn ui-btn ui-btn-ghost ui-btn-icon"
              onClick={onLogout}
              aria-label="Đăng xuất"
              title="Đăng xuất"
            >
              <LogOut size={18} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      <header className="pw-topbar">
        <div className="pw-topbar-left">
          <span className="pw-topbar-tab-label">{tabTitle}</span>
          <span className="pw-date-chip ui-muted">{todayLabel}</span>
        </div>

        <div className="pw-topbar-right">
          {user && user.role !== 'patient' && patients.length > 0 && (
            <label className="pw-patient-switcher">
              <span className="ui-muted">Bệnh nhân:</span>
              <select
                aria-label="Chọn bệnh nhân"
                className="ui-select"
                value={selectedPatientId}
                onChange={(e) => onSelectPatient?.(e.target.value)}
              >
                {patients.map((p) => (
                  <option key={p.patient_id} value={p.patient_id}>
                    {p.full_name} ({p.patient_id})
                  </option>
                ))}
              </select>
            </label>
          )}

          <button
            type="button"
            className="pw-icon-btn ui-btn ui-btn-ghost ui-btn-icon"
            onClick={onToggleNotifications}
            aria-label={
              reminders.length > 0
                ? `Thông báo nhắc nhở (${reminders.length})`
                : 'Thông báo nhắc nhở'
            }
            aria-expanded={showNotifications}
            title="Thông báo nhắc nhở"
          >
            <Bell size={18} aria-hidden="true" />
            {reminders.length > 0 && (
              <span className="pw-notif-badge ui-count is-alert">{reminders.length}</span>
            )}
          </button>

          <div className="pw-user-pill">
            <div className="pw-user-meta">
              <span className="pw-user-name">{displayName}</span>
              <span className="pw-user-sub ui-muted">{roleSubtitle}</span>
            </div>
          </div>
        </div>
      </header>
    </>
  );
}
