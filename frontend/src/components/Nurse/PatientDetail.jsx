import React from 'react';
import { caseStatusLabel, formatAge, minutesSince } from './nurseModel';
import { PriorityStatus, ZoneStatus } from './StatusBadges';
import CaseChat from '../Common/CaseChat';

// Ngăn bên phải: hồ sơ đang mở (lý do + thao tác) trên cùng, rồi lần đo gần nhất, xu hướng PEF, kế hoạch.
const SYMPTOM_LABEL = {
  nightWaking: 'Thức giấc ban đêm',
  relieverUsed: 'Đã dùng thuốc cắt cơn',
  activityLimited: 'Hạn chế hoạt động',
  dangerSign: 'Khó thở, khó nói/khó đi',
};
const CALLOUT = { P0_CRITICAL: 'ui-callout-danger', P1_HIGH: 'ui-callout-warn' };

function CaseCard({ kase, onAcknowledge, onOpenResolve }) {
  const reason = kase.doctor_decision ? kase.trigger_reason.split(' — Bác sĩ quyết định:')[0] : kase.trigger_reason;
  return (
    <section className={`ui-callout ${CALLOUT[kase.priority] || 'ui-callout-info'} nurse-case-card`} aria-label="Hồ sơ đang mở">
      <div className="nc-case-body">
        <p className="nc-case-head">
          <PriorityStatus priority={kase.priority} />
          <strong>{caseStatusLabel(kase)}</strong>
          <span className="ui-small">· mở {formatAge(minutesSince(kase.created_at))} trước</span>
        </p>
        <p className="nc-case-text">{reason}</p>
        {kase.doctor_decision && <p className="nc-case-text"><strong>Bác sĩ quyết định:</strong> {kase.doctor_decision}</p>}
        <div className="nc-case-actions">
          {kase.status === 'OPEN' && (
            <button type="button" className="ui-btn ui-btn-danger" onClick={() => onAcknowledge(kase.id)}>Nhận ca</button>
          )}
          {kase.status === 'ACKNOWLEDGED' && (
            <button type="button" className="ui-btn ui-btn-primary" onClick={() => onOpenResolve(kase)}>
              {kase.doctor_decision ? 'Ký biên bản đóng hồ sơ' : 'Xử lý & ký biên bản'}
            </button>
          )}
          {kase.status === 'WAITING_DOCTOR' && <span className="ui-small">Đã chuyển bác sĩ; nút ký đóng hiện khi bác sĩ quyết định.</span>}
          {kase.status === 'TAKEN' && <span className="ui-small">Điều dưỡng khác đang xử lý hồ sơ này.</span>}
        </div>
      </div>
    </section>
  );
}

function LatestCheckin({ latest, bestPef }) {
  if (!latest) return <p className="ui-muted">Chưa có lần check-in nào trong 14 ngày qua.</p>;
  const pct = latest.pef_value && bestPef ? Math.round((latest.pef_value / bestPef) * 100) : null;
  const symptoms = Object.entries(latest.symptoms || {}).filter(([, v]) => v).map(([k]) => SYMPTOM_LABEL[k]).filter(Boolean);
  const low = latest.spo2_value && latest.spo2_value < 92;
  return (
    <dl className="ui-kv">
      <dt>Ngày</dt><dd>{latest.date}</dd>
      <dt>Vùng</dt><dd><ZoneStatus zone={latest.action_zone || 'UNKNOWN'} /></dd>
      <dt>PEF</dt><dd>{latest.pef_value ? `${latest.pef_value} L/phút` : '—'}{pct != null && <span className="ui-muted"> · {pct}% nền</span>}</dd>
      <dt>SpO2</dt><dd className={low ? 'nc-low' : ''}>{latest.spo2_value ? `${latest.spo2_value}%${low ? ' · thấp' : ''}` : '—'}</dd>
      <dt>Nhát cắt cơn</dt><dd>{latest.reliever_puffs ?? 0}</dd>
      <dt>Triệu chứng</dt><dd className="nc-plain">{symptoms.length ? symptoms.join(', ') : 'Không ghi nhận'}</dd>
    </dl>
  );
}

