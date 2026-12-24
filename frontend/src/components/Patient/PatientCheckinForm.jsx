import React, { useState, useEffect } from 'react';
import { showNotice } from '../../utils/dialog';
import PatientVitalsCard from './PatientVitalsCard';
import PatientSymptomsGrid from './PatientSymptomsGrid';
import PatientMedsCheck from './PatientMedsCheck';
import PatientActionZoneCard from './PatientActionZoneCard';
import { evaluateScreener, confirmPatientSafety20m } from '../../services/api';
import { formatCheckinDateTimeVN } from '../../utils/patientDate';
import { validPef, validSpo2 } from '../../utils/vitals';
import useSettled from '../../hooks/useSettled';

export default function PatientCheckinForm({
  patientId,
  medicationState,
  personalBestPef = null,
  actionPlan: _actionPlan,
  pef,
  setPef,
  spo2,
  setSpo2,
  symptoms = {},
  setSymptoms,
  otherSymptom = '',
  setOtherSymptom,
  medsTicked = [],
  setMedsTicked,
  carePlan = null,
  currentZone = 'green',
  hasCheckedInToday = false,
  todaySavedCheckin = null,
  onOpenChatWithAlert,
  onSubmitCheckin
}) {
  const [countdownSeconds, setCountdownSeconds] = useState(1200);
  const [safetyConfirmed, setSafetyConfirmed] = useState(false);
  const [noSpo2Device, setNoSpo2Device] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [submitError, setSubmitError] = useState(null);

  const [screenerResult, setScreenerResult] = useState({
    risk_level: "NORMAL",
    matched_flags: [],
    matched_reasons: ["Các chỉ số sinh hiệu và triệu chứng ghi nhận đều trong giới hạn an toàn bình thường."],
    action_instructions: "Tình trạng ổn định. Tiếp tục duy trì phác đồ điều trị."
  });

  // Chỉ đánh giá khi số đo đã hợp lệ, tránh báo đỏ lúc đang gõ dở.
  const pefSettled = useSettled(pef);
  const spo2Settled = useSettled(spo2);
  const pefOk = validPef(pefSettled);
  const spo2Ok = validSpo2(spo2Settled);
  const pefRatio = personalBestPef > 0 && pefOk ? Math.round((pefOk / personalBestPef) * 100) : null;

  // Gọi evaluateScreener khi bệnh nhân thay đổi chỉ số
  useEffect(() => {
    let isMounted = true;
    const fetchScreener = async () => {
      try {
        const selectedList = [];
        if (symptoms.nightWaking) selectedList.push('night_waking');
        if (symptoms.relieverUsed) selectedList.push('reliever_frequent');
        if (symptoms.activityLimited) selectedList.push('activity_limited');
        if (symptoms.dangerSign) selectedList.push('severe_dyspnea');

        const result = await evaluateScreener({
          patient_id: patientId || 'BN-2026-ASTHMA-01',
          pef_value: pefOk,
          spo2: noSpo2Device ? 98 : spo2Ok,
          reliever_puffs: symptoms.relieverUsed ? 2 : 0,
          selected_symptoms: selectedList
        });

        if (isMounted && result) {
          setScreenerResult(result);
        }
      } catch (err) {
        console.error('Không thể đánh giá sàng lọc:', err);
      }
    };

    fetchScreener();
    return () => {
      isMounted = false;
    };
  }, [patientId, pefOk, spo2Ok, noSpo2Device, symptoms]);

  // Bộ đếm ngược 20 phút khi ở Vùng Vàng
  useEffect(() => {
    let timer = null;
    if (currentZone === 'yellow' && !safetyConfirmed) {
      timer = setInterval(() => {
        setCountdownSeconds((prev) => (prev > 0 ? prev - 1 : 0));
      }, 1000);
    } else {
      setCountdownSeconds(1200);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [currentZone, safetyConfirmed]);

  const handleConfirmSafety = async () => {
    try {
      await confirmPatientSafety20m(
        patientId || 'BN-2026-ASTHMA-01',
        'Bệnh nhân xác nhận đã dùng thuốc cắt cơn, nghỉ ngơi 20 phút và nhịp thở đã ổn định an toàn.'
      );
      setSafetyConfirmed(true);
    } catch (err) {
      showNotice({ tone: 'danger', title: 'Lỗi xác nhận an toàn', message: err.response?.data?.detail || err.message });
    }
  };

  const toggleSymptom = (key) => {
    if (!setSymptoms) return;
    // "Không có triệu chứng" loại trừ các triệu chứng khác và ngược lại.
    setSymptoms((prev) => {
      const on = !prev[key];
      if (key === 'none') {
        if (on) setOtherSymptom?.('');
        return on
          ? { ...prev, nightWaking: false, relieverUsed: false, activityLimited: false, dangerSign: false, none: true }
          : { ...prev, none: false };
      }
      return { ...prev, [key]: on, none: on ? false : prev.none };
    });
  };

  const changeOtherSymptom = (text) => {
    setOtherSymptom?.(text);
    if (text.trim() && symptoms.none) setSymptoms?.(prev => ({ ...prev, none: false }));
  };

  const handleSubmit = async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    if (isSubmitting) return;

    setIsSubmitting(true);
    setSubmitError(null);
    setSubmitSuccess(false);

    try {
      if (onSubmitCheckin) {
        await onSubmitCheckin({ noSpo2Device });
      }
      setSubmitSuccess(true);
      setTimeout(() => setSubmitSuccess(false), 5000);
    } catch (err) {
      setSubmitError(err.response?.data?.detail || err.message || 'Lỗi khi lưu kết quả check-in');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="pw-checkin-form">
      <div className="pw-checkin-grid">
      <div className="pw-checkin-col">
      <PatientVitalsCard
        pef={pef}
        setPef={setPef}
        personalBestPef={personalBestPef}
        pefRatio={pefRatio}
        currentZone={currentZone}
        spo2={spo2}
        setSpo2={setSpo2}
        noSpo2Device={noSpo2Device}
        setNoSpo2Device={setNoSpo2Device}
      />
      <PatientMedsCheck medicationState={medicationState} carePlan={carePlan} medsTicked={medsTicked} setMedsTicked={setMedsTicked} />
      </div>

      <PatientSymptomsGrid
        symptoms={symptoms}
        toggleSymptom={toggleSymptom}
        otherSymptom={otherSymptom}
        onOtherSymptomChange={changeOtherSymptom}
      />
      </div>

      {/* Phân biệt bản xem trước (chưa lưu) với bản đã lưu hôm nay */}
      <div className="pw-save-state">
        <p className="ui-muted">
          Phân tầng bên dưới đang tính xem trước theo chỉ số biểu mẫu hiện tại (chưa tự lưu nếu bạn chưa bấm Lưu đánh giá hôm nay).
        </p>
        {hasCheckedInToday && todaySavedCheckin ? (
          <p><strong>Đã gửi hôm nay: {formatCheckinDateTimeVN(todaySavedCheckin)}</strong></p>
        ) : (
          <p><strong>Hôm nay chưa có bản ghi đã lưu</strong></p>
        )}
      </div>

      <PatientActionZoneCard
        zone={currentZone}
        screenerResult={screenerResult}
        countdownSeconds={countdownSeconds}
        safetyConfirmed={safetyConfirmed}
        onConfirmSafety={handleConfirmSafety}
        onOpenChatWithAlert={onOpenChatWithAlert}
      />

      {submitSuccess && (
        <div className="ui-callout ui-callout-ok" role="status">
          <p>Đã lưu đánh giá sức khỏe hôm nay thành công! Dữ liệu đã đồng bộ tới điều dưỡng.</p>
        </div>
      )}

      {submitError && (
        <div className="ui-callout ui-callout-danger" role="alert">
          <p>Lỗi: {submitError}</p>
        </div>
      )}

      <div className="pw-save-bar">
        <p className="ui-muted">Kết quả sẽ được ghi vào lịch theo dõi 14 ngày và đồng bộ tới hệ thống.</p>
        <button
          type="button"
          onClick={handleSubmit}
          disabled={isSubmitting}
          className="ui-btn ui-btn-primary"
        >
          {isSubmitting ? (
            <>
              <span className="ui-spin pw-spinner" aria-hidden="true" />
              Đang lưu đánh giá...
            </>
          ) : (
            'Lưu đánh giá hôm nay'
          )}
        </button>
      </div>
    </div>
  );
}
