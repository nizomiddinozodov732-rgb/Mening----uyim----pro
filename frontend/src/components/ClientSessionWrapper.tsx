'use client';

import { useEffect, useRef } from 'react';
import { useStore, api } from '@/store/useStore';

export default function ClientSessionWrapper({ children }: { children: React.ReactNode }) {
  const { setUser, logout, user } = useStore();
  const fetched = useRef(false);

  useEffect(() => {
    // Faqat bir marta fetch qilish — re-renderda qayta chaqirmaslik
    if (fetched.current || user) return;
    fetched.current = true;

    // S-AUTH-1: autentifikatsiya HttpOnly cookie orqali — token
    // localStorage'da saqlanmaydi. Shu sababli har doim profilni so'raymiz;
    // cookie bo'lsa server foydalanuvchini qaytaradi, aks holda logout.
    api.get('/auth/profile/')
      .then(res => setUser(res.data))
      .catch(() => logout());
  }, []);

  return <>{children}</>;
}
