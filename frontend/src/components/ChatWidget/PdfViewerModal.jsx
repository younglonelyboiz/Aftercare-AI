import React, { useEffect } from 'react';
import { documentViewUrl } from '../../services/api';

export default function PdfViewerModal({ isOpen, onClose, documentTag, documentName, pdfPage }) {
  useEffect(() => {
    if (!isOpen) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const pdfUrl = documentViewUrl(documentTag, pdfPage);

  return (
    <div className="ui-scrim pdf-modal-overlay">
      <button type="button" className="pdf-modal-backdrop" onClick={onClose} aria-label="Đóng" tabIndex={-1} />
      <div className="ui-dialog pdf-modal-container" role="dialog" aria-modal="true" aria-label={documentName || 'Tài liệu hướng dẫn lâm sàng'}>
        <div className="ui-dialog-head">
          <div>
            <h2 className="ui-dialog-title">{documentName || 'Tài liệu hướng dẫn lâm sàng'}</h2>
            <p className="ui-muted ui-small">
              Đang mở tại trang {pdfPage || 1} (nguồn: Bộ Y tế / GINA)
            </p>
          </div>
          <div className="pdf-modal-actions">
            <a
              href={pdfUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="ui-btn ui-btn-sm"
            >
              Mở tab mới
            </a>
            <button type="button" className="ui-btn ui-btn-sm" onClick={onClose}>
              Đóng
            </button>
          </div>
        </div>
        <div className="pdf-modal-body">
          <iframe
            src={pdfUrl}
            title="Tài liệu PDF"
            className="pdf-iframe"
          />
        </div>
      </div>
    </div>
  );
}
