import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AlertOctagon, RefreshCw, Volume2, VolumeX } from 'lucide-react';
import {
  getNurseOverview,
  getCarePlan,
  getCheckinHistory,
  getActiveAlertTickets,
  acknowledgeAlertTicket,
  escalateAlertTicket,
  resolveAlertTicket,
} from '../../services/api';
import PatientTable from './PatientTable';
import CaseQueue from './CaseQueue';
import PatientDetail from './PatientDetail';
import TicketResolveModal from './TicketResolveModal';
import NotificationToast from '../Common/NotificationToast';
import { medicalAudioAlert } from '../../utils/audioAlert';
import { CASE_TABS, buildPatientRows } from './nurseModel';
import './nurse.css';

// Cổng điều dưỡng. Tab chính "Tất cả bệnh nhân" xếp theo mức độ; các tab còn lại theo dõi hồ sơ theo trạng thái.
// Bên phải luôn là chi tiết bệnh nhân đang chọn (hồ sơ + thao tác ở trên cùng).
const POLL_MS = 15000;
const ALL_TAB = { id: 'all', label: 'Tất cả bệnh nhân' };

export default function NurseCommandCenter({ patients = [], selectedPatientId, onSelectPatientId }) {
  const [tab, setTab] = useState('all');
  const [overview, setOverview] = useState([]);
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedPid, setSelectedPid] = useState('');
  const [selectedCaseId, setSelectedCaseId] = useState(null);
  const [plan, setPlan] = useState(null);
  const [history, setHistory] = useState([]);
  const [isMuted, setIsMuted] = useState(false);
  const [resolvingTicket, setResolvingTicket] = useState(null);
  const [toast, setToast] = useState({ show: false, type: 'info', title: '', message: '' });
  const showToast = config => setToast({ show: true, duration: 3000, ...config });

  // Tên + mã bệnh nhân lấy từ danh sách /patients (App truyền xuống).
  const info = useMemo(() => Object.fromEntries(patients.map(p => [p.patient_id, p])), [patients]);
  const rows = useMemo(() => buildPatientRows(
    overview.map(o => ({ ...o, patient_name: info[o.patient_id]?.full_name || o.patient_name || 'Bệnh nhân',
                         code: info[o.patient_id]?.code || '' })),
    tickets,
  ), [overview, tickets, info]);
  const counts = useMemo(() => Object.fromEntries(CASE_TABS.map(t => [t.id, tickets.filter(t.match).length])), [tickets]);

  const selectPatient = useCallback(async (pid, caseId = null) => {
    if (!pid) return;
    setSelectedPid(pid);
    setSelectedCaseId(caseId);
    onSelectPatientId?.(pid);
    setPlan(null);
    try {
      const [p, h] = await Promise.all([getCarePlan(pid), getCheckinHistory(pid, 14)]);
      setPlan(p);
      setHistory(h || []);
    } catch (err) {
      console.error('Lỗi tải chi tiết bệnh nhân:', err);
    }
  }, [onSelectPatientId]);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [ov, tk] = await Promise.all([getNurseOverview(), getActiveAlertTickets()]);
      setOverview(ov || []);
      setTickets(tk || []);
      return { ov: ov || [], tk: tk || [] };
    } catch (err) {
      console.error('Lỗi tải dữ liệu điều dưỡng:', err);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  // Lần đầu: chọn sẵn bệnh nhân nặng nhất (không theo lựa chọn mặc định của App, vốn là bệnh nhân đầu danh sách).
  useEffect(() => {
    refresh().then(res => {
      const first = res && buildPatientRows(res.ov, res.tk)[0];
      if (first) selectPatient(first.patient_id);
      else if (selectedPatientId) selectPatient(selectedPatientId);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Hỏi lại hồ sơ mỗi 15 giây (backend chưa có kênh đẩy). Hồ sơ mới -> chuông (khẩn = còi) và tải lại tổng quan.
  const seen = useRef(null);
  useEffect(() => {
    let stopped = false;
    const poll = async () => {
      try {
        const data = await getActiveAlertTickets();
        if (stopped) return;
        if (seen.current) {
          const fresh = data.filter(t => !seen.current.has(t.id));
          if (fresh.length) {
            if (!isMuted) {
              if (fresh.some(t => t.priority === 'P0_CRITICAL')) medicalAudioAlert.startP0Siren();
              else medicalAudioAlert.playWarningBeep();
            }
            setOverview((await getNurseOverview()) || []);
          }
        }
        seen.current = new Set(data.map(t => t.id));
        setTickets(data);
      } catch {
        // mất kết nối tạm thời: lần sau thử lại
      }
    };
    poll();
    const timer = setInterval(poll, POLL_MS);
    return () => { stopped = true; clearInterval(timer); medicalAudioAlert.stop(); };
  }, [isMuted]);

  // Còi chỉ kêu khi còn hồ sơ khẩn chưa ai nhận.
  const urgent = tickets.filter(t => t.priority === 'P0_CRITICAL' && t.status === 'OPEN');
  useEffect(() => {
    if (!urgent.length) medicalAudioAlert.stop();
  }, [urgent.length]);

  const afterAction = async (toastConfig) => {
    medicalAudioAlert.stop();
    await refresh();
    showToast(toastConfig);
  };

  const handleAcknowledge = async id => {
    try {
      await acknowledgeAlertTicket(id);
      await afterAction({ type: 'info', title: 'Đã nhận ca', message: 'Hồ sơ chuyển sang mục “Đang xử lý”. Hãy liên hệ bệnh nhân.' });
    } catch (err) {
      showToast({ type: 'error', title: 'Không nhận được ca', message: err.message });
    }
  };
  const handleResolve = async (id, nurseName, notes) => {
    try {
      await resolveAlertTicket(id, nurseName, notes);
      await afterAction({ type: 'success', title: 'Đã ký đóng hồ sơ', message: 'Biên bản xử lý đã được lưu.' });
    } catch (err) {
      showToast({ type: 'error', title: 'Không đóng được hồ sơ', message: err.message });
    }
  };
  const handleEscalate = async (id, notes) => {
    await escalateAlertTicket(id, notes);
    await afterAction({ type: 'info', title: 'Đã chuyển bác sĩ', message: 'Hồ sơ nằm ở mục “Chờ bác sĩ” cho tới khi bác sĩ quyết định.' });
  };
  const toggleMute = () => {
    const next = medicalAudioAlert.toggleMute();
    setIsMuted(next);
  };

  const selectedRow = rows.find(r => r.patient_id === selectedPid) || null;
  const selectedCase = tickets.find(t => t.id === selectedCaseId)
    || (selectedRow ? selectedRow.kase : null);
  const activeTab = CASE_TABS.find(t => t.id === tab);

  return (
    <div className="ui-page nurse-command-center">
      <NotificationToast toast={toast} onClose={() => setToast(t => ({ ...t, show: false }))} />

      <header className="nc-head">
        <div>
          <h1 className="ui-page-title">Theo dõi bệnh nhân</h1>
          <p className="ui-muted">{rows.length} bệnh nhân đang theo dõi · {counts.new || 0} ca chờ nhận</p>
        </div>
        <div className="nc-toolbar-actions">
          <button type="button" className="ui-btn ui-btn-icon" onClick={toggleMute}
                  aria-label={isMuted ? 'Bật chuông báo' : 'Tắt chuông báo'} title={isMuted ? 'Bật chuông báo' : 'Tắt chuông báo'}>
            {isMuted ? <VolumeX size={16} /> : <Volume2 size={16} />}
          </button>
          <button type="button" className="ui-btn ui-btn-icon" onClick={refresh} disabled={loading} aria-label="Làm mới" title="Làm mới">
            <RefreshCw size={16} className={loading ? 'ui-spin' : ''} />
          </button>
        </div>
      </header>

      {urgent.length > 0 && (
        <div className="ui-callout ui-callout-danger nc-urgent" role="alert">
          <AlertOctagon size={18} aria-hidden="true" />
          <p>
            <strong>{urgent.length} ca khẩn chưa ai nhận:</strong>{' '}
            {urgent.map(t => t.patient_name || 'Bệnh nhân').join(', ')}
          </p>
          <button type="button" className="ui-btn ui-btn-sm nc-urgent-btn"
                  onClick={() => { setTab('new'); selectPatient(urgent[0].patient_id, urgent[0].id); }}>
            Xem ca
          </button>
        </div>
      )}

      <div className="ui-tabs nc-tabs" role="tablist" aria-label="Theo dõi">
        {[ALL_TAB, ...CASE_TABS].map(t => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id}
                  className="ui-tab" title={t.hint} onClick={() => setTab(t.id)}>
            {t.label}
            <span className={`ui-count ${t.id === 'new' && counts.new ? 'is-alert' : ''}`}>
              {t.id === 'all' ? rows.length : counts[t.id]}
            </span>
          </button>
        ))}
      </div>

      <div className="nc-layout">
        <section className="nc-list" role="tabpanel" aria-label={activeTab?.label || ALL_TAB.label}>
          {tab === 'all' ? (
            <PatientTable rows={rows} selectedPid={selectedPid} onSelect={pid => selectPatient(pid)} />
          ) : (
            <CaseQueue tab={activeTab} cases={tickets.filter(activeTab.match)} selectedCaseId={selectedCase?.id}
                       onSelect={t => selectPatient(t.patient_id, t.id)} />
          )}
        </section>

        <PatientDetail row={selectedRow} kase={selectedCase} plan={plan} history={history}
                       onAcknowledge={handleAcknowledge} onOpenResolve={setResolvingTicket} />
      </div>

      {resolvingTicket && (
        <TicketResolveModal ticket={resolvingTicket} onClose={() => setResolvingTicket(null)}
                            onResolve={handleResolve} onEscalate={handleEscalate} />
      )}
    </div>
  );
}
