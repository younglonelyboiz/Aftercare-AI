import { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import {
  cancelFollowUp, decideCase, dischargePatient, endEpisode, errorMessage, extendEpisode, formatVisit, getDoctorCases,
  getMyEpisodes, getPatientRecords, setFollowUp,
} from '../../services/api';
import './doctor.css';
import '../../styles/p052.css';
import CaseChat from '../Common/CaseChat';
import { fmtDate } from '../../utils/format';

const plusDays = n => new Date(Date.now() + n * 86400000).toLocaleDateString('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' });

// Bác sĩ chỉ làm 2 việc trong phạm vi demo:
// 1) Xuất viện: chốt chỉ số nền, ngưỡng, thuốc, hướng dẫn vùng -> kế hoạch có hiệu lực ngay, cấp tài khoản bệnh nhân.
// 2) Quyết định hồ sơ điều dưỡng chuyển lên (CHO_BAC_SI).
const TABS = [
  { id: 'discharge', label: 'Xuất viện' },
  { id: 'episodes', label: 'Bệnh nhân tôi phụ trách' },
  { id: 'cases', label: 'Hồ sơ chờ quyết định' },
];


const slug = text => text.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/gi, 'd')
  .toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '') || 'thuoc';

const today = () => plusDays(0);
// tu_ngay mặc định hôm nay; den_ngay để trống = dùng suốt đợt (đợt thuốc ngắn như Prednisolone 5 ngày thì ghi ngày kết thúc).
const EMPTY_MED = () => ({ ten: '', lieu: '', cach_dung: 'theo_lich', gio: '08:00, 20:00', dieu_kien: '', tu_ngay: today(), den_ngay: '' });

