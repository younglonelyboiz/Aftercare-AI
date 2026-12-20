import { useCallback, useEffect, useRef, useState } from 'react';
import {
  sendChatMessageStream, getConversations, getConversation, deleteConversation, errorMessage, getChatFaq,
  conversationRealtimePath,
} from '../../services/api';
import useRealtime from '../../hooks/useRealtime';
import { asBotReply, asMessage, DEFAULT_STATUS, FALLBACK_FAQ, mergeMessages } from './chatUtils';

const POLL_MS = 15000;

// State + luồng gọi API của khung chat: lịch sử hội thoại, gửi tin (SSE), tải lại khi nhân viên nhắn
// (WebSocket báo tin mới; WS lỗi/đóng thì quay về polling định kỳ).
// onReplied: gọi sau mỗi lần gửi thành công (ví dụ làm mới bảng ghi nhớ).
export default function useChat({ patientId, isOpen, onReplied }) {
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [loadingStatus, setLoadingStatus] = useState('');
  const [historyLoading, setHistoryLoading] = useState(true);
  const [hasOlder, setHasOlder] = useState(false);
  const [error, setError] = useState('');
  const [faq, setFaq] = useState(FALLBACK_FAQ);
  const busyRef = useRef(false);
  const pendingReloadRef = useRef(false); // có tin mới trong lúc đang gửi: tải lại khi gửi xong
  const conversationRef = useRef(null);
  useEffect(() => { conversationRef.current = conversationId; }, [conversationId]);
  const onRepliedRef = useRef(onReplied);
  useEffect(() => { onRepliedRef.current = onReplied; }, [onReplied]);

  const showConversation = useCallback(detail => {
    setConversationId(detail.id);
    setMessages(detail.messages.map(asMessage));
    setHasOlder(detail.has_older);
  }, []);

  const refreshConversations = useCallback(
    () => getConversations(patientId).then(setConversations).catch(() => {}),
    [patientId],
  );

  // Lần đầu: mở hội thoại đang trao đổi với nhân viên, nếu không thì hội thoại gần nhất.
  useEffect(() => {
    if (!patientId) return undefined;
    let active = true;
    getConversations(patientId).then(async list => {
      if (!active) return;
      setConversations(list);
      if (!list.length) return;
      const detail = await getConversation((list.find(c => c.with_staff) || list[0]).id);
      if (active) showConversation(detail);
    }).catch(err => { if (active) setError(errorMessage(err)); })
      .finally(() => { if (active) setHistoryLoading(false); });
    return () => { active = false; };
  }, [patientId, showConversation]);

  // Bảng "Câu hỏi thường gặp": câu seed đã duyệt, bấm = gửi nguyên văn (trúng L1, trả gần như tức thì).
  useEffect(() => {
    if (!patientId) return undefined;
    let active = true;
    getChatFaq().then(d => { if (active && d?.faq?.length) setFaq(d.faq); }).catch(() => {});
    return () => { active = false; };
  }, [patientId]);

  // Điều dưỡng/bác sĩ có thể nhắn vào hội thoại bất kỳ lúc nào: tải lại hội thoại + danh sách.
  // Gộp với state (mergeMessages) để không mất suggestions/action_card của câu trả lời vừa nhận.
  const reload = useCallback(async () => {
    if (!conversationId) return;
    if (busyRef.current) { pendingReloadRef.current = true; return; }
    try {
      const [detail, list] = await Promise.all([getConversation(conversationId), getConversations(patientId)]);
      if (busyRef.current) { pendingReloadRef.current = true; return; }
      if (conversationRef.current !== conversationId) return; // đã chuyển hội thoại khác trong lúc chờ
      setConversations(list);
      setMessages(prev => (detail.messages.length !== prev.length
        ? mergeMessages(prev, detail.messages.map(asMessage)) : prev));
    } catch { /* thử lại ở lần báo / lần poll sau */ }
  }, [conversationId, patientId]);

  // Khi khung chat mở: WebSocket báo tin mới thì tải lại; nối được (cả nối lại) cũng tải bù phần có thể đã lỡ.
  const live = useRealtime(isOpen && conversationId ? conversationRealtimePath(conversationId) : null,
    { onEvent: reload, onOpen: reload });

  // Dự phòng: WS chưa nối được / mất kết nối thì poll định kỳ như cũ.
  useEffect(() => {
    if (!isOpen || !conversationId || live) return undefined;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [isOpen, conversationId, live, reload]);

  const withStaff = conversations.some(c => c.id === conversationId && c.with_staff);
  const busy = isLoading || historyLoading;

  // Bọc thao tác tải lịch sử: bật cờ đang tải, gom lỗi về `error`.
  const runHistory = async task => {
    setHistoryLoading(true); setError('');
    try { await task(); } catch (err) { setError(errorMessage(err)); } finally { setHistoryLoading(false); }
  };

  const resetConversation = () => { setConversationId(null); setMessages([]); setHasOlder(false); };

  const selectConversation = id => {
    if (busyRef.current) return Promise.resolve();
    return runHistory(async () => {
      if (!id) { resetConversation(); return; }
      showConversation(await getConversation(id));
    });
  };

  const loadOlder = () => runHistory(async () => {
    const detail = await getConversation(conversationId, messages[0]?.sequence);
    setMessages(prev => [...detail.messages.map(asMessage), ...prev]);
    setHasOlder(detail.has_older);
  });

  const removeConversation = () => runHistory(async () => {
    await deleteConversation(conversationId);
    setConversations(prev => prev.filter(c => c.id !== conversationId));
    resetConversation();
  });

  // Gửi một lượt. actionType: nút thao tác gửi thẳng action_type (backend không qua classify), text là nhãn nút.
  // Kết quả: 'sent' | 'skipped' (đang bận / rỗng) | 'failed' (lỗi: nơi gọi trả câu về ô nhập).
  const send = async (text, actionType) => {
    const query = (text || '').trim();
    if (!query || busyRef.current || historyLoading || !patientId) return 'skipped';
    busyRef.current = true; setIsLoading(true); setError('');
    const id = crypto.randomUUID();
    setMessages(prev => [...prev, { id, sender: 'user', text: query }]);
    setLoadingStatus(DEFAULT_STATUS);
    try {
      const data = await sendChatMessageStream(patientId, query, conversationId, setLoadingStatus, actionType);
      setConversationId(data.conversation_id);
      if (!data.forwarded_to_staff) setMessages(prev => [...prev, asBotReply(data)]);
      onRepliedRef.current?.();
      refreshConversations();
      return 'sent';
    } catch (err) {
      setMessages(prev => prev.filter(m => m.id !== id));
      setError(errorMessage(err));
      return 'failed';
    } finally {
      busyRef.current = false; setIsLoading(false); setLoadingStatus('');
      if (pendingReloadRef.current) { pendingReloadRef.current = false; reload(); }
    }
  };

  return {
    messages, conversationId, conversations, faq, withStaff,
    isLoading, loadingStatus, historyLoading, hasOlder, busy,
    error, setError,
    send, selectConversation, loadOlder, removeConversation,
  };
}
