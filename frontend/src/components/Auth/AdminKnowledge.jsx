import { useCallback, useEffect, useMemo, useState } from 'react';
import { showConfirm } from '../../utils/dialog';
import { fmtDateTime } from '../../utils/format';
import PdfViewerModal from '../ChatWidget/PdfViewerModal';
import {
  approveKnowledgeDocument, deleteKnowledgeDocument, editKnowledgeChunkContent, errorMessage, setKnowledgeChunkQuestions, getKnowledgeChunks, getKnowledgeDocuments, knowledgeDocumentPdfUrl, relabelKnowledgeChunk,
  rollbackKnowledgeDocument, setKnowledgeDocumentVisible, uploadKnowledgeDocument,
} from '../../services/api';

// Quản trị viên tải PDF phác đồ lên: backend tự bóc (Docling), chia đoạn, gán kho theo dải trang admin nhập
// (như script Docling ban đầu), nhúng vector (bge-m3). Xử lý xong thì CHỜ DUYỆT: admin xem trước, sửa nội dung/nhãn,
// rồi duyệt mới hiện. Mỗi khoá tài liệu có nhiều phiên bản, tối đa một phiên bản đang hiện; bản cũ phục vụ tới khi duyệt bản mới.
const STORES = {
  KHO_1_CANH_BAO_CO_DO_CAP_CUU: 'Kho 1 · Cấp cứu',
  KHO_2_CHAM_SOC_HOI_PHUC_THEO_DOI: 'Kho 2 · Chăm sóc tại nhà',
};


function statusOf(d) {
  if (d.trang_thai_xu_ly === 'DANG_XU_LY') return ['Đang xử lý…', 'ui-status-info'];
  if (d.trang_thai_xu_ly === 'LOI') return ['Lỗi xử lý', 'ui-status-danger'];
  if (d.trang_thai === 'DA_DUYET') return ['Đang hiện', 'ui-status-ok'];
  if (d.trang_thai === 'NHAP') return ['Chờ duyệt', 'ui-status-info'];
  if (d.trang_thai === 'HET_HIEU_LUC') return ['Bị thay thế', 'ui-status-warn'];
  return ['Đã ẩn', 'ui-status-warn'];
}

const EMPTY_FORM = { khoa_tai_lieu: '', nhan_phien_ban: '', ten_tai_lieu: '', trang_cap_cuu: '', trang_canh_bao: '', file: null };

const fmtTime = t => fmtDateTime(t, '');

