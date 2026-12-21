import React, { useMemo } from 'react';
import {
  formatCheckinDateTimeVN,
  formatCheckinShortDateVN,
  getLatestCheckin,
  getSortedHistoryAsc,
  hasCheckedInTodayVN,
} from '../../utils/patientDate';
import MedicationReminderBanner from '../CareTracker/MedicationReminderBanner';

const ZONE_META = {
  GREEN: {
    label: 'Ổn định',
    tag: 'Vùng Xanh',
    chipClass: 'green',
    statusClass: 'ui-status-ok',
  },
  YELLOW: {
    label: 'Cảnh báo',
    tag: 'Vùng Vàng',
    chipClass: 'yellow',
    statusClass: 'ui-status-warn',
  },
  RED: {
    label: 'Cấp cứu',
    tag: 'Vùng Đỏ',
    chipClass: 'red',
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
    tag: 'Chưa đánh giá',
    chipClass: 'unknown',
    statusClass: '',
  };
}

export default function PatientOverviewBento({
  profile,
  history = [],
  carePlan,
  reminders = [],
  onGoTodayCheckin,
  onOpenHistory,
  onOpenRecord,
  onAcknowledgeReminder,
  onSnoozeReminder,
  onOpenChat,
}) {
  const personalBest =
    carePlan?.personal_best_pef ||
    profile?.clinical_status?.personal_best_pef ||
    null;
  const fullName = profile?.patient_info?.full_name || 'Bệnh nhân';
  const nextAppointment = profile?.follow_up?.next_appointment;
  const followUpHospital = profile?.follow_up?.hospital;
  const doctorInCharge = profile?.follow_up?.doctor_in_charge;
  const followUpNote = profile?.follow_up?.note;

  const sortedAsc = useMemo(() => getSortedHistoryAsc(history), [history]);
  const latestSaved = useMemo(() => getLatestCheckin(sortedAsc), [sortedAsc]);
  const checkedInToday = useMemo(() => hasCheckedInTodayVN(sortedAsc), [sortedAsc]);

  const savedPefPct = useMemo(() => {
    if (!latestSaved || latestSaved.pef_value == null) return null;
    if (latestSaved.pef_percent != null) return Math.round(Number(latestSaved.pef_percent));
    if (!personalBest) return null;
    return Math.round((Number(latestSaved.pef_value) / personalBest) * 100);
  }, [latestSaved, personalBest]);

  const latestZoneMeta = getZoneMeta(latestSaved?.action_zone, savedPefPct);
  const activeReminders = useMemo(
    () => (Array.isArray(reminders) ? reminders.filter(Boolean) : []),
    [reminders]
  );

  // Pick next reminder/task strictly from existing state without inventing priorities or schedules
  const nextTaskSummary = useMemo(() => {
    if (activeReminders.length > 0) {
      const overdue = activeReminders.find((r) => r.status === 'OVERDUE' || r.is_overdue);
      const target = overdue || activeReminders[0];
      const isOverdue = Boolean(target && (target.status === 'OVERDUE' || target.is_overdue));
      return {
        kind: 'reminder',
        reminder: target,
        isOverdue,
        title: target?.title || 'Nhắc nhở điều trị',
        time: target?.scheduled_label || (target?.scheduled_time ? String(target.scheduled_time).slice(0, 5) : null),
        extraCount: Math.max(0, reminders.length - 1),
      };
    }

    const items = carePlan?.items?.filter((it) => it.active_today !== false);
    if (Array.isArray(items) && items.length > 0) {
      const scheduledItem = items.find(
        (item) => Array.isArray(item?.schedule_times) && item.schedule_times.length > 0
      );
      if (scheduledItem) {
        return {
          kind: 'careplan_scheduled',
          title: scheduledItem.title,
          scheduleText: scheduledItem.schedule_times.join(', '),
          totalItems: items.length,
        };
      }
      return {
        kind: 'careplan_unscheduled',
        title: items[0]?.title || 'Nhiệm vụ theo phác đồ',
        totalItems: items.length,
      };
    }

    return { kind: 'none' };
  }, [activeReminders, carePlan]);

  return (
    <div className="pw-overview-grid">
      <div className="pw-overview-main">
        {/* Chào, trạng thái hôm nay và một hành động chính */}
        <section className="pw-welcome-card" aria-label="Chào mừng và trạng thái hôm nay">
          <h1 className="pw-welcome-heading ui-page-title">Chào {fullName}</h1>
          <p className="pw-welcome-desc ui-page-lead">
            {profile?.clinical_status?.asthma_severity && profile.clinical_status.asthma_severity !== '--'
              ? `Phân loại: ${profile.clinical_status.asthma_severity}.`
              : 'Theo dõi hô hấp, thuốc và kế hoạch xử trí hen của bạn mỗi ngày.'}
          </p>

          <div className="pw-welcome-meta">
            {checkedInToday ? (
              <span className="pw-status-chip checked ui-status ui-status-ok">Đã check-in hôm nay</span>
            ) : (
              <span className="pw-status-chip unknown ui-status">Chưa check-in hôm nay</span>
            )}

            <span className={`pw-status-chip ${latestZoneMeta.chipClass} ui-status ${latestZoneMeta.statusClass}`}>
              {latestSaved
                ? checkedInToday
                  ? `${latestZoneMeta.tag} • ${latestZoneMeta.label}`
                  : `Lần cuối (${formatCheckinShortDateVN(latestSaved)}): ${latestZoneMeta.tag}`
                : 'Chưa có đánh giá đã lưu'}
            </span>
          </div>

          <div className="pw-welcome-actions">
            <button type="button" onClick={onGoTodayCheckin} className="pw-btn-primary ui-btn ui-btn-primary">
              {checkedInToday ? 'Cập nhật check-in hôm nay' : 'Check-in hôm nay'}
            </button>
            <button type="button" onClick={onOpenChat} className="pw-btn-outline-blue ui-btn">
              Trò chuyện với HOPI
            </button>
            <button type="button" onClick={onOpenRecord} className="pw-link-btn ui-link">
              Kế hoạch &amp; Hồ sơ
            </button>
          </div>
        </section>

        {/* Việc hôm nay: nhắc nhở đang chờ hoặc lịch theo kế hoạch */}
        <section className="pw-overview-next-card ui-section" aria-label="Việc cần làm tiếp theo và tái khám">
          <div className="ui-section-head">
            <h2 className="ui-section-title ui-section-title-lg">Hôm nay cần làm gì</h2>
          </div>

          {nextTaskSummary.kind === 'reminder' && (
            <MedicationReminderBanner
              reminders={[...activeReminders].sort(
                (a, b) =>
                  Number(Boolean(b.is_overdue || b.status === 'OVERDUE')) -
                  Number(Boolean(a.is_overdue || a.status === 'OVERDUE'))
              )}
              onAcknowledge={onAcknowledgeReminder}
              onSnooze={onSnoozeReminder}
              onMeasure={onGoTodayCheckin}
            />
          )}

          {nextTaskSummary.kind !== 'reminder' && carePlan?.items?.length > 0 && (
            <>
              <p className="ui-muted pw-today-note">Lịch theo kế hoạch cá nhân. Hiện không có nhắc nhở đang chờ.</p>
              <ul className="ui-list ui-card-list pw-today-schedule">
                {carePlan.items
                  .filter((item) => item.active_today !== false)
                  .sort((a, b) => (a.schedule_times?.[0] || '99:99').localeCompare(b.schedule_times?.[0] || '99:99'))
                  .map((item) => (
                  <li key={item.id}>
                    <div className="ui-list-row pw-plan-reference">
                      <span className="pw-time ui-num">
                        {item.schedule_times?.length ? item.schedule_times.join(' · ') : 'Khi cần'}
                      </span>
                      <div className="pw-row-main">
                        <strong>{item.title}</strong>
                        {item.dosage && <span className="ui-muted">{item.dosage}</span>}
                      </div>
                      {item.item_type === 'PEF_MEASURE' && (
                        <button type="button" className="pw-btn-soft ui-btn" onClick={onGoTodayCheckin}>
                          Nhập chỉ số
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}

          {nextTaskSummary.kind === 'none' && (
            <p className="pw-overview-empty ui-muted">
              Chưa có phác đồ chăm sóc hoặc nhắc nhở đang kích hoạt. Bạn vẫn có thể kiểm tra hoặc cập nhật check-in hôm nay.
            </p>
          )}
        </section>
      </div>

      <div className="pw-overview-side">
        {/* Chỉ số đã lưu gần nhất (PEF + SpO2 cùng thời điểm) */}
        <section className="pw-blue-metric-card ui-section" aria-label="Chỉ số đã lưu gần nhất">
          <div className="ui-section-head">
            <h2 className="ui-section-title">Chỉ số đã lưu gần nhất</h2>
            <button type="button" onClick={onOpenHistory} className="pw-link-btn ui-link">
              Xem lịch sử
            </button>
          </div>

          {latestSaved ? (
            <>
              <dl className="ui-kv pw-readings">
                <dt>PEF gần nhất</dt>
                <dd>
                  <span className="pw-big-metric">
                    {latestSaved.pef_value != null ? latestSaved.pef_value : 'Chưa có số đo'}{' '}
                    {latestSaved.pef_value != null && <span className="pw-big-unit">L/phút</span>}
                  </span>
                </dd>
                <dt>So với mức tốt nhất</dt>
                <dd>
                  {savedPefPct != null ? `${savedPefPct}% (mức tốt nhất ${personalBest} L/phút)` : (personalBest ? `Mức chuẩn ${personalBest} L/phút` : 'Chưa có PEF nền')}
                </dd>
                <dt>SpO₂ cùng lúc</dt>
                <dd>
                  <span className="pw-mini-value">
                    {latestSaved.spo2_value != null ? `${latestSaved.spo2_value}%` : 'Không có máy đo'}
                  </span>
                </dd>
                <dt>Thuốc cắt cơn</dt>
                <dd>{latestSaved.reliever_puffs ?? 0} nhát</dd>
              </dl>
              <p className="pw-blue-pill ui-muted ui-small">Đo lúc: {formatCheckinDateTimeVN(latestSaved)}</p>
            </>
          ) : (
            <>
              <dl className="ui-kv pw-readings">
                <dt>PEF gần nhất</dt>
                <dd>
                  <span className="pw-big-metric">Chưa có số đo</span>
                </dd>
                <dt>SpO₂ cùng lúc</dt>
                <dd>
                  <span className="pw-mini-value">Chưa có số đo</span>
                </dd>
              </dl>
              <p className="pw-blue-pill ui-muted ui-small">Mức chuẩn cá nhân: {personalBest ? `${personalBest} L/phút` : 'chưa có PEF nền'}</p>
            </>
          )}
        </section>

        {(nextAppointment || followUpHospital || doctorInCharge) && (
          <section className="pw-followup-row ui-section" aria-label="Tái khám">
            <div className="ui-section-head">
              <h2 className="ui-section-title">Tái khám</h2>
            </div>
            <dl className="ui-kv">
              {nextAppointment && (
                <>
                  <dt>Lịch hẹn</dt>
                  <dd>{nextAppointment}</dd>
                </>
              )}
              {doctorInCharge && (
                <>
                  <dt>Bác sĩ</dt>
                  <dd>{doctorInCharge}</dd>
                </>
              )}
              {followUpHospital && (
                <>
                  <dt>Nơi khám</dt>
                  <dd>{followUpHospital}</dd>
                </>
              )}
              {followUpNote && (
                <>
                  <dt>Dặn dò</dt>
                  <dd>{followUpNote}</dd>
                </>
              )}
            </dl>
          </section>
        )}
      </div>
    </div>
  );
}
