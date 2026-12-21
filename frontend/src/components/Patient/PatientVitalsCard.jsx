import React from 'react';
import { PEF_RANGE, SPO2_RANGE, inRange } from '../../utils/vitals';
import useSettled from '../../hooks/useSettled';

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
    if (!inRange(val, SPO2_RANGE)) return { text: `Nhập số ${SPO2_RANGE[0]}–${SPO2_RANGE[1]}`, cls: '' };
    if (val >= 95) return { text: 'Ổn định (≥ 95%)', cls: 'ui-status-ok' };
    if (val >= 92) return { text: 'Cảnh báo giảm nhẹ (92–94%)', cls: 'ui-status-warn' };
    return { text: 'Nguy hiểm (< 92% thiếu oxy)', cls: 'ui-status-danger' };
  };

  // Đang gõ thì chưa đánh giá; chờ số đứng yên rồi mới hiện nhãn.
  const pefSettled = useSettled(pef);
  const spo2Settled = useSettled(spo2);
  const pefTyping = pef != null && pef !== pefSettled;
  const spo2Typing = !noSpo2Device && spo2 != null && spo2 !== spo2Settled;
  const spo2Status = spo2Typing ? { text: 'Đang nhập…', cls: '' } : getSpo2Status(spo2Settled);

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
              min={PEF_RANGE[0]}
              max={PEF_RANGE[1]}
              value={pef ?? ''}
              placeholder="Nhập số đo"
              onChange={(e) => setPef(e.target.value === '' ? null : Number(e.target.value))}
              className="ui-input pw-num-input"
              aria-label="Chỉ số PEF đo được"
            />
            <span className="ui-muted">L/phút</span>
            {pefTyping && <span className="ui-status">Đang nhập…</span>}
            {!pefTyping && pefSettled != null && !inRange(pefSettled, PEF_RANGE) && (
              <span className="ui-status">Nhập số {PEF_RANGE[0]}–{PEF_RANGE[1]}</span>
            )}
            {!pefTyping && pefRatio !== null && (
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
              min={SPO2_RANGE[0]}
              max={SPO2_RANGE[1]}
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
