"""Reproducible exploratory chunking; no DB access or source mutations."""
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from pipeline.chunker import clean_text_in_chunk


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2))


def norm(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def preserves_tokens(source, output):
    """Source tokens must be a subsequence, preserving order AND multiplicity.

    Output may add repeated section headings and overlap; it may not drop tokens.
    """
    remaining = iter(norm(output).split())
    return all(any(candidate == word for candidate in remaining)
               for word in norm(source).split())


def blocks(text):
    """Keep consecutive Markdown table rows together; split prose at paragraphs/headings."""
    result, lines, kind = [], [], None
    for line in text.splitlines():
        new_kind = "table" if line.strip().startswith("|") else "text"
        heading = line.lstrip().startswith("#")
        if lines and (not line.strip() or new_kind != kind or heading):
            result.append((kind, "\n".join(lines).strip()))
            lines = []
        if line.strip():
            if heading:
                result.append(("heading", line.strip()))
                kind = None
                continue
            lines.append(line)
            kind = new_kind
    if lines:
        result.append((kind, "\n".join(lines).strip()))
    return result


def build(pages, tok, budget):
    chunks, checks = [], []
    count = lambda t: len(tok.encode(t, add_special_tokens=True))
    for page in pages:
        source = clean_text_in_chunk(page['formatted_markdown']).strip()
        heading = ""
        heading_emitted = False
        parts = []
        made = []

        def emit():
            nonlocal parts, heading_emitted
            if parts:
                body = "\n\n".join(parts)
                text = (heading + "\n\n" + body).strip()
                made.append({'content': text, 'section_title': heading.lstrip('# ').strip(),
                             'token_count': count(text), 'over_budget': count(text) > budget})
                heading_emitted = True
                parts = []

        def emit_orphan_heading():
            if heading and not heading_emitted:
                made.append({'content': heading, 'section_title': heading.lstrip('# ').strip(),
                             'token_count': count(heading), 'over_budget': count(heading) > budget,
                             'heading_only': True})

        for kind, block in blocks(source):
            if kind == 'heading':
                emit()
                emit_orphan_heading()
                heading = block
                heading_emitted = False
                continue
            if kind == 'table':
                emit()
                parts = [block]
                emit()
                continue
            units = [block] if count(block) <= budget else re.split(r'(?<=[.!?;])\s+(?=[A-ZÀ-Ỹ\-•])|\n(?=[\-•])', block)
            for unit in units:
                if not unit.strip():
                    continue
                candidate = '\n\n'.join([heading] + parts + [unit])
                if parts and count(candidate) > budget:
                    previous = parts[-1]
                    emit()
                    # bounded whole-unit overlap, only within the same section/page
                    if count(previous) <= 64 and count(heading+'\n'+previous+'\n'+unit) <= budget:
                        parts = [previous]
                parts.append(unit)
        emit()
        emit_orphan_heading()
        combined = ' '.join(c['content'] for c in made)
        assert preserves_tokens(source, combined), (page['document_tag'], page['pdf_page'])
        for i, c in enumerate(made, 1):
            c.update(chunk_id=f"EXP{budget}-{page['document_tag']}-P{page['pdf_page']:03d}-{i:03d}",
                     doc=page['document_tag'], pdf_page=page['pdf_page'],
                     knowledge_store=page['knowledge_store'], safety_tier=page['safety_tier'])
        chunks.extend(made)
        checks.append({'doc':page['document_tag'], 'pdf_page':page['pdf_page'],
                       'source_words_retained_in_order':True, 'chunks':len(made)})
    return chunks, checks


def main():
    from transformers import AutoTokenizer
    from huggingface_hub import snapshot_download
    model_path = snapshot_download('BAAI/bge-m3', local_files_only=True)
    tok = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    pages = sum([json.loads((ROOT/'Data'/f'page_indexed_{tag}.json').read_text())
                 for tag in ('byt_1851', 'gina_2023')], [])
    manifest = {'kind':'exploratory_derived_data_not_clinical_ground_truth',
                'tokenizer_revision':Path(model_path).name, 'inputs':{}, 'configurations':{}}
    for f in ['Data/page_indexed_byt_1851.json','Data/page_indexed_gina_2023.json',
              'Data/rag_chunks_with_page_index.json','Data/chunking_eval/docling_chunks.json','Data/golden_dataset_v2.json']:
        manifest['inputs'][f] = hashlib.sha256((ROOT/f).read_bytes()).hexdigest()
    for budget in (400,512):
        chunks, checks = build(pages,tok,budget)
        save(f'structure_{budget}.json',chunks)
        save(f'integrity_{budget}.json',checks)
        manifest['configurations'][str(budget)] = {'chunks':len(chunks),
            'over_budget':sum(c['over_budget'] for c in chunks),
            'max_tokens':max(c['token_count'] for c in chunks)}
    save('manifest.json',manifest)
    print(json.dumps(manifest['configurations'],indent=2))


if __name__ == '__main__':
    main()
