import { api, API_URL } from '@/store/useStore';
import type { Lang } from '@/store/useStore';

export interface AIMessage {
  role: 'user' | 'assistant';
  content: string;
}

/**
 * Backend AI yordamchisiga suhbat tarixini yuboradi.
 *
 * `mode`:
 *  - `user`  → sayt bo'ylab suzuvchi yordamchi (`/ai/chat/`)
 *  - `admin` → admin panel yordamchisi (`/ai/admin-chat/`)
 *
 * `lang` (ixtiyoriy) — javob tili (uz/ru/en). Berilganda backend tilga mos
 * system prompt va bilim bazasi bo'laklarini ishlatadi.
 *
 * Javob kelmasa (kalit sozlanmagan, tarmoq yoki server xatosi) — `null`
 * qaytaradi, shunda chaqiruvchi o'zining tayyor (fallback) javobiga o'tadi.
 */
export async function askAI(
  messages: AIMessage[],
  mode: 'user' | 'admin' = 'user',
  lang?: Lang,
): Promise<string | null> {
  try {
    const url = mode === 'admin' ? '/ai/admin-chat/' : '/ai/chat/';
    // AI javobi sekin kelishi mumkin — global 10s o'rniga uzoqroq kutamiz
    // (server tomonidagi AI_TIMEOUT=30s dan kattaroq bo'lishi kerak).
    const { data } = await api.post(url, { messages, lang }, { timeout: 45000 });
    const reply = typeof data?.reply === 'string' ? data.reply.trim() : '';
    return reply || null;
  } catch {
    return null;
  }
}

export interface AIStreamHandlers {
  /** Javobning har bir yangi bo'lagi kelganda chaqiriladi. */
  onDelta: (chunk: string) => void;
  /** Oqim tugaganda to'liq javob bilan chaqiriladi. */
  onDone?: (full: string) => void;
  /** Oqim o'rtasida xatolik yuz berganda chaqiriladi. */
  onError?: (message: string) => void;
}

/**
 * AI javobini SSE (Server-Sent Events) oqimi sifatida real vaqtda oladi.
 *
 * Muvaffaqiyatli bo'lsa — to'liq javob matnini qaytaradi. AI sozlanmagan
 * yoki umuman javob bo'lmagan bo'lsa — `null` qaytaradi (chaqiruvchi tayyor
 * javobga o'tadi). Qisman javob kelib, keyin uzilsa — kelgan qism qaytariladi.
 */
export async function askAIStream(
  messages: AIMessage[],
  mode: 'user' | 'admin' = 'user',
  handlers: AIStreamHandlers,
  lang?: Lang,
): Promise<string | null> {
  const url = `${API_URL}${mode === 'admin' ? '/ai/admin-chat/' : '/ai/chat/'}`;

  let response: Response;
  try {
    response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ messages, stream: true, ...(lang ? { lang } : {}) }),
    });
  } catch {
    return null;
  }

  // 503 (sozlanmagan) yoki boshqa xatolik — fallback'ka o'tamiz.
  if (!response.ok || !response.body) return null;

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let full = '';
  let errored = false;

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const events = buffer.split('\n\n');
      buffer = events.pop() ?? '';
      for (const event of events) {
        const dataLine = event.split('\n').find((l) => l.startsWith('data:'));
        if (!dataLine) continue;
        const payload = dataLine.slice(5).trim();
        if (!payload) continue;

        let evt: { type?: string; content?: string; message?: string };
        try {
          evt = JSON.parse(payload);
        } catch {
          continue;
        }

        if (evt.type === 'delta' && typeof evt.content === 'string') {
          full += evt.content;
          handlers.onDelta(evt.content);
        } else if (evt.type === 'error') {
          errored = true;
          handlers.onError?.(evt.message || '');
        }
      }
    }
  } catch {
    // Tarmoq uzildi — qo'limizdagi qismni saqlab qolamiz.
  }

  if (errored && !full) return null;
  handlers.onDone?.(full);
  return full || null;
}
