'use client';

import { useState, useRef, Suspense } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import { api, useStore } from '@/store/useStore';
import Link from 'next/link';
import {
  ArrowLeft, CheckCircle2, AlertCircle, CreditCard, Camera, X,
  Hammer, Compass, Wrench, User as UserIcon, Phone, Mail, Send,
  MessageCircle, Briefcase, Clock, DollarSign, Sparkles, FileText,
} from 'lucide-react';
import Avatar from '@/components/Avatar';

/* E'lon turi (kind) — usta/quruvchi/me'mor uchun ko'rinish ma'lumotlari. */
const KINDS = [
  { value: 'repairman', label: "Ta'mirlovchi usta", icon: Wrench, color: 'blue', listPath: '/workers' },
  { value: 'builder', label: 'Quruvchi', icon: Hammer, color: 'blue', listPath: '/workers' },
  { value: 'architect', label: "Me'mor / Arxitektor", icon: Compass, color: 'violet', listPath: '/architects' },
];

const PROFILE_FIELDS = ['first_name', 'last_name', 'phone', 'telegram', 'whatsapp', 'email'];

function AddServiceContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { isLoggedIn, user, setUser } = useStore();

  const initialKind = (() => {
    const k = searchParams.get('kind');
    return KINDS.some(x => x.value === k) ? (k as string) : 'repairman';
  })();

  const [kind, setKind] = useState<string>(initialKind);

  /* ── Majburiy aloqa maydonlari ───────────────────────── */
  const [firstName, setFirstName] = useState(user?.first_name || '');
  const [lastName, setLastName] = useState(user?.last_name || '');
  const [phone, setPhone] = useState(user?.phone || '');
  const [telegram, setTelegram] = useState(user?.telegram || '');
  const [whatsapp, setWhatsapp] = useState(user?.whatsapp || '');
  const [email, setEmail] = useState(user?.email || '');

  /* ── Profil rasmi ────────────────────────────────────── */
  const avatarRef = useRef<HTMLInputElement>(null);
  const [avatarFile, setAvatarFile] = useState<File | null>(null);
  const [avatarPreview, setAvatarPreview] = useState<string | null>(null);

  /* ── E'lon mazmuni ───────────────────────────────────── */
  const [specialization, setSpecialization] = useState('');
  const [experienceYears, setExperienceYears] = useState('0');
  const [hourlyRate, setHourlyRate] = useState('');
  const [skills, setSkills] = useState('');
  const [bio, setBio] = useState('');

  /* ── Holat ───────────────────────────────────────────── */
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const [limitReached, setLimitReached] = useState<{ limit: number; used: number } | null>(null);

  const handleAvatarChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) { setError("Rasm 5MB dan kichik bo'lishi kerak"); return; }
    if (!file.type.startsWith('image/')) { setError('Faqat rasm fayllari qabul qilinadi'); return; }
    setError('');
    setAvatarFile(file);
    setAvatarPreview(URL.createObjectURL(file));
  };

  const validate = () => {
    if (!phone.trim()) { setError('Telefon raqamini kiriting'); return false; }
    if (!firstName.trim()) { setError('Ismni kiriting'); return false; }
    if (!lastName.trim()) { setError('Familiyani kiriting'); return false; }
    if (!email.trim()) { setError('Elektron pochta manzilini kiriting'); return false; }
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) { setError("Email manzili noto'g'ri"); return false; }
    if (!telegram.trim()) { setError('Telegram aloqa ma\u2019lumotini kiriting (@username yoki telefon)'); return false; }
    if (!specialization.trim()) { setError('Mutaxassislikni kiriting'); return false; }
    if (!user?.avatar && !avatarFile) { setError('Profil rasmini yuklang'); return false; }
    return true;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!validate()) return;
    setLoading(true);
    try {
      const profile = {
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        phone: phone.trim(),
        telegram: telegram.trim(),
        whatsapp: whatsapp.trim(),
        email: email.trim(),
      };

      // 1) Profil rasmi va aloqa maydonlarini saqlaymiz (agar rasm tanlangan bo'lsa).
      if (avatarFile) {
        const fd = new FormData();
        Object.entries(profile).forEach(([k, v]) => fd.append(k, v));
        fd.append('avatar', avatarFile);
        await api.patch('/auth/profile/', fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
      }

      // 2) Xizmat e'lonini yaratamiz (backend profil maydonlarini ham saqlaydi).
      const payload = {
        kind,
        specialization: specialization.trim(),
        experience_years: parseInt(experienceYears, 10) || 0,
        hourly_rate: hourlyRate ? hourlyRate : '0',
        skills: skills.split(',').map(s => s.trim()).filter(Boolean),
        bio: bio.trim(),
        ...profile,
      };
      const res = await api.post('/services/providers/', payload);

      // 3) Yangilangan foydalanuvchi profilini yuklaymiz.
      try {
        const me = await api.get('/auth/profile/');
        setUser(me.data);
      } catch { /* ignore */ }

      setSuccess(true);
      const meta = KINDS.find(k => k.value === kind);
      setTimeout(() => {
        router.push(meta?.listPath || '/workers');
      }, 1600);
    } catch (err: unknown) {
      const e = err as { response?: { status?: number; data?: Record<string, unknown> } };
      if (e.response?.status === 402) {
        const d = e.response.data as { limit?: number; used?: number } | undefined;
        setLimitReached({ limit: d?.limit ?? 0, used: d?.used ?? 0 });
        return;
      }
      if (e.response?.status === 401) { router.push('/login'); return; }
      const d = e.response?.data;
      const msg = d
        ? Object.entries(d).map(([k, v]) => `${k}: ${Array.isArray(v) ? v[0] : v}`).join('; ')
        : "E'lon joylashtirishda xatolik yuz berdi";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  if (!isLoggedIn) return (
    <div className="py-20 text-center flex flex-col items-center gap-4">
      <h2 className="text-xl font-bold text-[var(--text)]">E&apos;lon berish uchun tizimga kiring</h2>
      <Link href="/login" className="btn btn-primary px-6 py-3 rounded-xl text-sm">Tizimga kirish</Link>
    </div>
  );

  if (success) return (
    <div className="py-20 text-center flex flex-col items-center gap-4">
      <div className="w-20 h-20 rounded-full bg-emerald-100 dark:bg-emerald-500/10 flex items-center justify-center">
        <CheckCircle2 size={40} className="text-emerald-500" />
      </div>
      <h2 className="text-2xl font-extrabold text-[var(--text)]">E&apos;lon muvaffaqiyatli joylashtirildi!</h2>
      <p className="text-[var(--text-3)]">Ro&apos;yxatga yo&apos;naltirilmoqda...</p>
    </div>
  );

  const active = KINDS.find(k => k.value === kind) || KINDS[0];
  const isArchitect = kind === 'architect';
  const accent = isArchitect ? 'violet' : 'blue';

  return (
    <div className="max-w-3xl mx-auto py-8 flex flex-col gap-6">
      {/* Header */}
      <div className="flex items-center gap-4 flex-wrap">
        <Link href={active.listPath}
          className="p-2 rounded-xl bg-[var(--bg-2)] hover:bg-[var(--border)] text-[var(--text-2)] transition-all border border-[var(--border)]">
          <ArrowLeft size={20} />
        </Link>
        <div>
          <h1 className="text-2xl font-extrabold text-[var(--text)]">Xizmat e&apos;lonini joylashtirish</h1>
          <p className="text-sm text-[var(--text-3)]">Usta, quruvchi yoki me&apos;mor sifatida e&apos;lon bering</p>
        </div>
      </div>

      {/* Limit tugagan (402) */}
      {limitReached && (
        <div className="card rounded-3xl p-6 border-2 border-rose-300 dark:border-rose-500/30 bg-rose-50/70 dark:bg-rose-500/10 flex flex-col gap-4">
          <div className="flex items-start gap-3">
            <AlertCircle size={22} className="text-rose-600 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-base font-extrabold text-slate-900 dark:text-white">Faol limit tugadi</h2>
              <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                Xizmat e&apos;lonlarining amal qilish muddati tugagan yoki yangi e&apos;lon uchun limit yo&apos;q.
                Davom etish uchun yangi limit paketi sotib oling.
              </p>
            </div>
          </div>
          <Link href="/quota"
            className="self-start inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold transition-all">
            <CreditCard size={15} /> Limit paketini sotib olish
          </Link>
        </div>
      )}

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 text-rose-600 text-sm flex items-start gap-2">
          <AlertCircle size={16} className="shrink-0 mt-0.5" /> {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="flex flex-col gap-6">
        {/* E'lon turi */}
        <div className="card rounded-3xl p-6 sm:p-8 flex flex-col gap-4">
          <h2 className="text-lg font-bold text-[var(--text)] flex items-center gap-2">
            <Sparkles size={20} className="text-blue-500" /> E&apos;lon turi
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {KINDS.map(({ value, label, icon: Icon }) => (
              <button key={value} type="button" onClick={() => setKind(value)}
                className={`flex flex-col items-center gap-2 p-4 rounded-2xl border-2 transition-all ${kind === value
                    ? 'border-blue-500 bg-blue-50 dark:bg-blue-500/10'
                    : 'border-[var(--border)] hover:border-blue-300'
                  }`}>
                <Icon size={22} className={kind === value ? 'text-blue-600' : 'text-[var(--text-3)]'} />
                <span className="text-xs font-bold text-[var(--text)] text-center">{label}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Majburiy aloqa ma'lumotlari */}
        <div className="card rounded-3xl p-6 sm:p-8 flex flex-col gap-5">
          <h2 className="text-lg font-bold text-[var(--text)] flex items-center gap-2">
            <UserIcon size={20} className="text-blue-500" /> Bog&apos;lanish ma&apos;lumotlari
          </h2>

          {/* Profil rasmi */}
          <div className="flex items-center gap-4 p-4 rounded-xl bg-[var(--bg-2)] border border-[var(--border)]">
            <div className="w-16 h-16 rounded-xl overflow-hidden border-2 border-[var(--border)] shrink-0">
              <Avatar user={avatarPreview ? { avatar: avatarPreview } : user} size={64} rounded="rounded-none" />
            </div>
            <div className="flex-1">
              <p className="text-sm font-bold text-[var(--text)]">Profil rasmi <span className="text-rose-500">*</span></p>
              <p className="text-xs text-[var(--text-3)] mt-0.5">JPG, PNG • Maksimal 5MB</p>
            </div>
            <button type="button" onClick={() => avatarRef.current?.click()}
              className={`btn btn-outline px-4 py-2 rounded-xl text-sm flex items-center gap-1.5 ${accent === 'violet' ? 'border-violet-300 text-violet-600' : ''}`}>
              <Camera size={15} /> {avatarFile || user?.avatar ? "O'zgartirish" : 'Yuklash'}
            </button>
            <input ref={avatarRef} type="file" accept="image/*" className="hidden" onChange={handleAvatarChange} />
            {avatarPreview && (
              <button type="button" onClick={() => { setAvatarPreview(null); setAvatarFile(null); }}
                className="p-2 rounded-xl text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition-all">
                <X size={16} />
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)]">Ism *</label>
              <input value={firstName} onChange={e => { setFirstName(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5" placeholder="Ismingiz" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)]">Familiya *</label>
              <input value={lastName} onChange={e => { setLastName(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5" placeholder="Familiyangiz" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <Phone size={13} /> Telefon raqami *
              </label>
              <input type="tel" value={phone} onChange={e => { setPhone(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5" placeholder="+998901234567" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <Mail size={13} /> Elektron pochta *
              </label>
              <input type="email" value={email} onChange={e => { setEmail(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5" placeholder="email@example.com" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <Send size={13} /> Telegram *
              </label>
              <input value={telegram} onChange={e => { setTelegram(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5" placeholder="@username yoki +998901234567" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <MessageCircle size={13} /> WhatsApp <span className="font-normal text-[var(--text-3)]">(ixtiyoriy)</span>
              </label>
              <input type="tel" value={whatsapp} onChange={e => setWhatsapp(e.target.value)}
                className="glass-input px-4 py-2.5" placeholder="+998901234567" />
            </div>
          </div>
          <p className="text-xs text-[var(--text-3)]">
            Telegram maydoniga o&apos;z username&apos;ingizni yoki hisobga bog&apos;langan telefon raqamini kiritishingiz mumkin.
            Bu ma&apos;lumotlar boshqa foydalanuvchilarga ko&apos;rsatiladi.
          </p>
        </div>

        {/* Xizmat tafsilotlari */}
        <div className="card rounded-3xl p-6 sm:p-8 flex flex-col gap-5">
          <h2 className="text-lg font-bold text-[var(--text)] flex items-center gap-2">
            <Briefcase size={20} className="text-blue-500" /> Xizmat tafsilotlari
          </h2>

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-semibold text-[var(--text-2)]">Mutaxassislik / Sarlavha *</label>
            <input value={specialization} onChange={e => { setSpecialization(e.target.value); setError(''); }}
              className="glass-input px-4 py-2.5"
              placeholder={isArchitect ? 'Masalan: Uy loyihalash va 3D vizualizatsiya' : 'Masalan: Santexnika va isitish tizimlari'} />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <Clock size={13} /> Tajriba (yil)
              </label>
              <input type="number" min="0" value={experienceYears} onChange={e => setExperienceYears(e.target.value)}
                className="glass-input px-4 py-2.5" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <DollarSign size={13} /> {isArchitect ? "Boshlang'ich narx (UZS)" : 'Soatlik narx (UZS)'}
              </label>
              <input type="number" min="0" value={hourlyRate} onChange={e => setHourlyRate(e.target.value)}
                className="glass-input px-4 py-2.5" placeholder="100000" />
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-semibold text-[var(--text-2)]">Ko&apos;nikmalar <span className="font-normal text-[var(--text-3)]">(vergul bilan ajratib yozing)</span></label>
            <input value={skills} onChange={e => setSkills(e.target.value)}
              className="glass-input px-4 py-2.5" placeholder="Santexnika, Isitish, Suv o'tkazgich" />
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
              <FileText size={13} /> O&apos;zingiz va xizmat haqida
            </label>
            <textarea rows={4} value={bio} onChange={e => setBio(e.target.value)}
              className="glass-input px-4 py-2.5 resize-none"
              placeholder="Tajribangiz, bajargan ishlaringiz va xizmat turlari haqida yozing..." />
          </div>
        </div>

        <div className="flex gap-3">
          <Link href={active.listPath}
            className="btn btn-outline flex-1 py-3.5 rounded-2xl text-sm text-center">
            Bekor qilish
          </Link>
          <button type="submit" disabled={loading}
            className={`btn flex-1 py-3.5 rounded-2xl text-sm flex items-center justify-center gap-2 disabled:opacity-60 text-white ${isArchitect ? 'bg-violet-600 hover:bg-violet-700' : 'bg-blue-600 hover:bg-blue-700'}`}>
            {loading
              ? <><div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" /> Joylashtirilmoqda...</>
              : <><CheckCircle2 size={17} /> E&apos;lonni joylashtirish</>
            }
          </button>
        </div>
      </form>
    </div>
  );
}

export default function AddService() {
  return (
    <Suspense fallback={<div className="p-10 text-center text-[var(--text-3)] text-sm font-semibold">Yuklanmoqda...</div>}>
      <AddServiceContent />
    </Suspense>
  );
}
