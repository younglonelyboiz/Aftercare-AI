import { citationLabel } from '../chatUtils';

// Căn cứ y khoa dưới câu trả lời; bấm để mở PDF (trừ nguồn không có PDF).
export default function Citations({ citations, onOpen }) {
  if (!citations?.length) return null;
  return (
    <div className="citations-box">
      <p className="citations-heading">Căn cứ y khoa (bấm để xem tài liệu)</p>
      <ul className="citations-list">
        {citations.map(c => (
          <li key={c.chunk_id}>
            <button
              type="button"
              onClick={() => onOpen(c)}
              disabled={!!c.no_pdf}
              className="ui-link citation-tag"
              title={`Xem tài liệu đối chứng: ${c.section_title || c.document_name || 'Phác đồ'}`}
            >
              {citationLabel(c)}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
