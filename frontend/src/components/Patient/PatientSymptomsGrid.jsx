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
  medsTaken = false,
  setMedsTaken
}) {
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

      <div className="pw-meds-check">
        <label className="ui-choice pw-choice">
          <input
            type="checkbox"
            checked={medsTaken}
            onChange={(e) => setMedsTaken(e.target.checked)}
          />
          <span className="pw-row-main">
            <strong>Tuân thủ thuốc kiểm soát duy trì</strong>
            <span className="ui-muted">Tôi đã xịt đúng và đủ liều thuốc duy trì sáng nay.</span>
          </span>
        </label>
      </div>
    </section>
  );
}
