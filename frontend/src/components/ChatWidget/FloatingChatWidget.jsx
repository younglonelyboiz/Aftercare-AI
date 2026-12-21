import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import { showConfirm } from '../../utils/dialog';
import { getMemory, deleteMemory, errorMessage } from '../../services/api';
import PdfViewerModal from './PdfViewerModal';
import useChat from './useChat';
import useSpeechInput from './useSpeechInput';
import { citationPdf } from './chatUtils';
import ChatHeader from './parts/ChatHeader';
import ChatToolbar from './parts/ChatToolbar';
import MemoryPanel from './parts/MemoryPanel';
import MessageList from './parts/MessageList';
import Composer, { MAX_MESSAGE_LENGTH } from './parts/Composer';

const CLOSED_PDF = { isOpen: false, documentTag: '', documentName: '', pdfPage: 1 };

// Nút mở + cửa sổ trò chuyện của bệnh nhân. State hội thoại nằm trong useChat; file này chỉ lắp ghép giao diện,
// quản lý focus khi mở / đóng, ghi nhớ dài hạn và ô nhập.
export default function FloatingChatWidget({
  patientId,
  patientName,
  isOpen,
  setIsOpen,
  initialAlertMessage,
  hideFab = false,
  patientLauncher = false,
}) {
  const [inputText, setInputText] = useState('');
  const [isExpanded, setIsExpanded] = useState(false);
  const [showMemory, setShowMemory] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [memory, setMemory] = useState([]);
  const [pdf, setPdf] = useState(CLOSED_PDF);
  const inputRef = useRef(null);
  const closeBtnRef = useRef(null);
  const lastOpenerRef = useRef(null);
  const wasOpenRef = useRef(isOpen);
  const titleId = useId();

  const showMemoryRef = useRef(showMemory);
  useEffect(() => { showMemoryRef.current = showMemory; }, [showMemory]);
  const refreshMemory = useCallback(() => {
    if (showMemoryRef.current) getMemory(patientId).then(setMemory).catch(() => {});
  }, [patientId]);

  const chat = useChat({ patientId, isOpen, onReplied: refreshMemory });
  const { messages, busy, setError } = chat;

  const speech = useSpeechInput({
    active: isOpen,
    getText: () => inputText,
    setText: setInputText,
    onError: setError,
    onEnd: () => inputRef.current?.focus(),
    maxLength: MAX_MESSAGE_LENGTH,
  });

  // Gửi một lượt từ ô nhập, chip FAQ hoặc nút gợi ý. Chưa gửi được / lỗi thì trả câu về ô nhập (nếu ô đang trống).
  const sendTurn = async (text, actionType, fromComposer = false) => {
    speech.stop();
    const query = (text || '').trim();
    if (!query) return;
    if (fromComposer) setInputText('');
    const result = await chat.send(query, actionType);
    if (result === 'failed' || (fromComposer && result === 'skipped')) setInputText(prev => prev || query);
  };
  // Nút gợi ý: TEMPLATE / PLAN gửi câu seed; ACTION gửi action_type kèm nhãn nút.
  const sendSuggestion = sg => (sg.action_type ? sendTurn(sg.label, sg.action_type) : sendTurn(sg.text));

  // Cảnh báo từ ngoài (ví dụ check-in vùng đỏ) thì mở khung chat.
  useEffect(() => { if (initialAlertMessage) setIsOpen(true); }, [initialAlertMessage, setIsOpen]);

  // Mở: nhớ phần tử đã mở và đưa focus vào ô nhập. Đóng: trả focus về phần tử đó.
  useEffect(() => {
    const wasOpen = wasOpenRef.current;
    wasOpenRef.current = isOpen;
    if (!wasOpen && isOpen) {
      const active = document.activeElement;
      if (active instanceof HTMLElement && !active.closest('.chat-popup')) lastOpenerRef.current = active;
      requestAnimationFrame(() => {
        if (inputRef.current && !inputRef.current.disabled) inputRef.current.focus();
        else closeBtnRef.current?.focus();
      });
    } else if (wasOpen && !isOpen) {
      const opener = lastOpenerRef.current;
      lastOpenerRef.current = null;
      if (opener?.isConnected && typeof opener.focus === 'function') requestAnimationFrame(() => opener.focus());
    }
  }, [isOpen]);

  // Esc đóng khung chat (trừ khi đang xem PDF: Esc chỉ đóng PDF).
  useEffect(() => {
    if (!isOpen || pdf.isOpen) return undefined;
    const onEscape = e => {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) { e.preventDefault(); setIsOpen(false); }
    };
    document.addEventListener('keydown', onEscape);
    return () => document.removeEventListener('keydown', onEscape);
  }, [isOpen, pdf.isOpen, setIsOpen]);

  const selectConversation = id => { setShowMemory(false); setShowHistory(false); return chat.selectConversation(id); };
  const removeConversation = async () => {
    if (!chat.conversationId) return;
    const ok = await showConfirm({
      tone: 'danger', title: 'Xoá cuộc trò chuyện?',
      message: 'Cuộc trò chuyện này và các ghi nhớ phát sinh từ nó sẽ bị xoá.', confirmLabel: 'Xoá',
    });
    if (!ok) return;
    setShowMemory(false);
    await chat.removeConversation();
  };
  const toggleMemory = async () => {
    if (showMemory) { setShowMemory(false); return; }
    try { setMemory(await getMemory(patientId)); setShowMemory(true); }
    catch (err) { setError(errorMessage(err)); }
  };
  const forget = async id => {
    try { await deleteMemory(id); setMemory(prev => prev.filter(n => n.id !== id)); }
    catch (err) { setError(errorMessage(err)); }
  };
  const openCitation = c => { if (!c.no_pdf) setPdf({ isOpen: true, ...citationPdf(c) }); };
  const closePdf = useCallback(() => setPdf(prev => ({ ...prev, isOpen: false })), []);

  const redAlert = initialAlertMessage?.safety_status === 'RED_ZONE';

  return (
    <>
      {/* Nút mở (ẩn trên cổng bệnh nhân khi đã có nút riêng) */}
      {!hideFab && (
        <button
          type="button"
          className={patientLauncher
            ? `hopi-patient-launcher ${redAlert ? 'pulse-red' : ''}`
            : `ui-btn ui-btn-primary chat-fab ${redAlert ? 'pulse-red' : ''}`}
          onClick={() => setIsOpen(!isOpen)}
          aria-label={isOpen ? 'Đóng trò chuyện HOPI' : 'Mở trò chuyện HOPI'}
          aria-expanded={isOpen}
        >
          {patientLauncher
            ? <img src="/pictures/hopi-mascot-clean.png" width={48} height={48} alt="" />
            : <span>Trợ lý hen AI</span>}
        </button>
      )}

      {isOpen && (
        <div
          className={`chat-popup ui-surface ${isExpanded ? 'expanded' : ''}`}
          data-density="comfortable"
          role="dialog"
          aria-modal="false"
          aria-labelledby={titleId}
        >
          <ChatHeader
            titleId={titleId}
            isExpanded={isExpanded}
            onToggleExpand={() => setIsExpanded(v => !v)}
            onClose={() => setIsOpen(false)}
            closeBtnRef={closeBtnRef}
            onNew={() => selectConversation('')}
            showHistory={showHistory}
            onToggleHistory={() => { setShowHistory(v => !v); setShowMemory(false); }}
            disabled={busy}
          />
          {showHistory && (
            <ChatToolbar
              conversations={chat.conversations}
              conversationId={chat.conversationId}
              disabled={busy}
              showMemory={showMemory}
              onSelect={selectConversation}
              onToggleMemory={toggleMemory}
              onDelete={removeConversation}
            />
          )}
          {chat.error && <p className="ui-callout ui-callout-danger chat-error" role="alert">{chat.error}</p>}
          {showMemory && <MemoryPanel notes={memory} onForget={forget} />}

          <MessageList
            messages={messages}
            patientName={patientName}
            initialAlertMessage={initialAlertMessage}
            historyLoading={chat.historyLoading}
            hasOlder={chat.hasOlder}
            onLoadOlder={chat.loadOlder}
            isLoading={chat.isLoading}
            loadingStatus={chat.loadingStatus}
            withStaff={chat.withStaff}
            busy={busy}
            isOpen={isOpen}
            onSuggestion={sendSuggestion}
            onOpenCitation={openCitation}
            faq={chat.faq}
            onPickFaq={q => sendTurn(q.text)}
          />

          <div className="chat-footer">
            <Composer
              value={inputText}
              onChange={setInputText}
              onSubmit={() => sendTurn(inputText, undefined, true)}
              disabled={busy}
              withStaff={chat.withStaff}
              speech={speech}
              inputRef={inputRef}
            />
          </div>
        </div>
      )}

      <PdfViewerModal
        isOpen={pdf.isOpen}
        onClose={closePdf}
        documentTag={pdf.documentTag}
        documentName={pdf.documentName}
        pdfPage={pdf.pdfPage}
        chunkId={pdf.chunkId}
      />
    </>
  );
}
