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

  return (
    <header className="p052-header">
      <div className="p052-header-inner">
        <div className="p052-brand">
          <div className="p052-brand-line">
            <h1>AfterCare AI</h1>
            <span>{roles[currentPortal]}</span>
          </div>
        </div>

        {user.role !== 'admin' && (
          <nav className="p052-header-actions" aria-label="Cổng làm việc">
            <div className="ui-tabs p052-portal-tabs">
              <button
                type="button"
                className={`ui-tab${currentPortal === 'patient' ? ' active is-active' : ''}`}
                aria-current={currentPortal === 'patient' ? 'page' : undefined}
                onClick={() => onSwitchPortal('patient')}
              >
                Bệnh nhân
              </button>
              {user.role === 'nurse' && (
                <button
                  type="button"
                  className={`ui-tab${currentPortal === 'nurse' ? ' active is-active' : ''}`}
                  aria-current={currentPortal === 'nurse' ? 'page' : undefined}
                  onClick={() => onSwitchPortal('nurse')}
                >
                  Điều dưỡng
                </button>
              )}
            </div>
          </nav>
        )}

        <div className="p052-user-area">
          <div className="p052-user">
            <span className="p052-user-name">{user.full_name}</span>
          </div>
          <button type="button" onClick={onLogout} className="ui-btn ui-btn-ghost p052-logout">
            Đăng xuất
          </button>
        </div>
      </div>

      {user.role !== 'patient' && currentPortal === 'patient' && (
        <div className="p052-patient-select">
          <label htmlFor="patient-select">Hồ sơ bệnh nhân</label>
          <select
            id="patient-select"
            className="ui-select p052-select"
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