function ChunkPreview({ doc, report, onClose }) {
  const [chunks, setChunks] = useState(null);
  const [filter, setFilter] = useState('ALL');

  useEffect(() => {
    let active = true;
    getKnowledgeChunks(doc.ma)
      .then(data => active && setChunks(data))
      .catch(err => active && report(errorMessage(err), true));
    return () => {
      active = false;
    };
  }, [doc.ma, report]);

  const relabel = async (c, store, tier) => {
    try {
      await relabelKnowledgeChunk(c.chunk_id, store, tier);
      setChunks(prev => prev.map(x => (x.chunk_id === c.chunk_id
        ? { ...x, knowledge_store: store, safety_tier: tier, nhan_sua_tay: true } : x)));
    } catch (err) {
      report(errorMessage(err), true);
    }
  };

  const [comparing, setComparing] = useState(null); // đoạn đang mở PDF để đối chiếu
  const closeCompare = useCallback(() => setComparing(null), []);
  const [editing, setEditing] = useState(null); // { chunk_id, text }
  const editable = doc.trang_thai !== 'DA_DUYET';
  const saveContent = async () => {
    try {
      await editKnowledgeChunkContent(editing.chunk_id, editing.text);
      setChunks(prev => prev.map(x => (x.chunk_id === editing.chunk_id
        ? { ...x, content: editing.text.trim(), noi_dung_sua_tay: true } : x)));
      setEditing(null);
      report('Đã lưu nội dung và tạo lại vector cho đoạn.');
    } catch (err) {
      report(errorMessage(err), true);
    }
  };

  const removeQuestion = async (c, q) => {
    const next = c.d2q_questions.filter(x => x !== q);
    try {
      await setKnowledgeChunkQuestions(c.chunk_id, next);
      setChunks(prev => prev.map(x => (x.chunk_id === c.chunk_id ? { ...x, d2q_questions: next } : x)));
    } catch (err) {
      report(errorMessage(err), true);
    }
  };

  const shown = (chunks || []).filter(c => filter === 'ALL' || c.knowledge_store === filter);
  const kho1 = (chunks || []).filter(c => c.knowledge_store === 'KHO_1_CANH_BAO_CO_DO_CAP_CUU').length;

  return (
    <section className="ui-section" aria-label="Xem trước các đoạn">
      <div className="ui-section-head">
        <h3 className="ui-section-title">Các đoạn của “{doc.ten_tai_lieu}” · {doc.nhan_phien_ban}</h3>
        <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost" onClick={onClose}>Đóng</button>
      </div>
      {!chunks ? <p className="ui-muted">Đang tải…</p> : (
        <>
          <p className="ui-muted ui-small">
            {chunks.length} đoạn · {kho1} vào Kho 1 (cấp cứu). Nhãn kho gán theo dải trang đã nhập lúc tải lên; sửa tay
            đoạn nào sai, vì router chỉ tìm trong đúng kho.
            {editable ? ' Bản này chưa hiện: có thể sửa nội dung (hệ thống tạo lại vector) trước khi duyệt.'
              : ' Bản đang hiện: muốn sửa nội dung, hãy ẩn trước hoặc tải phiên bản mới.'}
          </p>
          <div className="ui-field">
            <label className="ui-label">Lọc theo kho
              <select className="ui-select" value={filter} onChange={e => setFilter(e.target.value)}>
                <option value="ALL">Tất cả</option>
                {Object.entries(STORES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
          </div>
          <div className="ui-table-wrap">
            <table className="ui-table admin-chunk-table">
              <thead>
                <tr>
                  <th scope="col">Trang</th>
                  <th scope="col">Nội dung</th>
                  <th scope="col">Kho</th>
                </tr>
              </thead>
              <tbody>
                {shown.map(c => (
                  <tr key={c.chunk_id}>
                    <td>{c.pdf_page ?? '–'}</td>
                    <td>
                      <details>
                        <summary>
                          <strong>{c.section_title || 'Không tiêu đề'}</strong>
                          {c.has_table && <span className="ui-status ui-status-info admin-chip">Bảng</span>}
                          {c.pdf_page && (
                            <button type="button" className="ui-btn ui-btn-sm admin-chip" aria-label={`Mở PDF đối chiếu, trang ${c.pdf_page}`}
                              onClick={e => { e.preventDefault(); setComparing(c); }}>Mở PDF đối chiếu</button>
                          )}
                        </summary>
                        {c.quality_warnings?.length > 0 && <p className="ui-small">Các cách đọc tài liệu cho kết quả khác nhau ở đoạn này, nên mở PDF đối chiếu trước khi duyệt.</p>}
                        {c.ocr_corrections?.length > 0 && <p className="ui-small">Chữ được bổ sung theo OCR: {c.ocr_corrections.map(x => `${x.before} → ${x.after}`).join('; ')}.</p>}
                        {editing?.chunk_id === c.chunk_id ? (
                          <>
                            <textarea className="ui-input admin-chunk-text" rows={8} aria-label="Sửa nội dung đoạn"
                              value={editing.text} onChange={e => setEditing({ ...editing, text: e.target.value })} />
                            <button type="button" className="ui-btn ui-btn-sm ui-btn-primary" onClick={saveContent}
                              disabled={!editing.text.trim()}>Lưu</button>
                            <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost" onClick={() => setEditing(null)}>Huỷ</button>
                          </>
                        ) : (
                          <>
                            <pre className="admin-chunk-text">{c.content}</pre>
                            {editable && (
                              <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost"
                                onClick={() => setEditing({ chunk_id: c.chunk_id, text: c.content })}>Sửa nội dung</button>
                            )}
                          </>
                        )}
                        {c.noi_dung_sua_tay && <span className="ui-muted ui-small"> · nội dung đã sửa tay</span>}
                        {c.d2q_questions?.length > 0 && (
                          <div className="ui-small">
                            <p className="ui-muted">Câu hỏi gợi ý (chỉ dùng để tìm kiếm, người bệnh không thấy). Xoá câu đoạn này không trả lời được:</p>
                            <ul>
                              {c.d2q_questions.map(q => (
                                <li key={q}>
                                  {q}
                                  {editable && (
                                    <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost" aria-label={`Xoá câu hỏi: ${q}`}
                                      onClick={() => removeQuestion(c, q)}>Xoá</button>
                                  )}
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </details>
                    </td>
                    <td>
                      <select className="ui-select" aria-label="Kho tri thức" value={c.knowledge_store || ''}
                        onChange={e => relabel(c, e.target.value, e.target.value.startsWith('KHO_2') ? 'STANDARD_HOMECARE' : c.safety_tier === 'STANDARD_HOMECARE' ? 'HIGH_RISK_WARNING' : c.safety_tier)}>
                        {Object.entries(STORES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                      {c.nhan_sua_tay && <span className="ui-muted ui-small"> · đã sửa tay</span>}
                    </td>

                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <PdfViewerModal isOpen={Boolean(comparing)} onClose={closeCompare} documentName={doc.ten_tai_lieu}
        pdfUrl={knowledgeDocumentPdfUrl(doc.ma)} pdfPage={comparing?.pdf_page} chunkId={comparing?.chunk_id}
        compareText={comparing?.content ?? ''} />
    </section>
  );
}

export default function AdminKnowledge() {
  const [docs, setDocs] = useState([]);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [fileKey, setFileKey] = useState(0);

  const report = useCallback((text, error = false) => setNotice({ text, error }), []);
  const refresh = useCallback(() => getKnowledgeDocuments().then(setDocs), []);

  useEffect(() => {
    refresh().catch(err => report(errorMessage(err), true));
  }, [refresh, report]);

  // Đang có PDF xử lý: hỏi lại mỗi 3 giây tới khi xong.
  const processing = docs.some(d => d.trang_thai_xu_ly === 'DANG_XU_LY');
  useEffect(() => {
    if (!processing) return undefined;
    const t = setInterval(() => refresh().catch(() => {}), 3000);
    return () => clearInterval(t);
  }, [processing, refresh]);

  const groups = useMemo(() => {
    const m = new Map();
    docs.forEach(d => m.set(d.khoa_tai_lieu, [...(m.get(d.khoa_tai_lieu) || []), d]));
    return [...m.entries()];
  }, [docs]);
  const isNewKey = form.khoa_tai_lieu && !groups.some(([k]) => k === form.khoa_tai_lieu);

  const upload = async e => {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await uploadKnowledgeDocument(form);
      setForm(EMPTY_FORM);
      setFileKey(k => k + 1);
      await refresh();
      report('Đã tải lên. Hệ thống đang bóc PDF và tạo vector; xong sẽ ở trạng thái chờ duyệt (bản cũ vẫn phục vụ).');
    } catch (err) {
      report(errorMessage(err), true);
    } finally {
      setBusy(false);
    }
  };

  const act = async (fn, okText) => {
    setNotice(null);
    try {
      await fn();
      await refresh();
      report(okText);
    } catch (err) {
      report(errorMessage(err), true);
    }
  };

  const field = key => ({ value: form[key], onChange: e => setForm(prev => ({ ...prev, [key]: e.target.value })) });

  return (
    <>
      <section className="ui-section" aria-label="Tải tài liệu lên">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Tải tài liệu PDF</h3>
        </div>
        <p className="ui-muted ui-small">
          Chọn khoá tài liệu đã có để thêm phiên bản mới (bản cũ vẫn hiện tới khi bạn duyệt bản mới), hoặc gõ khoá mới.
          Nhập các trang thuộc Kho 1 (cấp cứu) theo số trang PDF; trang không nhập vào Kho 2. PDF phải có lớp chữ.
        </p>
        <form className="admin-create-form" onSubmit={upload}>
          <div className="ui-form-grid">
            <div className="ui-field">
              <label className="ui-label">Khoá tài liệu
                <input className="ui-input" list="knowledge-keys" {...field('khoa_tai_lieu')} required maxLength={200} />
              </label>
              <datalist id="knowledge-keys">
                {groups.map(([k]) => <option key={k} value={k} />)}
              </datalist>
            </div>
            <div className="ui-field">
              <label className="ui-label">Nhãn phiên bản
                <input className="ui-input" {...field('nhan_phien_ban')} required maxLength={50} placeholder="vd. 2024" />
              </label>
            </div>
            <div className="ui-field">
              <label className="ui-label">Tên hiển thị khi trích dẫn
                <input className="ui-input" {...field('ten_tai_lieu')} required={Boolean(isNewKey)} maxLength={300}
                  placeholder={isNewKey ? undefined : 'Bỏ trống để giữ tên cũ'} />
              </label>
            </div>
            <div className="ui-field">
              <label className="ui-label">Trang cấp cứu · nguy kịch
                <input className="ui-input" {...field('trang_cap_cuu')} placeholder="vd. 38-46" pattern="[0-9 ,;\-]*" />
              </label>
            </div>
            <div className="ui-field">
              <label className="ui-label">Trang cảnh báo nguy cơ cao
                <input className="ui-input" {...field('trang_canh_bao')} placeholder="vd. 19-20, 49" pattern="[0-9 ,;\-]*" />
              </label>
            </div>
            <div className="ui-field">
              <label className="ui-label">File PDF
                <input key={fileKey} className="ui-input" type="file" accept="application/pdf,.pdf" required
                  onChange={e => setForm(prev => ({ ...prev, file: e.target.files?.[0] || null }))} />
              </label>
            </div>
          </div>
          <div className="admin-form-footer">
            <button className="ui-btn ui-btn-primary" disabled={busy}>{busy ? 'Đang tải lên…' : 'Tải lên và tạo vector'}</button>
          </div>
        </form>
        {notice && (
          <p className={`ui-callout ${notice.error ? 'ui-callout-danger auth-error' : 'ui-callout-ok auth-notice-ok'}`} role={notice.error ? 'alert' : 'status'}>
            {notice.text}
          </p>
        )}
      </section>

      <section className="ui-section" aria-label="Danh sách tài liệu">
        <div className="ui-section-head">
          <h3 className="ui-section-title">Tài liệu và phiên bản</h3>
          <span className="ui-muted ui-small">{groups.length} tài liệu · {docs.length} phiên bản</span>
        </div>
        <div className="ui-table-wrap">
          <table className="ui-table">
            <thead>
              <tr>
                <th scope="col">Tài liệu</th>
                <th scope="col">Phiên bản</th>
                <th scope="col">Trạng thái</th>
                <th scope="col">Số đoạn</th>
                <th scope="col">Tạo lúc</th>
                <th scope="col"><span className="ui-visually-hidden">Thao tác</span></th>
              </tr>
            </thead>
            <tbody>
              {groups.flatMap(([khoa, versions]) => versions.map((d, i) => {
                const [label, cls] = statusOf(d);
                const done = d.trang_thai_xu_ly === 'XONG';
                const visible = d.trang_thai === 'DA_DUYET';
                const pending = d.trang_thai === 'NHAP';
                const canRollback = visible && versions.some(v => v.trang_thai === 'HET_HIEU_LUC' && v.duyet_luc);
                return (
                  <tr key={d.ma}>
                    <td>{i === 0 && <><strong>{d.ten_tai_lieu}</strong><br /><code className="ui-small">{khoa}</code></>}</td>
                    <td>{d.nhan_phien_ban}{d.ten_file && <div className="ui-muted ui-small">{d.ten_file}</div>}</td>
                    <td>
                      <span className={`ui-status ${cls}`}>{label}</span>
                      {d.loi_xu_ly && <div className="ui-small auth-error">{d.loi_xu_ly}</div>}
                    </td>
                    <td>{d.so_chunk ?? '–'}</td>
                    <td className="ui-small">{fmtTime(d.tao_luc)}</td>
                    <td className="admin-actions">
                      {done && pending && (
                        <button type="button" className="ui-btn ui-btn-sm ui-btn-primary" onClick={async () => {
                          if (await showConfirm({ title: 'Duyệt phiên bản này?', confirmLabel: 'Duyệt',
                            message: `Phiên bản ${d.nhan_phien_ban} của “${d.ten_tai_lieu}” sẽ được hiện cho chatbot. Phiên bản đang hiện (nếu có) sẽ bị thay thế.` })) {
                            act(() => approveKnowledgeDocument(d.ma), 'Đã duyệt; chatbot dùng phiên bản này.');
                          }
                        }}>
                          Duyệt
                        </button>
                      )}
                      {canRollback && (
                        <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost" onClick={() => act(
                          () => rollbackKnowledgeDocument(khoa), 'Đã quay lại phiên bản trước.',
                        )}>
                          Quay lại bản trước
                        </button>
                      )}
                      {done && !pending && (
                        <button type="button" className="ui-btn ui-btn-sm" onClick={() => act(
                          () => setKnowledgeDocumentVisible(d.ma, !visible),
                          visible ? 'Đã ẩn phiên bản, chatbot không dùng nữa.' : 'Đã hiện phiên bản; phiên bản khác của tài liệu tự ẩn.',
                        )}>
                          {visible ? 'Ẩn' : 'Hiện'}
                        </button>
                      )}
                      {done && <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost" onClick={() => setPreview(d)}>Xem đoạn</button>}
                      {!visible && d.trang_thai_xu_ly !== 'DANG_XU_LY' && (
                        <button type="button" className="ui-btn ui-btn-sm ui-btn-ghost" onClick={async () => {
                          if (await showConfirm({ tone: 'danger', title: 'Xoá hẳn phiên bản này?', confirmLabel: 'Xoá',
                            message: `Phiên bản ${d.nhan_phien_ban} của “${d.ten_tai_lieu}” và các vector của nó sẽ bị xoá, không khôi phục được.` })) {
                            act(() => deleteKnowledgeDocument(d.ma), 'Đã xoá phiên bản.');
                            if (preview?.ma === d.ma) setPreview(null);
                          }
                        }}>
                          Xoá
                        </button>
                      )}
                    </td>
                  </tr>
                );
              }))}
            </tbody>
          </table>
        </div>
      </section>

      {preview && <ChunkPreview key={preview.ma} doc={preview} report={report} onClose={() => setPreview(null)} />}
    </>
  );
}
