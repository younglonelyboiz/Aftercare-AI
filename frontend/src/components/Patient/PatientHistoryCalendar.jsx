import React, { useState } from 'react';
import {
  formatCheckinDateTimeVN,
  getCheckinDateKeyVN,
  getRecentDaysVN,
  getSortedHistoryAsc,
} from '../../utils/patientDate';

const ZONE_BADGE = {
  GREEN: { label: 'Ổn định', statusClass: 'ui-status-ok', dot: 'green' },
  YELLOW: { label: 'Cảnh báo', statusClass: 'ui-status-warn', dot: 'yellow' },
  RED: { label: 'Nguy cấp', statusClass: 'ui-status-danger', dot: 'red' },
};

function RiskBadge({ zone }) {
  const c = ZONE_BADGE[String(zone || '').toUpperCase()] || { label: 'Chưa đo', statusClass: '' };
  return <span className={`ui-status ${c.statusClass}`}>{c.label}</span>;
}

function ZoneLegend() {
  return (
    <ul className="pw-legend ui-small ui-muted" aria-label="Chú giải màu vùng">
      <li><span className="pw-dot green" aria-hidden="true" /> Xanh</li>
      <li><span className="pw-dot yellow" aria-hidden="true" /> Vàng</li>
      <li><span className="pw-dot red" aria-hidden="true" /> Đỏ</li>
      <li><span className="pw-dot" aria-hidden="true" /> Trống</li>
    </ul>
  );
}

export default function PatientHistoryCalendar({ history = [] }) {
  const [selectedDay, setSelectedDay] = useState(null);

  const sortedAsc = getSortedHistoryAsc(history);
  const sortedDesc = [...sortedAsc].reverse();

  // Map ngày (Asia/Ho_Chi_Minh) -> bản ghi mới nhất trong ngày
  const logMap = {};
  sortedAsc.forEach((item) => {
    const key = getCheckinDateKeyVN(item);
    if (key) {
      logMap[key] = item;
    }
  });

  // Danh sách 14 ngày gần nhất theo Asia/Ho_Chi_Minh
  const days = getRecentDaysVN(14).map((day) => ({
    ...day,
    log: logMap[day.dateStr] || null,
  }));

  return (
    <div className="pw-calendar">
      <section aria-label="Lưới 14 ngày gần nhất" className="ui-section">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Lưới theo dõi 14 ngày</h3>
          <ZoneLegend />
        </div>

        <div className="pw-day-grid">
          {days.map((item) => {
            const hasLog = !!item.log;
            const zone = (item.log?.action_zone || '').toUpperCase();
            const isSelected = selectedDay?.dateStr === item.dateStr;
            const badge = ZONE_BADGE[zone];

            return (
              <button
                key={item.dateStr}
                type="button"
                onClick={() => setSelectedDay(item)}
                aria-pressed={isSelected}
                className={`pw-day ${isSelected ? 'selected' : ''}`}
              >
                <span className="pw-day-head ui-muted ui-small">
                  <span>{item.weekday}</span>
                  <span className={`pw-dot ${badge ? badge.dot : ''}`} aria-hidden="true" />
                </span>
                <strong className="pw-day-date">{item.dayLabel}</strong>
                <span className="ui-num pw-day-pef">
                  {hasLog && item.log.pef_value ? `${item.log.pef_value} L/p` : 'Chưa đo'}
                </span>
                <span className="ui-muted ui-small">{badge ? badge.label : hasLog ? 'Đã đo' : 'Trống'}</span>
              </button>
            );
          })}
        </div>

        {selectedDay && (
          <div className="pw-day-detail">
            <div className="ui-section-head">
              <h4 className="ui-section-title">
                Chi tiết ngày {selectedDay.dayLabel} ({selectedDay.weekday})
              </h4>
              {selectedDay.log?.action_zone && <RiskBadge zone={selectedDay.log.action_zone} />}
            </div>
            {selectedDay.log ? (
              <dl className="ui-kv">
                <dt>Lưu lượng đỉnh (PEF)</dt>
                <dd>{selectedDay.log.pef_value || 'Chưa đo'} L/phút</dd>
                <dt>SpO₂</dt>
                <dd>{selectedDay.log.spo2_value ? `${selectedDay.log.spo2_value}%` : 'Không có máy đo'}</dd>
                <dt>Số nhát xịt cắt cơn</dt>
                <dd>{selectedDay.log.reliever_puffs || 0} nhát</dd>
              </dl>
            ) : (
              <p className="ui-muted">Không có dữ liệu check-in trong ngày này.</p>
            )}
          </div>
        )}
      </section>

      <section aria-label="Bảng danh sách check-in" className="ui-section">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Lịch sử đánh giá chi tiết ({history.length} bản ghi)</h3>
        </div>

        {history.length === 0 ? (
          <div className="ui-empty">
            <p><strong>Chưa có lịch sử check-in</strong></p>
            <p>Hãy thực hiện check-in hôm nay để theo dõi diễn biến sức khỏe.</p>
          </div>
        ) : (
          <ul className="ui-list">
            {sortedDesc.map((item, idx) => (
              <li key={item.id || `${getCheckinDateKeyVN(item)}-${idx}`}>
                <div className="ui-list-row pw-log-row">
                  <div className="pw-row-main">
                    <strong>{formatCheckinDateTimeVN(item)}</strong>
                    <span className="ui-muted ui-num">
                      PEF: {item.pef_value ? `${item.pef_value} L/phút` : 'Chưa đo'}
                      {item.spo2_value ? ` • SpO₂: ${item.spo2_value}%` : ''}
                      {item.reliever_puffs ? ` • Cắt cơn: ${item.reliever_puffs} nhát` : ''}
                    </span>
                  </div>
                  <RiskBadge zone={item.action_zone} />
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
