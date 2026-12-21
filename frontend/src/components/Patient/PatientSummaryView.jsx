import React from 'react';
import { fmtDate } from '../../utils/format';

const NOT_UPDATED = 'Chưa cập nhật';
const present = (v) => (v === undefined || v === null || v === '' || v === '--' ? null : v);

export default function PatientSummaryView({ profile }) {
  if (!profile) {
    return (
      <div className="pw-empty-inline ui-empty">
        <p><strong>Chưa có thông tin hồ sơ bệnh án</strong></p>
        <p>Dữ liệu hồ sơ sẽ tự động đồng bộ từ hệ thống bệnh viện.</p>
      </div>
    );
  }

  const { patient_info = {}, clinical_status = {}, current_medications = {}, follow_up = {}, action_plan_rules = {} } = profile;

  return (
    <div className="pw-summary">
      <section aria-label="Tóm tắt thông tin bệnh nhân" className="ui-section">
        <div className="ui-section-head">
          <h2 className="ui-section-title ui-section-title-lg">Hồ sơ xuất viện &amp; kế hoạch cá nhân</h2>
          <span className="ui-mono">{patient_info.patient_id || ''}</span>
        </div>
        <dl className="ui-kv">
          <dt>Họ và tên</dt>
          <dd>{patient_info.full_name || 'Bệnh nhân'}</dd>
          <dt>Tuổi và giới tính</dt>
          <dd>
            {[present(patient_info.age) && `${patient_info.age} tuổi`, present(patient_info.gender)].filter(Boolean).join(' • ') || NOT_UPDATED}
          </dd>
          <dt>Xuất viện</dt>
          <dd>{present(patient_info.discharge_date) ? fmtDate(patient_info.discharge_date) : NOT_UPDATED}</dd>
          <dt>Bệnh viện theo dõi</dt>
          <dd>{present(follow_up.hospital) || NOT_UPDATED}</dd>
          <dt>Tái khám dự kiến</dt>
          <dd>{present(follow_up.next_appointment) || NOT_UPDATED}</dd>
        </dl>
      </section>

      <section aria-label="Mức chuẩn sinh hiệu lâm sàng" className="ui-section">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Mức chuẩn sinh hiệu cá nhân (personal best)</h3>
        </div>
        <dl className="ui-kv">
          <dt>PEF tốt nhất</dt>
          <dd>{clinical_status.personal_best_pef ? `${clinical_status.personal_best_pef} L/phút` : 'Chưa có'}</dd>
          <dt>SpO₂ nền</dt>
          <dd>{clinical_status.baseline_spo2 ? `${clinical_status.baseline_spo2}%` : NOT_UPDATED}</dd>
          <dt>Chẩn đoán ra viện</dt>
          <dd>{present(clinical_status.diagnosis) || NOT_UPDATED}</dd>
          <dt>Dị nguyên cần tránh</dt>
          <dd>
            {clinical_status.known_triggers?.length > 0
              ? clinical_status.known_triggers.join(', ')
              : NOT_UPDATED}
          </dd>
        </dl>
        <p className="ui-muted ui-small pw-section-lead">
          PEF tốt nhất là mốc 100% để phân vùng vàng (60–80%) và đỏ (dưới 60%).
        </p>
      </section>

      <section aria-label="Phác đồ thuốc điều trị" className="ui-section">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Phác đồ thuốc ra viện</h3>
        </div>
        <dl className="ui-kv">
          <dt>Thuốc duy trì hằng ngày</dt>
          <dd className="pw-plain">{current_medications.controller_med || NOT_UPDATED}</dd>
          <dt>Thuốc cắt cơn khi có triệu chứng</dt>
          <dd className="pw-plain">{current_medications.reliever_med || NOT_UPDATED}</dd>
        </dl>
      </section>

      {action_plan_rules && (
        <section aria-label="Hướng dẫn vùng hành động" className="ui-section">
          <div className="ui-section-head">
            <h3 className="ui-section-title">Hướng dẫn phân vùng hành động cá nhân</h3>
          </div>

          <div className="pw-zone-rules">
            {action_plan_rules.green_zone && (
              <div>
                <strong className="ui-status ui-status-ok">Vùng xanh (PEF ≥ 80%)</strong>
                <p className="pw-pre">{action_plan_rules.green_zone}</p>
              </div>
            )}
            {action_plan_rules.yellow_zone && (
              <div>
                <strong className="ui-status ui-status-warn">Vùng vàng (PEF 60–80%)</strong>
                <p className="pw-pre">{action_plan_rules.yellow_zone}</p>
              </div>
            )}
            {action_plan_rules.red_zone && (
              <div>
                <strong className="ui-status ui-status-danger">Vùng đỏ (PEF &lt; 60%)</strong>
                <p className="pw-pre">{action_plan_rules.red_zone}</p>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
