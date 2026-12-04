import { Activity, User, LogOut } from 'lucide-react';

function getInitials(name = '') {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'NV';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export default function Header({
  patients,
  selectedPatientId,
  onSelectPatient,
  currentPortal,
  onSwitchPortal,
  user,
  onLogout
}) {
  const roles = { patient: 'Bệnh nhân', nurse: 'Điều dưỡng', admin: 'Quản trị' };
  const roleSubtitle = user.role === 'admin' ? 'Quản trị hệ thống' : 'Nhân viên y tế';

  return (
    <header className="p052-header">
      <div className="p052-header-inner">
        <div className="p052-brand">
          <div className="p052-brand-avatar">
            <img src="/pictures/hopi-mascot-clean.png" alt="" width="32" height="32" />
          </div>
          <div>
            <div className="p052-brand-line">
              <h1>AfterCare AI</h1>
              <span>{roles[currentPortal]}</span>
            </div>
            <p>Trợ lý Hopi • Chăm sóc hen phế quản</p>
          </div>
        </div>

        {user.role !== 'admin' && (
          <div className="p052-header-actions">
            <div className="p052-portal-tabs">
              <button
                type="button"
                className={currentPortal === 'patient' ? 'active' : ''}
                onClick={() => onSwitchPortal('patient')}
              >
                <User size={14} aria-hidden="true" />
                <span>Bệnh nhân</span>
              </button>
              {user.role === 'nurse' && (
                <button
                  type="button"
                  className={currentPortal === 'nurse' ? 'active' : ''}
                  onClick={() => onSwitchPortal('nurse')}
                >
                  <Activity size={14} aria-hidden="true" />
                  <span>Điều dưỡng</span>
                </button>
              )}
            </div>
          </div>
        )}

        <div className="p052-user-area">
          <div className="p052-user">
            <span className="p052-user-avatar" aria-hidden="true">{getInitials(user.full_name)}</span>
            <span className="p052-user-meta">
              <span className="p052-user-name">{user.full_name}</span>
              <span className="p052-user-role">{roleSubtitle}</span>
            </span>
          </div>
          <button type="button" onClick={onLogout} className="p052-logout" aria-label="Đăng xuất">
            <LogOut size={15} aria-hidden="true" />
            <span>Đăng xuất</span>
          </button>
        </div>
      </div>

      {user.role !== 'patient' && currentPortal === 'patient' && (
        <div className="p052-patient-select">
          <label htmlFor="patient-select">Hồ sơ bệnh nhân</label>
          <select
            id="patient-select"
            className="p052-select"
            value={selectedPatientId}
            onChange={(e) => onSelectPatient(e.target.value)}
          >
            {patients.map((p) => (
              <option key={p.patient_id} value={p.patient_id}>
                {p.full_name} ({p.age} tuổi - {p.patient_id})
              </option>
            ))}
          </select>
        </div>
      )}
    </header>
  );
}
