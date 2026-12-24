import React, { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, Loader2 } from 'lucide-react';
import { documentPdfUrl, documentViewUrl, getChunkText } from '../../services/api';
import { matchChunk } from './pdfHighlight';

const FLASH_MS = 2500; // thời gian đoạn trích sáng lên khi vừa mở

// pdf.js nạp lười: chỉ tải khi người dùng mở tài liệu lần đầu.
let pdfjsPromise = null;
const loadPdfjs = () => {
  pdfjsPromise ||= Promise.all([
    import('pdfjs-dist'),
    import('pdfjs-dist/build/pdf.worker.min.mjs?url'),
  ]).then(([lib, worker]) => {
    lib.GlobalWorkerOptions.workerSrc = worker.default;
    return lib;
  });
  return pdfjsPromise;
};

// pdfUrl: mở file theo URL riêng (quản trị viên xem bản chờ duyệt) thay vì theo documentTag.
// compareText: nội dung đã bóc, hiện cạnh trang PDF để đối chiếu; khi đó đoạn được tô sáng liên tục.
export default function PdfViewerModal({ isOpen, onClose, documentTag, documentName, pdfPage, chunkId, pdfUrl, compareText }) {
  const fileUrl = pdfUrl || (documentTag ? documentPdfUrl(documentTag) : null);
  const tabUrl = page => (pdfUrl ? `${pdfUrl}#page=${page || 1}` : documentViewUrl(documentTag, page));
  const comparing = compareText != null;
  const bodyRef = useRef(null);
  const pageRef = useRef(null);
  const docRef = useRef(null);
  const [page, setPage] = useState(pdfPage || 1);
  const [numPages, setNumPages] = useState(0);
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [chunk, setChunk] = useState(null);

  useEffect(() => {
    if (!isOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowLeft') setPage(p => Math.max(1, p - 1));
      if (e.key === 'ArrowRight') setPage(p => (numPages ? Math.min(numPages, p + 1) : p));
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [isOpen, onClose, numPages]);

  // Mở tài liệu (và lấy nội dung chunk để tô sáng) mỗi lần mở modal.
  useEffect(() => {
    if (!isOpen || !fileUrl) return undefined;
    let cancelled = false;
    setPage(pdfPage || 1);
    setStatus('loading');
    setChunk(null);
    if (chunkId) getChunkText(chunkId).then(c => { if (!cancelled) setChunk(c); }).catch(() => {});
    // pdf.js 6: giải phóng tài liệu qua loadingTask.destroy() (PDFDocumentProxy không còn destroy()).
    let task = null;
    loadPdfjs()
      .then(lib => {
        if (cancelled) return null;
        task = lib.getDocument({ url: fileUrl, withCredentials: true });
        return task.promise;
      })
      .then(doc => {
        if (!doc || cancelled) return;
        docRef.current = doc;
        setNumPages(doc.numPages);
      })
      .catch(() => { if (!cancelled) setStatus('error'); });
    return () => {
      cancelled = true;
      docRef.current = null;
      task?.destroy().catch(() => {});
      setNumPages(0);
    };
  }, [isOpen, fileUrl, pdfPage, chunkId]);

  // Vẽ trang hiện tại: canvas + lớp chữ trong suốt (để tô sáng và bôi chọn chữ).
  useEffect(() => {
    const doc = docRef.current;
    const host = pageRef.current;
    if (!isOpen || !doc || !host || !numPages) return undefined;
    let cancelled = false;
    let renderTask = null;
    let timer = null;
    (async () => {
      const lib = await loadPdfjs();
      const pdfPageObj = await doc.getPage(Math.min(Math.max(page, 1), numPages));
      if (cancelled) return;
      const base = pdfPageObj.getViewport({ scale: 1 });
      const avail = (bodyRef.current?.clientWidth || 900) - 32;
      const scale = Math.min(Math.max(avail / base.width, 0.6), 1.6);
      const viewport = pdfPageObj.getViewport({ scale });
      const dpr = window.devicePixelRatio || 1;

      const canvas = document.createElement('canvas');
      canvas.width = Math.floor(viewport.width * dpr);
      canvas.height = Math.floor(viewport.height * dpr);
      canvas.className = 'pdf-canvas';
      const text = document.createElement('div');
      text.className = 'textLayer';

      host.replaceChildren(canvas, text);
      host.style.width = `${viewport.width}px`;
      host.style.height = `${viewport.height}px`;
      host.style.setProperty('--scale-factor', String(scale));
      host.style.setProperty('--total-scale-factor', String(scale));

      renderTask = pdfPageObj.render({
        canvas,
        canvasContext: canvas.getContext('2d'),
        viewport,
        transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined,
      });
      await renderTask.promise;
      if (cancelled) return;
      const layer = new lib.TextLayer({
        textContentSource: pdfPageObj.streamTextContent(),
        container: text,
        viewport,
      });
      await layer.render();
      if (cancelled) return;
      setStatus('ready');

      // Tô sáng đoạn trợ lý đã dùng nếu trang này thuộc chunk.
      const onChunkPage = chunk && (chunk.pdf_pages?.length ? chunk.pdf_pages : [chunk.pdf_page]).includes(page);
      if (!onChunkPage) return;
      const hits = matchChunk(layer.textContentItemsStr, chunk.content);
      const divs = hits.map(i => layer.textDivs[i]).filter(Boolean);
      if (!divs.length) return;
      divs.forEach(d => d.classList.add('pdf-hl'));
      divs[0].scrollIntoView({ block: 'center', behavior: 'smooth' });
      requestAnimationFrame(() => divs.forEach(d => d.classList.add('is-on')));
      if (!comparing) timer = setTimeout(() => divs.forEach(d => d.classList.remove('is-on')), FLASH_MS);
    })().catch(err => {
      if (!cancelled && err?.name !== 'RenderingCancelledException') setStatus('error');
    });
    return () => {
      cancelled = true;
      renderTask?.cancel();
      clearTimeout(timer);
    };
  }, [isOpen, page, numPages, chunk, comparing]);

  if (!isOpen) return null;

  return (
    <div className="ui-scrim pdf-modal-overlay">
      <button type="button" className="pdf-modal-backdrop" onClick={onClose} aria-label="Đóng" tabIndex={-1} />
      <div className="ui-dialog pdf-modal-container" role="dialog" aria-modal="true" aria-label={documentName || 'Tài liệu hướng dẫn lâm sàng'}>
        <div className="ui-dialog-head">
          <div>
            <h2 className="ui-dialog-title">{documentName || 'Tài liệu hướng dẫn lâm sàng'}</h2>
            <p className="ui-muted ui-small">
              {comparing ? 'Đoạn đang đối chiếu được tô sáng trên trang PDF' : chunkId ? 'Đoạn trợ lý đã dùng được tô sáng trong vài giây đầu' : `Đang mở tại trang ${page}`}
            </p>
          </div>
          <div className="pdf-modal-actions">
            <div className="pdf-pager">
              <button type="button" className="ui-btn ui-btn-sm" onClick={() => setPage(p => Math.max(1, p - 1))}
                disabled={page <= 1} aria-label="Trang trước"><ChevronLeft size={16} /></button>
              <span className="ui-small">Trang {page}{numPages ? ` / ${numPages}` : ''}</span>
              <button type="button" className="ui-btn ui-btn-sm" onClick={() => setPage(p => Math.min(numPages, p + 1))}
                disabled={!numPages || page >= numPages} aria-label="Trang sau"><ChevronRight size={16} /></button>
            </div>
            <a href={tabUrl(page)} target="_blank" rel="noopener noreferrer" className="ui-btn ui-btn-sm">
              Mở tab mới
            </a>
            <button type="button" className="ui-btn ui-btn-sm" onClick={onClose}>
              Đóng
            </button>
          </div>
        </div>
        <div className={comparing ? 'pdf-compare' : 'pdf-compare-off'}>
        <div className="pdf-modal-body" ref={bodyRef}>
          {status === 'loading' && (
            <p className="pdf-status ui-muted"><Loader2 size={18} className="ui-spin" /> Đang tải tài liệu…</p>
          )}
          {status === 'error' && (
            <p className="pdf-status ui-muted">
              Không hiển thị được tài liệu. <a className="ui-link" href={tabUrl(page)} target="_blank" rel="noopener noreferrer">Mở trong tab mới</a>
            </p>
          )}
          <div className="pdf-page" ref={pageRef} hidden={status === 'error'} />
        </div>
        {comparing && (
          <aside className="pdf-compare-text" aria-label="Nội dung hệ thống bóc được">
            <h3 className="ui-section-title">Hệ thống bóc được</h3>
            <pre className="admin-chunk-text">{compareText}</pre>
          </aside>
        )}
        </div>
      </div>
    </div>
  );
}
