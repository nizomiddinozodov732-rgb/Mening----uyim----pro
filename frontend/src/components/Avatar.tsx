'use client';

/**
 * Telegram uslubidagi avtomatik avatar.
 *
 * Foydalanuvchi profil rasmi (`avatar`) yuklamagan bo'lsa, ism-familiyasining
 * bosh harflari tasodifiy ko'rinishdagi, lekin barqaror rangli fon ustida
 * ko'rsatiladi. Rang backend tomonidan (`avatar_color`) beriladi; mavjud
 * bo'lmasa frontendda deterministik hisoblanadi.
 */

export interface AvatarUser {
  avatar?: string | null;
  initials?: string;
  avatar_color?: string;
  first_name?: string;
  last_name?: string;
  username?: string;
}

// Backend palitrasi bilan bir xil — fallback uchun.
const FALLBACK_COLORS = [
  '#1d4ed8', '#0891b2', '#0d9488', '#16a34a', '#65a30d',
  '#ca8a04', '#ea580c', '#dc2626', '#e11d48', '#c026d3',
  '#9333ea', '#7c3aed', '#4f46e5', '#0284c7', '#059669',
];

function hashColor(seed: string): string {
  let h = 0;
  for (let i = 0; i < seed.length; i += 1) {
    h = (h * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return FALLBACK_COLORS[h % FALLBACK_COLORS.length];
}

function computeInitials(user: AvatarUser): string {
  if (user.initials) return user.initials;
  const first = (user.first_name || '').trim();
  const last = (user.last_name || '').trim();
  const letters = (first.slice(0, 1) + last.slice(0, 1)).trim();
  if (letters) return letters.toUpperCase();
  return (user.username || '?').slice(0, 1).toUpperCase() || '?';
}

interface AvatarProps {
  user: AvatarUser | null | undefined;
  /** Pikseldagi o'lcham (kvadrat). */
  size?: number;
  /** Tashqi konteyner uchun qo'shimcha klasslar (border, shadow va h.k.). */
  className?: string;
  /** Burchak yumaloqligi klassi (standart: `rounded-2xl`). */
  rounded?: string;
  /** Harflar o'lchami klassi (standart o'lchamga moslashadi). */
  textClassName?: string;
  alt?: string;
}

export default function Avatar({
  user,
  size = 48,
  className = '',
  rounded = 'rounded-2xl',
  textClassName,
  alt,
}: AvatarProps) {
  const src = user?.avatar || '';
  const initials = computeInitials(user || {});
  const color = user?.avatar_color || hashColor(user?.username || initials);
  const fontSize = textClassName ? undefined : Math.max(12, Math.round(size * 0.4));

  if (src) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={src}
        alt={alt || user?.username || 'avatar'}
        width={size}
        height={size}
        className={`object-cover ${rounded} ${className}`}
        style={{ width: size, height: size }}
      />
    );
  }

  return (
    <div
      role="img"
      aria-label={alt || user?.username || 'avatar'}
      className={`flex items-center justify-center select-none font-bold text-white ${rounded} ${className}`}
      style={{ width: size, height: size, backgroundColor: color, fontSize }}
    >
      <span className={textClassName}>{initials}</span>
    </div>
  );
}
