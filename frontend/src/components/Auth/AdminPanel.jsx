import { useEffect, useState } from 'react';
import { ShieldCheck, UserPlus, Users } from 'lucide-react';
import { createUser, errorMessage, getUsers, updateUser } from '../../services/api';

// Quản trị viên chỉ quản lý tài khoản (tạo, khóa/mở khóa, gắn hồ sơ bệnh nhân).
// Không xem dữ liệu lâm sàng. Tài khoản bệnh nhân mới thường do bác sĩ cấp lúc xuất viện.
const roleLabels = {
  admin: 'Quản trị viên',
  nurse: 'Điều dưỡng',
  doctor: 'Bác sĩ',
  patient: 'Bệnh nhân',
};

function UserRow({ account, actorId, onChange, report }) {
  const [busy, setBusy] = useState(false);
  const toggle = async () => {
    setBusy(true);
    try {
      await updateUser(account.id, { is_active: !account.is_active });
      await onChange();
      report(account.is_active ? 'Đã khóa tài khoản.' : 'Đã mở khóa tài khoản.');
    } catch (err) {
      report(errorMessage(err), true);
    } finally {
      setBusy(false);
    }
  };
  return (
    <article className="admin-user-row">
      <div className="admin-user-main">
        <strong className="admin-user-name">{account.full_name}</strong>
        <div className="admin-user-meta">
          <code className="admin-username">{account.username}</code>
          <span className="admin-badge role">{roleLabels[account.role] || account.role}</span>
          <span className={`admin-badge ${account.is_active ? 'active' : 'locked'}`}>
            {account.is_active ? 'Đang hoạt động' : 'Đã khóa'}
          </span>
        </div>
      </div>
      <div className="admin-user-actions">
        <button type="button" disabled={busy || account.id === actorId} onClick={toggle}>
          {account.is_active ? 'Khóa tài khoản' : 'Mở khóa'}
        </button>
      </div>
    </article>
  );
}

export default function AdminPanel({ user, patients }) {
  const [users, setUsers] = useState([]);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const freePatients = patients.filter(p => !p.has_account);
  const [form, setForm] = useState({ username: '', full_name: '', password: '', role: 'patient', patient_id: '' });

  const refresh = async () => setUsers(await getUsers());
  useEffect(() => {
    let active = true;
    getUsers()
      .then(data => active && setUsers(data))
      .catch(err => active && setNotice({ text: errorMessage(err), error: true }));
    return () => {
      active = false;
    };
  }, []);

  const create = async e => {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await createUser({ ...form, patient_id: form.role === 'patient' && form.patient_id ? form.patient_id : null });
      setForm(prev => ({ ...prev, username: '', full_name: '', password: '', patient_id: '' }));
      await refresh();
      setNotice({ text: 'Đã tạo tài khoản.' });
    } catch (err) {
      setNotice({ text: errorMessage(err), error: true });
    } finally {
      setBusy(false);
    }
  };
  const field = key => ({
    value: form[key],
    onChange: e => setForm(prev => ({ ...prev, [key]: e.target.value })),
  });

  return (
    <main className="admin-panel">
      <section className="admin-header-card">
        <div className="admin-title-group">
          <span className="admin-icon-badge" aria-hidden="true">
            <ShieldCheck size={20} />
          </span>
          <div>
            <h2>Quản lý tài khoản</h2>
            <p>Tạo tài khoản, gắn hồ sơ bệnh nhân và khóa hoặc mở khóa truy cập. Quản trị viên không xem dữ liệu lâm sàng.</p>
          </div>
        </div>
        <span className="admin-count-pill">{users.length} tài khoản</span>
      </section>

      <section className="admin-card" aria-label="Quản lý tài khoản">
        <h3 className="admin-card-title flex items-center gap-2">
          <UserPlus size={16} className="text-[#2568d4]" aria-hidden="true" />
          <span>Cấp tài khoản mới</span>
        </h3>
        <form className="admin-create-form" onSubmit={create}>
          <div className="admin-form-grid">
            <label>
              Họ và tên
              <input {...field('full_name')} required maxLength={200} />
            </label>
            <label>
              Tên đăng nhập
              <input {...field('username')} required pattern="[a-zA-Z0-9_.\-]{3,100}" autoComplete="off" />
            </label>
            <label>
              Mật khẩu ban đầu
              <input {...field('password')} required type="password" minLength={8} maxLength={256} autoComplete="new-password" />
            </label>
            <label>
              Vai trò
              <select {...field('role')}>
                {['patient', 'nurse', 'doctor', 'admin'].map(id => (
                  <option key={id} value={id}>
                    {roleLabels[id]}
                  </option>
                ))}
              </select>
            </label>
            {form.role === 'patient' && (
              <label>
                Hồ sơ bệnh nhân
                <select {...field('patient_id')}>
                  <option value="">Chưa gắn hồ sơ</option>
                  {freePatients.map(p => (
                    <option key={p.patient_id} value={p.patient_id}>
                      {p.full_name} ({p.code})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <div className="admin-form-footer">
            <button className="auth-primary" disabled={busy}>
              {busy ? 'Đang tạo…' : 'Tạo tài khoản'}
            </button>
          </div>
        </form>
        {notice && (
          <p className={notice.error ? 'auth-error' : 'auth-notice-ok'} role={notice.error ? 'alert' : 'status'}>
            {notice.text}
          </p>
        )}
      </section>

      <section className="admin-card" aria-label="Danh sách tài khoản">
        <h3 className="admin-card-title flex items-center gap-2">
          <Users size={16} className="text-[#2568d4]" aria-hidden="true" />
          <span>Danh sách tài khoản hệ thống</span>
        </h3>
        <div className="admin-user-list">
          {users.map(u => (
            <UserRow
              key={`${u.id}:${u.is_active}`}
              account={u}
              actorId={user.id}
              onChange={refresh}
              report={(text, error = false) => setNotice({ text, error })}
            />
          ))}
        </div>
      </section>
    </main>
  );
}
