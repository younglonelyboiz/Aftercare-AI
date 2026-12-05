import React, { useEffect, useState } from 'react';
import { errorMessage, getDemoClock, setDemoClock } from '../../services/api';

// Đồng hồ demo (trang quản trị): đặt giờ giả cho toàn hệ thống để nhắc uống thuốc / check-in hiện ngay khi trình diễn.
// Backend chỉ bật khi DEMO_MODE; giờ giả mất khi khởi động lại backend. Không đổi giờ máy hay dữ liệu lâm sàng.
const fmt = new Intl.DateTimeFormat('vi-VN', {
  timeZone: 'Asia/Ho_Chi_Minh', weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric',
  hour: '2-digit', minute: '2-digit',
});
// 'YYYY-MM-DDTHH:MM' theo giờ Việt Nam, cho ô datetime-local
const toLocalInput = ms => new Date(ms + 7 * 3600e3).toISOString().slice(0, 16);

export default function DemoClock() {
  const [clock, setClock] = useState(null);
  const [tick, setTick] = useState(Date.now());
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    getDemoClock().then(setClock).catch(() => setError('Không đọc được đồng hồ demo. Backend cần bật DEMO_MODE.'));
    const t = setInterval(() => setTick(Date.now()), 15000);
    return () => clearInterval(t);
  }, []);

  const nowMs = clock ? tick + clock.offset_giay * 1000 : null;

  const run = async body => {
    setBusy(true); setMsg(''); setError('');
    try {
      const r = await setDemoClock(body);
      setClock(r); setTick(Date.now());
      setMsg(r.label === 'Đã về giờ thật' ? r.label
        : `${r.label}: ${fmt.format(new Date(r.now))}. Đã tạo ${r.created} nhắc nhở.`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const jump = e => {
    e.preventDefault();
    if (value) run({ at: `${value}:00+07:00` });
  };

  return (
    <section className="ui-section" aria-label="Đồng hồ demo">
      <div className="ui-section-head">
        <h3 className="ui-section-title">Đồng hồ demo</h3>
        {clock?.dang_gia && <span className="ui-status ui-status-info">Đang dùng giờ giả</span>}
      </div>
      <p className="ui-small ui-muted">
        Đặt giờ hệ thống giả để nhắc uống thuốc / check-in hiện ngay cho bệnh nhân. Chỉ tiến về sau,
        mất khi khởi động lại backend.
      </p>

      <dl className="ui-kv">
        <dt>Giờ hệ thống</dt>
        <dd className="ui-num">{nowMs ? fmt.format(new Date(nowMs)) : '—'}</dd>
      </dl>

      <form className="demo-clock-form" onSubmit={jump}>
        <div className="ui-field">
          <label className="ui-label" htmlFor="demo-clock-at">Nhảy tới</label>
          <input id="demo-clock-at" type="datetime-local" className="ui-input" value={value}
                 min={nowMs ? toLocalInput(nowMs) : undefined} onChange={e => setValue(e.target.value)} />
        </div>
        <button type="submit" className="ui-btn ui-btn-primary" disabled={busy || !value}>Nhảy tới giờ này</button>
        <button type="button" className="ui-btn" disabled={busy} onClick={() => run({ next: true })}>
          Tới giờ nhắc kế tiếp
        </button>
        {clock?.dang_gia && (
          <button type="button" className="ui-btn ui-btn-ghost" disabled={busy} onClick={() => run({ reset: true })}>
            Về giờ thật
          </button>
        )}
      </form>

      {msg && <p className="ui-callout ui-callout-ok" role="status">{msg}</p>}
      {error && <p className="ui-callout ui-callout-danger" role="alert">{error}</p>}
    </section>
  );
}
