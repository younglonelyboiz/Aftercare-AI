import { useEffect, useState } from 'react';

// Thời gian chờ sau lần gõ cuối rồi mới đánh giá số đo (tránh báo đỏ khi đang gõ dở).
export const VITALS_SETTLE_MS = 2500;

// Trả về giá trị sau khi nó đứng yên `ms` mili giây. Xoá trống thì cập nhật ngay.
export default function useSettled(value, ms = VITALS_SETTLE_MS) {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    if (value == null) { setSettled(value); return undefined; }
    const t = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return settled;
}
