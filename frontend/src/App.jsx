import React, { useState, useEffect } from 'react';
import Header from './components/Header';
import FloatingChatWidget from './components/ChatWidget/FloatingChatWidget';
import { PREFILL_CHECKIN_EVENT } from './components/ChatWidget/chatUtils';
import NurseCommandCenter from './components/Nurse/NurseCommandCenter';
import AdminPanel from './components/Auth/AdminPanel';
import AuthenticatedShell from './components/Layout/AuthenticatedShell';
import { showNotice } from './utils/dialog';
import PatientDashboard from './components/Patient/PatientDashboard';
import { validPef, validSpo2, PEF_RANGE, SPO2_RANGE } from './utils/vitals';
import useSettled from './hooks/useSettled';
import { describeFields } from './utils/symptomFields';
import {
  getPatients,
  getPatientDetail,
  getCarePlan,
  getCheckinHistory,
  getActiveReminders,
  actOnReminder,
  submitCheckin
} from './services/api';

export default function App({ user, onLogout }) {
  const [currentPortal, setCurrentPortal] = useState(user.role === 'admin' ? 'admin' : user.role === 'nurse' ? 'nurse' : 'patient');
  const [patients, setPatients] = useState([]);
  const [selectedPatientId, setSelectedPatientId] = useState(user.patient_id || '');
  const [patientProfile, setPatientProfile] = useState(null);
  const [carePlan, setCarePlan] = useState(null);
  const [history, setHistory] = useState([]);
  const [reminders, setReminders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [patientLoadError, setPatientLoadError] = useState(null);

  // Check-in State
  // Ô trống cho tới khi bệnh nhân nhập: không tự điền chỉ số nền (lưu nhầm thành số bệnh nhân khai)
  const [pef, setPef] = useState(null);
  const [spo2, setSpo2] = useState(null);
  // Vùng do server tính cho lần lưu gần nhất; xoá khi bệnh nhân sửa lại số liệu
  const [serverZone, setServerZone] = useState(null);
  const [symptoms, setSymptoms] = useState({
    nightWaking: false,
    relieverUsed: false,
    activityLimited: false,
    dangerSign: false,
    none: false // "Không có triệu chứng": chỉ để bệnh nhân xác nhận, không tính vùng
  });
  const [otherSymptom, setOtherSymptom] = useState(''); // triệu chứng tự nhập, lưu vào loi_ke_goc cho điều dưỡng đọc
  const [medsTicked, setMedsTicked] = useState([]); // 'med_key@HH:MM' (theo lịch) hoặc 'med_key' (khi cần)

  // Trợ lý điền sẵn form check-in (thẻ "dien_checkin"): chỉ điền ô, bệnh nhân tự bấm Gửi.
  useEffect(() => {
    const onPrefill = e => {
      const p = e.detail || {};
      if (Number.isFinite(p.pef)) setPef(p.pef);
      if (Number.isFinite(p.spo2)) setSpo2(p.spo2);
      if (p.symptoms) setSymptoms(prev => ({ ...prev, ...p.symptoms, dangerSign: prev.dangerSign }));
      setServerZone(null);
    };
    window.addEventListener(PREFILL_CHECKIN_EVENT, onPrefill);
    return () => window.removeEventListener(PREFILL_CHECKIN_EVENT, onPrefill);
  }, []);

  // Chatbot state
  const [isChatOpen, setIsChatOpen] = useState(false);
  const [initialAlertMessage, setInitialAlertMessage] = useState(null);

  const selectPatient = (pid) => {
    if (pid !== selectedPatientId) {
      setInitialAlertMessage(null);
      setIsChatOpen(false);
      setSelectedPatientId(pid);
    }
  };

  // 1. Load sample patients
  useEffect(() => {
    const fetchPatients = async () => {
      try {
        const data = await getPatients();
        setPatients(data);
        // Quản trị viên chỉ quản lý tài khoản: không mở hồ sơ lâm sàng nào.
        const initialId = user.role === 'admin' ? '' : user.patient_id || data[0]?.patient_id || '';
        setSelectedPatientId(initialId);
        if (!initialId) setLoading(false);
      } catch (err) {
        console.error('Lỗi tải danh sách bệnh nhân:', err);
        setLoading(false);
      }
    };
    fetchPatients();
  }, [user.patient_id]);

  // 2. Load detailed profile, Care Plan, Reminders & History when patient changes
  const loadPatientData = async (pid, isInitial = false) => {
    if (!pid) return;
    setPatientLoadError(null);
    if (isInitial || !patientProfile) {
      setLoading(true);
      setPatientProfile(null); setCarePlan(null); setHistory([]); setReminders([]);
    }
    try {
      const [detail, plan, hist, rems] = await Promise.allSettled([
        getPatientDetail(pid),
        getCarePlan(pid),
        getCheckinHistory(pid, 14),
        getActiveReminders(pid)
      ]);

      if (detail.status === 'fulfilled') {
        setPatientProfile(detail.value);
      }

      if (plan.status === 'fulfilled') {
        setCarePlan(plan.value);
      } else if (isInitial) {
        setCarePlan(null);
      }

      if (hist.status === 'fulfilled') {
        setHistory(hist.value);
      }

      if (rems.status === 'fulfilled') {
        setReminders(rems.value);
      }

      if (detail.status === 'rejected' && hist.status === 'rejected') {
        setPatientLoadError('Không thể tải dữ liệu bệnh nhân. Vui lòng kiểm tra kết nối và thử lại.');
      }
    } catch (err) {
      console.error('Lỗi tải dữ liệu bệnh nhân:', err);
      setPatientLoadError('Không thể tải dữ liệu bệnh nhân. Vui lòng thử lại.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedPatientId) {
      loadPatientData(selectedPatientId, true);
    }
  }, [selectedPatientId]);

  // Calculate Action Zone
  // Bệnh nhân chưa có PEF nền (chỉ theo dõi SpO2) thì không xét PEF, giống engine phân tầng của server.
  const personalBest = carePlan?.personal_best_pef || patientProfile?.clinical_status?.personal_best_pef || null;
  // Giá trị đang gõ dở (vd SpO₂ "9") chưa được dùng để phân vùng.
  // Chờ người dùng ngừng gõ 2,5 giây rồi mới phân vùng.
  const pefSettled = useSettled(pef);
  const spo2Settled = useSettled(spo2);
  const pefOk = validPef(pefSettled);
  const spo2Ok = validSpo2(spo2Settled);
  const pefRatio = personalBest && pefOk ? (pefOk / personalBest) * 100 : null;
  const redPct = carePlan?.pef_red_pct ?? 60;
  const yellowPct = carePlan?.pef_yellow_pct ?? 80;

  // Xem trước phía client; sau khi lưu thì hiển thị đúng kết quả server trả về.
  let previewZone = 'green';
  if ((pefRatio !== null && pefRatio < redPct) || (spo2Ok != null && spo2Ok < 92) || symptoms.dangerSign) {
    previewZone = 'red';
  } else if ((pefRatio !== null && pefRatio < yellowPct) || (spo2Ok != null && spo2Ok < 95)
    || symptoms.nightWaking || symptoms.relieverUsed || symptoms.activityLimited) {
    previewZone = 'yellow';
  }
  const currentZone = serverZone || previewZone;
  useEffect(() => { setServerZone(null); }, [pefSettled, spo2Settled, symptoms]);

  // Handle Proactive Trigger to open chat
  const handleOpenChatWithAlert = (targetZone) => {
    const zone = targetZone || currentZone;
    const name = patientProfile?.patient_info?.full_name || 'Bác';
    const reliever = patientProfile?.current_medications?.reliever_med || 'Thuốc cắt cơn Ventolin';

    if (zone === 'red' || zone === 'RED_ZONE') {
      setInitialAlertMessage({
        safety_status: 'RED_ZONE',
        text: `🚨 CẢNH BÁO CỜ ĐỎ CẤP CỨU: Chỉ số của ${name} (PEF ${pef ?? 'chưa đo'}, SpO2 ${spo2 != null ? `${spo2}%` : 'chưa đo'}) hoặc triệu chứng đang ở mức NGUY KỊCH.\n\n1. Hãy ngồi thẳng, hơi cúi người ra trước, tuyệt đối không nằm.\n2. Dùng ngay ${reliever}.\n3. Nhờ người thân gọi ngay Cấp cứu 115 hoặc đưa tới cơ sở y tế gần nhất!`
      });
      setIsChatOpen(true);
    } else if (zone === 'yellow' || zone === 'YELLOW_ZONE') {
      setInitialAlertMessage({
        safety_status: 'YELLOW_ZONE',
        text: `⚠️ CẢNH BÁO VÙNG VÀNG: Bệnh nhân ${name} đang có dấu hiệu hen bùng phát (${pef != null ? `PEF ${pef} L/phút` : `SpO₂ ${spo2 ?? '?'}%`}${pefRatio !== null ? ` = ${Math.round(pefRatio)}% mức tốt nhất` : ''}).\n\nHãy xịt ngay ${reliever} theo phác đồ Vùng Vàng. Nghỉ ngơi và theo dõi lại nhịp thở sau 20-30 phút.`
      });
      setIsChatOpen(true);
    } else {
      setIsChatOpen(true);
    }
  };

  // Submit check-in to PostgreSQL backend
  const handleSubmitCheckin = async ({ noSpo2Device = false } = {}) => {
    if (pef == null && (noSpo2Device || spo2 == null)) {
      throw new Error('Hãy nhập ít nhất một chỉ số: PEF hoặc SpO₂.');
    }
    if (pef != null && validPef(pef) == null) {
      throw new Error(`PEF phải trong khoảng ${PEF_RANGE[0]}–${PEF_RANGE[1]} L/phút.`);
    }
    if (!noSpo2Device && spo2 != null && validSpo2(spo2) == null) {
      throw new Error(`SpO₂ phải trong khoảng ${SPO2_RANGE[0]}–${SPO2_RANGE[1]}%.`);
    }
    try {
      const res = await submitCheckin({
        patient_id: selectedPatientId,
        pef_value: pef,
        spo2_value: noSpo2Device ? null : spo2,
        spo2_no_device: noSpo2Device,
        symptoms: symptoms,
        meds_taken: medsTicked,
        reliever_puffs: symptoms.relieverUsed ? 2 : 0,
        notes: otherSymptom.trim() || null
      });

      // Reload history
      loadPatientData(selectedPatientId);
      setOtherSymptom('');
      if (res.action_zone) setServerZone(res.action_zone.toLowerCase());

      // Trợ lý đọc ô "Triệu chứng khác" như tin nhắn chat; báo lại cho bệnh nhân biết đã ghi nhận gì.
      const fromNote = describeFields(res.tu_loi_ke);
      if (fromNote.length) {
        const alerted = res.action_zone === 'RED' || res.action_zone === 'YELLOW'; // DO/VANG tự mở hồ sơ cho điều dưỡng
        showNotice({ tone: alerted ? 'danger' : 'ok', title: 'Trợ lý đã đọc phần bạn tự nhập',
          message: `Đã tính vào đánh giá: ${fromNote.join('; ')}.${alerted ? ' Điều dưỡng đã được báo.' : ''}` });
      }
      if (res.action_zone === 'RED') {
        handleOpenChatWithAlert('red');
      } else if (res.action_zone === 'YELLOW') {
        handleOpenChatWithAlert('yellow');
      } else if (!fromNote.length) {
        showNotice({ tone: 'ok', title: 'Đã lưu check-in', message: 'Bạn đang ở vùng xanh: hen được kiểm soát tốt. Tiếp tục dùng thuốc theo kế hoạch.' });
      }
    } catch (err) {
      showNotice({ tone: 'danger', title: 'Chưa lưu được check-in', message: err.message });
      throw err;
    }
  };

  // Nhắc nhở: tải lại mỗi phút (nhắc mới đến giờ) và sau khi đổi đồng hồ demo
  const reloadReminders = async () => {
    if (!selectedPatientId) return;
    try { setReminders(await getActiveReminders(selectedPatientId)); } catch { /* giữ danh sách cũ */ }
  };
  useEffect(() => {
    if (!selectedPatientId || user?.role !== 'patient') return undefined;
    const t = setInterval(reloadReminders, 60000);
    return () => clearInterval(t);
  }, [selectedPatientId, user?.role]);

  // Reminder Actions
  const handleAcknowledgeReminder = async (remId) => {
    try {
      await actOnReminder(remId, 'ACKNOWLEDGE');
      setReminders(prev => prev.filter(r => r.id !== remId));
      showNotice({ tone: 'ok', title: 'Đã ghi nhận', message: 'Lần dùng thuốc hoặc đo PEF này đã được lưu để điều dưỡng theo dõi.' });
    } catch (err) {
      showNotice({ tone: 'danger', title: 'Chưa ghi nhận được', message: err.message });
    }
  };

  const handleSnoozeReminder = async (remId) => {
    try {
      await actOnReminder(remId, 'SNOOZE');
      setReminders(prev => prev.filter(r => r.id !== remId));
      showNotice({ tone: 'info', title: 'Đã hoãn nhắc nhở', message: 'Hệ thống sẽ nhắc lại bạn sau 15 phút.' });
    } catch (err) {
      showNotice({ tone: 'danger', title: 'Chưa hoãn được nhắc nhở', message: err.message });
    }
  };


  // Cổng điều dưỡng tự tải dữ liệu riêng: không thay cả trang bằng màn hình chờ khi đổi bệnh nhân
  // (nếu không, cổng bị dựng lại từ đầu: mất tab đang mở, trang nháy).
  if (loading && (currentPortal !== 'nurse' || patients.length === 0)) {
    return (
      <div className="app-loading-state">
        Đang khởi động hệ thống Aftercare-AI...
      </div>
    );
  }

  const isPatientPortal =
    currentPortal === 'patient' &&
    Boolean(selectedPatientId) &&
    !(currentPortal === 'admin' && user.role === 'admin');

  return (
    <AuthenticatedShell currentPortal={currentPortal}>
      {/* 1. Header & Switcher (Patient Portal hosts its own unified Wellness sidebar + topbar) */}
      {!isPatientPortal && (
        <Header
          user={user}
          onLogout={onLogout}
          patients={patients}
          selectedPatientId={selectedPatientId}
          onSelectPatient={selectPatient}
          currentPortal={currentPortal}
          onSwitchPortal={setCurrentPortal}
        />
      )}

      {/* 2. Conditional Portal Rendering */}
      {currentPortal === 'admin' && user.role === 'admin' ? <AdminPanel user={user} patients={patients} /> : !selectedPatientId ? <p>Chưa có bệnh nhân trong phạm vi truy cập. Vui lòng liên hệ quản trị viên để được phân công.</p> : currentPortal === 'nurse' && user.role !== 'patient' ? (
        /* PORTAL ĐIỀU DƯỠNG (CLINICAL COMMAND CENTER) */
        <main className="nurse-portal-wrap">
          <NurseCommandCenter
            patients={patients}
            selectedPatientId={selectedPatientId}
            onSelectPatientId={selectPatient}
          />
        </main>
      ) : (
        /* PORTAL BỆNH NHÂN (PATIENT WELLNESS & CHECKIN) */
        <PatientDashboard
          profile={patientProfile}
          history={history}
          carePlan={carePlan}
          checkinProps={{
            patientId: selectedPatientId,
            personalBestPef: personalBest,
            actionPlan: patientProfile?.action_plan_rules,
            pef, setPef, spo2, setSpo2, symptoms, setSymptoms, otherSymptom, setOtherSymptom, medsTicked, setMedsTicked, carePlan,
            currentZone, onOpenChatWithAlert: handleOpenChatWithAlert, onSubmitCheckin: handleSubmitCheckin,
          }}
          onOpenChat={() => { setInitialAlertMessage(null); setIsChatOpen(true); }}
          user={user}
          patients={patients}
          selectedPatientId={selectedPatientId}
          onSelectPatient={selectPatient}
          currentPortal={currentPortal}
          onSwitchPortal={setCurrentPortal}
          onLogout={onLogout}
          reminders={reminders}
          onAcknowledgeReminder={handleAcknowledgeReminder}
          onSnoozeReminder={handleSnoozeReminder}
          loadError={patientLoadError}
          onRetryLoad={() => loadPatientData(selectedPatientId, true)}
        />
      )}

      {/* 3. Floating Popup Chatbot Widget */}
      {/* Trợ lý chỉ dành cho bệnh nhân (backend /chat từ chối vai trò khác). */}
      {user.role === 'patient' && selectedPatientId && <FloatingChatWidget
        key={`${user.id}:${selectedPatientId}`}
        patientId={selectedPatientId}
        patientName={patientProfile?.patient_info?.full_name}
        isOpen={isChatOpen}
        setIsOpen={setIsChatOpen}
        initialAlertMessage={initialAlertMessage}
        patientLauncher={isPatientPortal && user.role === 'patient'}
        hideFab={isPatientPortal && user.role !== 'patient'}
      />}
    </AuthenticatedShell>
  );
}

