import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Activity, ClipboardCheck, Clock, FileText } from 'lucide-react';
import '../../styles/patient-wellness.css';
import PatientWellnessSidebar from './PatientWellnessSidebar';
import PatientWellnessTopbar from './PatientWellnessTopbar';
import PatientOverviewBento from './PatientOverviewBento';
import PatientCheckinForm from './PatientCheckinForm';
import PatientHistoryView from './PatientHistoryView';
import PatientSummaryView from './PatientSummaryView';
import PatientCarePlanView from './PatientCarePlanView';
import MedicationReminderBanner from '../CareTracker/MedicationReminderBanner';
import { ACTION_ZONE_ALERT_COPY } from './actionZoneCopy';
import {
  formatMonthPillVN,
  getMonthKeyVN,
  getTodayLatestCheckinVN,
  hasCheckedInTodayVN,
} from '../../utils/patientDate';

import { getMedicationHistory, MEDICATION_UPDATED_EVENT } from '../../services/api';

const VALID_TABS = new Set(['overview', 'checkin', 'plan', 'history']);

function getTabFromLocation() {
  if (typeof window === 'undefined') return 'overview';
  const raw = new URLSearchParams(window.location.search).get('tab');
  return raw && VALID_TABS.has(raw) ? raw : 'overview';
}

function syncUrlTab(nextTab, { replace = false } = {}) {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (url.searchParams.get('tab') === nextTab) return;
  url.searchParams.set('tab', nextTab);
  if (replace) {
    window.history.replaceState({ tab: nextTab }, '', url.toString());
  } else {
    window.history.pushState({ tab: nextTab }, '', url.toString());
  }
}

