import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, Info, XCircle } from 'lucide-react';
import { subscribeDialog } from '../../utils/dialog';

// Hiển thị hộp thoại từ utils/dialog.js (thay alert/confirm). Nhiều hộp thoại cùng lúc thì xếp hàng.
const ICON = { ok: CheckCircle2, info: Info, warn: AlertTriangle, danger: XCircle };

export default function AppDialog() {
  const [queue, setQueue] = useState([]);
  const ref = useRef(null);
  const okRef = useRef(null);
  const current = queue[0];

  useEffect(() => subscribeDialog(d => setQueue(q => [...q, d])), []);

  useEffect(() => {
    const el = ref.current;
    if (current && el && !el.open) {
      el.showModal();
      okRef.current?.focus();
    }
  }, [current]);

  if (!current) return null;

  const close = result => {
    ref.current?.close();
    current.resolve(current.kind === 'confirm' ? result : undefined);
    setQueue(q => q.slice(1));
  };
  const Icon = ICON[current.tone] || Info;
  const isConfirm = current.kind === 'confirm';

  return (
    <dialog ref={ref} className={`ui-dialog app-dialog tone-${current.tone}`} aria-labelledby="app-dialog-title"
            aria-describedby="app-dialog-msg" onCancel={e => { e.preventDefault(); close(false); }}>
      <div className="app-dialog-body">
        <span className="app-dialog-icon" aria-hidden="true"><Icon size={22} /></span>
        <div>
          <h2 id="app-dialog-title" className="ui-dialog-title">{current.title}</h2>
          {current.message && <p id="app-dialog-msg" className="app-dialog-msg">{current.message}</p>}
        </div>
      </div>
      <div className="ui-dialog-foot">
        {isConfirm && <button type="button" className="ui-btn" onClick={() => close(false)}>{current.cancelLabel || 'Huỷ'}</button>}
        <button ref={okRef} type="button" className={`ui-btn ${current.tone === 'danger' && isConfirm ? 'ui-btn-danger' : 'ui-btn-primary'}`}
                onClick={() => close(true)}>
          {current.confirmLabel || (isConfirm ? 'Đồng ý' : 'Đã hiểu')}
        </button>
      </div>
    </dialog>
  );
}
