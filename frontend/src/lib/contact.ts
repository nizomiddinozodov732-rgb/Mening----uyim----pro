/**
 * Aloqa havolalari: foydalanuvchi kiritgan Telegram/WhatsApp ma'lumotlaridan
 * tegishli ilovaga yo'naltiruvchi havola hosil qiladi.
 */

/**
 * Telegram havolasi. Qiymat `@username`, `username` yoki telefon raqami
 * (`+998901234567`) bo'lishi mumkin.
 */
export function buildTelegramLink(value?: string | null): string | null {
  const v = (value || '').trim();
  if (!v) return null;
  if (v.startsWith('@')) return `https://t.me/${v.slice(1)}`;
  const digits = v.replace(/[^\d+]/g, '');
  if (/^\+?\d{7,}$/.test(digits)) {
    return `https://t.me/${digits.startsWith('+') ? digits : `+${digits}`}`;
  }
  return `https://t.me/${v}`;
}

/** WhatsApp havolasi. Faqat raqamli qiymatlar uchun ishlaydi. */
export function buildWhatsappLink(value?: string | null): string | null {
  const v = (value || '').trim();
  if (!v) return null;
  const digits = v.replace(/\D/g, '');
  if (digits.length < 7) return null;
  return `https://wa.me/${digits}`;
}
