import React, { useState } from 'react';
import { errorMessage, resetDemoData } from '../../services/api';
import { showConfirm, showNotice } from '../../utils/dialog';

// Đặt lại dữ liệu demo (trang quản trị, chỉ khi DEMO_MODE). Logic ở backend/src/workers/demo_data.py.
const SCENARIO = [
  ['Trần Thị Mai', '9 ngày vùng xanh, hôm nay chưa check-in (để check-in trực tiếp).'],
  ['Lê Hoàng Long', 'Vùng xanh, thiếu check-in 3 ngày trước, hôm nay chưa check-in.'],
  ['Nguyễn Văn An', 'Vàng từ sáng hôm qua, sáng nay vẫn vàng: nâng lên Đỏ, hồ sơ khẩn chờ nhận.'],
  ['Đỗ Thị Hoa', 'Xanh tới hôm qua, sáng nay PEF dưới 60% và SpO₂ 89%: hồ sơ khẩn chờ nhận.'],
  ['Vũ Đức Nam', 'Bỏ check-in 3 ngày gần nhất: hồ sơ yêu cầu liên hệ.'],
];

const CONFIRM = {
  title: 'Đặt lại dữ liệu demo?',
  message: 'Toàn bộ check-in, hồ sơ, tin nhắn chat, thông báo và các tài khoản tạo thêm sẽ bị xoá, rồi tạo lại dữ liệu mẫu. Đồng hồ demo về giờ thật. Kho tài liệu không bị ảnh hưởng.',
  confirmLabel: 'Đặt lại', tone: 'danger',
};

// Nút gọn cho thanh bên (bệnh nhân, bác sĩ...): đặt lại xong thì tải lại trang.
export function DemoResetButton({ className = 'ui-btn ui-btn-ghost' }) {
  const [busy, setBusy] = useState(false);
  const run = async () => {
    if (!(await showConfirm(CONFIRM))) return;
    setBusy(true);
    try {
      await resetDemoData();
      window.location.reload();
    } catch (err) {
      setBusy(false);
      showNotice({ title: 'Không đặt lại được', message: errorMessage(err), tone: 'danger' });
    }
  };
  return (
    <button type="button" className={className} disabled={busy} onClick={run}>
      {busy ? 'Đang đặt lại…' : 'Đặt lại dữ liệu demo'}
    </button>
  );
}

export default function DemoReset({ onDone }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const reset = async () => {
    const ok = await showConfirm(CONFIRM);
    if (!ok) return;
    setBusy(true); setMsg(''); setError('');
    try {
      const r = await resetDemoData();
      setMsg(`Đã đặt lại: ${r.counts.observations} lần check-in, ${r.counts.medication_logs} lần dùng thuốc, ${r.counts.care_cases} hồ sơ.`);
      onDone?.();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="ui-section" aria-label="Dữ liệu demo">
      <div className="ui-section-head">
        <h3 className="ui-section-title">Dữ liệu demo</h3>
      </div>
      <p className="ui-muted">Đưa hệ thống về trạng thái mẫu, có sẵn lịch sử 9 ngày:</p>
      <ul className="ui-list">
        {SCENARIO.map(([name, desc]) => (
          <li key={name} className="ui-list-row"><span><strong>{name}</strong>: {desc}</span></li>
        ))}
      </ul>
      <div>
        <button type="button" className="ui-btn ui-btn-danger" disabled={busy} onClick={reset}>
          {busy ? 'Đang đặt lại…' : 'Đặt lại dữ liệu demo'}
        </button>
      </div>
      {msg && <p className="ui-callout ui-callout-ok" role="status">{msg}</p>}
      {error && <p className="ui-callout ui-callout-danger" role="alert">{error}</p>}
    </section>
  );
}
