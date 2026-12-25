import React, { useMemo, useState } from 'react';
import PatientHistoryCalendar from './PatientHistoryCalendar';
import {
  formatCheckinDateVN,
  formatCheckinShortDateVN,
  formatMonthPillVN,
  getCheckinDateKeyVN,
  getMonthKeyVN,
  getRecentDaysVN,
  getSortedHistoryAsc,
} from '../../utils/patientDate';

const ZONE_META = {
  GREEN: {
    label: 'Ổn định',
    chipClass: 'green',
    barClass: 'green',
    statusClass: 'ui-status-ok',
  },
  YELLOW: {
    label: 'Cảnh báo',
    chipClass: 'yellow',
    barClass: 'yellow',
    statusClass: 'ui-status-warn',
  },
  RED: {
    label: 'Cấp cứu',
    chipClass: 'red',
    barClass: 'red',
    statusClass: 'ui-status-danger',
  },
};

function getZoneMeta(zone, pefPct) {
  const normalized = String(zone || '').toUpperCase();
  if (ZONE_META[normalized]) return ZONE_META[normalized];
  if (typeof pefPct === 'number') {
    if (pefPct < 60) return ZONE_META.RED;
    if (pefPct < 80) return ZONE_META.YELLOW;
    return ZONE_META.GREEN;
  }
  return {
    label: 'Chưa có',
    chipClass: 'unknown',
    barClass: 'green',
    statusClass: '',
  };
}

