'use client';

import { useEffect } from 'react';
import { useStore } from '@/store/useStore';

export default function ThemeProvider() {
  const theme = useStore(s => s.theme);
  const lang = useStore(s => s.lang);

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle('dark',  theme === 'dark');
    root.classList.toggle('light', theme !== 'dark');
  }, [theme]);

  useEffect(() => {
    document.documentElement.lang = lang || 'uz';
  }, [lang]);

  return null;
}
