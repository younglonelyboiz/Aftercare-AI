import React from 'react';
import { ZoneStatus, CaseStatus } from './StatusBadges';

// Tab chính: mọi bệnh nhân đang theo dõi, xếp theo mức độ (nurseModel.buildPatientRows).
// Cả hàng bấm được nhờ nút ở ô tên phủ lên hàng (giữ được bàn phím và trình đọc màn hình).
export default function PatientTable({ rows, selectedPid, onSelect }) {
  if (!rows.length) return <p className="ui-empty">Chưa có bệnh nhân nào đang được theo dõi.</p>;
  return (
    <div className="ui-table-wrap">
      <table className="ui-table nc-table">
        <thead>
          <tr>
            <th scope="col">Mức độ</th>
            <th scope="col">Bệnh nhân</th>
            <th scope="col" className="num">PEF gần nhất</th>
            <th scope="col" className="num">SpO2</th>
            <th scope="col" className="num">Tuân thủ 7 ngày</th>
            <th scope="col">Hồ sơ</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(r => {
            const spo2 = r.latest_checkin?.spo2_value;
            const selected = selectedPid === r.patient_id;
            return (
              <tr key={r.patient_id} className={selected ? 'is-selected' : ''}>
                <td><ZoneStatus zone={r.zone} /></td>
                <td>
                  <button type="button" className="nc-row-name" aria-pressed={selected} onClick={() => onSelect(r.patient_id)}>
                    {r.patient_name}
                  </button>
                  <span className="ui-mono">{r.code}</span>
                </td>
                <td className="num">{r.pef ? <>{r.pef} {r.pefPct != null && r.pefPct !== '' && <span className="ui-muted">({r.pefPct}%)</span>}</> : <span className="ui-muted">—</span>}</td>
                <td className={`num ${spo2 && spo2 < 92 ? 'nc-low' : ''}`}>{spo2 ? `${spo2}%` : <span className="ui-muted">—</span>}</td>
                <td className="num">{r.adherence_rate_7d}%</td>
                <td>{r.kase ? <CaseStatus kase={r.kase} withAge /> : <span className="ui-muted">—</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
