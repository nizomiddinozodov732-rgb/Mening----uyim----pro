'use client';

import { useEffect, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { api, useStore } from '@/store/useStore';
import {
  ArrowLeft, CheckCircle2, AlertCircle, CreditCard, Camera, X,
  Store, Package, MapPin, Phone, Clock, DollarSign, Hash, ImagePlus,
  FileText, Sparkles, Navigation, Tag, Info,
} from 'lucide-react';

/* ─── Material kategoriyalari (backend bilan bir xil) ─── */
const MATERIAL_CATEGORIES = [
  { value: 'cement', label: 'Sement' },
  { value: 'brick', label: "G'isht" },
  { value: 'wood', label: "Yog'och" },
  { value: 'metal', label: 'Metall' },
  { value: 'paint', label: "Bo'yoq" },
  { value: 'plumbing', label: 'Santexnika' },
  { value: 'electrical', label: 'Elektr' },
  { value: 'tiles', label: 'Plitka' },
  { value: 'roofing', label: 'Tom yopish' },
  { value: 'insulation', label: 'Izolyatsiya' },
  { value: 'tools', label: 'Asboblar' },
  { value: 'other', label: 'Boshqa' },
];

/* O'lchov birliklari — Material.unit erkin matn, tez tanlash uchun. */
const UNIT_OPTIONS = ['dona', 'kg', 'tonna', 'm²', 'm³', 'metr', 'litr', 'qop', 'rulon', 'paket'];

interface StoreDetail {
  id: number;
  name: string;
  phone: string;
  location: string;
}

const MAX_MB = 5;

export default function AddMaterial() {
  const router = useRouter();
  const { isLoggedIn, user } = useStore();
  const storeImgRef = useRef<HTMLInputElement>(null);
  const materialImgRef = useRef<HTMLInputElement>(null);

  /* ── Mavjud do'kon holati ─────────────────────────────── */
  const [storeLoading, setStoreLoading] = useState(true);
  const [existingStore, setExistingStore] = useState<StoreDetail | null>(null);

  /* ── Do'kon maydonlari (do'kon yo'q bo'lsa) ───────────── */
  const [storeName, setStoreName] = useState('');
  const [storeCategory, setStoreCategory] = useState('');
  const [storeLocation, setStoreLocation] = useState('');
  const [storeLat, setStoreLat] = useState('');
  const [storeLng, setStoreLng] = useState('');
  const [storePhone, setStorePhone] = useState(user?.phone || '');
  const [storeHours, setStoreHours] = useState('9:00 - 18:00');
  const [storeDescription, setStoreDescription] = useState('');
  const [storeImage, setStoreImage] = useState<File | null>(null);
  const [storeImagePreview, setStoreImagePreview] = useState<string | null>(null);

  /* ── Material maydonlari ──────────────────────────────── */
  const [name, setName] = useState('');
  const [category, setCategory] = useState('cement');
  const [price, setPrice] = useState('');
  const [unit, setUnit] = useState('dona');
  const [quantity, setQuantity] = useState('0');
  const [description, setDescription] = useState('');
  const [materialImage, setMaterialImage] = useState<File | null>(null);
  const [materialImagePreview, setMaterialImagePreview] = useState<string | null>(null);

  /* ── Holat ───────────────────────────────────────────── */
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const [limitReached, setLimitReached] = useState<{ limit: number; used: number } | null>(null);

  /* ── Mavjud do'konni aniqlash ─────────────────────────── */
  useEffect(() => {
    if (!isLoggedIn) { setStoreLoading(false); return; }
    api.get('/materials/stores/', { params: { mine: 1 } })
      .then(res => {
        const list = res.data?.results || res.data || [];
        const store = list[0];
        if (store) setExistingStore({ id: store.id, name: store.name, phone: store.phone, location: store.location });
      })
      .catch(() => { /* jim — foydalanuvchi yangi do'kon yaratadi */ })
      .finally(() => setStoreLoading(false));
  }, [isLoggedIn]);

  /* ── Rasm tanlash yordamchisi ─────────────────────────── */
  const pickImage = (
    e: React.ChangeEvent<HTMLInputElement>,
    setFile: (f: File | null) => void,
    setPreview: (p: string | null) => void,
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > MAX_MB * 1024 * 1024) { setError(`Rasm hajmi ${MAX_MB}MB dan oshmasligi kerak`); return; }
    if (!file.type.startsWith('image/')) { setError('Faqat rasm fayllari qabul qilinadi'); return; }
    setError('');
    setFile(file);
    setPreview(URL.createObjectURL(file));
  };

  const getMyLocation = () => {
    if (!navigator.geolocation) { setError("Geolokatsiya qo'llab-quvvatlanmaydi"); return; }
    navigator.geolocation.getCurrentPosition(
      pos => { setStoreLat(pos.coords.latitude.toFixed(6)); setStoreLng(pos.coords.longitude.toFixed(6)); },
      () => setError('Joylashuvni aniqlashda xatolik'),
    );
  };

  /* ── Validatsiya ──────────────────────────────────────── */
  const validate = () => {
    if (!existingStore) {
      if (!storeName.trim()) { setError("Do'kon nomini kiriting"); return false; }
      if (!storeCategory.trim()) { setError("Do'kon yo'nalishini kiriting"); return false; }
      if (!storeLocation.trim()) { setError("Do'kon manzilini kiriting"); return false; }
      if (!storePhone.trim()) { setError('Do\u2019kon telefon raqamini kiriting'); return false; }
    }
    if (!name.trim()) { setError('Mahsulot nomini kiriting'); return false; }
    if (!category) { setError('Kategoriyani tanlang'); return false; }
    if (!price || Number(price) <= 0) { setError("Narxni to'g'ri kiriting"); return false; }
    if (!unit.trim()) { setError("O'lchov birligini kiriting"); return false; }
    return true;
  };

  /* ── Submit ───────────────────────────────────────────── */
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!validate()) return;
    setLoading(true);
    try {
      let storeId = existingStore?.id;

      // 1) Do'kon bo'lmasa yaratamiz.
      if (!storeId) {
        const fd = new FormData();
        fd.append('name', storeName.trim());
        fd.append('category', storeCategory.trim());
        fd.append('location', storeLocation.trim());
        fd.append('phone', storePhone.trim());
        fd.append('working_hours', storeHours.trim() || '9:00 - 18:00');
        if (storeDescription.trim()) fd.append('description', storeDescription.trim());
        if (storeLat) fd.append('latitude', storeLat);
        if (storeLng) fd.append('longitude', storeLng);
        if (storeImage) fd.append('image', storeImage);
        const storeRes = await api.post('/materials/stores/', fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
          timeout: 120000,
        });
        storeId = storeRes.data.id;
      }

      // 2) Materialni yaratamiz (limit tekshiruvi backendda: 402).
      const fd = new FormData();
      fd.append('store', String(storeId));
      fd.append('name', name.trim());
      fd.append('category', category);
      fd.append('price', price);
      fd.append('unit', unit.trim());
      fd.append('quantity', String(parseInt(quantity, 10) || 0));
      if (description.trim()) fd.append('description', description.trim());
      if (materialImage) fd.append('image', materialImage);

      await api.post('/materials/items/', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120000,
      });

      setSuccess(true);
      setTimeout(() => router.push('/materials'), 1600);
    } catch (err: unknown) {
      const e = err as { response?: { status?: number; data?: Record<string, unknown> } };
      if (e.response?.status === 402) {
        const d = e.response.data as { limit?: number; used?: number } | undefined;
        setError('');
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

  /* ── Auth check ───────────────────────────────────────── */
  if (!isLoggedIn) return (
    <div className="py-20 text-center flex flex-col items-center gap-4">
      <h2 className="text-xl font-bold text-[var(--text)]">E&apos;lon berish uchun tizimga kiring</h2>
      <Link href="/login" className="btn btn-primary px-6 py-3 rounded-xl text-sm">Tizimga kirish</Link>
    </div>
  );

  /* ── Success ──────────────────────────────────────────── */
  if (success) return (
    <div className="py-20 text-center flex flex-col items-center gap-4">
      <div className="w-20 h-20 rounded-full bg-emerald-100 dark:bg-emerald-500/10 flex items-center justify-center">
        <CheckCircle2 size={40} className="text-emerald-500" />
      </div>
      <h2 className="text-2xl font-extrabold text-[var(--text)]">Material e&apos;loni joylashtirildi!</h2>
      <p className="text-[var(--text-3)]">Materiallar sahifasiga yo&apos;naltirilmoqda...</p>
    </div>
  );

  return (
    <div className="max-w-3xl mx-auto py-8 flex flex-col gap-6">
      {/* Header */}
      <div className="flex items-center gap-4 flex-wrap">
        <Link href="/materials"
          className="p-2 rounded-xl bg-[var(--bg-2)] hover:bg-[var(--border)] text-[var(--text-2)] transition-all border border-[var(--border)]">
          <ArrowLeft size={20} />
        </Link>
        <div>
          <h1 className="text-2xl font-extrabold text-[var(--text)]">Qurilish materiali e&apos;lonini joylashtirish</h1>
          <p className="text-sm text-[var(--text-3)]">Do&apos;koningiz va mahsulotingiz haqida ma&apos;lumot kiriting</p>
        </div>
      </div>

      {/* Limit tugagan (402) */}
      {limitReached && (
        <div className="card rounded-3xl p-6 border-2 border-rose-300 dark:border-rose-500/30 bg-rose-50/70 dark:bg-rose-500/10 flex flex-col gap-4">
          <div className="flex items-start gap-3">
            <AlertCircle size={22} className="text-rose-600 shrink-0 mt-0.5" />
            <div>
              <h2 className="text-base font-extrabold text-slate-900 dark:text-white">E&apos;lon limiti tugadi</h2>
              <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                Yangi material e&apos;loni qo&apos;shish uchun limit paketi sotib oling.
                {limitReached.limit > 0 && (
                  <> Joriy limit: {limitReached.used}/{limitReached.limit} ishlatilgan.</>
                )}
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
        {/* ════ Do'kon ════ */}
        {storeLoading ? (
          <div className="card rounded-3xl p-6 text-center text-sm font-semibold text-[var(--text-3)]">
            Do&apos;kon ma&apos;lumotlari yuklanmoqda...
          </div>
        ) : existingStore ? (
          <div className="card rounded-3xl p-6 sm:p-8 flex flex-col gap-3">
            <h2 className="text-lg font-bold text-[var(--text)] flex items-center gap-2">
              <Store size={20} className="text-cyan-600" /> Do&apos;koningiz
            </h2>
            <div className="p-4 rounded-2xl bg-cyan-50 dark:bg-cyan-500/10 border border-cyan-200 dark:border-cyan-500/20 flex items-start gap-3">
              <Store size={20} className="text-cyan-600 shrink-0 mt-0.5" />
              <div className="text-sm">
                <p className="font-bold text-[var(--text)]">{existingStore.name}</p>
                <p className="text-xs text-[var(--text-3)] mt-0.5 flex items-center gap-3 flex-wrap">
                  <span className="flex items-center gap-1"><MapPin size={11} /> {existingStore.location}</span>
                  <span className="flex items-center gap-1"><Phone size={11} /> {existingStore.phone}</span>
                </p>
              </div>
            </div>
            <p className="text-xs text-[var(--text-3)] flex items-center gap-1.5">
              <Info size={13} /> Mahsulot ushbu do&apos;konga qo&apos;shiladi. Ma&apos;lumotlarni do&apos;kon sahifasida tahrirlashingiz mumkin.
            </p>
          </div>
        ) : (
          <div className="card rounded-3xl p-6 sm:p-8 flex flex-col gap-5">
            <h2 className="text-lg font-bold text-[var(--text)] flex items-center gap-2">
              <Store size={20} className="text-cyan-600" /> Do&apos;kon ma&apos;lumotlari
            </h2>

            {/* Do'kon rasmi */}
            <div className="flex items-center gap-4 p-4 rounded-xl bg-[var(--bg-2)] border border-[var(--border)]">
              <div className="w-16 h-16 rounded-xl overflow-hidden border-2 border-[var(--border)] shrink-0 bg-[var(--surface)] flex items-center justify-center">
                {storeImagePreview
                  // eslint-disable-next-line @next/next/no-img-element
                  ? <img src={storeImagePreview} alt="" className="w-full h-full object-cover" />
                  : <Store size={26} className="text-[var(--text-3)]" />}
              </div>
              <div className="flex-1">
                <p className="text-sm font-bold text-[var(--text)]">Do&apos;kon rasmi</p>
                <p className="text-xs text-[var(--text-3)] mt-0.5">JPG, PNG • Maksimal {MAX_MB}MB</p>
              </div>
              <button type="button" onClick={() => storeImgRef.current?.click()}
                className="btn btn-outline px-4 py-2 rounded-xl text-sm flex items-center gap-1.5">
                <Camera size={15} /> {storeImage ? "O'zgartirish" : 'Yuklash'}
              </button>
              <input ref={storeImgRef} type="file" accept="image/*" className="hidden"
                onChange={e => pickImage(e, setStoreImage, setStoreImagePreview)} />
              {storeImagePreview && (
                <button type="button" onClick={() => { setStoreImagePreview(null); setStoreImage(null); }}
                  className="p-2 rounded-xl text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition-all">
                  <X size={16} />
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="flex flex-col gap-1.5 sm:col-span-2">
                <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                  <Store size={13} /> Do&apos;kon nomi *
                </label>
                <input value={storeName} onChange={e => { setStoreName(e.target.value); setError(''); }}
                  className="glass-input px-4 py-2.5" placeholder="Masalan: Baraka Qurilish Mollari" />
              </div>
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                  <Tag size={13} /> Yo&apos;nalish *
                </label>
                <input value={storeCategory} onChange={e => { setStoreCategory(e.target.value); setError(''); }}
                  className="glass-input px-4 py-2.5" placeholder="Qurilish materiallari" />
              </div>
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                  <Phone size={13} /> Telefon *
                </label>
                <input type="tel" value={storePhone} onChange={e => { setStorePhone(e.target.value); setError(''); }}
                  className="glass-input px-4 py-2.5" placeholder="+998901234567" />
              </div>
              <div className="flex flex-col gap-1.5 sm:col-span-2">
                <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                  <MapPin size={13} /> Manzil *
                </label>
                <input value={storeLocation} onChange={e => { setStoreLocation(e.target.value); setError(''); }}
                  className="glass-input px-4 py-2.5" placeholder="Toshkent, Chilonzor tumani" />
              </div>
              <div className="flex flex-col gap-1.5">
                <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                  <Clock size={13} /> Ish vaqti
                </label>
                <input value={storeHours} onChange={e => setStoreHours(e.target.value)}
                  className="glass-input px-4 py-2.5" placeholder="9:00 - 18:00" />
              </div>
              <div className="flex flex-col gap-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                    <Navigation size={13} /> GPS (ixtiyoriy)
                  </label>
                  <button type="button" onClick={getMyLocation}
                    className="text-xs font-semibold text-cyan-600 hover:underline">Mening joylashuvim</button>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <input type="number" step="any" placeholder="Kenglik" value={storeLat}
                    onChange={e => setStoreLat(e.target.value)} className="glass-input px-3 py-2.5 text-sm" />
                  <input type="number" step="any" placeholder="Uzunlik" value={storeLng}
                    onChange={e => setStoreLng(e.target.value)} className="glass-input px-3 py-2.5 text-sm" />
                </div>
              </div>
              <div className="flex flex-col gap-1.5 sm:col-span-2">
                <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                  <FileText size={13} /> Do&apos;kon haqida
                </label>
                <textarea rows={3} value={storeDescription} onChange={e => setStoreDescription(e.target.value)}
                  className="glass-input px-4 py-2.5 resize-none"
                  placeholder="Do'kon, xizmatlar va yetkazib berish haqida qisqacha..." />
              </div>
            </div>
          </div>
        )}

        {/* ════ Material ════ */}
        <div className="card rounded-3xl p-6 sm:p-8 flex flex-col gap-5">
          <h2 className="text-lg font-bold text-[var(--text)] flex items-center gap-2">
            <Package size={20} className="text-cyan-600" /> Mahsulot ma&apos;lumotlari
          </h2>

          {/* Mahsulot rasmi */}
          <div className="flex items-center gap-4 p-4 rounded-xl bg-[var(--bg-2)] border border-[var(--border)]">
            <div className="w-16 h-16 rounded-xl overflow-hidden border-2 border-[var(--border)] shrink-0 bg-[var(--surface)] flex items-center justify-center">
              {materialImagePreview
                // eslint-disable-next-line @next/next/no-img-element
                ? <img src={materialImagePreview} alt="" className="w-full h-full object-cover" />
                : <ImagePlus size={26} className="text-[var(--text-3)]" />}
            </div>
            <div className="flex-1">
              <p className="text-sm font-bold text-[var(--text)]">Mahsulot rasmi</p>
              <p className="text-xs text-[var(--text-3)] mt-0.5">JPG, PNG • Maksimal {MAX_MB}MB</p>
            </div>
            <button type="button" onClick={() => materialImgRef.current?.click()}
              className="btn btn-outline px-4 py-2 rounded-xl text-sm flex items-center gap-1.5">
              <Camera size={15} /> {materialImage ? "O'zgartirish" : 'Yuklash'}
            </button>
            <input ref={materialImgRef} type="file" accept="image/*" className="hidden"
              onChange={e => pickImage(e, setMaterialImage, setMaterialImagePreview)} />
            {materialImagePreview && (
              <button type="button" onClick={() => { setMaterialImagePreview(null); setMaterialImage(null); }}
                className="p-2 rounded-xl text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition-all">
                <X size={16} />
              </button>
            )}
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
              <Sparkles size={13} /> Mahsulot nomi *
            </label>
            <input value={name} onChange={e => { setName(e.target.value); setError(''); }}
              className="glass-input px-4 py-2.5" placeholder="Masalan: M400 Sement 50kg" />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <Tag size={13} /> Kategoriya *
              </label>
              <select value={category} onChange={e => { setCategory(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5">
                {MATERIAL_CATEGORIES.map(c => (
                  <option key={c.value} value={c.value}>{c.label}</option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <DollarSign size={13} /> Narx (UZS) *
              </label>
              <input type="number" min="0" value={price} onChange={e => { setPrice(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5" placeholder="45000" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <Hash size={13} /> O&apos;lchov birligi *
              </label>
              <input list="unit-options" value={unit} onChange={e => { setUnit(e.target.value); setError(''); }}
                className="glass-input px-4 py-2.5" placeholder="dona / kg / m²" />
              <datalist id="unit-options">
                {UNIT_OPTIONS.map(u => <option key={u} value={u} />)}
              </datalist>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
                <Package size={13} /> Miqdor
              </label>
              <input type="number" min="0" value={quantity} onChange={e => setQuantity(e.target.value)}
                className="glass-input px-4 py-2.5" placeholder="100" />
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-semibold text-[var(--text-2)] flex items-center gap-1">
              <FileText size={13} /> Mahsulot tavsifi
            </label>
            <textarea rows={4} value={description} onChange={e => setDescription(e.target.value)}
              className="glass-input px-4 py-2.5 resize-none"
              placeholder="Sifat, brend, yetkazib berish shartlari va boshqa ma'lumotlar..." />
          </div>
        </div>

        {/* Amallar */}
        <div className="flex gap-3">
          <Link href="/materials" className="btn btn-outline flex-1 py-3.5 rounded-2xl text-sm text-center">
            Bekor qilish
          </Link>
          <button type="submit" disabled={loading}
            className="btn flex-1 py-3.5 rounded-2xl text-sm flex items-center justify-center gap-2 disabled:opacity-60 text-white bg-cyan-600 hover:bg-cyan-700">
            {loading
              ? <><div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" /> Joylashtirilmoqda...</>
              : <><CheckCircle2 size={17} /> E&apos;lonni joylashtirish</>}
          </button>
        </div>
      </form>
    </div>
  );
}
