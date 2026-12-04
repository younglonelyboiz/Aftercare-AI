import React, { useState, useEffect } from 'react';
import {
  Activity,
  RefreshCw,
  TrendingUp,
  Settings,
  Clock,
  User,
  Pill
} from 'lucide-react';
import {
  getNurseOverview,
  getCarePlan,
  getCheckinHistory,
  getActiveAlertTickets,
  acknowledgeAlertTicket,
  escalateAlertTicket,
  resolveAlertTicket
} from '../../services/api';
import LiveAlertBanner from './LiveAlertBanner';
import TicketResolveModal from './TicketResolveModal';
import NotificationToast from '../Common/NotificationToast';
import { medicalAudioAlert } from '../../utils/audioAlert';
import './nurse.css';

// Danh mục nhãn cảnh báo sinh từ Chatbot (W07-T5.1)
const CHATBOT_ALERT_TYPES = new Set([
  'CHAT_RED_FLAG_DETECTION',
  'CHAT_YELLOW_ZONE_ALERT',
  'MEDICATION_NONADHERENCE_INTENT',
  'MENTAL_HEALTH_CONCERN',
  'SYSTEM_DEGRADED_PATIENT_UNSERVED',
]);

export function isChatbotTicket(ticket) {
  if (!ticket) return false;
  return (
    ticket.source_channel === 'CHATBOT' ||
    ticket.clinical_data?.source === 'CHAT' ||
    CHATBOT_ALERT_TYPES.has(ticket.alert_type)
  );
}

