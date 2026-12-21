import { useId, useRef, useState } from 'react';
import { Check, Loader2, Pill } from 'lucide-react';
import { confirmMedicationDoses, errorMessage } from '../../../services/api';

// type "xac_nhan_uong_thuoc" ({ngay, items:[{ten, payload, idempotency_key}], endpoint, method, label}).
// Mỗi liều đã tick được POST lần lượt tới endpoint (header Idempotency-Key). Liều đã ghi được đánh dấu xong;
// nếu một liều lỗi thì dừng, giữ các liều còn lại để bấm "Thử lại" (API tick idempotent theo liều).
export default function MedicationConfirmCard({ card, disabled }) {
  const [checked, setChecked] = useState(() => new Set(card.items.map(it => it.idempotency_key)));
  const [saved, setSaved] = useState(() => new Set());
  const [status, setStatus] = useState('idle'); // idle | saving | done | error
  const [error, setError] = useState('');
  const savingRef = useRef(false);
  const titleId = useId();

  const pending = card.items.filter(it => checked.has(it.idempotency_key) && !saved.has(it.idempotency_key));
  const locked = disabled || status === 'saving' || status === 'done';

  const toggle = key => setChecked(prev => {
    const next = new Set(prev);
    if (next.has(key)) next.delete(key); else next.add(key);
    return next;
  });

  const confirm = async () => {
    if (savingRef.current || !pending.length) return;
    savingRef.current = true;
    setStatus('saving'); setError('');
    try {
      for (const it of pending) {
        await confirmMedicationDoses(card, [it]);
        setSaved(prev => new Set(prev).add(it.idempotency_key));
      }
      setStatus('done');
    } catch (err) {
      setStatus('error'); setError(errorMessage(err));
    } finally {
      savingRef.current = false;
    }
  };

  return (
    <section className="chat-card" aria-labelledby={titleId} aria-busy={status === 'saving'}>
      <h4 id={titleId} className="chat-card-title">
        <Pill size={16} aria-hidden="true" />
        Liều hôm nay chưa ghi nhận{card.ngay ? ` (${card.ngay})` : ''}
      </h4>
      <ul className="chat-card-items">
        {card.items.map(it => {
          const key = it.idempotency_key;
          const isSaved = saved.has(key);
          return (
            <li key={key} className={isSaved ? 'is-done' : undefined}>
              <label className="ui-choice chat-card-item">
                <input
                  type="checkbox"
                  checked={isSaved || checked.has(key)}
                  onChange={() => toggle(key)}
                  disabled={locked || isSaved}
                />
                <span>
                  {it.ten}
                  {it.payload?.gio_du_kien && <span className="ui-muted"> lúc {it.payload.gio_du_kien}</span>}
                </span>
                {isSaved && <span className="ui-status ui-status-ok"><Check size={12} aria-hidden="true" />Đã ghi</span>}
              </label>
            </li>
          );
        })}
      </ul>
      {status === 'done' ? (
        <p className="chat-card-result is-ok" role="status">
          <Check size={16} aria-hidden="true" /> Đã ghi nhận {saved.size} liều bạn chọn.
        </p>
      ) : (
        <button
          type="button"
          className="ui-btn ui-btn-sm ui-btn-primary chat-card-submit"
          onClick={confirm}
          disabled={locked || !pending.length}
        >
          {status === 'saving' && <Loader2 size={14} className="ui-spin" aria-hidden="true" />}
          {status === 'saving' ? 'Đang ghi nhận…' : status === 'error' ? 'Thử lại' : (card.label || 'Xác nhận đã dùng')}
        </button>
      )}
      {status === 'error' && <p className="ui-callout ui-callout-danger chat-card-error" role="alert">{error}</p>}
    </section>
  );
}
