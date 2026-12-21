// Nhãn tiếng Việt cho các trường triệu chứng (observation/schemas.py FIELD_SPECS) mà trợ lý đọc được từ lời kể.
const ENUM_TEXT = {
  khong: 'không', khi_gang_suc: 'khi gắng sức', khi_nghi: 'cả khi nghỉ', kho_noi_kho_di: 'khó nói, khó đi',
  binh_thuong: 'bình thường', han_che_mot_phan: 'hạn chế một phần', khong_lam_duoc: 'không làm được',
};
const LABEL = {
  pef: 'PEF', spo2: 'SpO₂', kho_tho: 'Khó thở', ho: 'Ho', kho_khe: 'Khò khè', tuc_nguc: 'Tức ngực',
  thuc_giac_dem: 'Thức giấc đêm', trieu_chung_sang: 'Triệu chứng buổi sáng', nang_len_nhanh: 'Nặng lên nhanh',
  hoat_dong: 'Sinh hoạt', so_nhat_cat_con: 'Số nhát cắt cơn', cat_con_khong_do: 'Xịt cắt cơn không đỡ',
  can_cat_con_lai_3h: 'Phải xịt lại trong 3 giờ', tim_moi: 'Tím môi', lo_mo: 'Lơ mơ',
  so_ngay_trieu_chung_7n: 'Số ngày có triệu chứng (7 ngày)', so_ngay_cat_con_7n: 'Số ngày dùng cắt cơn (7 ngày)',
};

export function describeFields(fields = {}) {
  return Object.entries(fields).map(([k, v]) => {
    const label = LABEL[k] || k;
    if (v === true) return label;
    if (v === false) return `${label}: không`;
    return `${label}: ${ENUM_TEXT[v] || v}`;
  });
}
