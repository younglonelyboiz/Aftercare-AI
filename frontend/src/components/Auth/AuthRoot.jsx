import { useEffect, useState } from 'react';
import App from '../../App';
import DoctorPortal from '../Doctor/DoctorPortal';
import { demoLogin, errorMessage, getCurrentUser, getDemoAccounts, login, logout } from '../../services/api';
import './auth.css';

const ROLES = [
  { id: 'patient', label: 'Bệnh nhân', description: 'Theo dõi sức khỏe và trò chuyện với trợ lý.' },
  { id: 'doctor', label: 'Bác sĩ', description: 'Xuất viện bệnh nhân: chốt chỉ số nền, ngưỡng, thuốc và cấp tài khoản.' },
  { id: 'nurse', label: 'Điều dưỡng', description: 'Chăm sóc bệnh nhân được phân công.' },
  { id: 'admin', label: 'Quản trị viên', description: 'Quản lý tài khoản và phân quyền.' },
];

export default function AuthRoot() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [accounts, setAccounts] = useState([]);
  const [role, setRole] = useState('patient');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');

  useEffect(() => {
    let active = true;
    Promise.allSettled([getCurrentUser(), getDemoAccounts()]).then(([me, demo]) => {
      if (!active) return;
      if (me.status === 'fulfilled') setUser(me.value);
      else if (me.reason.response?.status !== 401) setError('Chưa kết nối được máy chủ. Vui lòng thử lại.');
      if (demo.status === 'fulfilled' && demo.value.enabled) setAccounts(demo.value.accounts);
      setChecking(false);
    });
    const expire = () => { setUser(null); setError('Phiên đăng nhập đã kết thúc. Vui lòng đăng nhập lại.'); };
    window.addEventListener('aftercare-session-expired', expire);
    return () => { active = false; window.removeEventListener('aftercare-session-expired', expire); };
  }, []);

  const authenticate = async (action) => {
    setBusy(true); setError('');
    try {
      setUser(await action());
      setPassword('');
      window.scrollTo(0, 0);
    }
    catch (err) { setError(errorMessage(err)); }
    finally { setBusy(false); }
  };
  const signOut = async () => {
    try { await logout(); setUser(null); setError(''); }
    catch (err) { setError(errorMessage(err)); }
  };

  if (checking) return <main className="auth-shell"><p role="status">Đang kiểm tra phiên đăng nhập…</p></main>;
  if (user?.role === 'doctor') return <><DoctorPortal key={user.id} user={user} onLogout={signOut} />{error && <p className="auth-session-error" role="alert">{error}</p>}</>;
  if (user) return <><App key={user.id} user={user} onLogout={signOut} />{error && <p className="auth-session-error" role="alert">{error}</p>}</>;
  return (
    <main className="auth-shell">
      <div className="auth-panel">
        <h1 className="auth-title">AfterCare AI</h1>
        <p className="ui-muted">Theo dõi sức khỏe và kế hoạch chăm sóc hen phế quản sau xuất viện. Mỗi vai trò chỉ truy cập dữ liệu trong phạm vi của mình.</p>
        <section className="auth-login" aria-label="Đăng nhập">
          <form onSubmit={e => { e.preventDefault(); authenticate(() => login(username, password)); }}>
            <div className="ui-field">
              <label className="ui-label" htmlFor="login-username">Tên đăng nhập</label>
              <input id="login-username" className="ui-input" autoComplete="username" value={username} onChange={e => setUsername(e.target.value)} required maxLength={100} />
            </div>
            <div className="ui-field">
              <label className="ui-label" htmlFor="login-password">Mật khẩu</label>
              <input id="login-password" className="ui-input" type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required maxLength={256} />
            </div>
            <button className="ui-btn ui-btn-primary ui-btn-block auth-primary" disabled={busy}>{busy ? 'Đang đăng nhập…' : 'Đăng nhập'}</button>
          </form>
          {error && <p className="ui-callout ui-callout-danger auth-error" role="alert">{error}</p>}
        </section>
        {accounts.length > 0 && <section className="auth-demo" aria-labelledby="auth-demo-title">
          <h2 id="auth-demo-title" className="ui-section-title">Tài khoản demo</h2>
          <p className="ui-muted ui-small">Vào thẳng tài khoản mẫu, không cần mật khẩu. Chọn vai trò rồi chọn tài khoản.</p>
          <div className="ui-tabs auth-role-options" aria-label="Vai trò demo">
            {ROLES.map(({ id, label }) => <button key={id} type="button" className={`ui-tab${role === id ? ' is-active' : ''}`} aria-pressed={role === id} onClick={() => setRole(id)} disabled={busy}>{label}</button>)}
          </div>
          <p className="ui-muted ui-small auth-role-description">{ROLES.find(r => r.id === role).description}</p>
          <ul className="ui-list auth-demo-accounts">{accounts.filter(a => a.role === role).map(a => <li key={a.id}>
            <button type="button" className="ui-list-row" disabled={busy} onClick={() => authenticate(() => demoLogin(a.id))}>{a.full_name}</button>
          </li>)}</ul>
        </section>}
      </div>
    </main>
  );
}
