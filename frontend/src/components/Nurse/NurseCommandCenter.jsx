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
      {/* 0. Toast Notification UI chuyên nghiệp thay thế window.alert */}
      <NotificationToast toast={toast} onClose={closeToast} />

      {/* 0. Live Escalation Alert Banner (W06 Real-Time Siren & Flash) */}
      <LiveAlertBanner
        tickets={tickets}
        onAcknowledge={handleAcknowledgeTicket}
        onOpenResolve={(t) => setResolvingTicket(t)}
        isMuted={isMuted}
        onToggleMute={handleToggleMute}
      />

      {/* 1. Header & Triage Stats */}
      <div className="nurse-header">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 4 }}>
            <span
              style={{
                width: 32,
                height: 32,
                borderRadius: '8px',
                backgroundColor: 'var(--primary-subtle)',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--primary)'
              }}
            >
              <Activity size={18} />
            </span>
            <h2 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 600, color: '#0f172a' }}>
              Trung Tâm Điều Dưỡng Giám Sát Sau Xuất Viện (Asthma Care)
            </h2>
          </div>
          <p style={{ margin: 0, fontSize: '0.85rem', color: '#64748b' }}>
            Phân loại mức độ ưu tiên theo chuẩn GINA & Tự động phát hiện ca nguy kịch tức thời (Escalation Engine W06)
          </p>
        </div>


        <div style={{ display: 'flex', gap: 8 }}>

          <button className="btn-refresh" onClick={fetchOverview} disabled={loading}>
            <RefreshCw size={14} className={loading ? 'spin' : ''} style={{ marginRight: 6, verticalAlign: 'middle' }} />
            Làm mới dữ liệu
          </button>
        </div>
      </div>


      <div className="nurse-layout-grid">
        {/* CỘT TRÁI: DANH SÁCH BỆNH NHÂN THEO ĐỘ ƯU TIÊN */}
        <div className="nurse-patient-list-card">
          <div className="card-header" style={{ marginBottom: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ margin: 0, fontSize: '1rem', fontWeight: 600, color: '#0f172a' }}>
                Danh Sách Bệnh Nhân ({patientsOverview.length})
              </h3>
              <span
                style={{
                  fontSize: '0.72rem',
                  fontWeight: 500,
                  backgroundColor: '#f1f5f9',
                  color: '#475569',
                  padding: '2px 8px',
                  borderRadius: 4
                }}
              >
                Ưu tiên Triage
              </span>
            </div>
            <span className="sort-hint">Sắp xếp tự động: Cấp cứu ➔ Cảnh báo ➔ Ổn định</span>
          </div>

          <div className="patient-cards-scroll">
            {patientsOverview.map((item) => {
              const zone = item.latest_checkin?.action_zone || 'UNKNOWN';
              const isSelected = selectedPid === item.patient_id;
              const nameDisplay = patientNameMap[item.patient_id] || item.patient_id;
              const patientTickets = tickets.filter((t) => t.patient_id === item.patient_id && t.status !== 'RESOLVED');
              const chatTicket = patientTickets.find((t) => isChatbotTicket(t));

              return (
                <div
                  key={item.patient_id}
                  className={`nurse-p-card zone-border-${zone.toLowerCase()} ${isSelected ? 'active' : ''}`}
                  onClick={() => handleSelectPatient(item.patient_id)}
                >
                  <div className="p-card-top">
                    <div>
                      <div style={{ fontWeight: 600, fontSize: '0.92rem', color: '#0f172a' }}>
                        {nameDisplay}
                      </div>
                      <span className="p-card-id" style={{ fontSize: '0.76rem', color: '#64748b' }}>
                        {codeMap[item.patient_id] || item.patient_id}
                      </span>
                    </div>

                    <span className={`zone-chip zone-${zone.toLowerCase()}`}>
                      <span className={`status-circle status-${zone.toLowerCase()}`} style={{ marginRight: 4 }}></span>
                      {zone === 'RED' && 'Cấp cứu'}
                      {zone === 'YELLOW' && 'Cảnh báo'}
                      {zone === 'GREEN' && 'Ổn định'}
                      {zone === 'UNKNOWN' && 'Chưa đo'}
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
                      <strong className="val" style={{ color: (item.latest_checkin?.spo2_value && item.latest_checkin.spo2_value < 92) ? '#dc2626' : 'inherit' }}>
                        {item.latest_checkin?.spo2_value ? `${item.latest_checkin.spo2_value}%` : '---'}
                      </strong>
                      <small className="sub">{item.latest_checkin?.spo2_value ? (item.latest_checkin.spo2_value < 92 ? 'Thiếu oxy' : 'Bình thường') : 'Chưa đo'}</small>
                    </div>

                    <div className="stat-col">
                      <span className="lbl">Tuân thủ 7 ngày</span>
                      <strong className="val text-primary">{item.adherence_rate_7d}%</strong>
                      <div className="adherence-bar-bg">
                        <div className="adherence-bar-fill" style={{ width: `${item.adherence_rate_7d}%` }}></div>
                      </div>
                    </div>
                  </div>

                  {chatTicket && (
                    <div
                      className="chatbot-alert-badge"
                      style={{
                        marginTop: 8,
                        padding: '6px 8px',
                        borderRadius: 6,
                        backgroundColor: chatTicket.priority === 'P0_CRITICAL' ? '#fef2f2' : '#fffbeb',
                        border: chatTicket.priority === 'P0_CRITICAL' ? '1px solid #fecaca' : '1px solid #fde68a',
                        fontSize: '0.74rem',
                        color: chatTicket.priority === 'P0_CRITICAL' ? '#991b1b' : '#92400e',
                        fontWeight: 600,
                      }}
                    >
                      <span>Nguồn: Chatbot ({chatTicket.priority})</span> — <span>{chatTicket.trigger_reason}</span>
                    </div>
                  )}

                  {item.has_overdue_reminders && (
                    <div
                      style={{
                        marginTop: 10,
                        paddingTop: 8,
                        borderTop: '1px dashed #fcd34d',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 6,
                        fontSize: '0.74rem',
                        color: '#b45309',
                        fontWeight: 500
                      }}
                    >
                      <Clock size={12} /> Có lịch xịt thuốc / đo PEF chưa xác nhận
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* CỘT PHẢI: CHI TIẾT LÂM SÀNG & CẤU HÌNH PHÁC ĐỒ */}
        <div className="nurse-detail-panel">
          {selectedPlan ? (
            <div>
              <div className="detail-top-bar">
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.2rem', color: '#0f172a', fontWeight: 600 }}>
                    Hồ Sơ Giám Sát: <span style={{ color: '#0284c7' }}>{selectedPatientName}</span>
                  </h3>
                  <span style={{ fontSize: '0.8rem', color: '#64748b' }}>
                    Mã hồ sơ: <span style={{ fontFamily: 'var(--font-mono)', fontWeight: 600, color: '#334155' }}>{selectedPid}</span> • Phác đồ theo chuẩn GINA 2024
                  </span>
                </div>
                <span className="tag-best">
                  Personal Best PEF: <strong>{selectedPlan.personal_best_pef} L/phút</strong>
                </span>
              </div>

              {/* Biểu đồ xu hướng PEF 14 ngày */}
              <div className="trend-box">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                  <h4 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 6, fontSize: '0.92rem', color: '#1e293b' }}>
                    <TrendingUp size={16} color="var(--primary)" />
                    Biến Thiên Lưu Lượng Đỉnh PEF (14 Ngày Gần Nhất)
                  </h4>
                  <div style={{ display: 'flex', gap: 12, fontSize: '0.72rem', color: '#64748b' }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 8, height: 8, borderRadius: '50%', backgroundColor: '#10b981' }}></span> &ge; 80% (Xanh)
                    </span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 8, height: 8, borderRadius: '50%', backgroundColor: '#f59e0b' }}></span> 60-80% (Vàng)
                    </span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <span style={{ width: 8, height: 8, borderRadius: '50%', backgroundColor: '#ef4444' }}></span> &lt; 60% (Đỏ)
                    </span>
                  </div>
                </div>

                {patientHistory && patientHistory.length > 0 ? (
                  <div className="trend-bars-container">
                    {patientHistory.map((h, i) => {
                      const ratio = Math.min(100, Math.round((h.pef_value / (selectedPlan.personal_best_pef || 500)) * 100));
                      return (
                        <div key={i} className="trend-bar-wrapper" title={`${h.date}: ${h.pef_value} L/min (${ratio}% chuẩn)`}>
                          <div className="trend-bar-val">{h.pef_value}</div>
                          <div
                            className={`trend-bar-fill bar-zone-${(h.action_zone || 'green').toLowerCase()}`}
                            style={{ height: `${ratio}%` }}
                          ></div>
                          <div className="trend-bar-date">{h.date ? h.date.slice(5) : ''}</div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div style={{ padding: '30px 20px', textAlign: 'center', color: '#94a3b8', fontSize: '0.85rem' }}>
                    Bệnh nhân chưa có dữ liệu đo PEF trong 14 ngày qua.
                  </div>
                )}
              </div>

              {/* Kế hoạch (chỉ đọc): ngưỡng do bác sĩ chốt lúc xuất viện */}
              <div className="care-plan-edit-form">
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                  <Settings size={15} color="var(--primary)" />
                  <h4 style={{ margin: 0, fontSize: '0.98rem', fontWeight: 600, color: '#0f172a' }}>
                    Ngưỡng & kế hoạch (bác sĩ chốt lúc xuất viện)
                  </h4>
                </div>
                {selectedPlan.personal_best_pef ? (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, fontSize: '0.82rem' }}>
                    <span>PEF nền: <strong>{selectedPlan.personal_best_pef} L/phút</strong></span>
                    <span style={{ background: '#f0fdf4', border: '1px solid #bbf7d0', color: '#166534', padding: '2px 8px', borderRadius: 4 }}>
                      Xanh ≥ {selectedPlan.pef_yellow_pct}%: ≥ {Math.round(selectedPlan.personal_best_pef * selectedPlan.pef_yellow_pct / 100)} L/phút
                    </span>
                    <span style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#991b1b', padding: '2px 8px', borderRadius: 4 }}>
                      Đỏ &lt; {selectedPlan.pef_red_pct}%: &lt; {Math.round(selectedPlan.personal_best_pef * selectedPlan.pef_red_pct / 100)} L/phút
                    </span>
                  </div>
                ) : (
                  <p style={{ fontSize: '0.85rem', color: '#64748b' }}>Chưa có PEF nền: sàng lọc dựa trên triệu chứng và SpO2.</p>
                )}
                {selectedPlan.doctor_notes && (
                  <p style={{ fontSize: '0.85rem', color: '#334155', whiteSpace: 'pre-line', marginTop: 10 }}>{selectedPlan.doctor_notes}</p>
                )}
                <div className="current-meds-summary">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                    <Pill size={15} color="var(--primary)" />
                    <h5 style={{ margin: 0, fontSize: '0.88rem', fontWeight: 600, color: '#1e293b' }}>Thuốc & lịch đo</h5>
                  </div>
                  <ul style={{ margin: 0, paddingLeft: 20 }}>
                    {selectedPlan.items?.length ? selectedPlan.items.map((it, idx) => (
                      <li key={idx} style={{ marginBottom: 6, fontSize: '0.85rem', color: '#334155' }}>
                        <strong>{it.title}</strong>{it.dosage ? `: ${it.dosage}` : ''} ({it.schedule_times?.join(', ') || 'khi cần'})
                        {it.instructions && <span style={{ color: '#64748b' }}> — {it.instructions}</span>}
                      </li>
                    )) : <li style={{ color: '#94a3b8', fontSize: '0.85rem' }}>Chưa có thuốc.</li>}
                  </ul>
                </div>
              </div>
            </div>
          ) : (
            <div style={{ padding: '60px 20px', textAlign: 'center', color: '#64748b' }}>
              <User size={36} color="#cbd5e1" style={{ marginBottom: 12 }} />
              <p className="select-prompt">Vui lòng chọn một bệnh nhân từ danh sách để xem chi tiết.</p>
            </div>
          )}
        </div>
      </div>

      {/* MODAL BIÊN BẢN GIẢI QUYẾT VÉ CẢNH BÁO LÂM SÀNG */}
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
