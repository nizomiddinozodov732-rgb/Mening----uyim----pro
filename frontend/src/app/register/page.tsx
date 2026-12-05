'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api, useStore } from '@/store/useStore';
import Link from 'next/link';
import {
  UserPlus, AlertCircle, CheckCircle2, Eye, EyeOff,
} from 'lucide-react';

export default function Register() {
  const router = useRouter();
  const { setToken, setUser } = useStore();

  const [showPass, setShowPass] = useState(false);
  const [showPass2, setShowPass2] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [form, setForm] = useState({
    username: '', email: '', first_name: '', last_name: '',
    phone: '', password: '', password2: '',
  });

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm(f => ({ ...f, [k]: e.target.value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (form.password !== form.password2) {
      setError('Parollar mos emas!');
      return;
    }
    if (form.password.length < 8) {
      setError("Parol kamida 8 ta belgidan iborat bo'lishi kerak!");
      return;
    }

    setLoading(true);
    try {
      const res = await api.post('/auth/register/', form);
      const { user, tokens } = res.data;
      setToken(tokens.access);
      localStorage.setItem('refresh_token', tokens.refresh);
      setUser(user);
      router.push('/');
    } catch (err: unknown) {
      const e = err as {
        response?: { data?: Record<string, unknown>; status?: number };
        message?: string;
      };
      console.error('Register error:', e.response?.data || e.message);

      if (!e.response) {
        setError("Server bilan bog'lanib bo'lmadi. Backend ishga tushganini tekshiring (localhost:8000).");
        return;
      }

      const d = e.response.data;
      if (d && typeof d === 'object') {
        const msgs = Object.entries(d)
          .map(([k, v]) => `${k}: ${Array.isArray(v) ? v[0] : v}`)
          .join('; ');
        setError(msgs);
      } else {
        setError(`Xatolik (${e.response.status})`);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex justify-center items-center py-10 min-h-[85vh]">
      <div className="card rounded-3xl p-8 w-full max-w-lg flex flex-col gap-6 shadow-xl">

        {/* Header */}
        <div className="text-center">
          <div className="w-12 h-12 rounded-2xl bg-blue-600 flex items-center justify-center mx-auto mb-4 shadow-lg shadow-blue-600/30">
            <UserPlus size={22} className="text-white" />
          </div>
          <h1 className="text-2xl font-extrabold text-[var(--text)]">Ro&apos;yxatdan o&apos;tish</h1>
          <p className="text-sm text-[var(--text-3)] mt-1">Faqat kerakli maydonlarni to&apos;ldiring — 1 daqiqada tayyor</p>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 text-rose-600 text-sm flex items-center gap-2">
            <AlertCircle size={15} /> {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-semibold text-[var(--text-3)]">Username *</label>
            <input type="text" required placeholder="noyob_username"
              value={form.username} onChange={set('username')}
              className="glass-input px-3 py-2.5" />
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-semibold text-[var(--text-3)]">Email</label>
            <input type="email" placeholder="email@example.com"
              value={form.email} onChange={set('email')}
              className="glass-input px-3 py-2.5" />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-[var(--text-3)]">Ism <span className="font-normal text-[var(--text-3)]/70">(ixtiyoriy)</span></label>
              <input type="text" placeholder="Ismingiz"
                value={form.first_name} onChange={set('first_name')}
                className="glass-input px-3 py-2.5" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-[var(--text-3)]">Familiya <span className="font-normal text-[var(--text-3)]/70">(ixtiyoriy)</span></label>
              <input type="text" placeholder="Familiyangiz"
                value={form.last_name} onChange={set('last_name')}
                className="glass-input px-3 py-2.5" />
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-xs font-semibold text-[var(--text-3)]">Telefon <span className="font-normal text-[var(--text-3)]/70">(ixtiyoriy)</span></label>
            <input type="tel" placeholder="+998901234567"
              value={form.phone} onChange={set('phone')}
              className="glass-input px-3 py-2.5" />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-[var(--text-3)]">Parol *</label>
              <div className="relative">
                <input type={showPass ? 'text' : 'password'} required placeholder="Kamida 8 ta belgi"
                  value={form.password} onChange={set('password')}
                  className="glass-input px-3 py-2.5 pr-10 w-full" />
                <button type="button" onClick={() => setShowPass(!showPass)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--text-3)] hover:text-[var(--text)]">
                  {showPass ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-[var(--text-3)]">Tasdiqlash *</label>
              <div className="relative">
                <input type={showPass2 ? 'text' : 'password'} required placeholder="Qayta kiriting"
                  value={form.password2} onChange={set('password2')}
                  className="glass-input px-3 py-2.5 pr-10 w-full" />
                <button type="button" onClick={() => setShowPass2(!showPass2)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--text-3)] hover:text-[var(--text)]">
                  {showPass2 ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>
          </div>

          <button type="submit" disabled={loading}
            className="btn btn-primary w-full py-3 rounded-xl text-sm mt-2 flex items-center justify-center gap-2 disabled:opacity-60">
            {loading ? (
              <><div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" /> Yaratilmoqda...</>
            ) : (
              <><CheckCircle2 size={17} /> Ro&apos;yxatdan o&apos;tish</>
            )}
          </button>
        </form>

        <p className="text-center text-sm text-[var(--text-3)]">
          Hisobingiz bormi?{' '}
          <Link href="/login" className="text-[var(--primary)] hover:underline font-semibold">
            Kirish
          </Link>
        </p>
      </div>
    </div>
  );
}
