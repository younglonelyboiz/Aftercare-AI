// Khoảng hợp lệ khớp với backend (observation/schemas.py). Ngoài khoảng này coi như
// người dùng đang gõ dở, chưa đánh giá vùng.
export const PEF_RANGE = [50, 900];
export const SPO2_RANGE = [50, 100];

export const inRange = (v, [lo, hi]) => v != null && Number.isFinite(v) && v >= lo && v <= hi;

// Trả về giá trị nếu hợp lệ, ngược lại null.
export const validPef = (v) => (inRange(v, PEF_RANGE) ? v : null);
export const validSpo2 = (v) => (inRange(v, SPO2_RANGE) ? v : null);
