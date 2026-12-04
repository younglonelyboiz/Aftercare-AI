import { useEffect, useState } from 'react';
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
      <div>
        <strong>{account.full_name}</strong>
        <small>
          {account.username} · {roleLabels[account.role] || account.role} ·{' '}
          {account.is_active ? 'Đang hoạt động' : 'Đã khóa'}
        </small>
      </div>
      <div className="admin-user-actions">
        <button disabled={busy || account.id === actorId} onClick={toggle}>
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
      <div className="admin-tabs-header">
        <div>
          <h2>Quản lý tài khoản</h2>
          <p>Tạo tài khoản, gắn hồ sơ bệnh nhân và khóa/mở khóa truy cập. Quản trị viên không xem dữ liệu lâm sàng.</p>
        </div>
      </div>
      <section aria-label="Quản lý tài khoản">
        <form className="admin-create-form" onSubmit={create}>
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
          <button className="auth-primary" disabled={busy}>
            {busy ? 'Đang tạo…' : 'Tạo tài khoản'}
          </button>
        </form>
        {notice && (
          <p className={notice.error ? 'auth-error' : ''} role={notice.error ? 'alert' : 'status'}>
            {notice.text}
          </p>
        )}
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
