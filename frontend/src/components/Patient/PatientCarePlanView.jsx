import React, { useState } from 'react';

const vnDate = iso => iso.split('-').reverse().join('/');
// "Từ 15/09/2026 đến hết 19/09/2026" theo ngày bắt đầu / kết thúc bác sĩ ghi cho từng thuốc.
const dateRange = ({ start_date: tu, end_date: den }) => {
  if (tu && den) return `Từ ${vnDate(tu)} đến hết ${vnDate(den)}`;
  if (den) return `Dùng đến hết ${vnDate(den)}`;
  if (tu) return `Bắt đầu từ ${vnDate(tu)}`;
  return '';
};
const DATE_STATUS = { chua_bat_dau: 'Chưa tới ngày dùng', da_ket_thuc: 'Đã hết đợt dùng' };

export default function PatientCarePlanView({ carePlan, onCheckinToday, compactHeader = false }) {
  const [completedItems, setCompletedItems] = useState({});

  if (!carePlan || !carePlan.items) {
    return (
      <div className="pw-empty-inline ui-empty">
        <p><strong>Chưa có kế hoạch chăm sóc được thiết lập</strong></p>
        <p>Điều dưỡng phụ trách sẽ cập nhật phác đồ cho bạn sớm.</p>
      </div>
    );
  }

  const toggleItem = (itemId) => {
    setCompletedItems(prev => ({
      ...prev,
      [itemId]: !prev[itemId]
    }));
  };

  const controllers = carePlan.items.filter(i => i.item_type === 'CONTROLLER_MED');
  const measures = carePlan.items.filter(i => i.item_type === 'PEF_MEASURE');
  const relievers = carePlan.items.filter(i => i.item_type === 'RELIEVER_MED');

  return (
    <section aria-label="Kế hoạch chăm sóc và thuốc" className="pw-careplan ui-section">
      {!compactHeader && (
        <div className="ui-section-head">
          <div>
            <h2 className="ui-section-title ui-section-title-lg">Nhiệm vụ điều trị hôm nay</h2>
            <p className="ui-muted">Danh sách ghi nhớ tạm trên trình duyệt theo phác đồ xuất viện.</p>
          </div>
          <span className="ui-muted ui-num">
            PEF mục tiêu: <strong>{carePlan.personal_best_pef ? `${carePlan.personal_best_pef} L/phút` : 'chưa có'}</strong>
          </span>
        </div>
      )}

      <div className="pw-subsection">
        <h3 className="pw-subtitle">Thuốc kiểm soát duy trì (hằng ngày)</h3>

        {controllers.length === 0 ? (
          <p className="ui-muted">Không có thuốc duy trì hằng ngày (Bậc 1 theo GINA).</p>
        ) : (
          <ul className="ui-list ui-card-list">
            {controllers.map(item => {
              const isDone = !!completedItems[item.id];
              const checkboxId = `careplan-item-${item.id}`;
              return (
                <li key={item.id}>
                  <label htmlFor={checkboxId} className={`ui-list-row pw-check-row ${isDone ? 'is-done' : ''}`}>
                    <input
                      id={checkboxId}
                      type="checkbox"
                      checked={isDone}
                      onChange={() => toggleItem(item.id)}
                    />
                    <span className="pw-row-main">
                      <strong className="pw-row-title">{item.title}</strong>
                      {item.dosage && <span className="pw-dose">{item.dosage}</span>}
                      {item.instructions && <span className="ui-muted">{item.instructions}</span>}
                      {item.schedule_times?.length > 0 && (
                        <span className="ui-muted ui-num">Giờ dùng: {item.schedule_times.join(', ')}</span>
                      )}
                      {dateRange(item) && <span className="ui-muted ui-num">{dateRange(item)}</span>}
                      {DATE_STATUS[item.date_status] && <span className="ui-status">{DATE_STATUS[item.date_status]}</span>}
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {measures.length > 0 && (
        <div className="pw-subsection">
          <h3 className="pw-subtitle">Đo lưu lượng đỉnh (PEF)</h3>
          <ul className="ui-list ui-card-list">
            {measures.map(item => {
              const isDone = !!completedItems[item.id];
              const checkboxId = `careplan-measure-${item.id}`;
              return (
                <li key={item.id} className="ui-list-row pw-measure-row">
                  <label htmlFor={checkboxId} className={`pw-check-row pw-check-grow ${isDone ? 'is-done' : ''}`}>
                    <input
                      id={checkboxId}
                      type="checkbox"
                      checked={isDone}
                      onChange={() => toggleItem(item.id)}
                    />
                    <span className="pw-row-main">
                      <strong className="pw-row-title">{item.title}</strong>
                      {item.instructions && <span className="ui-muted">{item.instructions}</span>}
                    </span>
                  </label>

                  {onCheckinToday && (
                    <button type="button" onClick={onCheckinToday} className="ui-btn">
                      Đo ngay
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {relievers.length > 0 && (
        <div className="pw-subsection">
          <h3 className="pw-subtitle">Thuốc cắt cơn (dùng khi cần)</h3>
          <ul className="ui-list ui-card-list">
            {relievers.map(item => (
              <li key={item.id} className="ui-list-row pw-row-main-wrap">
                <span className="pw-row-main">
                  <strong className="pw-row-title">{item.title}</strong>
                  {item.dosage && <span className="pw-dose">{item.dosage}</span>}
                  {item.instructions && <span className="ui-muted">{item.instructions}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
