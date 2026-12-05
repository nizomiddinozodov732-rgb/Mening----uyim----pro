/* Video havolalari bilan ishlash uchun yordamchi funksiyalar. */

/**
 * YouTube havolasini iframe uchun embed manziliga aylantiradi.
 * `watch?v=`, `youtu.be/`, `shorts/`, `embed/` ko'rinishlarini qo'llab-quvvatlaydi.
 * Havola YouTube'ga tegishli bo'lmasa `null` qaytaradi.
 */
export function getYouTubeEmbedUrl(url: string): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  const match = trimmed.match(
    /(?:youtube\.com\/(?:watch\?(?:.*&)?v=|embed\/|shorts\/|live\/)|youtu\.be\/)([A-Za-z0-9_-]{6,})/
  );
  return match ? `https://www.youtube.com/embed/${match[1]}` : null;
}

export function isYouTubeUrl(url: string): boolean {
  return getYouTubeEmbedUrl(url) !== null;
}
