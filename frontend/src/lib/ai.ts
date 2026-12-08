import { api } from '@/store/useStore';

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
 * Javob kelmasa (kalit sozlanmagan, tarmoq yoki server xatosi) — `null`
 * qaytaradi, shunda chaqiruvchi o'zining tayyor (fallback) javobiga o'tadi.
 */
export async function askAI(
  messages: AIMessage[],
  mode: 'user' | 'admin' = 'user',
): Promise<string | null> {
  try {
    const url = mode === 'admin' ? '/ai/admin-chat/' : '/ai/chat/';
    // AI javobi sekin kelishi mumkin — global 10s o'rniga uzoqroq kutamiz
    // (server tomonidagi AI_TIMEOUT=30s dan kattaroq bo'lishi kerak).
    const { data } = await api.post(url, { messages }, { timeout: 45000 });
    const reply = typeof data?.reply === 'string' ? data.reply.trim() : '';
    return reply || null;
  } catch {
    return null;
  }
}