export default function PatientHistoryView({
  history = [],
  medicationState,
  carePlan,
  profile,
  trendRange = '14d',
  onSelectTrendRange,
  monthOptions: passedMonthOptions,
  onOpenCheckin,
}) {
  const [historyTab, setHistoryTab] = useState('checkin');
  const [selectedPointKey, setSelectedPointKey] = useState(null);
  const [currentMonthKey] = useState(() => getMonthKeyVN(new Date()));

  const personalBest =
    carePlan?.personal_best_pef ||
    profile?.clinical_status?.personal_best_pef ||
    null;

  const sortedAsc = useMemo(() => getSortedHistoryAsc(history), [history]);

  const monthOptions = useMemo(() => {
    if (Array.isArray(passedMonthOptions)) return passedMonthOptions;
    const uniqueKeys = new Set();
    history.forEach((item) => {
      const mKey = getMonthKeyVN(item);
      if (/^\d{4}-\d{2}$/.test(mKey)) uniqueKeys.add(mKey);
    });
    return Array.from(uniqueKeys)
      .sort((a, b) => b.localeCompare(a))
      .slice(0, 2)
      .map((key) => ({ key, label: formatMonthPillVN(key) }));
  }, [history, passedMonthOptions]);

  const chartItems = useMemo(() => {
    const withPef = sortedAsc.filter(
      (item) => item && item.pef_value !== null && item.pef_value !== undefined && Number(item.pef_value) > 0
    );
    if (withPef.length === 0) return [];

    if (trendRange === '7d') {
      const allowed = new Set(getRecentDaysVN(7).map((d) => d.dateStr));
      return withPef.filter((item) => allowed.has(getCheckinDateKeyVN(item)));
    }
    if (trendRange === '14d') {
      const allowed = new Set(getRecentDaysVN(14).map((d) => d.dateStr));
      return withPef.filter((item) => allowed.has(getCheckinDateKeyVN(item)));
    }
    return withPef.filter((item) => getMonthKeyVN(item) === trendRange);
  }, [sortedAsc, trendRange]);

  const chartScaleMax = useMemo(() => {
    const maxPoint = chartItems.reduce((acc, item) => Math.max(acc, Number(item.pef_value) || 0), 0);
    return Math.max(personalBest || 0, maxPoint, 100);
  }, [chartItems, personalBest]);

  const greenCutoff = personalBest ? Math.round(personalBest * 0.8) : null;
  const refLineBottomPx = greenCutoff ? 17 + Math.round((greenCutoff / chartScaleMax) * 122) : null;

  const activePoint = useMemo(() => {
    if (chartItems.length === 0) return null;
    const found = chartItems.find((item, idx) => `${getCheckinDateKeyVN(item)}-${idx}` === selectedPointKey);
    return found || chartItems[chartItems.length - 1];
  }, [chartItems, selectedPointKey]);

  const rangeTitleLabel =
    trendRange === '7d'
      ? '7 ngày gần nhất'
      : trendRange === '14d'
      ? '14 ngày gần nhất'
      : formatMonthPillVN(trendRange);

  return (
    <div className="pw-history">
      <header className="pw-page-head pw-page-head-row">
        <div>
          <h1 className="pw-welcome-heading ui-page-title">Nhật ký &amp; xu hướng kiểm soát hen</h1>
          <p className="ui-page-lead">
            Theo dõi các lần check-in và lịch sử dùng thuốc theo kế hoạch điều trị của bạn.
          </p>
        </div>
        {onOpenCheckin && (
          <button type="button" onClick={onOpenCheckin} className="pw-btn-soft ui-btn">
            Điền check-in hôm nay
          </button>
        )}
      </header>

      <div className="pw-history-tabs" role="tablist" aria-label="Loại lịch sử">
        {[['checkin', 'Lịch sử check-in'], ['medication', 'Lịch sử uống thuốc']].map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`history-tab-${key}`}
            aria-controls={`history-panel-${key}`}
            aria-selected={historyTab === key}
            tabIndex={historyTab === key ? 0 : -1}
            onClick={() => setHistoryTab(key)}
            onKeyDown={event => {
              if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
              event.preventDefault();
              const next = event.key === 'Home' ? 'checkin' : event.key === 'End' ? 'medication' : key === 'checkin' ? 'medication' : 'checkin';
              setHistoryTab(next);
              document.getElementById(`history-tab-${next}`)?.focus();
            }}
          >{label}</button>
        ))}
      </div>
      <div role="tabpanel" id="history-panel-checkin" aria-labelledby="history-tab-checkin" hidden={historyTab !== 'checkin'}>
      <div className="pw-history-toolbar">
        <div className="pw-period-pills" role="group" aria-label="Bộ lọc khoảng thời gian xu hướng PEF">
          <button
            type="button"
            className={`pw-pill ${trendRange === '7d' ? 'active' : ''}`}
            aria-pressed={trendRange === '7d'}
            onClick={() => onSelectTrendRange?.('7d')}
          >
            7 ngày
          </button>
          <button
            type="button"
            className={`pw-pill ${trendRange === '14d' ? 'active' : ''}`}
            aria-pressed={trendRange === '14d'}
            onClick={() => onSelectTrendRange?.('14d')}
          >
            14 ngày
          </button>

          {monthOptions.length > 0 ? (
            monthOptions.map((opt) => (
              <button
                key={opt.key}
                type="button"
                className={`pw-pill ${trendRange === opt.key ? 'active' : ''}`}
                aria-pressed={trendRange === opt.key}
                onClick={() => onSelectTrendRange?.(opt.key)}
              >
                <span className="pw-pill-month-short">{opt.key.replace(/^\d{2}(\d{2})-(\d{2})$/, 'T$2/$1')}</span>
                <span className="pw-pill-month-full">{opt.label}</span>
              </button>
            ))
          ) : (
            <button
              type="button"
              className="pw-pill"
              disabled
              aria-disabled="true"
              title="Chưa có dữ liệu tháng này"
            >
              <span className="pw-pill-month-short">{currentMonthKey.replace(/^\d{2}(\d{2})-(\d{2})$/, 'T$2/$1')}</span>
              <span className="pw-pill-month-full">{formatMonthPillVN(currentMonthKey)} (Chưa có dữ liệu)</span>
            </button>
          )}
        </div>

        {greenCutoff && <span className="pw-chart-ref-tag ui-muted ui-small">Mốc xanh ≥ 80% ({greenCutoff} L/p)</span>}
      </div>

      <section className="pw-chart-card ui-section" aria-label="Xu hướng PEF">
        <div className="ui-section-head">
          <div>
            <h2 className="ui-section-title ui-section-title-lg">Xu hướng PEF</h2>
            <p className="ui-muted">
              {rangeTitleLabel} • {chartItems.length} lần đo thật
            </p>
          </div>
        </div>

        {chartItems.length > 0 ? (
          <div className="pw-chart-area">
            <div className="pw-chart-bars" role="list" aria-label="Các điểm dữ liệu PEF theo thời gian">
              {refLineBottomPx !== null && (
                <div
                  className="pw-chart-ref-line"
                  style={{ bottom: `${refLineBottomPx}px` }}
                  aria-hidden="true"
                />
              )}

              {chartItems.map((item, idx) => {
                const val = Number(item.pef_value);
                const pctHeight = Math.min(100, Math.max(10, Math.round((val / chartScaleMax) * 100)));
                const pctPersonal = personalBest ? Math.round((val / personalBest) * 100) : null;
                const meta = getZoneMeta(item.action_zone, pctPersonal);
                const key = `${getCheckinDateKeyVN(item)}-${idx}`;
                const isActive = activePoint === item;

                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setSelectedPointKey(key)}
                    aria-pressed={isActive}
                    aria-label={`Ngày ${formatCheckinDateVN(item)}, PEF ${val} L/phút, ${meta.label}`}
                    className={`pw-bar-col ${isActive ? 'selected' : ''}`}
                  >
                    <span className="pw-bar-val">{val}</span>
                    <span className="pw-bar-track">
                      <span
                        className={`pw-bar-fill ${meta.barClass}`}
                        style={{ height: `${pctHeight}%` }}
                      />
                    </span>
                    <span className="pw-bar-date">{formatCheckinShortDateVN(item)}</span>
                  </button>
                );
              })}
            </div>

            {activePoint && (() => {
              const pct = personalBest ? Math.round((Number(activePoint.pef_value) / personalBest) * 100) : null;
              const meta = getZoneMeta(activePoint.action_zone, pct);
              return (
                <div className="pw-chart-inspector">
                  <p>
                    <strong>{formatCheckinDateVN(activePoint)}</strong>
                    <span className="ui-muted">
                      {' '}• PEF {activePoint.pef_value} L/phút{pct != null ? ` (${pct}%)` : ''}
                      {activePoint.spo2_value != null ? ` • SpO₂ ${activePoint.spo2_value}%` : ''}
                    </span>
                  </p>
                  <span className={`pw-status-chip ui-status ${meta.statusClass}`}>{meta.label}</span>
                </div>
              );
            })()}
          </div>
        ) : (
          <div className="pw-empty-inline ui-empty">
            <p>
              Chưa có điểm đo PEF nào trong khoảng <strong>{rangeTitleLabel}</strong>.
            </p>
            {history.length > 0 && trendRange === '7d' && onSelectTrendRange && (
              <button type="button" className="pw-btn-soft ui-btn" onClick={() => onSelectTrendRange('14d')}>
                Xem 14 ngày gần nhất
              </button>
            )}
          </div>
        )}
      </section>

      <PatientHistoryCalendar history={history} />
      </div>
      <div role="tabpanel" id="history-panel-medication" aria-labelledby="history-tab-medication" hidden={historyTab !== 'medication'}>
      <section className="ui-section" aria-label="Lịch sử uống thuốc">
        <h2 className="ui-section-title">Lịch sử uống thuốc</h2>
        <p className="ui-muted">Các lần dùng thuốc đã được ghi nhận, bao gồm từ chat và Check-in.</p>
        {medicationState?.loading ? <p role="status">Đang tải lịch sử uống thuốc…</p>
          : medicationState?.error ? <p role="alert">{medicationState.error}</p>
          : !medicationState?.logs.length ? <p>Chưa có bản ghi uống thuốc.</p>
          : <ul className="ui-list">
            {[...medicationState.logs].sort((a, b) => new Date(b.dung_thuc_te_luc) - new Date(a.dung_thuc_te_luc)).map(log => (
              <li key={log.id} className="ui-list-row">
                <div>
                  <strong>{carePlan?.items?.find(item => item.id === log.med_key)?.title || 'Thuốc trong kế hoạch'}</strong>
                  <p className="ui-muted">{log.gio_du_kien
                    ? `Theo lịch: ${log.ngay_du_kien.split('-').reverse().join('/')} lúc ${log.gio_du_kien}`
                    : 'Dùng khi cần'}</p>
                  <p>Đã ghi nhận dùng: {new Date(log.dung_thuc_te_luc).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}</p>
                </div>
                <span className="ui-status ui-status-ok">Đã ghi nhận</span>
              </li>
            ))}
          </ul>}
      </section>
      </div>
    </div>
  );
}
