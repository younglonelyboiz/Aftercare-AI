import React from 'react';

const SYMPTOM_ITEMS = [
  {
    key: 'nightWaking',
    label: 'Tỉnh giấc ban đêm',
    desc: 'Thức giấc nửa đêm hoặc gần sáng vì ho, khó thở, thở khò khè',
    isDanger: false
  },
  {
    key: 'relieverUsed',
    label: 'Cần xịt cắt cơn',
    desc: 'Phải xịt thuốc cắt cơn (Ventolin/Bricanyl) từ 2 lần trở lên trong ngày',
    isDanger: false
  },
  {
    key: 'activityLimited',
    label: 'Hạn chế sinh hoạt',
    desc: 'Cảm thấy hụt hơi, mệt mỏi khi đi lại nhẹ nhàng hoặc làm việc nhà',
    isDanger: false
  },
  {
    key: 'dangerSign',
    label: 'Dấu hiệu nguy cấp',
    desc: 'Khó thở dữ dội, không nói trọn câu, co kéo cơ ngực hoặc cánh mũi phập phồng',
    isDanger: true
  }
];

export default function PatientSymptomsGrid({
  symptoms = {},
  toggleSymptom,
  carePlan = null,
  medsTicked = [],
  setMedsTicked
}) {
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
  const toggleDose = key => setMedsTicked?.(prev => (prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]));
  return (
    <section aria-label="Khối triệu chứng và tuân thủ thuốc" className="pw-symptoms ui-section">
      <div className="ui-section-head">
        <h3 className="ui-section-title">Triệu chứng trong 24 giờ qua</h3>
      </div>
      <p className="ui-muted pw-section-lead">
        Chọn tất cả các biểu hiện bạn đã gặp để trợ lý tính toán vùng an toàn.
      </p>

      <ul className="ui-list pw-symptom-list">
        {SYMPTOM_ITEMS.map(({ key, label, desc, isDanger }) => (
          <li key={key}>
            <label className={`ui-list-row pw-symptom-row ${isDanger ? 'is-danger' : ''}`}>
              <input
                type="checkbox"
                checked={!!symptoms[key]}
                onChange={() => toggleSymptom(key)}
              />
              <span className="pw-row-main">
                <strong>{label}</strong>
                <span className="ui-muted">{desc}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>

      <div className="pw-meds-check" role="group" aria-label="Thuốc đã dùng hôm nay">
        <h4 className="ui-section-title">Thuốc đã dùng hôm nay</h4>
        <p className="ui-muted pw-section-lead">Tick đúng những liều bạn đã dùng. Điều dưỡng thấy từng liều, không chỉ một ô chung.</p>
        {doses.length === 0 && <p className="ui-muted">Kế hoạch chưa có thuốc để ghi nhận.</p>}
        {doses.map(d => (
          <label key={d.key} className="ui-choice pw-choice">
            <input type="checkbox" checked={medsTicked.includes(d.key)} onChange={() => toggleDose(d.key)} />
            <span className="pw-row-main">
              <strong>{d.title}</strong>
              <span className="ui-muted">{d.desc}</span>
            </span>
          </label>
        ))}
      </div>
    </section>
  );
}
