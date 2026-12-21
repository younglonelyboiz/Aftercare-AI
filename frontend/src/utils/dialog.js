// Hộp thoại của ứng dụng thay cho alert()/confirm() của trình duyệt.
// showNotice({ title, message, tone }) → Promise<void>; showConfirm({ title, message, confirmLabel, tone }) → Promise<boolean>.
// tone: 'ok' | 'info' | 'warn' | 'danger'. Component AppDialog (gắn ở main.jsx) hiển thị lần lượt từng hộp thoại.
const listeners = new Set();

export function subscribeDialog(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function open(opts) {
  return new Promise(resolve => {
    if (!listeners.size) {
      // Chưa gắn AppDialog (ví dụ trong test đơn vị): vẫn trả kết quả để luồng không treo.
      resolve(opts.kind === 'confirm' ? false : undefined);
      return;
    }
    listeners.forEach(fn => fn({ ...opts, resolve }));
  });
}

export const showNotice = opts => open({ kind: 'notice', tone: 'info', ...opts });
export const showConfirm = opts => open({ kind: 'confirm', tone: 'warn', ...opts });
