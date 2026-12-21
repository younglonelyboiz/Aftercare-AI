import { useEffect, useState } from 'react';
import DemoClock from '../Common/DemoClock';
import DemoReset from '../Common/DemoReset';

const ADMIN_TABS = {
  accounts: { label: 'Tài khoản', title: 'Quản lý tài khoản',
    lead: 'Quản trị viên tạo tài khoản, gắn hồ sơ bệnh nhân và khóa hoặc mở khóa truy cập. Không xem dữ liệu lâm sàng.' },
  knowledge: { label: 'Tài liệu tri thức', title: 'Tài liệu tri thức',
    lead: 'Tải PDF phác đồ để chatbot dùng làm nguồn trích dẫn, quản lý phiên bản và ẩn/hiện tài liệu.' },
  clock: { label: 'Đồng hồ demo', title: 'Đồng hồ và dữ liệu demo',
    lead: 'Tua giờ hệ thống để nhắc uống thuốc và nhắc check-in hiện ra ngay; đặt lại dữ liệu mẫu trước mỗi buổi trình diễn.' },
};
import AdminKnowledge from './AdminKnowledge';
import { createUser, errorMessage, getUsers, updateUser } from '../../services/api';

// Quản trị viên chỉ quản lý tài khoản (tạo, khóa/mở khóa, gắn hồ sơ bệnh nhân).
// Không xem dữ liệu lâm sàng. Tab "Tài liệu tri thức": tải PDF phác đồ, quản lý phiên bản, ẩn/hiện. Tài khoản bệnh nhân mới thường do bác sĩ cấp lúc xuất viện.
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
    <tr>
      <td><strong>{account.full_name}</strong></td>
      <td><code>{account.username}</code></td>
      <td>{roleLabels[account.role] || account.role}</td>
      <td>
        <span className={`ui-status ${account.is_active ? 'ui-status-ok' : 'ui-status-danger'}`}>
          {account.is_active ? 'Đang hoạt động' : 'Đã khóa'}
        </span>
      </td>
      <td className="admin-actions">
        <button type="button" className="ui-btn ui-btn-sm" disabled={busy || account.id === actorId} onClick={toggle}>
          {account.is_active ? 'Khóa tài khoản' : 'Mở khóa'}
        </button>
      </td>
    </tr>
  );
}

export default function AdminPanel({ user, patients }) {
  const [users, setUsers] = useState([]);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState('accounts');
  const [clockKey, setClockKey] = useState(0);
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

  const fieldRow = (label, control) => (
    <div className="ui-field">
      <label className="ui-label">{label}{control}</label>
    </div>
  );

  return (
    <main className="ui-page admin-panel">
      <h2 className="ui-page-title">{ADMIN_TABS[tab].title}</h2>
      <p className="ui-page-lead">{ADMIN_TABS[tab].lead}</p>
      <div className="ui-tabs" role="tablist" aria-label="Khu vực quản trị">
        {Object.entries(ADMIN_TABS).map(([id, { label }]) => (
          <button key={id} type="button" role="tab" className="ui-tab" aria-selected={tab === id} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>

      {tab === 'knowledge' && <AdminKnowledge />}
      {tab === 'clock' && (<><DemoClock key={clockKey} /><DemoReset onDone={() => { setClockKey(k => k + 1); refresh().catch(() => {}); }} /></>)}
      {tab === 'accounts' && (<>
      <section className="ui-section" aria-label="Quản lý tài khoản">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Cấp tài khoản mới</h3>
        </div>
        <form className="admin-create-form" onSubmit={create}>
          <div className="ui-form-grid">
            {fieldRow('Họ và tên', <input className="ui-input" {...field('full_name')} required maxLength={200} />)}
            {fieldRow('Tên đăng nhập', <input className="ui-input" {...field('username')} required pattern="[a-zA-Z0-9_.\-]{3,100}" autoComplete="off" />)}
            {fieldRow('Mật khẩu ban đầu', <input className="ui-input" {...field('password')} required type="password" minLength={8} maxLength={256} autoComplete="new-password" />)}
            {fieldRow('Vai trò', (
              <select className="ui-select" {...field('role')}>
                {['patient', 'nurse', 'doctor', 'admin'].map(id => (
                  <option key={id} value={id}>
                    {roleLabels[id]}
                  </option>
                ))}
              </select>
            ))}
            {form.role === 'patient' && fieldRow('Hồ sơ bệnh nhân', (
              <select className="ui-select" {...field('patient_id')}>
                <option value="">Chưa gắn hồ sơ</option>
                {freePatients.map(p => (
                  <option key={p.patient_id} value={p.patient_id}>
                    {p.full_name} ({p.code})
                  </option>
                ))}
              </select>
            ))}
          </div>
          <div className="admin-form-footer">
            <button className="ui-btn ui-btn-primary" disabled={busy}>
              {busy ? 'Đang tạo…' : 'Tạo tài khoản'}
            </button>
          </div>
        </form>
        {notice && (
          <p className={`ui-callout ${notice.error ? 'ui-callout-danger auth-error' : 'ui-callout-ok auth-notice-ok'}`} role={notice.error ? 'alert' : 'status'}>
            {notice.text}
          </p>
        )}
      </section>

      <section className="ui-section" aria-label="Danh sách tài khoản">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Danh sách tài khoản hệ thống</h3>
          <span className="ui-muted ui-small">{users.length} tài khoản</span>
        </div>
        <div className="ui-table-wrap">
          <table className="ui-table">
            <thead>
              <tr>
                <th scope="col">Họ và tên</th>
                <th scope="col">Tên đăng nhập</th>
                <th scope="col">Vai trò</th>
                <th scope="col">Trạng thái</th>
                <th scope="col"><span className="ui-visually-hidden">Thao tác</span></th>
              </tr>
            </thead>
            <tbody>
              {users.map(u => (
                <UserRow
                  key={`${u.id}:${u.is_active}`}
                  account={u}
                  actorId={user.id}
                  onChange={refresh}
                  report={(text, error = false) => setNotice({ text, error })}
                />
              ))}
            </tbody>
          </table>
        </div>
      </section>
      </>)}
    </main>
  );
}
