import React from 'react';
import { ACTION_ZONE_ALERT_COPY } from './actionZoneCopy';

export default function PatientActionZoneCard({
  zone = 'green',
  screenerResult,
  countdownSeconds = 1200,
  safetyConfirmed = false,
  onConfirmSafety,
  onOpenChatWithAlert
}) {
  const formatTime = (secs) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
  };

  const isGreen = zone === 'green';
  const isYellow = zone === 'yellow';
  const isRed = zone === 'red';

  const zoneName = isRed ? 'Vùng đỏ' : isYellow ? 'Vùng vàng' : 'Vùng xanh';
  const zoneStatusClass = isRed ? 'ui-status-danger' : isYellow ? 'ui-status-warn' : 'ui-status-ok';

  return (
    <section aria-label="Khối vùng hành động và khuyến nghị an toàn" className="pw-zone-card ui-section">
      <div className="ui-section-head">
        <h3 className="ui-section-title">Đánh giá phân tầng an toàn</h3>
        <span className={`ui-status ${zoneStatusClass}`}>{zoneName}</span>
      </div>
      <p className="ui-muted pw-section-lead">Phác đồ hành động theo dõi xử trí hen ngoại trú</p>

      {isGreen && (
        <div className="ui-callout ui-callout-ok">
          <div>
            <strong>Kiểm soát tốt, tiếp tục duy trì</strong>
            <p>
              Các chỉ số PEF, SpO₂ và triệu chứng của bạn đều nằm trong vùng an toàn. Tiếp tục hít/xịt thuốc kiểm soát đúng giờ, giữ ấm cổ ngực và tránh khói bụi, dị nguyên.
            </p>
          </div>
        </div>
      )}

      {isYellow && (
        <div className="pw-zone-stack">
          <div className="ui-callout ui-callout-warn">
            <div>
              <strong>{ACTION_ZONE_ALERT_COPY.yellow.heading}</strong>
              <p>
                {ACTION_ZONE_ALERT_COPY.yellow.subtitle} Hãy xịt ngay thuốc cắt cơn theo phác đồ, ngồi nghỉ ngơi nơi thoáng khí và theo dõi nhịp thở.
              </p>
            </div>
          </div>

          <div className="pw-timer">
            <div>
              <p><strong>Bộ đếm giờ an toàn 20 phút: {formatTime(countdownSeconds)}</strong></p>
              <p className="ui-muted">
                Dùng thuốc cắt cơn, nghỉ ngơi 20 phút. Nếu nhịp thở dịu, bấm xác nhận để không kích hoạt báo động tới điều dưỡng.
              </p>
            </div>
            <button
              type="button"
              onClick={onConfirmSafety}
              disabled={safetyConfirmed}
              className="ui-btn"
            >
              {safetyConfirmed ? 'Đã xác nhận an toàn' : 'Xác nhận an toàn sau 20p'}
            </button>
          </div>
        </div>
      )}

      {isRed && (
        <div className="ui-callout ui-callout-danger">
          <div className="pw-red-body">
            <strong>{ACTION_ZONE_ALERT_COPY.red.heading}</strong>
            <p>{ACTION_ZONE_ALERT_COPY.red.subtitle}</p>
            <ol className="pw-steps">
              <li><strong>Dùng thuốc cắt cơn khẩn cấp:</strong> xịt ngay 2–4 nhát thuốc cắt cơn qua buồng đệm.</li>
              <li><strong>Tư thế:</strong> ngồi thẳng lưng, hơi cúi người ra trước, tuyệt đối không nằm ngửa.</li>
              <li><strong>Hỗ trợ y tế:</strong> gọi ngay người nhà hoặc bấm nút cấp cứu bên dưới.</li>
            </ol>
            <div className="pw-zone-actions">
              <a href="tel:115" className="ui-btn ui-btn-danger">
                {ACTION_ZONE_ALERT_COPY.red.emergencyCta}
              </a>
              {onOpenChatWithAlert && (
                <button type="button" onClick={onOpenChatWithAlert} className="ui-btn">
                  {ACTION_ZONE_ALERT_COPY.red.hopiCta}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {screenerResult?.matched_reasons?.length > 0 && (
        <p className="pw-reasons ui-muted">
          <strong>Căn cứ lâm sàng:</strong> {screenerResult.matched_reasons.join('; ')}
        </p>
      )}
    </section>
  );
}
