import { useEffect, useRef, useState } from 'react';
import { realtimeUrl } from '../services/api';

const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 30000;
// Backend đóng với 4401 (chưa đăng nhập / hết phiên) hoặc 4403 (không có quyền): thử lại vô ích, để polling lo.
const NO_RETRY_CODES = new Set([4401, 4403]);

// Mở WebSocket báo tin mới tại `path` (tương đối API, ví dụ /ws/cases/<id>); path rỗng thì không mở.
// Mất kết nối thì tự nối lại, chờ tăng dần 1s, 2s, 4s… tối đa 30s (có nhiễu để nhiều tab không nối cùng lúc).
// onEvent(sự kiện): mỗi sự kiện khác ping, ví dụ { type: 'tin_nhan_moi', conversation_id }.
// onOpen(): mỗi lần nối được (cả nối lại) để nơi dùng tải bù phần có thể đã lỡ khi mất kết nối.
// Trả true khi WS của đúng `path` đang mở: nơi dùng tắt polling; false thì quay về polling như cũ.
export default function useRealtime(path, { onEvent, onOpen } = {}) {
  const [open, setOpen] = useState(null); // { path, socket } của kết nối đang mở
  const handlers = useRef({ onEvent, onOpen });
  useEffect(() => { handlers.current = { onEvent, onOpen }; });

  useEffect(() => {
    if (!path || typeof WebSocket === 'undefined') return undefined;
    let socket = null;
    let timer = null;
    let attempt = 0;
    let stopped = false;

    const connect = () => {
      const ws = new WebSocket(realtimeUrl(path));
      socket = ws;
      ws.onopen = () => {
        attempt = 0;
        setOpen({ path, socket: ws });
        handlers.current.onOpen?.();
      };
      ws.onmessage = e => {
        let data;
        try { data = JSON.parse(e.data); } catch { return; }
        if (data?.type && data.type !== 'ping') handlers.current.onEvent?.(data);
      };
      ws.onclose = e => {
        // Chỉ xóa cờ nếu cờ còn là của chính socket này (socket cũ đóng muộn không tắt cờ của socket mới).
        setOpen(cur => (cur?.socket === ws ? null : cur));
        if (stopped || NO_RETRY_CODES.has(e.code)) return;
        const delay = Math.min(MAX_DELAY_MS, BASE_DELAY_MS * 2 ** attempt) * (0.5 + Math.random() / 2);
        attempt += 1;
        timer = setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, [path]);

  return Boolean(path) && open?.path === path;
}
