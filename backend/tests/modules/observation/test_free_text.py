from src.modules.observation import free_text

FORM = {
    "pef": {"trang_thai": "co_du_lieu", "gia_tri": 400, "nguon": "benh_nhan_khai"},
    "kho_tho": {"trang_thai": "co_du_lieu", "gia_tri": "khong", "nguon": "benh_nhan_khai"},
    "hoat_dong": {"trang_thai": "co_du_lieu", "gia_tri": "han_che_mot_phan", "nguon": "benh_nhan_khai"},
    "thuc_giac_dem": {"trang_thai": "co_du_lieu", "gia_tri": False, "nguon": "benh_nhan_khai"},
}


def test_merge_only_makes_worse_and_keeps_measured():
    found = {"kho_tho": "khi_nghi", "hoat_dong": "binh_thuong", "thuc_giac_dem": True, "pef": 150, "ho": True}
    out, changed = free_text.merge(FORM, found)
    assert changed == {"kho_tho": "khi_nghi", "thuc_giac_dem": True, "ho": True}
    assert out["kho_tho"] == {"trang_thai": "co_du_lieu", "gia_tri": "khi_nghi", "nguon": "ai_trich_xuat"}
    assert out["hoat_dong"]["gia_tri"] == "han_che_mot_phan"   # lời kể nhẹ hơn form -> giữ form
    assert out["pef"]["gia_tri"] == 400                        # số đo trên form luôn giữ


def test_merge_negative_note_changes_nothing():
    out, changed = free_text.merge(FORM, {"kho_tho": "khong", "thuc_giac_dem": False})
    assert changed == {} and out == FORM


def test_read_adds_lexical_red_flags_when_llm_fails():
    def boom(text, ctx):
        raise RuntimeError("LLM down")
    found = free_text.read("tím môi, nói từng từ", None, extract=boom)
    assert found == {"tim_moi": True, "kho_tho": "kho_noi_kho_di"}


def test_read_llm_negation_wins_over_lexicon():
    found = free_text.read("không tím môi", None, extract=lambda t, c: {"tim_moi": False})
    assert found == {"tim_moi": False}


def test_read_drops_unknown_fields():
    assert free_text.read("x", None, extract=lambda t, c: {"la": 1, "ho": True}, flags=lambda t: ()) == {"ho": True}
