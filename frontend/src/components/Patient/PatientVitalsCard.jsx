import React from 'react';

export default function PatientVitalsCard({
  pef,
  setPef,
  personalBestPef = null,
  pefRatio = null,
  currentZone = 'green',
  spo2,
  setSpo2,
  noSpo2Device = false,
  setNoSpo2Device
}) {
  const zoneStatusClass = {
    green: 'ui-status-ok',
    yellow: 'ui-status-warn',
    red: 'ui-status-danger'
  };

  const getSpo2Status = (val) => {
    if (noSpo2Device) return { text: 'Chưa có thiết bị đo', cls: '' };
    if (val == null) return { text: 'Chưa nhập', cls: '' };
    if (val >= 95) return { text: 'Ổn định (≥ 95%)', cls: 'ui-status-ok' };
    if (val >= 92) return { text: 'Cảnh báo giảm nhẹ (92–94%)', cls: 'ui-status-warn' };
    return { text: 'Nguy hiểm (< 92% thiếu oxy)', cls: 'ui-status-danger' };
  };

  const spo2Status = getSpo2Status(spo2);

  return (
    <section aria-label="Khối sinh hiệu hô hấp" className="pw-vitals ui-section">
      <div className="ui-section-head">
        <h3 className="ui-section-title">Sinh hiệu hô hấp buổi sáng</h3>
      </div>
      <p className="ui-muted pw-section-lead">
        Đo lưu lượng đỉnh 3 lần, lấy số cao nhất, trước khi dùng thuốc xịt.
      </p>

      <div className="pw-field-block">
        <div className="ui-field">
          <label htmlFor="pef-number-input" className="ui-label pw-label">Lưu lượng đỉnh (PEF)</label>
          <div className="pw-input-row">
            <input
              id="pef-number-input"
              type="number"
              min="100"
              max="800"
              value={pef ?? ''}
              placeholder="Nhập số đo"
              onChange={(e) => setPef(e.target.value === '' ? null : Number(e.target.value))}
              className="ui-input pw-num-input"
              aria-label="Chỉ số PEF đo được"
            />
            <span className="ui-muted">L/phút</span>
            {pefRatio !== null && (
              <span className={`ui-status ${zoneStatusClass[currentZone] || zoneStatusClass.green}`}>
                {pefRatio}% chuẩn
              </span>
            )}
          </div>
        </div>

        <input
          id="pef-input-slider"
          type="range"
          min="100"
          max={Math.max(800, Math.round((personalBestPef || 0) * 1.2))}
          value={pef ?? personalBestPef ?? 300}
          onChange={(e) => setPef(Number(e.target.value))}
          className="pw-slider"
          aria-label="Thanh trượt lưu lượng đỉnh PEF"
        />

        <div className="pw-slider-scale ui-muted ui-small">
          <span>100 L/phút</span>
          <span>Chuẩn cá nhân: {personalBestPef ? `${personalBestPef} L/phút` : 'chưa có (theo dõi SpO₂)'}</span>
          <span>800 L/phút</span>
        </div>
      </div>

      <div className="pw-field-block">
        <div className="ui-field">
          <label htmlFor="spo2-number-input" className="ui-label pw-label">Nồng độ oxy trong máu (SpO₂)</label>
          <div className="pw-input-row">
            <input
              id="spo2-number-input"
              type="number"
              min="70"
              max="100"
              disabled={noSpo2Device}
              value={noSpo2Device ? '' : (spo2 ?? '')}
              placeholder={noSpo2Device ? '' : 'Nhập số đo'}
              onChange={(e) => setSpo2(e.target.value === '' ? null : Number(e.target.value))}
              className="ui-input pw-num-input"
              aria-label="Nồng độ SpO2"
            />
            <span className="ui-muted">%</span>
            <span className={`ui-status ${spo2Status.cls}`}>{spo2Status.text}</span>
          </div>
        </div>

        {setNoSpo2Device && (
          <label className="ui-choice pw-choice">
            <input
              type="checkbox"
              checked={noSpo2Device}
              onChange={(e) => setNoSpo2Device(e.target.checked)}
            />
            <span>Tôi chưa có máy đo SpO₂ tại nhà hôm nay</span>
          </label>
        )}
      </div>
    </section>
  );
}
