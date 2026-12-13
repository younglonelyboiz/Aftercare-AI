import React, { useState, useEffect } from 'react';
import PatientVitalsCard from './PatientVitalsCard';
import PatientSymptomsGrid from './PatientSymptomsGrid';
import PatientActionZoneCard from './PatientActionZoneCard';
import { evaluateScreener, confirmPatientSafety20m } from '../../services/api';
import { formatCheckinDateTimeVN } from '../../utils/patientDate';

export default function PatientCheckinForm({
  patientId,
  personalBestPef = null,
  actionPlan: _actionPlan,
  pef,
  setPef,
  spo2,
  setSpo2,
  symptoms = {},
  setSymptoms,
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

  const pefRatio = personalBestPef > 0 && pef ? Math.round((pef / personalBestPef) * 100) : null;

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
          pef_value: pef,
          spo2: noSpo2Device ? 98 : spo2,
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
  }, [patientId, pef, spo2, noSpo2Device, symptoms]);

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
      alert('Lỗi xác nhận an toàn: ' + (err.response?.data?.detail || err.message));
    }
  };

  const toggleSymptom = (key) => {
    if (!setSymptoms) return;
    setSymptoms((prev) => ({
      ...prev,
      [key]: !prev[key]
    }));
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

      <PatientSymptomsGrid
        symptoms={symptoms}
        toggleSymptom={toggleSymptom}
        carePlan={carePlan}
        medsTicked={medsTicked}
        setMedsTicked={setMedsTicked}
      />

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
