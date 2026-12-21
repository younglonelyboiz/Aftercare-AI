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
  otherSymptom = '',
  onOtherSymptomChange
}) {
  return (
    <section aria-label="Khối triệu chứng" className="pw-symptoms ui-section">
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
        <li>
          <label className="ui-list-row pw-symptom-row">
            <input
              type="checkbox"
              checked={!!symptoms.none}
              onChange={() => toggleSymptom('none')}
            />
            <span className="pw-row-main">
              <strong>Không có triệu chứng</strong>
              <span className="ui-muted">Hôm nay tôi thấy bình thường, không có biểu hiện nào ở trên</span>
            </span>
          </label>
        </li>
      </ul>

      <label className="ui-field pw-symptom-other">
        <span className="ui-label">Triệu chứng khác (tự nhập, không bắt buộc)</span>
        <textarea
          className="ui-textarea"
          rows={2}
          maxLength={500}
          placeholder="Ví dụ: ho có đờm vàng, sốt nhẹ, tức ngực khi leo cầu thang…"
          value={otherSymptom}
          onChange={e => onOtherSymptomChange?.(e.target.value)}
        />
        <span className="ui-muted">Khi bạn lưu, trợ lý đọc phần này như tin nhắn chat. Dấu hiệu nặng đọc được sẽ tính vào vùng an toàn và báo điều dưỡng.</span>
      </label>

    </section>
  );
}
