import { useState, useCallback, useEffect, useRef } from 'react';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { ChatMessage, StreamMetadataEvent } from '@/types/chat';
import { predictStream } from '@/services/api';

const STORAGE_KEY = 'mediassist_chat_history';
export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isReady, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const messagesRef = useRef<ChatMessage[]>([]);
  const busy = useRef(false);
  const generation = useRef(0);
  const close = useRef<(() => void) | null>(null);
  const writes = useRef(Promise.resolve());
  const persist = useCallback((value: ChatMessage[]) => {
    writes.current = writes.current.catch(() => {}).then(() => AsyncStorage.setItem(STORAGE_KEY, JSON.stringify(value)));
    void writes.current.catch(() => setError('Your conversation could not be saved on this device.'));
  }, []);
  useEffect(() => {
    let mounted = true;
    AsyncStorage.getItem(STORAGE_KEY).then(stored => {
      if (!mounted) return;
      const value: unknown = stored ? JSON.parse(stored) : [];
      if (Array.isArray(value)) {
        const valid = value.filter(m => m && ['user', 'assistant'].includes(m.role) && typeof m.content === 'string');
        messagesRef.current = valid; setMessages(valid);
      }
    }).catch(() => { if (mounted) setError('Saved conversation could not be loaded.'); })
      .finally(() => { if (mounted) setReady(true); });
    return () => { mounted = false; generation.current++; close.current?.(); };
  }, []);

  const sendMessage = useCallback((text: string) => {
    const input = text.trim();
    if (!isReady || busy.current || !input) return;
    busy.current = true;
    const token = ++generation.current;
    const previous = messagesRef.current;
    const user: ChatMessage = { role: 'user', content: input.slice(0, 2000), timestamp: Date.now() };
    const base = [...previous, user];
    let content = '';
    let metadata: StreamMetadataEvent | undefined;
    const active = () => generation.current === token;
    const finish = (message: ChatMessage) => {
      if (!active()) return;
      const final = [...base, message]; messagesRef.current = final; setMessages(final); persist(final);
      busy.current = false; setIsLoading(false); setIsStreaming(false); close.current = null;
    };
    setMessages(base); messagesRef.current = base; setError(null); setIsLoading(true);
    const history = previous.filter((m, i) => m.status !== 'error' && !(m.role === 'user' && previous[i + 1]?.status === 'error'))
      .filter(m => m.content.trim()).slice(-10).map(({ role, content }) => ({ role, content: content.slice(0, 12000) }));
    close.current = predictStream({ text: user.content, history }, {
      onMetadata: value => { if (active()) metadata = value; },
      onContent: chunk => {
        if (!active()) return;
        content += chunk; setIsLoading(false); setIsStreaming(true);
        setMessages([...base, { role: 'assistant', content, metadata, isEmergency: metadata?.is_emergency }]);
      },
      onDone: () => {
        const status = metadata?.status ?? 'error';
        finish({ role: 'assistant', content: content || 'No answer was returned. Please try again.', status: content ? status : 'error',
          metadata: status === 'success' ? metadata : undefined,
          source_tag: status === 'success' ? metadata?.source_tag : undefined,
          isEmergency: status === 'emergency', timestamp: Date.now() });
      },
      onError: err => { if (active()) { setError(err.message); finish({ role: 'assistant', content: err.message, status: 'error', timestamp: Date.now() }); } },
    });
  }, [isReady, persist]);

  const clearChat = useCallback(() => {
    generation.current++; close.current?.(); close.current = null; busy.current = false;
    messagesRef.current = []; setMessages([]); setError(null); setIsLoading(false); setIsStreaming(false); persist([]);
  }, [persist]);
  return { messages, isLoading, isStreaming, isReady, error, sendMessage, clearChat };
}
