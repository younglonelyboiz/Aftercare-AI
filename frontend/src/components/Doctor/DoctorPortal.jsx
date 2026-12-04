import { useEffect, useState } from 'react';
import {
  CheckCircle2,
  ClipboardCheck,
  ClipboardPlus,
  HeartPulse,
  KeyRound,
  LogOut,
  Pill,
  Plus,
  ShieldAlert,
  Sliders,
  Trash2,
  UserRound,
  Users,
} from 'lucide-react';
import {
  decideCase, dischargePatient, endEpisode, errorMessage, extendEpisode, getDoctorCases, getMyEpisodes, getPatientRecords,
} from '../../services/api';
import './doctor.css';

// Bác sĩ chỉ làm 2 việc trong phạm vi demo:
// 1) Xuất viện: chốt chỉ số nền, ngưỡng, thuốc, hướng dẫn vùng -> kế hoạch có hiệu lực ngay, cấp tài khoản bệnh nhân.
// 2) Quyết định hồ sơ điều dưỡng chuyển lên (CHO_BAC_SI).
const TABS = [
  { id: 'discharge', label: 'Xuất viện', Icon: ClipboardPlus },
  { id: 'episodes', label: 'Bệnh nhân tôi phụ trách', Icon: Users },
  { id: 'cases', label: 'Hồ sơ chờ quyết định', Icon: ShieldAlert },
];

const plusDays = n => new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);

const slug = text => text.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/gi, 'd')
  .toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '') || 'thuoc';

const EMPTY_MED = { ten: '', lieu: '', cach_dung: 'theo_lich', gio: '08:00, 20:00', dieu_kien: '' };