export default function NurseCommandCenter({ patients = [], selectedPatientId, onSelectPatientId }) {
  const [patientsOverview, setPatientsOverview] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedPid, setSelectedPid] = useState(selectedPatientId || '');
  const [selectedPlan, setSelectedPlan] = useState(null);
  const [patientHistory, setPatientHistory] = useState([]);

  // REAL-TIME ESCALATION & ALERT TICKETS STATES (W06)
  const [tickets, setTickets] = useState([]);
  const [isMuted, setIsMuted] = useState(false);
  const [resolvingTicket, setResolvingTicket] = useState(null);

  // NOTIFICATION TOAST UI (Thay thế hoàn toàn window.alert mặc định)
  const [toast, setToast] = useState({ show: false, type: 'info', title: '', message: '', stats: null });
  const showToast = (config) => {
    setToast({ show: true, stats: null, duration: 3000, ...config });
  };
  const closeToast = () => {
    setToast((prev) => ({ ...prev, show: false }));
  };

  // Map tên bệnh nhân theo ID
  const patientNameMap = React.useMemo(() => {
    const map = {
      'BN-2026-ASTHMA-01': 'Nguyễn Văn An (28t)',
      'BN-2026-ASTHMA-02': 'Trần Thị Mai (61t)',
      'BN-2026-ASTHMA-03': 'Lê Hoàng Long (45t)'
    };
    if (patients && patients.length > 0) {
      patients.forEach(p => {
        map[p.patient_id] = p.age && p.age !== '--' ? `${p.full_name} (${p.age}t)` : p.full_name;
      });
    }
    return map;
  }, [patients]);

  const codeMap = React.useMemo(() => Object.fromEntries((patients || []).map(p => [p.patient_id, p.code])), [patients]);

  const handleSelectPatient = async (pid) => {
    if (!pid) return;
    setSelectedPid(pid);
    if (onSelectPatientId) {
      onSelectPatientId(pid);
    }
    try {
      const plan = await getCarePlan(pid);
      setSelectedPlan(plan);

      const hist = await getCheckinHistory(pid, 14);
      setPatientHistory(hist || []);
    } catch (err) {
      console.error('Lỗi tải chi tiết bệnh nhân:', err);
    }
  };

  const fetchOverview = async () => {
    try {
      setLoading(true);
      const data = await getNurseOverview();
      setPatientsOverview(data || []);

      const targetId = selectedPid || (data && data.length > 0 ? data[0].patient_id : '');
      handleSelectPatient(targetId);
    } catch (err) {
      console.error('Lỗi tải tổng quan điều dưỡng:', err);
      // Fallback nếu API có độ trễ
      if (selectedPid) handleSelectPatient(selectedPid);
    } finally {
      setLoading(false);
    }
  };

  // 1. Tải danh sách vé cảnh báo từ Server
  const fetchTickets = async () => {
    try {
      const activeTickets = await getActiveAlertTickets();
      setTickets(activeTickets || []);
      // Nếu có vé P0_CRITICAL trạng thái OPEN thì phát còi báo động
      const hasOpenP0 = activeTickets && activeTickets.some(t => t.priority === 'P0_CRITICAL' && t.status === 'OPEN');
      if (hasOpenP0 && !isMuted) {
        medicalAudioAlert.startP0Siren();
      } else {
        medicalAudioAlert.stop();
      }
    } catch (err) {
      console.warn('Lỗi tải danh sách vé cảnh báo:', err);
    }
  };

  // 2. Hỏi lại danh sách hồ sơ mỗi 15 giây (backend chưa có kênh đẩy realtime).
  //    Hồ sơ mới xuất hiện -> phát chuông (KHẨN = còi, còn lại = bíp) nếu chưa tắt tiếng.
  const seenTicketIds = React.useRef(null);
  useEffect(() => {
    let stopped = false;
    const poll = async () => {
      try {
        const data = await getActiveAlertTickets();
        if (stopped) return;
        const ids = new Set(data.map(t => t.id));
        if (seenTicketIds.current) {
          const fresh = data.filter(t => !seenTicketIds.current.has(t.id));
          if (fresh.length) {
            if (!isMuted) {
              if (fresh.some(t => t.priority === 'P0_CRITICAL')) medicalAudioAlert.startP0Siren();
              else medicalAudioAlert.playWarningBeep();
            }
            fetchOverview();
          }
        }
        seenTicketIds.current = ids;
        setTickets(data);
      } catch {
        // mất kết nối tạm thời: lần hỏi sau thử lại
      }
    };
    poll();
    const timer = setInterval(poll, 15000);
    return () => {
      stopped = true;
      clearInterval(timer);
      medicalAudioAlert.stop();
    };
  }, [isMuted]);

  // Handlers thao tác vé
  const handleAcknowledgeTicket = async (ticketId) => {
    try {
      await acknowledgeAlertTicket(ticketId, 'Điều dưỡng trực ban');
      medicalAudioAlert.stop();
      fetchTickets();
      showToast({
        type: 'info',
        title: 'Đã Tiếp Nhận Ca',
        message: 'Đã ngắt còi báo động. Vui lòng liên hệ hỗ trợ bệnh nhân.'
      });
    } catch (err) {
      showToast({ type: 'error', title: 'Lỗi Tiếp Nhận', message: err.message });
    }
  };

  const handleResolveTicket = async (ticketId, nurseName, notes) => {
    try {
      await resolveAlertTicket(ticketId, nurseName, notes);
      medicalAudioAlert.stop();
      fetchTickets();
      fetchOverview();
      showToast({
        type: 'success',
        title: 'Đã Đóng Ca Can Thiệp Thành Công',
        message: 'Biên bản xử lý lâm sàng đã được lưu vào hệ thống kiểm toán y tế.'
      });
    } catch (err) {
      showToast({ type: 'error', title: 'Lỗi Xử Lý Ca', message: err.message });
    }
  };

  const handleEscalateTicket = async (ticketId, notes) => {
    await escalateAlertTicket(ticketId, notes);
    medicalAudioAlert.stop();
    fetchTickets();
    showToast({ type: 'info', title: 'Đã chuyển bác sĩ', message: 'Hồ sơ chờ bác sĩ phụ trách quyết định; bạn sẽ thấy lại khi có quyết định.' });
  };

  const handleToggleMute = () => {
    const nextMuted = medicalAudioAlert.toggleMute();
    setIsMuted(nextMuted);
    showToast({
      type: nextMuted ? 'warning' : 'info',
      title: nextMuted ? 'Đã Tắt Chuông Báo Động' : 'Đã Bật Chuông Báo Động',
      message: nextMuted ? 'Âm thanh cảnh báo sẽ tạm thời không phát.' : 'Hệ thống sẽ phát còi khi có ca P0 nguy cấp.'
    });
  };

  useEffect(() => {
    fetchOverview();
  }, []);

  const selectedPatientName = patientNameMap[selectedPid] || selectedPid;

  return (
    <div className="nurse-command-center">
      {/* Toast Notification UI */}
      <NotificationToast toast={toast} onClose={closeToast} />

      {/* Vùng 1 (Trên cùng): Banner hồ sơ đang cần xử lý */}
      <LiveAlertBanner
        tickets={tickets}
        onAcknowledge={handleAcknowledgeTicket}
        onOpenResolve={(t) => setResolvingTicket(t)}
        isMuted={isMuted}
        onToggleMute={handleToggleMute}
      />

      {/* Thanh tiêu đề cổng điều dưỡng */}
      <section className="nurse-header" aria-label="Tổng quan điều dưỡng">
        <div className="nurse-header-title-row">
          <span className="nurse-header-icon" aria-hidden="true">
            <Activity size={18} />
          </span>
          <div>
            <h2>Trung tâm điều dưỡng theo dõi sau xuất viện</h2>
            <p>Phân loại mức độ ưu tiên theo phác đồ GINA và tiếp nhận cảnh báo lâm sàng.</p>
          </div>
        </div>

        <button type="button" className="btn-refresh" onClick={fetchOverview} disabled={loading}>
          <RefreshCw size={14} className={loading ? 'spin' : ''} aria-hidden="true" />
          <span>Làm mới dữ liệu</span>
        </button>
      </section>

      <div className="nurse-layout-grid">
        {/* Vùng 2 (Trái): Danh sách bệnh nhân theo độ ưu tiên */}
        <section className="nurse-patient-list-card" aria-label="Danh sách bệnh nhân">
          <div className="nurse-list-header">
            <div className="nurse-list-title-row">
              <h3>Danh sách bệnh nhân ({patientsOverview.length})</h3>
              <span className="nurse-triage-pill">Ưu tiên phân tầng</span>
            </div>
            <span className="sort-hint">Thứ tự: Cấp cứu · Cảnh báo · Ổn định</span>
          </div>

          <div className="patient-cards-scroll">
            {patientsOverview.map((item) => {
              const zone = item.latest_checkin?.action_zone || 'UNKNOWN';
              const isSelected = selectedPid === item.patient_id;
              const nameDisplay = patientNameMap[item.patient_id] || item.patient_id;
              const patientTickets = tickets.filter((t) => t.patient_id === item.patient_id && t.status !== 'RESOLVED');
              const chatTicket = patientTickets.find((t) => isChatbotTicket(t));

              return (
                <button
                  type="button"
                  key={item.patient_id}
                  aria-pressed={isSelected}
                  className={`nurse-p-card zone-border-${zone.toLowerCase()} ${isSelected ? 'active' : ''}`}
                  onClick={() => handleSelectPatient(item.patient_id)}
                >
                  <div className="p-card-top">
                    <div className="p-card-name-group">
                      <div className="p-card-name">{nameDisplay}</div>
                      <span className="p-card-id">{codeMap[item.patient_id] || item.patient_id}</span>
                    </div>

                    <span className={`zone-chip zone-${zone.toLowerCase()}`}>
                      <span className={`status-circle status-${zone.toLowerCase()}`} aria-hidden="true" />
                      <span>
                        {zone === 'RED' && 'Cấp cứu'}
                        {zone === 'YELLOW' && 'Cảnh báo'}
                        {zone === 'GREEN' && 'Ổn định'}
                        {zone === 'UNKNOWN' && 'Chưa đo'}
                      </span>
                    </span>
                  </div>

                  <div className="p-card-stats">
                    <div className="stat-col">
                      <span className="lbl">PEF gần nhất</span>
                      <strong className="val">
                        {item.latest_checkin?.pef_value ? `${item.latest_checkin.pef_value} L/m` : '---'}
                      </strong>
                      <small className="sub">Chuẩn: {item.personal_best_pef}</small>
                    </div>

                    <div className="stat-col">
                      <span className="lbl">SpO2</span>
                      <strong className={`val ${(item.latest_checkin?.spo2_value && item.latest_checkin.spo2_value < 92) ? 'is-low' : ''}`}>
                        {item.latest_checkin?.spo2_value ? `${item.latest_checkin.spo2_value}%` : '---'}
                      </strong>
                      <small className="sub">
                        {item.latest_checkin?.spo2_value ? (item.latest_checkin.spo2_value < 92 ? 'Thiếu oxy' : 'Bình thường') : 'Chưa đo'}
                      </small>
                    </div>

                    <div className="stat-col">
                      <span className="lbl">Tuân thủ 7 ngày</span>
                      <strong className="val is-primary">{item.adherence_rate_7d}%</strong>
                      <div className="adherence-bar-bg">
                        <div className="adherence-bar-fill" style={{ width: `${item.adherence_rate_7d}%` }} />
                      </div>
                    </div>
                  </div>

                  {chatTicket && (
                    <div className={`chatbot-alert-badge ${chatTicket.priority === 'P0_CRITICAL' ? 'is-critical' : ''}`}>
                      <span>Nguồn: Chatbot ({chatTicket.priority})</span> — <span>{chatTicket.trigger_reason}</span>
                    </div>
                  )}

                  {item.has_overdue_reminders && (
                    <div className="overdue-reminder-note">
                      <Clock size={12} aria-hidden="true" />
                      <span>Có lịch xịt thuốc / đo PEF chưa xác nhận</span>
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </section>

        {/* Vùng 3 (Giữa): Chi tiết bệnh nhân và phác đồ chỉ đọc */}
        <section className="nurse-detail-panel" aria-label="Chi tiết bệnh nhân">
          {selectedPlan ? (
            <div>
              <div className="detail-top-bar">
                <div>
                  <h3 className="detail-patient-title">
                    Hồ sơ giám sát: <span>{selectedPatientName}</span>
                  </h3>
                  <span className="detail-patient-meta">
                    Mã bệnh nhân: <code>{codeMap[selectedPid] || selectedPid}</code> • Phác đồ theo chuẩn GINA 2024
                  </span>
                </div>
                <span className="tag-best">
                  PEF tốt nhất: <strong>{selectedPlan.personal_best_pef} L/phút</strong>
                </span>
              </div>

              {/* Biểu đồ xu hướng PEF 14 ngày */}
              <div className="trend-box">
                <div className="trend-header-row">
                  <h4>
                    <TrendingUp size={16} className="trend-header-icon" aria-hidden="true" />
                    <span>Biến thiên lưu lượng đỉnh PEF (14 ngày gần nhất)</span>
                  </h4>
                  <div className="trend-legend-row">
                    <span className="trend-legend-item">
                      <span className="trend-dot green" aria-hidden="true" /> ≥ 80% (Xanh)
                    </span>
                    <span className="trend-legend-item">
                      <span className="trend-dot yellow" aria-hidden="true" /> 60–80% (Vàng)
                    </span>
                    <span className="trend-legend-item">
                      <span className="trend-dot red" aria-hidden="true" /> &lt; 60% (Đỏ)
                    </span>
                  </div>
                </div>

                {patientHistory && patientHistory.length > 0 ? (
                  <div className="trend-bars-container">
                    {patientHistory.map((h, i) => {
                      const ratio = Math.min(100, Math.round((h.pef_value / (selectedPlan.personal_best_pef || 500)) * 100));
                      return (
                        <div key={i} className="trend-bar-wrapper" title={`${h.date}: ${h.pef_value} L/phút (${ratio}% chuẩn)`}>
                          <div className="trend-bar-val">{h.pef_value}</div>
                          <div
                            className={`trend-bar-fill bar-zone-${(h.action_zone || 'green').toLowerCase()}`}
                            style={{ height: `${ratio}%` }}
                          />
                          <div className="trend-bar-date">{h.date ? h.date.slice(5) : ''}</div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div className="trend-empty">
                    Bệnh nhân chưa có dữ liệu đo PEF trong 14 ngày qua.
                  </div>
                )}
              </div>

              {/* Kế hoạch (chỉ đọc): ngưỡng do bác sĩ chốt lúc xuất viện */}
              <div className="care-plan-readonly">
                <div className="plan-section-heading">
                  <Settings size={15} className="trend-header-icon" aria-hidden="true" />
                  <h4>Ngưỡng và kế hoạch (bác sĩ chốt lúc xuất viện)</h4>
                </div>
                {selectedPlan.personal_best_pef ? (
                  <div className="plan-thresholds-row">
                    <span>PEF nền: <strong>{selectedPlan.personal_best_pef} L/phút</strong></span>
                    <span className="threshold-pill green">
                      Xanh ≥ {selectedPlan.pef_yellow_pct}%: ≥ {Math.round(selectedPlan.personal_best_pef * selectedPlan.pef_yellow_pct / 100)} L/phút
                    </span>
                    <span className="threshold-pill red">
                      Đỏ &lt; {selectedPlan.pef_red_pct}%: &lt; {Math.round(selectedPlan.personal_best_pef * selectedPlan.pef_red_pct / 100)} L/phút
                    </span>
                  </div>
                ) : (
                  <p className="plan-muted-note">Chưa có PEF nền: sàng lọc dựa trên triệu chứng và SpO2.</p>
                )}
                {selectedPlan.doctor_notes && (
                  <p className="plan-doctor-notes">{selectedPlan.doctor_notes}</p>
                )}
                <div className="current-meds-summary">
                  <div className="meds-heading">
                    <Pill size={15} className="trend-header-icon" aria-hidden="true" />
                    <h5>Thuốc và lịch đo</h5>
                  </div>
                  <ul className="meds-list-clean">
                    {selectedPlan.items?.length ? selectedPlan.items.map((it, idx) => (
                      <li key={idx}>
                        <strong>{it.title}</strong>{it.dosage ? `: ${it.dosage}` : ''} ({it.schedule_times?.join(', ') || 'khi cần'})
                        {it.instructions && <span className="med-item-instructions"> — {it.instructions}</span>}
                      </li>
                    )) : <li className="med-item-empty">Chưa có thuốc.</li>}
                  </ul>
                </div>
              </div>
            </div>
          ) : (
            <div className="nurse-empty-detail">
              <User size={36} aria-hidden="true" />
              <p className="select-prompt">Vui lòng chọn một bệnh nhân từ danh sách để xem chi tiết.</p>
            </div>
          )}
        </section>
      </div>

      {/* Modal biên bản giải quyết cảnh báo lâm sàng */}
      {resolvingTicket && (
        <TicketResolveModal
          ticket={resolvingTicket}
          onClose={() => setResolvingTicket(null)}
          onResolve={handleResolveTicket}
          onEscalate={handleEscalateTicket}
        />
      )}
    </div>
  );
}