function PefTrend({ history, bestPef }) {
  const points = history.filter(h => h.pef_value).sort((a, b) => String(a.date).localeCompare(String(b.date)));
  if (points.length < 2) {
    return <p className="ui-muted">{points.length ? 'Mới có 1 lần đo; cần ít nhất 2 lần để xem xu hướng.' : 'Chưa có số đo PEF trong 14 ngày qua.'}</p>;
  }
  return (
    <div className="nc-trend" role="img" aria-label={`PEF 14 ngày: ${points.map(p => `${p.date} ${p.pef_value}`).join(', ')}`}>
      {points.map(h => {
        const ratio = Math.min(100, Math.round((h.pef_value / (bestPef || 500)) * 100));
        return (
          <div key={h.id || h.date} className="nc-trend-col" title={`${h.date}: ${h.pef_value} L/phút (${ratio}% nền)`}>
            <span className="nc-trend-val">{h.pef_value}</span>
            <span className={`nc-trend-bar bar-${(h.action_zone || 'unknown').toLowerCase()}`} style={{ height: `${ratio}%` }} />
            <span className="nc-trend-date">{String(h.date).slice(5)}</span>
          </div>
        );
      })}
    </div>
  );
}

export default function PatientDetail({ row, kase, plan, history, onAcknowledge, onOpenResolve }) {
  if (!row) return <aside className="nc-detail ui-empty" aria-label="Chi tiết bệnh nhân">Chọn một bệnh nhân hoặc một hồ sơ để xem chi tiết.</aside>;
  const bestPef = plan?.personal_best_pef || row.personal_best_pef;
  const latest = [...history].sort((a, b) => String(b.date).localeCompare(String(a.date)))[0] || null;
  return (
    <aside className="nc-detail" aria-label="Chi tiết bệnh nhân">
      <header className="nc-detail-head">
        <div>
          <h2 className="ui-section-title-lg">{row.patient_name}</h2>
          <span className="ui-mono">{row.code}</span>
        </div>
        <ZoneStatus zone={row.zone} />
      </header>

      {kase && <CaseCard kase={kase} onAcknowledge={onAcknowledge} onOpenResolve={onOpenResolve} />}
      {kase && <CaseChat caseId={kase.id} caseStatus={kase.case_status} />}

      <section className="ui-section">
        <h3 className="ui-section-title nc-h">Lần check-in gần nhất</h3>
        <LatestCheckin latest={latest} bestPef={bestPef} />
      </section>

      <section className="ui-section">
        <h3 className="ui-section-title nc-h">PEF 14 ngày</h3>
        <PefTrend history={history} bestPef={bestPef} />
      </section>

      <section className="ui-section">
        <h3 className="ui-section-title nc-h">Kế hoạch bác sĩ chốt</h3>
        {plan ? (
          <>
            <dl className="ui-kv">
              {plan.personal_best_pef ? (
                <>
                  <dt>PEF nền</dt><dd>{plan.personal_best_pef} L/phút</dd>
                  <dt>Ngưỡng</dt>
                  <dd className="nc-plain">
                    Xanh ≥ {Math.round(plan.personal_best_pef * plan.pef_yellow_pct / 100)} · Đỏ &lt; {Math.round(plan.personal_best_pef * plan.pef_red_pct / 100)} L/phút
                  </dd>
                </>
              ) : <><dt>PEF nền</dt><dd className="nc-plain">Chưa có — sàng lọc theo triệu chứng và SpO2</dd></>}
            </dl>
            {plan.doctor_notes && <p className="ui-muted nc-gap">{plan.doctor_notes}</p>}
            <ul className="nc-meds">
              {plan.items?.length ? plan.items.map((it, i) => (
                <li key={i}>
                  <strong>{it.title}</strong>{it.dosage ? ` — ${it.dosage}` : ''}
                  <span className="ui-muted"> · {it.schedule_times?.join(', ') || 'khi cần'}</span>
                </li>
              )) : <li className="ui-muted">Chưa có thuốc.</li>}
            </ul>
          </>
        ) : <p className="ui-muted">Đang tải kế hoạch…</p>}
      </section>
    </aside>
  );
}
