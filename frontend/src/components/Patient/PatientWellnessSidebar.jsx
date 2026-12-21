import React from 'react';
import { DemoResetButton } from '../Common/DemoReset';

const NAV_ITEMS = [
  { id: 'overview', label: 'Tổng quan' },
  { id: 'checkin', label: 'Check-in' },
  { id: 'plan', label: 'Kế hoạch' },
  { id: 'history', label: 'Lịch sử' },
];

export default function PatientWellnessSidebar({
  tab = 'overview',
  onSelectTab,
  onOpenChat,
  zone = 'green',
  user,
  onSwitchPortal,
  onLogout,
}) {
  const showAlertTag = zone === 'yellow' || zone === 'red';

  return (
    <aside className="pw-sidebar" aria-label="Điều hướng cổng bệnh nhân">
      <div>
        <div className="pw-brand">
          <img
            src="/pictures/hopi-mascot-clean.png"
            alt="AfterCare AI"
            width={32}
            height={32}
            className="pw-brand-logo"
          />
          <div className="pw-brand-text">
            <div className="pw-brand-title">AfterCare AI</div>
            <div className="pw-brand-sub">Theo dõi hen sau xuất viện</div>
          </div>
        </div>

        <nav className="pw-nav-list" aria-label="Menu chính bệnh nhân">
          {NAV_ITEMS.map((item) => {
            const isActive = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-label={item.label}
                onClick={() => onSelectTab?.(item.id)}
                aria-current={isActive ? 'page' : undefined}
                className={`pw-nav-btn ${isActive ? 'active' : ''}`}
              >
                {item.label}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="pw-sidebar-footer">
        {user && user.role !== 'patient' && (
          <div className="pw-staff-box">
            <span className="ui-muted ui-small">Chế độ nhân viên</span>
            <div className="pw-staff-pills">
              <button
                type="button"
                className="pw-staff-pill ui-btn ui-btn-sm"
                onClick={() => onSwitchPortal?.('nurse')}
              >
                Điều dưỡng
              </button>
              {user.role === 'admin' && (
                <button
                  type="button"
                  className="pw-staff-pill ui-btn ui-btn-sm"
                  onClick={() => onSwitchPortal?.('admin')}
                >
                  Quản trị
                </button>
              )}
            </div>
          </div>
        )}

        <button type="button" onClick={onOpenChat} className="pw-utility-btn hopi ui-btn">
          <span>Hỏi trợ lý HOPI</span>
          {showAlertTag && (
            <span className={`ui-status ${zone === 'red' ? 'ui-status-solid-danger' : 'ui-status-warn'}`}>
              {zone === 'red' ? 'Cấp cứu' : 'Lưu ý'}
            </span>
          )}
        </button>

        <DemoResetButton className="pw-utility-btn ui-btn ui-btn-ghost" />

        {onLogout && (
          <button type="button" onClick={onLogout} className="pw-utility-btn ui-btn ui-btn-ghost">
            Đăng xuất
          </button>
        )}
      </div>
    </aside>
  );
}
