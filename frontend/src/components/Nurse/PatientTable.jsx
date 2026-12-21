import React from 'react';
import { ZoneStatus, CaseStatus, formatDay } from './StatusBadges';

// Tab chính: mọi bệnh nhân đang theo dõi, xếp theo mức độ (nurseModel.buildPatientRows).
// Cả hàng bấm được nhờ nút ở ô tên phủ lên hàng (giữ được bàn phím và trình đọc màn hình).
export default function PatientTable({ rows, selectedPid, onSelect }) {
  if (!rows.length) return <p className="ui-empty">Chưa có bệnh nhân nào đang được theo dõi.</p>;
  return (
    <div className="ui-table-wrap">
      <table className="ui-table nc-table">
        <thead>
          <tr>
            <th scope="col">Bệnh nhân</th>
            <th scope="col">Vùng</th>
            <th scope="col">Check-in gần nhất</th>
            <th scope="col">Tuân thủ 7 ngày</th>
            <th scope="col">Ca</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(r => {
            const last = r.latest_checkin;
            const spo2 = last?.spo2_value;
            const selected = selectedPid === r.patient_id;
            return (
              <tr key={r.patient_id} className={selected ? 'is-selected' : ''}>
                <td>
                  <button type="button" className="nc-row-name" aria-pressed={selected} onClick={() => onSelect(r.patient_id)}>
                    {r.patient_name}
                  </button>
                  <span className="ui-mono">{r.code}</span>
                </td>
                <td><ZoneStatus zone={last ? r.zone : 'NONE'} /></td>
                <td>
                  {last ? (
                    <>
                      <span className="nc-reading">
                        PEF <strong>{r.pef ?? '—'}</strong>
                        {r.pefPct != null && <span className="ui-muted"> ({r.pefPct}%)</span>}
                        {' · '}SpO2 <strong className={spo2 && spo2 < 92 ? 'nc-low' : ''}>{spo2 ? `${spo2}%` : '—'}</strong>
                      </span>
                      <span className="nc-sub">{formatDay(last.date)}</span>
                    </>
                  ) : <span className="ui-muted">Chưa có trong 14 ngày</span>}
                </td>
                <td>
                  <span className="nc-meter" aria-hidden="true"><span style={{ width: `${r.adherence_rate_7d}%` }} /></span>
                  <span className="nc-sub">{r.adherence_rate_7d}%</span>
                </td>
                <td>{r.kase ? <CaseStatus kase={r.kase} withAge /> : <span className="ui-muted">Không có ca</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