const initialForm = () => ({
  mode: 'new',
  patientId: '',
  code: '', fullName: '', dob: '', phone: '',
  endDate: plusDays(30),
  visitAt: '', visitPlace: '', visitNote: '',
  pef: '', spo2: '',
  pefRed: 60, pefYellow: 80, spo2Red: 90, spo2Yellow: 95,
  meds: [
    { ...EMPTY_MED(), ten: 'Symbicort 160/4.5mcg', lieu: '2 nhát' },
    { ...EMPTY_MED(), ten: 'Montelukast 10mg', lieu: '1 viên uống', gio: '21:00' },
    { ...EMPTY_MED(), ten: 'Ventolin 100mcg', lieu: '2 nhát', cach_dung: 'khi_can', gio: '', dieu_kien: 'Khi khó thở, ho, khò khè' },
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
    const han = { tu_ngay: m.tu_ngay || null, den_ngay: m.den_ngay || null };
    return m.cach_dung === 'theo_lich'
      ? { med_key: key, ten: m.ten.trim(), lieu: m.lieu.trim() || '-', cach_dung: 'theo_lich',
          gio: m.gio.split(',').map(g => g.trim()).filter(Boolean), ...han }
      : { med_key: key, ten: m.ten.trim(), lieu: m.lieu.trim() || '-', cach_dung: 'khi_can',
          dieu_kien: m.dieu_kien.trim() || null, ...han };
  });
  return {
    ...(f.mode === 'new'
      ? { benh_nhan_moi: { ma_benh_nhan: f.code.trim(), ho_ten: f.fullName.trim(), ngay_sinh: f.dob || null,
                           so_dien_thoai: f.phone.trim() || null } }
      : { ma_benh_nhan: f.patientId }),
    ket_thuc_du_kien: f.endDate || null,
    tai_kham: f.visitAt
      ? { tai_kham_luc: f.visitAt, noi_tai_kham: f.visitPlace.trim() || null, ghi_chu: f.visitNote.trim() || null }
      : null,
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
        <h3 className="ui-section-title-lg">Đã xuất viện và kích hoạt kế hoạch</h3>
        <p className="ui-muted">
          Đợt theo dõi đang hoạt động đến {result.episode.ket_thuc_du_kien || 'khi bác sĩ kết thúc'}.
          Kế hoạch phiên bản {result.plan.phien_ban} đã duyệt.
        </p>
        {result.tai_khoan ? (
          <div className="doctor-credentials">
            <p>Đưa thông tin đăng nhập cho bệnh nhân (mật khẩu tạm chỉ hiện <strong>một lần</strong>):</p>
            <dl className="ui-kv">
              <dt>Tên đăng nhập</dt><dd><code className="ui-mono">{result.tai_khoan.ten_dang_nhap}</code></dd>
              <dt>Mật khẩu tạm</dt><dd><code className="ui-mono">{result.tai_khoan.mat_khau_tam}</code></dd>
            </dl>
          </div>
        ) : <p className="ui-muted">Bệnh nhân dùng tài khoản đã có.</p>}
        <div>
          <button type="button" className="ui-btn ui-btn-primary" onClick={() => setResult(null)}>
            Xuất viện bệnh nhân khác
          </button>
        </div>
      </section>
    );
  }

  const zones = [
    { key: 'green', label: 'Vùng xanh', cls: 'ui-status-ok', tag: 'Ổn định' },
    { key: 'yellow', label: 'Vùng vàng', cls: 'ui-status-warn', tag: 'Cần chú ý' },
    { key: 'red', label: 'Vùng đỏ', cls: 'ui-status-danger', tag: 'Khẩn cấp' },
  ];

  return (
    <form className="doctor-form" onSubmit={submit}>
      <fieldset className="ui-section">
        <legend className="ui-section-title">1. Bệnh nhân</legend>
        <div className="doctor-mode">
          <label className="ui-choice">
            <input type="radio" checked={f.mode === 'new'} onChange={() => setF(p => ({ ...p, mode: 'new' }))} />
            <span>Hồ sơ mới</span>
          </label>
          <label className="ui-choice">
            <input type="radio" checked={f.mode === 'existing'} onChange={() => setF(p => ({ ...p, mode: 'existing' }))} />
            <span>Hồ sơ đã có (không có đợt đang mở)</span>
          </label>
        </div>
        {f.mode === 'new' ? (
          <div className="ui-form-grid">
            <label className="ui-field"><span className="ui-label">Mã bệnh nhân</span><input className="ui-input" {...set('code')} required maxLength={50} /></label>
            <label className="ui-field"><span className="ui-label">Họ và tên</span><input className="ui-input" {...set('fullName')} required maxLength={200} /></label>
            <label className="ui-field"><span className="ui-label">Ngày sinh</span><input className="ui-input" type="date" {...set('dob')} /></label>
            <label className="ui-field"><span className="ui-label">Số điện thoại</span><input className="ui-input" {...set('phone')} maxLength={20} /></label>
          </div>
        ) : (
          <label className="ui-field"><span className="ui-label">Hồ sơ</span>
            <select className="ui-select" {...set('patientId')} required>
              <option value="">Chọn hồ sơ</option>
              {free.map(r => <option key={r.id} value={r.id}>{r.full_name} ({r.code})</option>)}
            </select>
          </label>
        )}
        <div className="ui-form-grid">
          <label className="ui-field"><span className="ui-label">Theo dõi đến ngày</span><input className="ui-input" type="date" {...set('endDate')} /></label>
          <label className="ui-field"><span className="ui-label">Hẹn tái khám (tùy chọn)</span><input className="ui-input" type="datetime-local" {...set('visitAt')} /></label>
          <label className="ui-field"><span className="ui-label">Nơi tái khám</span><input className="ui-input" {...set('visitPlace')} placeholder="VD: Phòng khám Hô hấp, tầng 2" /></label>
          <label className="ui-field"><span className="ui-label">Dặn khi đi tái khám</span><input className="ui-input" {...set('visitNote')} placeholder="VD: Mang theo sổ PEF và thuốc đang dùng" /></label>
        </div>
        <p className="ui-help">Có lịch hẹn thì bệnh nhân được nhắc trước 3 ngày, 1 ngày và 2 giờ.</p>
      </fieldset>

      <fieldset className="ui-section">
        <legend className="ui-section-title">2. Chỉ số nền lúc xuất viện (giấy ra viện)</legend>
        <div className="ui-form-grid">
          <label className="ui-field"><span className="ui-label">PEF tốt nhất (L/phút)</span><input className="ui-input" type="number" min={50} max={900} {...set('pef')} /></label>
          <label className="ui-field"><span className="ui-label">SpO2 nền (%)</span><input className="ui-input" type="number" min={50} max={100} {...set('spo2')} /></label>
        </div>
        <p className="ui-help">Cần ít nhất một chỉ số. Thiếu PEF nền thì sàng lọc dựa trên triệu chứng và SpO2.</p>
      </fieldset>

      <fieldset className="ui-section">
        <legend className="ui-section-title">3. Ngưỡng sàng lọc (trong khoảng cho phép của bộ quy tắc)</legend>
        <div className="ui-form-grid">
          <label className="ui-field"><span className="ui-label">PEF đỏ dưới (% nền)</span><input className="ui-input" type="number" min={40} max={70} {...set('pefRed')} /></label>
          <label className="ui-field"><span className="ui-label">PEF vàng dưới (% nền)</span><input className="ui-input" type="number" min={70} max={90} {...set('pefYellow')} /></label>
          <label className="ui-field"><span className="ui-label">SpO2 đỏ dưới (%)</span><input className="ui-input" type="number" min={88} max={94} {...set('spo2Red')} /></label>
          <label className="ui-field"><span className="ui-label">SpO2 vàng dưới (%)</span><input className="ui-input" type="number" min={92} max={96} {...set('spo2Yellow')} /></label>
        </div>
      </fieldset>

      <fieldset className="ui-section">
        <legend className="ui-section-title">4. Thuốc</legend>
        <div className="doctor-med-list">
          <div className="doctor-med doctor-med-head" aria-hidden="true">
            <span className="ui-label">Tên thuốc</span>
            <span className="ui-label">Liều</span>
            <span className="ui-label">Cách dùng</span>
            <span className="ui-label">Giờ/ghi chú</span>
            <span className="ui-label">Từ ngày</span>
            <span className="ui-label">Đến ngày</span>
            <span />
          </div>
          {f.meds.map((m, i) => (
            <div className="doctor-med" key={i}>
              <input className="ui-input" aria-label="Tên thuốc" placeholder="Tên thuốc" value={m.ten} onChange={e => setMed(i, 'ten', e.target.value)} />
              <input className="ui-input" aria-label="Liều" placeholder="Liều" value={m.lieu} onChange={e => setMed(i, 'lieu', e.target.value)} />
              <select className="ui-select" aria-label="Cách dùng" value={m.cach_dung} onChange={e => setMed(i, 'cach_dung', e.target.value)}>
                <option value="theo_lich">Duy trì theo giờ</option>
                <option value="khi_can">Cắt cơn khi cần</option>
              </select>
              {m.cach_dung === 'theo_lich'
                ? <input className="ui-input" aria-label="Giờ dùng" placeholder="08:00, 20:00" value={m.gio} onChange={e => setMed(i, 'gio', e.target.value)} />
                : <input className="ui-input" aria-label="Điều kiện dùng" placeholder="Khi khó thở" value={m.dieu_kien} onChange={e => setMed(i, 'dieu_kien', e.target.value)} />}
              <input className="ui-input" type="date" aria-label="Dùng từ ngày" value={m.tu_ngay} onChange={e => setMed(i, 'tu_ngay', e.target.value)} />
              <input className="ui-input" type="date" aria-label="Dùng đến ngày" title="Để trống nếu dùng suốt đợt theo dõi"
                     min={m.tu_ngay || undefined} value={m.den_ngay} onChange={e => setMed(i, 'den_ngay', e.target.value)} />
              <button
                type="button"
                className="ui-btn ui-btn-ghost ui-btn-icon"
                onClick={() => setF(p => ({ ...p, meds: p.meds.filter((_, j) => j !== i) }))}
                aria-label="Xóa thuốc"
              >
                <Trash2 size={16} aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
        <div>
          <button type="button" className="ui-btn ui-btn-sm" onClick={() => setF(p => ({ ...p, meds: [...p.meds, EMPTY_MED()] }))}>
            <Plus size={14} aria-hidden="true" />
            <span>Thêm thuốc</span>
          </button>
        </div>
        <p className="ui-help">Cần ít nhất một thuốc cắt cơn: tên thuốc này được điền vào thông điệp khẩn cấp.
          Để trống "Đến ngày" nếu thuốc dùng suốt đợt; thuốc đợt ngắn (ví dụ Prednisolone 5 ngày) thì ghi ngày kết thúc để hệ thống ngừng nhắc.</p>
      </fieldset>

      <fieldset className="ui-section">
        <legend className="ui-section-title">5. Hướng dẫn vùng hành động và theo dõi</legend>
        {zones.map(z => (
          <label className="ui-field" key={z.key}>
            <span className="ui-label doctor-zone-label">{z.label} <span className={`ui-status ${z.cls}`}>{z.tag}</span></span>
            <textarea className="ui-textarea" rows={2} required={z.key === 'red'} {...set(z.key)} />
          </label>
        ))}
        <div className="ui-form-grid">
          <label className="ui-field"><span className="ui-label">Giờ nhắc check-in hằng ngày</span><input className="ui-input" type="time" {...set('followTime')} required /></label>
        </div>
        <label className="ui-field"><span className="ui-label">Dặn dò khác (mỗi dòng một ý)</span><textarea className="ui-textarea" rows={2} {...set('other')} /></label>
      </fieldset>

      <fieldset className="ui-section">
        <legend className="ui-section-title">6. Tài khoản bệnh nhân</legend>
        <div className="ui-form-grid">
          <label className="ui-field">
            <span className="ui-label">Tên đăng nhập cấp cho bệnh nhân</span>
            <input className="ui-input" {...set('username')} pattern="[a-zA-Z0-9_.\-]{3,100}" placeholder="bỏ trống nếu đã có tài khoản" />
          </label>
        </div>
        <p className="ui-help">Nếu nhập tên đăng nhập mới, hệ thống tự sinh mật khẩu tạm hiển thị một lần sau khi kích hoạt kế hoạch.</p>
      </fieldset>

      {error && <p className="ui-error" role="alert">{error}</p>}
      <div className="doctor-submit-bar">
        <span className="ui-help">Kế hoạch có hiệu lực ngay sau khi bấm kích hoạt.</span>
        <button className="ui-btn ui-btn-primary" disabled={busy}>
          {busy ? 'Đang xử lý…' : 'Xuất viện & kích hoạt kế hoạch'}
        </button>
      </div>
    </form>
  );
}

function EpisodeActions({ ep, onChanged }) {
  const [mode, setMode] = useState(null); // 'extend' | 'end' | 'visit' | 'cancel_visit'
  const [date, setDate] = useState('');
  const [visit, setVisit] = useState({ at: '', place: '', note: '' });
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
      else if (mode === 'visit') await setFollowUp(ep.ma, { taiKhamLuc: visit.at, noiTaiKham: visit.place.trim(), ghiChu: visit.note.trim(), lyDo: reason.trim() });
      else if (mode === 'cancel_visit') await cancelFollowUp(ep.ma, reason);
      else await endEpisode(ep.ma, reason);
      setMode(null);
      setReason('');
      onChanged({
        extend: 'Đã gia hạn đợt theo dõi.',
        visit: 'Đã lưu lịch tái khám. Bệnh nhân sẽ được nhắc trước 3 ngày, 1 ngày và 2 giờ.',
        cancel_visit: 'Đã hủy lịch tái khám và các nhắc chưa gửi.',
        end: 'Đã kết thúc đợt theo dõi. Kết thúc theo dõi không có nghĩa là ngừng thuốc.',
      }[mode]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const openVisit = () => {
    // datetime-local cần "YYYY-MM-DDTHH:MM" theo giờ VN
    const cur = ep.tai_kham_luc
      ? new Date(new Date(ep.tai_kham_luc).getTime() + 7 * 3600000).toISOString().slice(0, 16) : '';
    setVisit({ at: cur, place: ep.noi_tai_kham || '', note: ep.ghi_chu_tai_kham || '' });
    setMode('visit');
  };
  const needReason = mode !== 'visit' || Boolean(ep.tai_kham_luc);
  if (!mode) {
    return (
      <div className="doctor-row-actions">
        <button type="button" className="ui-btn ui-btn-sm" onClick={openVisit}>{ep.tai_kham_luc ? 'Đổi lịch tái khám' : 'Hẹn tái khám'}</button>
        {ep.tai_kham_luc && <button type="button" className="ui-btn ui-btn-sm" onClick={() => setMode('cancel_visit')}>Hủy lịch</button>}
        <button type="button" className="ui-btn ui-btn-sm" onClick={() => setMode('extend')}>Gia hạn</button>
        <button type="button" className="ui-btn ui-btn-sm" onClick={() => setMode('end')}>Kết thúc đợt</button>
      </div>
    );
  }
  return (
    <form className="doctor-row-form" onSubmit={submit}>
      {mode === 'extend' && (
        <label className="ui-field"><span className="ui-label">Đến ngày</span>
          <input className="ui-input" type="date" required value={date} min={ep.ket_thuc_du_kien || undefined} onChange={e => setDate(e.target.value)} />
        </label>
      )}
      {mode === 'visit' && (
        <>
          <label className="ui-field"><span className="ui-label">Thời gian tái khám</span>
            <input className="ui-input" type="datetime-local" required value={visit.at} onChange={e => setVisit(v => ({ ...v, at: e.target.value }))} />
          </label>
          <label className="ui-field"><span className="ui-label">Nơi khám</span>
            <input className="ui-input" value={visit.place} onChange={e => setVisit(v => ({ ...v, place: e.target.value }))} placeholder="VD: Phòng khám Hô hấp" />
          </label>
          <label className="ui-field"><span className="ui-label">Dặn dò</span>
            <input className="ui-input" value={visit.note} onChange={e => setVisit(v => ({ ...v, note: e.target.value }))} placeholder="VD: Mang theo sổ PEF" />
          </label>
        </>
      )}
      {needReason && (
        <label className="ui-field"><span className="ui-label">Lý do</span>
          <input className="ui-input" required value={reason} onChange={e => setReason(e.target.value)}
                 placeholder={{ extend: 'VD: PEF chưa ổn định', visit: 'VD: Bệnh nhân xin đổi ngày', cancel_visit: 'VD: Đã khám sớm', end: 'VD: ổn định sau tái khám' }[mode]} />
        </label>
      )}
      {mode === 'end' && <p className="ui-help">Hồ sơ còn mở sẽ được đóng và các nhắc nhở chưa gửi sẽ bị hủy.</p>}
      {error && <p className="ui-error" role="alert">{error}</p>}
      <div className="doctor-row-actions">
        <button className="ui-btn ui-btn-sm ui-btn-primary" disabled={busy}>
          {busy ? 'Đang lưu…' : { extend: 'Xác nhận gia hạn', visit: 'Lưu lịch tái khám', cancel_visit: 'Xác nhận hủy lịch', end: 'Xác nhận kết thúc' }[mode]}
        </button>
        <button type="button" className="ui-btn ui-btn-sm" onClick={() => setMode(null)} disabled={busy}>Hủy</button>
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
  if (error) return <p className="ui-error" role="alert">{error}</p>;
  if (!rows) return <p className="ui-empty">Đang tải…</p>;
  if (!rows.length) return <p className="ui-empty">Chưa có bệnh nhân nào.</p>;
  const statusMeta = {
    nhap: { label: 'Nháp', cls: '' },
    dang_theo_doi: { label: 'Đang theo dõi', cls: 'ui-status-ok' },
    da_ket_thuc: { label: 'Đã kết thúc', cls: '' },
  };
  const changed = text => { setNotice(text); load(); };
  return (
    <section aria-label="Bệnh nhân tôi phụ trách">
      <div className="doctor-panel-head">
        <h3 className="ui-section-title-lg">Bệnh nhân tôi phụ trách</h3>
        <span className="ui-small ui-muted">{rows.length} đợt theo dõi</span>
      </div>
      {notice && <p className="ui-callout ui-callout-ok" role="status">{notice}</p>}
      <div className="ui-table-wrap">
        <table className="ui-table doctor-table">
          <thead>
            <tr>
              <th>Bệnh nhân</th>
              <th>Mã</th>
              <th>Trạng thái</th>
              <th>Bắt đầu</th>
              <th>Đến</th>
              <th>Tái khám</th>
              <th>Tài khoản</th>
              <th>Thao tác</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => {
              const st = statusMeta[r.trang_thai] || { label: r.trang_thai, cls: '' };
              return (
                <tr key={r.ma}>
                  <td><strong>{r.benh_nhan?.ho_ten}</strong></td>
                  <td><code className="ui-mono">{r.benh_nhan?.ma_benh_nhan}</code></td>
                  <td><span className={`ui-status ${st.cls}`}>{st.label}</span></td>
                  <td>{fmtDate(r.bat_dau_luc)}</td>
                  <td>{fmtDate(r.ket_thuc_du_kien)}</td>
                  <td>{r.tai_kham_luc ? formatVisit(r.tai_kham_luc) : '—'}</td>
                  <td>{r.benh_nhan?.co_tai_khoan ? 'Có' : 'Chưa'}</td>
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
  if (!cases) return <p className="ui-empty">Đang tải…</p>;
  const priorityMeta = {
    KHAN: { label: 'Ưu tiên khẩn', cls: 'ui-status-danger' },
    CAO: { label: 'Ưu tiên cao', cls: 'ui-status-warn' },
    THUONG: { label: 'Ưu tiên thường', cls: '' },
  };
  return (
    <section aria-label="Hồ sơ chờ quyết định">
      <div className="doctor-panel-head">
        <h3 className="ui-section-title-lg">Hồ sơ chờ quyết định</h3>
        <span className="ui-small ui-muted">{cases.length} hồ sơ</span>
      </div>
      {msg && <p className={msg.error ? 'ui-error' : 'ui-callout ui-callout-ok'} role="status">{msg.text}</p>}
      {!cases.length && <p className="ui-empty">Không có hồ sơ nào chờ bác sĩ.</p>}
      <div className="ui-list">
        {cases.map(c => {
          const pri = priorityMeta[c.uu_tien] || { label: c.uu_tien, cls: '' };
          const inputId = `decision-input-${c.id}`;
          return (
            <article key={c.id} className="doctor-case">
              <div className="doctor-case-top">
                <strong>{names[c.ma_dot] || 'Bệnh nhân'}</strong>
                <span className="ui-muted">{c.loai_label}</span>
                <span className={`ui-status ${pri.cls}`}>{pri.label}</span>
              </div>
              <p>{c.huong_dan_tiep_theo || 'Điều dưỡng chuyển lên, chưa ghi hướng dẫn.'}</p>
              <CaseChat caseId={c.id} caseStatus={c.trang_thai} />
              <div className="ui-field">
                <label htmlFor={inputId} className="ui-label">Quyết định</label>
                <textarea
                  id={inputId}
                  className="ui-textarea"
                  rows={2}
                  placeholder="Nhập quyết định hoặc chỉ định điều trị cho điều dưỡng"
                  value={notes[c.id] || ''}
                  onChange={e => setNotes(p => ({ ...p, [c.id]: e.target.value }))}
                />
              </div>
              <div className="doctor-case-actions">
                <button
                  type="button"
                  className="ui-btn ui-btn-primary"
                  disabled={!notes[c.id]?.trim()}
                  onClick={() => decide(c.id)}
                >
                  Gửi quyết định
                </button>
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
      <header className="p052-header">
        <div className="p052-header-inner">
          <div className="p052-brand">
            <div className="p052-brand-line">
              <h1>AfterCare AI</h1>
              <span>Bác sĩ</span>
            </div>
          </div>
          <div className="p052-user-area">
            <span className="p052-user-name">{user.full_name}</span>
            <button type="button" className="ui-btn ui-btn-sm" onClick={onLogout}>Đăng xuất</button>
          </div>
        </div>
      </header>

      <main className="doctor-portal ui-page">
        <nav className="ui-tabs" role="tablist" aria-label="Chức năng bác sĩ">
          {TABS.map(({ id, label }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              className="ui-tab"
              onClick={() => setTab(id)}
            >
              {label}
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
