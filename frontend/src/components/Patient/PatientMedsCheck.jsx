import React from 'react';
import { formatDateKeyVN } from '../../utils/patientDate';

// Tick từng liều thuốc hôm nay; đặt ngay dưới khối PEF/SpO₂ của form check-in.
export default function PatientMedsCheck({ carePlan = null, medsTicked = [], setMedsTicked, medicationState }) {
  // Thuốc chưa tới ngày bắt đầu hoặc đã qua ngày kết thúc thì không có liều hôm nay.
  const items = (carePlan?.items || []).filter(it => it.active_today !== false);
  // Mỗi liều theo lịch là một dòng (thuốc + giờ); thuốc khi cần là một dòng cho cả ngày.
  const doses = items.flatMap(it => {
    if (it.item_type === 'CONTROLLER_MED') {
      return (it.schedule_times || []).map(t => ({ key: `${it.id}@${t}`, title: it.title, desc: `${it.dosage || ''} · liều ${t}` }));
    }
    if (it.item_type === 'RELIEVER_MED') {
      return [{ key: it.id, title: it.title, desc: `${it.dosage || ''} · dùng khi cần, hôm nay tôi đã dùng` }];
    }
    return [];
  });
  const today = formatDateKeyVN();
  const recorded = new Set((medicationState?.logs || []).filter(log =>
    log.gio_du_kien ? log.ngay_du_kien === today : formatDateKeyVN(new Date(log.dung_thuc_te_luc)) === today
  ).map(log => log.gio_du_kien ? `${log.med_key}@${log.gio_du_kien}` : log.med_key));
  const toggleDose = key => setMedsTicked?.(prev => (prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]));
  return (
    <section className="pw-meds pw-meds-check ui-section" aria-label="Thuốc đã dùng hôm nay">
      <div className="ui-section-head">
        <h3 className="ui-section-title">Thuốc đã dùng hôm nay</h3>
      </div>
      <p className="ui-muted pw-section-lead">Tick từng liều bạn đã dùng để điều dưỡng theo dõi.</p>
      {medicationState?.error && <p role="alert" className="ui-callout ui-callout-danger">{medicationState.error}</p>}
      {doses.length === 0 ? (
        <p className="ui-muted">Kế hoạch chưa có thuốc để ghi nhận.</p>
      ) : (
        <ul className="ui-list pw-symptom-list">
          {doses.map(d => (
            <li key={d.key}>
              <label className="ui-list-row pw-symptom-row">
                <input type="checkbox" checked={recorded.has(d.key) || medsTicked.includes(d.key)} disabled={recorded.has(d.key) || medicationState?.loading} onChange={() => toggleDose(d.key)} />
                <span className="pw-row-main">
                  <strong>{d.title}</strong>
                  {recorded.has(d.key) && <span className="ui-status ui-status-ok">Đã ghi nhận</span>}
                  <span className="ui-muted">{d.desc}</span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
