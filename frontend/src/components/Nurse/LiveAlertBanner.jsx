import React, { useState, useEffect } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  Bell,
  Volume2,
  VolumeX,
  Clock,
  FileEdit
} from 'lucide-react';

export default function LiveAlertBanner({
  tickets = [],
  onAcknowledge,
  onOpenResolve,
  isMuted,
  onToggleMute
}) {
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  // Lọc vé ưu tiên cao nhất
  const p0Ticket = tickets.find(t => t.priority === 'P0_CRITICAL' && t.status === 'OPEN');
  const p1Ticket = !p0Ticket ? tickets.find(t => t.priority === 'P1_HIGH' && t.status === 'OPEN') : null;
  // Chưa có ca mới chờ nhận thì hiện ca mình đang xử lý để còn ký biên bản đóng ca.
  const currentTicket = p0Ticket || p1Ticket || tickets.find(t => t.status === 'OPEN')
    || tickets.find(t => t.status === 'ACKNOWLEDGED')
    || tickets.find(t => t.status === 'WAITING_DOCTOR');
  const isOpen = currentTicket?.status === 'OPEN';
  const isWaiting = currentTicket?.status === 'WAITING_DOCTOR';

  useEffect(() => {
    if (!currentTicket) {
      setElapsedSeconds(0);
      return;
    }

    const createdTime = new Date(currentTicket.created_at).getTime();
    const updateElapsed = () => {
      const now = Date.now();
      setElapsedSeconds(Math.max(0, Math.floor((now - createdTime) / 1000)));
    };

    updateElapsed();
    const interval = setInterval(updateElapsed, 1000);
    return () => clearInterval(interval);
  }, [currentTicket]);

  if (!currentTicket) return null;

  const isP0 = currentTicket.priority === 'P0_CRITICAL';
  const isUrgentUnclaimed = isP0 && isOpen;
  const isChatbotSource =
    currentTicket.source_channel === 'CHATBOT' ||
    currentTicket.clinical_data?.source === 'CHAT' ||
    [
      'CHAT_RED_FLAG_DETECTION',
      'CHAT_YELLOW_ZONE_ALERT',
      'MEDICATION_NONADHERENCE_INTENT',
      'MENTAL_HEALTH_CONCERN',
      'SYSTEM_DEGRADED_PATIENT_UNSERVED',
    ].includes(currentTicket.alert_type);

  const bannerToneClass = isUrgentUnclaimed
    ? 'banner-p0-unclaimed'
    : isWaiting
    ? 'banner-waiting-doctor'
    : !isOpen
    ? 'banner-in-progress'
    : 'banner-p1-open';

  const headlineLabel = isWaiting
    ? 'Chờ bác sĩ quyết định:'
    : !isOpen
    ? 'Đang xử lý:'
    : isP0
    ? 'Báo động khẩn cấp P0:'
    : 'Cảnh báo cần xử lý:';

  const formatTime = (secs) => {
    const mins = Math.floor(secs / 60);
    const s = secs % 60;
    return `${mins > 0 ? `${mins}m ` : ''}${s}s`;
  };

  return (
    <div className={`live-escalation-banner ${bannerToneClass}`}>
      <div className="banner-left-content">
        <div className="banner-icon-box" aria-hidden="true">
          {isP0 ? <AlertOctagon size={20} /> : <AlertTriangle size={20} />}
        </div>
        <div className="banner-text-group">
          <div className="banner-headline">
            <strong>{headlineLabel}</strong>
            <span>{currentTicket.patient_name || currentTicket.patient_id}</span>
            {isChatbotSource && (
              <span className="source-chatbot-badge">Nguồn: Chatbot</span>
            )}
          </div>
          <div className="banner-subtext">
            <span>{currentTicket.trigger_reason}</span>
            <span className="elapsed-counter">
              <Clock size={13} aria-hidden="true" />
              <span>Đã trôi qua: <strong>{formatTime(elapsedSeconds)}</strong></span>
            </span>
          </div>
        </div>
      </div>

      <div className="banner-actions">
        <button
          type="button"
          className="btn-banner-mute"
          onClick={onToggleMute}
          title={isMuted ? 'Bật chuông' : 'Tắt chuông tạm thời'}
        >
          {isMuted ? <VolumeX size={15} aria-hidden="true" /> : <Volume2 size={15} aria-hidden="true" />}
          <span>{isMuted ? 'Đã tắt tiếng' : 'Tắt tiếng'}</span>
        </button>

        {isOpen && (
          <button
            type="button"
            className="btn-banner-ack"
            onClick={() => onAcknowledge(currentTicket.id)}
            title="Tiếp nhận ca và ngắt chuông báo động"
          >
            <Bell size={15} aria-hidden="true" />
            <span>Tiếp Nhận Ca</span>
          </button>
        )}

        {!isWaiting && (
          <button
            type="button"
            className="btn-banner-resolve"
            onClick={() => onOpenResolve(currentTicket)}
            title="Xử lý và nhập biên bản can thiệp"
          >
            <FileEdit size={15} aria-hidden="true" />
            <span>Xử Lý &amp; Ký Biên Bản</span>
          </button>
        )}
      </div>
    </div>
  );
}
