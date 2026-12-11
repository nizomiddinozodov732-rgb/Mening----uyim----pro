import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import axios from 'axios';

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';

// S-AUTH-1: tokenlar endi HttpOnly cookie'da saqlanadi — frontend ularni
// o'qiy olmaydi. Shu sababli har bir so'rov cookie'ni yuborishi kerak
// (`withCredentials: true`). XSS orqali token o'g'irlanishining oldi olinadi.
export const api = axios.create({
  baseURL: API_URL,
  timeout: 10000,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
});

// Bir vaqtda bir nechta 401 kelsa, refresh faqat bir marta bajarilsin
// (ROTATE_REFRESH_TOKENS bilan bir nechta parallel refresh xatolikka olib keladi).
let _refreshing: Promise<unknown> | null = null;

const AUTH_PATHS = ['/auth/login/', '/auth/register/', '/auth/token/refresh/'];

function refreshAccessToken() {
  if (!_refreshing) {
    _refreshing = api
      .post('/auth/token/refresh/', {})
      .finally(() => { _refreshing = null; });
  }
  return _refreshing;
}

// Access cookie eskirsa 401 qaytadi — refresh cookie orqali tokenni yangilab,
// asl so'rovni qayta yuboramiz. Refresh ham muvaffaqiyatsiz bo'lsa — logout.
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config as
      | (typeof error.config & { _retried?: boolean })
      | undefined;
    const url: string = original?.url ?? '';
    const isAuthEndpoint = AUTH_PATHS.some((p) => url.includes(p));

    if (
      error.response?.status === 401 &&
      original &&
      !original._retried &&
      !isAuthEndpoint
    ) {
      original._retried = true;
      try {
        await refreshAccessToken();
        return api(original);
      } catch (refreshError) {
        useStore.getState().logout();
        return Promise.reject(refreshError);
      }
    }
    return Promise.reject(error);
  }
);

export interface User {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  telegram?: string;
  whatsapp?: string;
  instagram?: string;
  profession: string;
  profession_display: string;
  avatar: string | null;
  initials?: string;
  avatar_color?: string;
  bio: string;
  rating: number;
  rating_count: number;
  is_verified: boolean;
  is_admin: boolean;
  is_super_admin: boolean;
  is_subscribed: boolean;
  subscription_end: string | null;
}

export interface WishlistItem {
  id: number;
  type: 'property' | 'material' | 'service';
  title: string;
  price: string;
  image: string | null;
  location?: string;
  addedAt: string;
}

export type Lang = 'uz' | 'en' | 'ru';

interface AppState {
  user: User | null;
  wishlist: WishlistItem[];
  isLoggedIn: boolean;
  theme: 'dark' | 'light';
  lang: Lang;

  setUser: (user: User | null) => void;
  addToWishlist: (item: WishlistItem) => void;
  removeFromWishlist: (id: number, type: WishlistItem['type']) => void;
  isInWishlist: (id: number, type: WishlistItem['type']) => boolean;
  toggleWishlist: (item: WishlistItem) => void;
  clearWishlist: () => void;
  logout: () => void;
  toggleTheme: () => void;
  setTheme: (theme: 'dark' | 'light') => void;
  setLang: (lang: Lang) => void;
}

export const useStore = create<AppState>()(
  persist(
    (set, get) => ({
      user: null,
      wishlist: [],
      isLoggedIn: false,
      theme: 'light',
      lang: 'uz',

      setTheme: (theme) => {
        set({ theme });
      },

      setLang: (lang) => {
        set({ lang });
      },

      setUser: (user) => set({ user, isLoggedIn: !!user }),

      addToWishlist: (item) =>
        set((state) => {
          if (state.wishlist.some(w => w.id === item.id && w.type === item.type)) return state;
          return { wishlist: [item, ...state.wishlist] };
        }),

      removeFromWishlist: (id, type) =>
        set((state) => ({
          wishlist: state.wishlist.filter(w => !(w.id === id && w.type === type)),
        })),

      isInWishlist: (id, type) =>
        get().wishlist.some(w => w.id === id && w.type === type),

      toggleWishlist: (item) => {
        const exists = get().isInWishlist(item.id, item.type);
        if (exists) get().removeFromWishlist(item.id, item.type);
        else get().addToWishlist(item);
      },

      clearWishlist: () => set({ wishlist: [] }),

      logout: () => {
        // Serverdagi HttpOnly cookie'larni ham tozalaymiz (faqat kirgan bo'lsa).
        if (get().user) {
          api.post('/auth/logout/', {}).catch(() => {});
        }
        set({ user: null, isLoggedIn: false });
      },

      toggleTheme: () =>
        set((state) => ({ theme: state.theme === 'dark' ? 'light' : 'dark' })),
    }),
    {
      name: 'houseshop-storage',
      storage: createJSONStorage(() => localStorage),
      // Faqat wishlist, theme va lang ni saqlash — user/token saqlanmaydi.
      partialize: (state) => ({
        wishlist: state.wishlist,
        theme: state.theme,
        lang: state.lang,
      }),
    }
  )
);