function getInitials(name = '') {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'BS';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

const initialForm = () => ({
  mode: 'new',
  patientId: '',
  code: '', fullName: '', dob: '', phone: '',
  endDate: plusDays(30),
  pef: '', spo2: '',
  pefRed: 60, pefYellow: 80, spo2Red: 90, spo2Yellow: 95,
  meds: [
    { ...EMPTY_MED, ten: 'Symbicort 160/4.5mcg', lieu: '2 nhát' },
    { ...EMPTY_MED, ten: 'Ventolin 100mcg', lieu: '2 nhát', cach_dung: 'khi_can', gio: '', dieu_kien: 'Khi khó thở, ho, khò khè' },
  ],
  followTime: '19:00',
  green: 'PEF ≥ 80% trị số tốt nhất. Tiếp tục thuốc duy trì, sinh hoạt bình thường.',
  yellow: 'PEF 60–80%. Xịt thuốc cắt cơn 2–4 nhát, nghỉ ngơi, đánh giá lại sau 20 phút.',
  red: 'PEF < 60% hoặc khó thở nặng. Xịt thuốc cắt cơn ngay và gọi 115 / đến cơ sở y tế gần nhất.',
  other: '',
  username: '',
});

function buildPayload(f) {
  const num = v => (v === '' || v === null ? null : Number(v));
  const usedKeys = new Set();
  const thuoc = f.meds.filter(m => m.ten.trim()).map(m => {
    let key = slug(m.ten);
    while (usedKeys.has(key)) key += '_2';
    usedKeys.add(key);
    return m.cach_dung === 'theo_lich'
      ? { med_key: key, ten: m.ten.trim(), lieu: m.lieu.trim() || '-', cach_dung: 'theo_lich',
          gio: m.gio.split(',').map(g => g.trim()).filter(Boolean) }
      : { med_key: key, ten: m.ten.trim(), lieu: m.lieu.trim() || '-', cach_dung: 'khi_can',
          dieu_kien: m.dieu_kien.trim() || null };
  });
  return {
    ...(f.mode === 'new'
      ? { benh_nhan_moi: { ma_benh_nhan: f.code.trim(), ho_ten: f.fullName.trim(), ngay_sinh: f.dob || null,
                           so_dien_thoai: f.phone.trim() || null } }
      : { ma_benh_nhan: f.patientId }),
    ket_thuc_du_kien: f.endDate || null,
    ten_dang_nhap: f.username.trim() || null,
    noi_dung: {
      chi_so_nen: { pef: num(f.pef), spo2: num(f.spo2) },
      thuoc,
      theo_doi: { gio: f.followTime, moi_n_ngay: 1, nguong_mat_phan_hoi_ngay: 2 },
      nguong: { pef_do_pct: num(f.pefRed), pef_vang_pct: num(f.pefYellow), spo2_do: num(f.spo2Red), spo2_vang: num(f.spo2Yellow) },
      huong_dan_hanh_dong: { xanh: f.green, vang: f.yellow, do: f.red },
      huong_dan_khac: f.other.split('\n').map(x => x.trim()).filter(Boolean),
    },
  };
}

function DischargeForm({ onDone }) {
  const [f, setF] = useState(initialForm);
  const [records, setRecords] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  useEffect(() => { getPatientRecords().then(setRecords).catch(() => setRecords([])); }, [result]);
  const free = records.filter(r => !r.open_episode);
  const set = key => ({ value: f[key], onChange: e => setF(prev => ({ ...prev, [key]: e.target.value })) });
  const setMed = (i, key, value) => setF(prev => ({ ...prev, meds: prev.meds.map((m, j) => (j === i ? { ...m, [key]: value } : m)) }));

  const submit = async e => {
    e.preventDefault();
    setBusy(true); setError('');
    try {
      const out = await dischargePatient(buildPayload(f));
      setResult(out);
      setF(initialForm());
      onDone?.();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (result) {
    return (
      <section className="doctor-result" aria-live="polite">
        <div className="doctor-result-head">
          <span className="doctor-step-icon" aria-hidden="true">
            <CheckCircle2 size={20} />
          </span>
          <div>
            <h3>Đã xuất viện và kích hoạt kế hoạch</h3>
            <p>
              Đợt theo dõi đang hoạt động đến {result.episode.ket_thuc_du_kien || 'khi bác sĩ kết thúc'}.
              Kế hoạch phiên bản {result.plan.phien_ban} đã duyệt.
            </p>
          </div>
        </div>
        {result.tai_khoan ? (
          <div className="doctor-credentials">
            <p>Đưa thông tin đăng nhập cho bệnh nhân (mật khẩu tạm chỉ hiện <strong>một lần</strong>):</p>
            <dl>
              <dt>Tên đăng nhập</dt><dd><code>{result.tai_khoan.ten_dang_nhap}</code></dd>
              <dt>Mật khẩu tạm</dt><dd><code>{result.tai_khoan.mat_khau_tam}</code></dd>
            </dl>
          </div>
        ) : <p className="doctor-hint">Bệnh nhân dùng tài khoản đã có.</p>}
        <div className="doctor-result-actions">
          <button type="button" className="doctor-primary-btn" onClick={() => setResult(null)}>
            Xuất viện bệnh nhân khác
          </button>
        </div>
      </section>
    );
  }

  return (
    <form className="doctor-form" onSubmit={submit}>
      <fieldset className="doctor-step-card">
        <legend className="sr-only">1. Bệnh nhân</legend>
        <div className="doctor-step-header">
          <span className="doctor-step-num" aria-hidden="true">1</span>
          <UserRound size={16} className="doctor-step-svg" aria-hidden="true" />
          <h3>Bệnh nhân</h3>
        </div>
        <div className="doctor-mode">
          <label className={`doctor-mode-pill ${f.mode === 'new' ? 'selected' : ''}`}>
            <input type="radio" checked={f.mode === 'new'} onChange={() => setF(p => ({ ...p, mode: 'new' }))} />
            <span>Hồ sơ mới</span>
          </label>
          <label className={`doctor-mode-pill ${f.mode === 'existing' ? 'selected' : ''}`}>
            <input type="radio" checked={f.mode === 'existing'} onChange={() => setF(p => ({ ...p, mode: 'existing' }))} />
            <span>Hồ sơ đã có (không có đợt đang mở)</span>
          </label>
        </div>
        {f.mode === 'new' ? (
          <div className="doctor-grid">
            <label>Mã bệnh nhân<input {...set('code')} required maxLength={50} /></label>
            <label>Họ và tên<input {...set('fullName')} required maxLength={200} /></label>
            <label>Ngày sinh<input type="date" {...set('dob')} /></label>
            <label>Số điện thoại<input {...set('phone')} maxLength={20} /></label>
          </div>
        ) : (
          <label>Hồ sơ
            <select {...set('patientId')} required>
              <option value="">Chọn hồ sơ</option>
              {free.map(r => <option key={r.id} value={r.id}>{r.full_name} ({r.code})</option>)}
            </select>
          </label>
        )}
        <div className="doctor-grid">
          <label>Theo dõi đến ngày<input type="date" {...set('endDate')} /></label>
        </div>
      </fieldset>

      <fieldset className="doctor-step-card">
        <legend className="sr-only">2. Chỉ số nền lúc xuất viện (giấy ra viện)</legend>
        <div className="doctor-step-header">
          <span className="doctor-step-num" aria-hidden="true">2</span>
          <HeartPulse size={16} className="doctor-step-svg" aria-hidden="true" />
          <h3>Chỉ số nền lúc xuất viện (giấy ra viện)</h3>
        </div>
        <div className="doctor-grid">
          <label>PEF tốt nhất (L/phút)<input type="number" min={50} max={900} {...set('pef')} /></label>
          <label>SpO2 nền (%)<input type="number" min={50} max={100} {...set('spo2')} /></label>
        </div>
        <small>Cần ít nhất một chỉ số. Thiếu PEF nền thì sàng lọc dựa trên triệu chứng và SpO2.</small>
      </fieldset>

      <fieldset className="doctor-step-card">
        <legend className="sr-only">3. Ngưỡng sàng lọc (trong khoảng cho phép của bộ quy tắc)</legend>
        <div className="doctor-step-header">
          <span className="doctor-step-num" aria-hidden="true">3</span>
          <Sliders size={16} className="doctor-step-svg" aria-hidden="true" />
          <h3>Ngưỡng sàng lọc (trong khoảng cho phép của bộ quy tắc)</h3>
        </div>
        <div className="doctor-grid four">
          <label>PEF đỏ dưới (% nền)<input type="number" min={40} max={70} {...set('pefRed')} /></label>
          <label>PEF vàng dưới (% nền)<input type="number" min={70} max={90} {...set('pefYellow')} /></label>
          <label>SpO2 đỏ dưới (%)<input type="number" min={88} max={94} {...set('spo2Red')} /></label>
          <label>SpO2 vàng dưới (%)<input type="number" min={92} max={96} {...set('spo2Yellow')} /></label>
        </div>
      </fieldset>

      <fieldset className="doctor-step-card">
        <legend className="sr-only">4. Thuốc</legend>
        <div className="doctor-step-header">
          <span className="doctor-step-num" aria-hidden="true">4</span>
          <Pill size={16} className="doctor-step-svg" aria-hidden="true" />
          <h3>Thuốc</h3>
        </div>
        <div className="doctor-med-list">
          {f.meds.map((m, i) => (
            <div className="doctor-med" key={i}>
              <input aria-label="Tên thuốc" placeholder="Tên thuốc" value={m.ten} onChange={e => setMed(i, 'ten', e.target.value)} />
              <input aria-label="Liều" placeholder="Liều" value={m.lieu} onChange={e => setMed(i, 'lieu', e.target.value)} />
              <select aria-label="Cách dùng" value={m.cach_dung} onChange={e => setMed(i, 'cach_dung', e.target.value)}>
                <option value="theo_lich">Duy trì theo giờ</option>
                <option value="khi_can">Cắt cơn khi cần</option>
              </select>
              {m.cach_dung === 'theo_lich'
                ? <input aria-label="Giờ dùng" placeholder="08:00, 20:00" value={m.gio} onChange={e => setMed(i, 'gio', e.target.value)} />
                : <input aria-label="Điều kiện dùng" placeholder="Khi khó thở" value={m.dieu_kien} onChange={e => setMed(i, 'dieu_kien', e.target.value)} />}
              <button
                type="button"
                className="doctor-med-remove"
                onClick={() => setF(p => ({ ...p, meds: p.meds.filter((_, j) => j !== i) }))}
                aria-label="Xóa thuốc"
              >
                <Trash2 size={15} aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
        <button type="button" className="doctor-link" onClick={() => setF(p => ({ ...p, meds: [...p.meds, { ...EMPTY_MED }] }))}>
          <Plus size={15} aria-hidden="true" />
          <span>Thêm thuốc</span>
        </button>
        <small>Cần ít nhất một thuốc cắt cơn: tên thuốc này được điền vào thông điệp khẩn cấp.</small>
      </fieldset>

      <fieldset className="doctor-step-card">
        <legend className="sr-only">5. Hướng dẫn vùng hành động và theo dõi</legend>
        <div className="doctor-step-header">
          <span className="doctor-step-num" aria-hidden="true">5</span>
          <ClipboardCheck size={16} className="doctor-step-svg" aria-hidden="true" />
          <h3>Hướng dẫn vùng hành động và theo dõi</h3>
        </div>
        <div className="doctor-zone-inputs">
          <label className="doctor-zone-field green">
            <span>Vùng xanh</span>
            <textarea rows={2} {...set('green')} />
          </label>
          <label className="doctor-zone-field yellow">
            <span>Vùng vàng</span>
            <textarea rows={2} {...set('yellow')} />
          </label>
          <label className="doctor-zone-field red">
            <span>Vùng đỏ</span>
            <textarea rows={2} required {...set('red')} />
          </label>
        </div>
        <div className="doctor-grid">
          <label>Giờ nhắc check-in hằng ngày<input type="time" {...set('followTime')} required /></label>
        </div>
        <label>Dặn dò khác (mỗi dòng một ý)<textarea rows={2} {...set('other')} /></label>
      </fieldset>

      <fieldset className="doctor-step-card">
        <legend className="sr-only">6. Tài khoản bệnh nhân</legend>
        <div className="doctor-step-header">
          <span className="doctor-step-num" aria-hidden="true">6</span>
          <KeyRound size={16} className="doctor-step-svg" aria-hidden="true" />
          <h3>Tài khoản bệnh nhân</h3>
        </div>
        <div className="doctor-grid">
          <label>
            Tên đăng nhập cấp cho bệnh nhân
            <input {...set('username')} pattern="[a-zA-Z0-9_.\-]{3,100}" placeholder="bỏ trống nếu đã có tài khoản" />
          </label>
        </div>
        <small>Nếu nhập tên đăng nhập mới, hệ thống tự sinh mật khẩu tạm hiển thị một lần sau khi kích hoạt kế hoạch.</small>
      </fieldset>

      {error && <p className="doctor-error" role="alert">{error}</p>}
      <div className="doctor-submit-bar">
        <span className="doctor-submit-hint">Kế hoạch có hiệu lực ngay sau khi bấm kích hoạt.</span>
        <button className="doctor-primary-btn" disabled={busy}>
          {busy ? 'Đang xử lý…' : 'Xuất viện & kích hoạt kế hoạch'}
        </button>
      </div>
    </form>
  );
}

function EpisodeActions({ ep, onChanged }) {
  const [mode, setMode] = useState(null); // 'extend' | 'end'
  const [date, setDate] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (ep.trang_thai !== 'dang_theo_doi') return null;
  const submit = async e => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (mode === 'extend') await extendEpisode(ep.ma, date, reason);
      else await endEpisode(ep.ma, reason);
      setMode(null);
      setReason('');
      onChanged(mode === 'extend' ? 'Đã gia hạn đợt theo dõi.' : 'Đã kết thúc đợt theo dõi. Kết thúc theo dõi không có nghĩa là ngừng thuốc.');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  if (!mode) {
    return (
      <div className="doctor-row-actions">
        <button type="button" onClick={() => setMode('extend')}>Gia hạn</button>
        <button type="button" onClick={() => setMode('end')}>Kết thúc đợt</button>
      </div>
    );
  }
  return (
    <form className="doctor-row-form" onSubmit={submit}>
      {mode === 'extend' && (
        <label>Đến ngày
          <input type="date" required value={date} min={ep.ket_thuc_du_kien || undefined} onChange={e => setDate(e.target.value)} />
        </label>
      )}
      <label>Lý do
        <input required value={reason} onChange={e => setReason(e.target.value)}
               placeholder={mode === 'extend' ? 'VD: PEF chưa ổn định' : 'VD: ổn định sau tái khám'} />
      </label>
      {mode === 'end' && <small>Hồ sơ còn mở sẽ được đóng và các nhắc nhở chưa gửi sẽ bị hủy.</small>}
      {error && <p className="doctor-error" role="alert">{error}</p>}
      <div className="doctor-row-actions">
        <button className="doctor-row-confirm" disabled={busy}>
          {busy ? 'Đang lưu…' : mode === 'extend' ? 'Xác nhận gia hạn' : 'Xác nhận kết thúc'}
        </button>
        <button type="button" onClick={() => setMode(null)} disabled={busy}>Hủy</button>
      </div>
    </form>
  );
}

function MyEpisodes({ reloadKey }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const load = () => getMyEpisodes().then(setRows).catch(err => setError(errorMessage(err)));
  useEffect(() => { load(); }, [reloadKey]);
  if (error) return <p className="doctor-error" role="alert">{error}</p>;
  if (!rows) return <p className="doctor-empty-state">Đang tải…</p>;
  if (!rows.length) return <p className="doctor-empty-state">Chưa có bệnh nhân nào.</p>;
  const statusMeta = {
    nhap: { label: 'Nháp', cls: 'draft' },
    dang_theo_doi: { label: 'Đang theo dõi', cls: 'active' },
    da_ket_thuc: { label: 'Đã kết thúc', cls: 'ended' },
  };
  const changed = text => { setNotice(text); load(); };
  return (
    <section className="doctor-panel-card" aria-label="Bệnh nhân tôi phụ trách">
      <div className="doctor-panel-header">
        <div>
          <h3>Bệnh nhân tôi phụ trách</h3>
          <p>Danh sách các đợt theo dõi sau xuất viện và thao tác gia hạn hoặc kết thúc.</p>
        </div>
        <span className="doctor-count-pill">{rows.length} đợt theo dõi</span>
      </div>
      {notice && <p className="doctor-notice-ok" role="status">{notice}</p>}
      <div className="doctor-table-wrap">
        <table className="doctor-table">
          <thead>
            <tr>
              <th>Bệnh nhân</th>
              <th>Mã</th>
              <th>Trạng thái</th>
              <th>Bắt đầu</th>
              <th>Đến</th>
              <th>Tài khoản</th>
              <th>Thao tác</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => {
              const st = statusMeta[r.trang_thai] || { label: r.trang_thai, cls: 'draft' };
              return (
                <tr key={r.ma}>
                  <td className="doctor-td-name">{r.benh_nhan?.ho_ten}</td>
                  <td><code className="doctor-code">{r.benh_nhan?.ma_benh_nhan}</code></td>
                  <td><span className={`doctor-status-badge ${st.cls}`}>{st.label}</span></td>
                  <td className="doctor-td-mono">{r.bat_dau_luc ? new Date(r.bat_dau_luc).toLocaleDateString('vi-VN') : '-'}</td>
                  <td className="doctor-td-mono">{r.ket_thuc_du_kien ? new Date(r.ket_thuc_du_kien).toLocaleDateString('vi-VN') : '-'}</td>
                  <td>
                    <span className={`doctor-account-badge ${r.benh_nhan?.co_tai_khoan ? 'has' : 'none'}`}>
                      {r.benh_nhan?.co_tai_khoan ? 'Có' : 'Chưa'}
                    </span>
                  </td>
                  <td><EpisodeActions ep={r} onChanged={changed} /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function PendingCases() {
  const [cases, setCases] = useState(null);
  const [names, setNames] = useState({});
  const [notes, setNotes] = useState({});
  const [msg, setMsg] = useState(null);
  const load = () => Promise.all([getDoctorCases(), getMyEpisodes()])
    .then(([cs, eps]) => {
      setNames(Object.fromEntries(eps.map(e => [e.ma, `${e.benh_nhan?.ho_ten || ''} (${e.benh_nhan?.ma_benh_nhan || ''})`])));
      setCases(cs);
    })
    .catch(err => setMsg({ text: errorMessage(err), error: true }));
  useEffect(() => { load(); }, []);
  const decide = async id => {
    try {
      await decideCase(id, notes[id]);
      setMsg({ text: 'Đã gửi quyết định cho điều dưỡng.' });
      load();
    } catch (err) {
      setMsg({ text: errorMessage(err), error: true });
    }
  };
  if (!cases) return <p className="doctor-empty-state">Đang tải…</p>;
  const priorityMeta = {
    KHAN: { label: 'Ưu tiên khẩn', cls: 'urgent' },
    CAO: { label: 'Ưu tiên cao', cls: 'high' },
    THUONG: { label: 'Ưu tiên thường', cls: 'normal' },
  };
  return (
    <section className="doctor-panel-card" aria-label="Hồ sơ chờ quyết định">
      <div className="doctor-panel-header">
        <div>
          <h3>Hồ sơ chờ quyết định</h3>
          <p>Các ca điều dưỡng chuyển lên để bác sĩ cho chỉ định xử trí.</p>
        </div>
        <span className="doctor-count-pill">{cases.length} hồ sơ</span>
      </div>
      {msg && <p className={msg.error ? 'doctor-error' : 'doctor-notice-ok'} role="status">{msg.text}</p>}
      {!cases.length && <p className="doctor-empty-inline">Không có hồ sơ nào chờ bác sĩ.</p>}
      <div className="doctor-cases">
        {cases.map(c => {
          const pri = priorityMeta[c.uu_tien] || { label: c.uu_tien, cls: 'normal' };
          const inputId = `decision-input-${c.id}`;
          return (
            <article key={c.id} className="doctor-case-card">
              <div className="doctor-case-top">
                <div className="doctor-case-title">
                  <strong>{names[c.ma_dot] || 'Bệnh nhân'}</strong>
                  <span className="doctor-case-type">{c.loai_label}</span>
                </div>
                <span className={`doctor-priority-badge ${pri.cls}`}>{pri.label}</span>
              </div>
              <p className="doctor-case-note">
                {c.huong_dan_tiep_theo || 'Điều dưỡng chuyển lên, chưa ghi hướng dẫn.'}
              </p>
              <div className="doctor-case-decision">
                <label htmlFor={inputId} className="doctor-case-label">Quyết định</label>
                <div className="doctor-case-input-row">
                  <input
                    id={inputId}
                    placeholder="Nhập quyết định hoặc chỉ định điều trị cho điều dưỡng"
                    value={notes[c.id] || ''}
                    onChange={e => setNotes(p => ({ ...p, [c.id]: e.target.value }))}
                  />
                  <button
                    type="button"
                    className="doctor-primary-btn"
                    disabled={!notes[c.id]?.trim()}
                    onClick={() => decide(c.id)}
                  >
                    Gửi quyết định
                  </button>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}

export default function DoctorPortal({ user, onLogout }) {
  const [tab, setTab] = useState('discharge');
  const [reloadKey, setReloadKey] = useState(0);
  return (
    <div className="doctor-shell">
      <header className="doctor-topbar">
        <div className="doctor-topbar-inner">
          <div className="doctor-brand">
            <span className="doctor-brand-avatar" aria-hidden="true">
              <img src="/pictures/hopi-mascot-clean.png" alt="" width="30" height="30" />
            </span>
            <div>
              <div className="doctor-brand-line">
                <h2>Cổng bác sĩ</h2>
                <span className="doctor-role-pill">Bác sĩ điều trị</span>
              </div>
              <p>AfterCare AI • Quản lý xuất viện &amp; chỉ định lâm sàng</p>
            </div>
          </div>

          <div className="doctor-user-area">
            <div className="doctor-user-pill">
              <span className="doctor-user-avatar" aria-hidden="true">{getInitials(user.full_name)}</span>
              <div className="doctor-user-meta">
                <span className="doctor-user-name">{user.full_name}</span>
                <span className="doctor-user-sub">Bác sĩ phụ trách</span>
              </div>
            </div>
            <button type="button" className="doctor-logout" onClick={onLogout}>
              <LogOut size={15} aria-hidden="true" />
              <span>Đăng xuất</span>
            </button>
          </div>
        </div>
      </header>

      <main className="doctor-portal">
        <nav className="doctor-tab-switcher" role="tablist" aria-label="Chức năng bác sĩ">
          {TABS.map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              className={`doctor-tab-btn ${tab === id ? 'active' : ''}`}
              onClick={() => setTab(id)}
            >
              <Icon size={15} aria-hidden="true" />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        {tab === 'discharge' && <DischargeForm onDone={() => setReloadKey(k => k + 1)} />}
        {tab === 'episodes' && <MyEpisodes reloadKey={reloadKey} />}
        {tab === 'cases' && <PendingCases />}
      </main>
    </div>
  );
}