export default function PatientDashboard({
  profile,
  history = [],
  carePlan,
  checkinProps,
  onOpenChat,
  user,
  patients = [],
  selectedPatientId = '',
  onSelectPatient,
  currentPortal = 'patient',
  onSwitchPortal,
  onLogout,
  reminders = [],
  onAcknowledgeReminder,
  onSnoozeReminder,
  loadError = null,
  onRetryLoad,
}) {
  const [medicationState, setMedicationState] = useState({ logs: [], loading: true, error: '' });
  const medicationPatientId = checkinProps?.patientId;
  useEffect(() => {
    let active = true;
    let request = 0;
    setMedicationState({ logs: [], loading: true, error: '' });
    const refresh = async () => {
      const current = ++request;
      try {
        const logs = medicationPatientId ? await getMedicationHistory(medicationPatientId) : [];
        if (active && current === request) setMedicationState({ logs, loading: false, error: '' });
      } catch {
        if (active && current === request) setMedicationState(prev => ({ ...prev, loading: false, error: 'Không tải được lịch sử uống thuốc. Vui lòng tải lại trang để thử lại.' }));
      }
    };
    refresh();
    window.addEventListener(MEDICATION_UPDATED_EVENT, refresh);
    return () => { active = false; window.removeEventListener(MEDICATION_UPDATED_EVENT, refresh); };
  }, [medicationPatientId]);
  const [tab, setTab] = useState(() => getTabFromLocation());
  const [trendRange, setTrendRange] = useState('14d');
  const [showNotifications, setShowNotifications] = useState(false);
  const shouldFocusCheckinRef = useRef(false);

  useEffect(() => {
    const url = new URL(window.location.href);
    const raw = url.searchParams.get('tab');
    if (raw !== null && !VALID_TABS.has(raw)) {
      syncUrlTab('overview', { replace: true });
    }
    const handlePopState = () => {
      setTab(getTabFromLocation());
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const zone = checkinProps?.currentZone || 'green';
  const checkedInToday = useMemo(() => hasCheckedInTodayVN(history), [history]);
  const todaySavedCheckin = useMemo(() => getTodayLatestCheckinVN(history), [history]);

  // Distinct real months present in history for HistoryView range pills
  const monthOptions = useMemo(() => {
    const uniqueKeys = new Set();
    history.forEach((item) => {
      const mKey = getMonthKeyVN(item);
      if (/^\d{4}-\d{2}$/.test(mKey)) uniqueKeys.add(mKey);
    });
    return Array.from(uniqueKeys)
      .sort((a, b) => b.localeCompare(a))
      .slice(0, 2)
      .map((key) => ({ key, label: formatMonthPillVN(key) }));
  }, [history]);

  const effectiveTrendRange =
    trendRange !== '7d' &&
    trendRange !== '14d' &&
    !monthOptions.some((opt) => opt.key === trendRange)
      ? '14d'
      : trendRange;

  const overdueReminders = useMemo(
    () => reminders.filter((r) => r && (r.status === 'OVERDUE' || r.is_overdue)),
    [reminders]
  );

  const sortedReminders = useMemo(() => {
    const overdue = reminders.filter((r) => r && (r.status === 'OVERDUE' || r.is_overdue));
    const pending = reminders.filter((r) => r && r.status !== 'OVERDUE' && !r.is_overdue);
    return [...overdue, ...pending];
  }, [reminders]);

  const activeAlertZone = useMemo(() => {
    const fz = String(zone || '').toLowerCase();
    if (fz === 'red' || fz === 'yellow') return fz;
    return null;
  }, [zone]);
  const activeAlertCopy = activeAlertZone ? ACTION_ZONE_ALERT_COPY[activeAlertZone] : null;

  const navigateToTab = useCallback((tabId) => {
    if (!VALID_TABS.has(tabId)) return;
    setTab(tabId);
    syncUrlTab(tabId);
  }, []);

  const showCheckin = useCallback(() => {
    shouldFocusCheckinRef.current = true;
    navigateToTab('checkin');
  }, [navigateToTab]);

  useEffect(() => {
    if (tab !== 'checkin' || !shouldFocusCheckinRef.current) return;
    shouldFocusCheckinRef.current = false;

    const frameId = requestAnimationFrame(() => {
      const prefersReducedMotion =
        typeof window !== 'undefined' &&
        typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const target =
        document.getElementById('pef-number-input') ||
        document.getElementById('pef-input-slider');
      target?.scrollIntoView({
        behavior: prefersReducedMotion ? 'auto' : 'smooth',
        block: 'center',
      });
      const numberInput = document.getElementById('pef-number-input');
      if (numberInput && typeof numberInput.focus === 'function') {
        numberInput.focus({ preventScroll: true });
      }
    });

    return () => cancelAnimationFrame(frameId);
  }, [tab]);

  const handleViewActionZone = useCallback(() => {
    if (tab !== 'checkin') {
      navigateToTab('checkin');
    }
    requestAnimationFrame(() => {
      const prefersReducedMotion =
        typeof window !== 'undefined' &&
        typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const zoneSection = document.querySelector(
        '#patient-checkin-section section[aria-label="Khối vùng hành động và khuyến nghị an toàn"]'
      );
      zoneSection?.scrollIntoView({
        behavior: prefersReducedMotion ? 'auto' : 'smooth',
        block: 'center',
      });
    });
  }, [tab, navigateToTab]);

  return (
    <div className="pw-shell" data-density="comfortable">
      <PatientWellnessSidebar
        tab={tab}
        onSelectTab={navigateToTab}
        onOpenChat={onOpenChat}
        zone={zone}
        user={user}
        currentPortal={currentPortal}
        onSwitchPortal={onSwitchPortal}
        onLogout={onLogout}
      />

      <div className="pw-main">
        <PatientWellnessTopbar
          activeTab={tab}
          reminders={reminders}
          showNotifications={showNotifications}
          onToggleNotifications={() => setShowNotifications((prev) => !prev)}
          patients={patients}
          selectedPatientId={selectedPatientId}
          onSelectPatient={onSelectPatient}
          user={user}
          patientName={profile?.patient_info?.full_name}
          onOpenChat={onOpenChat}
          onSwitchPortal={onSwitchPortal}
          onLogout={onLogout}
        />

        {loadError && (
          <div className="pw-notice-strip error ui-callout ui-callout-danger" role="alert">
            <p>{loadError}</p>
            {onRetryLoad && (
              <button type="button" className="pw-notice-btn ui-btn" onClick={onRetryLoad}>
                Thử lại
              </button>
            )}
          </div>
        )}

        {showNotifications && (
          <div className="pw-notice-strip info ui-callout ui-callout-info" role="status">
            <p>
              {reminders.length > 0
                ? `Bạn có ${reminders.length} nhắc nhở (uống thuốc, đo PEF, tái khám) đang chờ xác nhận trong tab Kế hoạch.`
                : 'Hiện không có nhắc nhở uống thuốc hoặc đo PEF nào đang chờ.'}
            </p>
            <div className="pw-notice-actions">
              {tab !== 'plan' && reminders.length > 0 && (
                <button
                  type="button"
                  className="pw-notice-btn ui-btn"
                  onClick={() => {
                    navigateToTab('plan');
                    setShowNotifications(false);
                  }}
                >
                  Xem trong Kế hoạch
                </button>
              )}
              <button
                type="button"
                className="pw-notice-btn ui-btn"
                onClick={() => setShowNotifications(false)}
              >
                Đóng
              </button>
            </div>
          </div>
        )}

        {/* Shell-level overdue reminder notice across all 4 tabs (non-emergency status) */}
        {overdueReminders.length > 0 && (
          <div className="pw-overdue-strip ui-callout ui-callout-warn" role="status">
            <p>
              <strong>Nhắc nhở quá hạn ({overdueReminders.length}):</strong>{' '}
              {overdueReminders[0].title}
              {overdueReminders[0].scheduled_time
                ? ` (giờ hẹn ${overdueReminders[0].scheduled_label || String(overdueReminders[0].scheduled_time).slice(0, 5)})`
                : ''}
              {overdueReminders.length > 1 ? ` và ${overdueReminders.length - 1} mục khác` : ''}
            </p>
            {tab !== 'plan' && (
              <button type="button" className="pw-notice-btn ui-btn" onClick={() => navigateToTab('plan')}>
                Mở Kế hoạch
              </button>
            )}
          </div>
        )}

        {/* Persistent live-form Yellow / Red Zone Alert across all 4 tabs */}
        {activeAlertCopy && (
          <div
            className={`pw-priority-zone ${activeAlertZone} ui-callout ${
              activeAlertZone === 'red' ? 'ui-callout-danger' : 'ui-callout-warn'
            }`}
            role="alert"
          >
            <div className="pw-priority-zone-text">
              <strong>{activeAlertCopy.heading}</strong>{' '}
              <span>{activeAlertCopy.subtitle}</span>
            </div>
            <div className="pw-priority-zone-actions">
              {activeAlertZone === 'red' && (
                <a className="pw-priority-btn danger ui-btn ui-btn-danger" href="tel:115">
                  {activeAlertCopy.emergencyCta}
                </a>
              )}
              <button type="button" className="pw-priority-btn ui-btn" onClick={onOpenChat}>
                {activeAlertCopy.hopiCta}
              </button>
              <button type="button" className="pw-priority-btn ui-btn" onClick={handleViewActionZone}>
                Xem xử trí
              </button>
            </div>
          </div>
        )}

        <main aria-label="Nội dung cổng bệnh nhân" className="pw-main-panels">
          {/* Tab 1: Overview */}
          <section
            id="patient-overview-section"
            hidden={tab !== 'overview'}
            inert={tab !== 'overview'}
            aria-label="Tổng quan sức khỏe"
          >
            <PatientOverviewBento
              profile={profile}
              history={history}
              carePlan={carePlan}
              reminders={reminders}
              onGoTodayCheckin={showCheckin}
              onOpenHistory={() => navigateToTab('history')}
              onOpenRecord={() => navigateToTab('plan')}
              onAcknowledgeReminder={onAcknowledgeReminder}
              onSnoozeReminder={onSnoozeReminder}
              onOpenChat={onOpenChat}
            />
          </section>

          {/* Tab 2: Check-in (always mounted so inputs & 20m timer persist across tab switches/resize) */}
          <section
            id="patient-checkin-section"
            className="pw-checkin-wrap"
            hidden={tab !== 'checkin'}
            inert={tab !== 'checkin'}
            aria-label="Khảo sát kiểm soát hen hằng ngày"
          >
            <header className="pw-page-head">
              <h1 className="pw-welcome-heading ui-page-title">Khảo sát kiểm soát hen hằng ngày</h1>
              <p className="ui-page-lead">
                Nhập chỉ số buổi sáng và triệu chứng 24 giờ qua. Điều dưỡng phụ trách theo dõi kết quả bạn lưu.
              </p>
            </header>

            <PatientCheckinForm
              {...checkinProps}
              medicationState={medicationState}
              hasCheckedInToday={checkedInToday}
              todaySavedCheckin={todaySavedCheckin}
            />
          </section>

          {/* Tab 3: Plan (mounted so temporary checklist state persists across tab switches/resize) */}
          <section
            id="patient-plan-section"
            className="pw-plan-wrap"
            hidden={tab !== 'plan'}
            inert={tab !== 'plan'}
            aria-label="Kế hoạch điều trị và hồ sơ"
          >
            <header className="pw-page-head pw-page-head-row">
              <div>
                <h1 className="pw-welcome-heading ui-page-title">Kế hoạch điều trị &amp; nhắc nhở</h1>
                <p className="ui-page-lead">
                  Nhắc nhở uống thuốc, đo PEF, nhiệm vụ hằng ngày và hồ sơ xuất viện của bạn.
                </p>
              </div>
              <button type="button" onClick={showCheckin} className="pw-btn-soft ui-btn">
                Đi tới Check-in
              </button>
            </header>

            <section className="ui-section" aria-label="Nhắc nhở uống thuốc và đo PEF">
              <div className="ui-section-head">
                <h2 className="ui-section-title ui-section-title-lg">Nhắc nhở đang hoạt động</h2>
                <span className="ui-muted">
                  {sortedReminders.length > 0 ? `${sortedReminders.length} nhắc nhở` : 'Không có nhắc nhở chờ'}
                </span>
              </div>

              {sortedReminders.length > 0 ? (
                <MedicationReminderBanner
                  reminders={sortedReminders}
                  onAcknowledge={onAcknowledgeReminder}
                  onSnooze={onSnoozeReminder}
                />
              ) : (
                <p className="pw-empty-inline ui-muted">
                  Hiện không có nhắc nhở uống thuốc hoặc đo PEF nào đang chờ xác nhận.
                </p>
              )}
            </section>

            <PatientCarePlanView carePlan={carePlan} onCheckinToday={showCheckin} />
            <PatientSummaryView profile={profile} />
          </section>

          {/* Tab 4: History (mounted so selected chart point & selected calendar day persist) */}
          <section
            id="patient-history-section"
            hidden={tab !== 'history'}
            inert={tab !== 'history'}
            aria-label="Lịch sử check-in và xu hướng PEF"
          >
            <PatientHistoryView
              medicationState={medicationState}
              history={history}
              carePlan={carePlan}
              profile={profile}
              trendRange={effectiveTrendRange}
              onSelectTrendRange={setTrendRange}
              monthOptions={monthOptions}
              onOpenCheckin={showCheckin}
            />
          </section>
        </main>
      </div>

      {/* Bottom Bar Mobile (<= 900px) — 4 tabs matching desktop navigation; HOPI stays in mobile header */}
      <nav className="p052-bottom-nav" aria-label="Điều hướng bệnh nhân">
        <button
          type="button"
          aria-label="Tổng quan"
          className={`p052-bottom-btn ${tab === 'overview' ? 'active' : ''}`}
          aria-current={tab === 'overview' ? 'page' : undefined}
          onClick={() => navigateToTab('overview')}
        >
          <Activity size={18} aria-hidden="true" />
          <span>Tổng quan</span>
        </button>

        <button
          type="button"
          aria-label="Check-in"
          className={`p052-bottom-btn ${tab === 'checkin' ? 'active' : ''}`}
          aria-current={tab === 'checkin' ? 'page' : undefined}
          onClick={() => navigateToTab('checkin')}
        >
          <ClipboardCheck size={18} aria-hidden="true" />
          <span>Check-in</span>
        </button>

        <button
          type="button"
          aria-label="Kế hoạch"
          className={`p052-bottom-btn ${tab === 'plan' ? 'active' : ''}`}
          aria-current={tab === 'plan' ? 'page' : undefined}
          onClick={() => navigateToTab('plan')}
        >
          <FileText size={18} aria-hidden="true" />
          <span>Kế hoạch</span>
        </button>

        <button
          type="button"
          aria-label="Lịch sử"
          className={`p052-bottom-btn ${tab === 'history' ? 'active' : ''}`}
          aria-current={tab === 'history' ? 'page' : undefined}
          onClick={() => navigateToTab('history')}
        >
          <Clock size={18} aria-hidden="true" />
          <span>Lịch sử</span>
        </button>
      </nav>
    </div>
  );
}
