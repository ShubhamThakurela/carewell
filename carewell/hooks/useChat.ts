import { useState } from 'react';
import { API_BASE_URL } from '../catalogApi';

export type ChatMessage = { id: string; role: 'assistant' | 'user'; content: string };
type ChatResponse = { response: string };

export function useChat() {
  const [input, setInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: 'Hi! I can help you find products and get support from your pharmacy.',
    },
  ]);

  async function send() {
    const message = input.trim();
    if (!message || isSending) return;

    setInput('');
    setError('');
    setMessages((current) => [...current, { id: `${Date.now()}-user`, role: 'user', content: message }]);
    setIsSending(true);

    try {
      const response = await fetch(`${API_BASE_URL}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
      });
      if (!response.ok) throw new Error(`The API returned status ${response.status}.`);

      const data = (await response.json()) as ChatResponse;
      if (typeof data.response !== 'string') throw new Error('The API response did not contain a valid reply.');

      setMessages((current) => [
        ...current,
        { id: `${Date.now()}-assistant`, role: 'assistant', content: data.response },
      ]);
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? `Unable to reach the pharmacy assistant: ${err.message}`
          : 'Unable to reach the pharmacy assistant. Please try again.',
      );
    } finally {
      setIsSending(false);
    }
  }

  return { input, setInput, messages, isSending, error, send };
}
