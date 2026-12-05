'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { api, useStore } from '@/store/useStore';
import {
  Check, CreditCard, Sparkles, AlertCircle,
  ArrowRight, Shield, Zap, Star, CheckCircle2,
  Copy, Building2, Info,
} from 'lucide-react';
import Link from 'next/link';

const PLANS = [
  {
    id: 'monthly',
    name: 'Oylik',
    price: '50 000',
    period: 'oy',
    save: null,
    perks: [
      "Cheksiz e'lonlar joylash",
      'Mijozlar bilan to\'g\'ridan-to\'g\'ri chat',
      'Shaxsiy profil sahifasi',
      'Reyting tizimi',
      'Statistika va tahlil',
    ],
  },
  {
    id: 'yearly',
    name: 'Yillik',
    price: '500 000',
    period: 'yil',
    save: '100 000 UZS tejaladi',
    perks: [
      'Oylik obunaning barcha imkoniyatlari',
      '2 oy bepul (12 oy narxida 14 oy)',
      "Katalogda yuqoriroq o'rin",
      'Premium "Verified" belgisi',
      'Maxsus qo\'llab-quvvatlash',
    ],
  },
] as const;

// Payme checkout'ga o'tib ketilgani yoki kartaga o'tkazma boshlangani uchun
// kutilayotgan to'lov ID'sini brauzerda saqlaymiz — qaytgach holatni shu ID
// bo'yicha tekshiramiz.
const PENDING_ORDER_KEY = 'house-shop:pending-order';

interface CardInfo {
  enabled: boolean;
  card_number: string;
  card_holder: string;
  card_bank: string;
}

interface CardOrder {
  order_id: string;
  payable_amount: string;
  card_number: string;
  card_holder: string;
  card_bank: string;
}

export default function SubscriptionPage() {
  const router = useRouter();
  const { user, setUser } = useStore();
  const [plan,    setPlan]    = useState<'monthly' | 'yearly'>('monthly');
  const [method,  setMethod]  = useState('payme');
  const [loading, setLoading] = useState(false);
  const [error,   setError]   = useState('');
  // Payme'ga o'tib qaytilgach yoki kartaga o'tkazmadan keyin to'lov
  // tasdiqlanishini kutish holati.
  const [waiting, setWaiting] = useState(false);
  // Super admin karta ma'lumotlari (kartaga o'tkazma mavjudmi).
  const [cardInfo,  setCardInfo]  = useState<CardInfo | null>(null);
  // Kartaga o'tkazma uchun yaratilgan to'lov (noyob summa bilan).
  const [cardOrder, setCardOrder] = useState<CardOrder | null>(null);
  const [copied,    setCopied]    = useState('');

  // Karta ma'lumotlarini yuklaymiz (kartaga o'tkazma yoqilganmi).
  useEffect(() => {
    api.get('/payments/card-info/')
      .then(res => setCardInfo(res.data))
      .catch(() => setCardInfo(null));
  }, []);

  // To'lov holatini so'rab turadi (webhook javobini kutmasdan).
  useEffect(() => {
    if (!user || user.is_subscribed) return;
    const orderId = typeof window !== 'undefined'
      ? window.localStorage.getItem(PENDING_ORDER_KEY)
      : null;
    if (!orderId) return;

    setWaiting(true);
    const check = async () => {
      try {
        const res = await api.get(`/payments/status/${orderId}/`);
        const data = res.data;
        if (data.status === 'completed') {
          window.localStorage.removeItem(PENDING_ORDER_KEY);
          setWaiting(false);
          setUser({ ...user, is_subscribed: data.is_subscribed, subscription_end: data.subscription_end });
          router.push('/profile');
        } else if (data.status === 'cancelled' || data.status === 'failed') {
          window.localStorage.removeItem(PENDING_ORDER_KEY);
          setWaiting(false);
          setCardOrder(null);
          setError("To'lov bekor qilindi yoki amalga oshmadi. Qaytadan urinib ko'ring.");
        }
      } catch {
        // Tarmoq xatosi — keyingi urinishda qayta tekshiriladi.
      }
    };
    check();
    const timer = setInterval(check, 3000);
    return () => clearInterval(timer);
  }, [user, setUser, router]);

  const copy = async (value: string, key: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(key);
      setTimeout(() => setCopied(''), 1500);
    } catch {
      // Clipboard mavjud emas — foydalanuvchi qo'lda ko'chiradi.
    }
  };

  const handleSubscribe = useCallback(async () => {
    if (!user) { router.push('/login'); return; }
    setLoading(true);
    setError('');
    try {
      const res = await api.post('/payments/subscribe/', { plan, method });

      // Kartaga o'tkazma — karta raqami va noyob summani ko'rsatamiz.
      if (method === 'card') {
        const d = res.data;
        if (!d.payable_amount || !d.card) {
          setError("Karta ma'lumotlarini olishda xatolik yuz berdi.");
          setLoading(false);
          return;
        }
        window.localStorage.setItem(PENDING_ORDER_KEY, d.order_id);
        setCardOrder({
          order_id: d.order_id,
          payable_amount: d.payable_amount,
          card_number: d.card.number,
          card_holder: d.card.holder,
          card_bank: d.card.bank,
        });
        setWaiting(true);
        setLoading(false);
        return;
      }

      // Payme — checkout sahifasiga o'tamiz.
      const payLink: string | undefined = res.data.pay_link;
      const orderId: string | undefined = res.data.order_id;
      if (!payLink || !orderId) {
        setError("To'lov havolasini olishda xatolik yuz berdi.");
        setLoading(false);
        return;
      }
      window.localStorage.setItem(PENDING_ORDER_KEY, orderId);
      setWaiting(true);
      window.location.href = payLink;
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string; message?: string } } };
      setError(e.response?.data?.error || e.response?.data?.message || 'Xatolik yuz berdi');
      setLoading(false);
    }
  }, [user, plan, method, router]);

  // Allaqachon obuna bor
  if (user?.is_subscribed) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[70vh] text-center px-4 gap-6">
        <div className="w-20 h-20 rounded-full bg-emerald-100 dark:bg-emerald-500/10 flex items-center justify-center">
          <CheckCircle2 size={40} className="text-emerald-500" />
        </div>
        <div>
          <h1 className="text-2xl font-extrabold text-[var(--text)]">Obunangiz faol!</h1>
          <p className="text-[var(--text-3)] mt-2 max-w-sm">
            Barcha premium imkoniyatlardan foydalanishingiz mumkin.
            {user.subscription_end && (
              <> Muddat: <b>{new Date(user.subscription_end).toLocaleDateString('uz-UZ')}</b></>
            )}
          </p>
        </div>
        <Link href="/" className="btn btn-primary px-8 py-3 rounded-2xl text-sm">
          Bosh sahifaga qaytish
        </Link>
      </div>
    );
  }

  const planPrice = plan === 'monthly' ? '50 000' : '500 000';

  return (
    <div className="max-w-4xl mx-auto py-10 px-4 flex flex-col gap-10">

      {/* Header */}
      <div className="text-center flex flex-col gap-3">
        <div className="inline-flex items-center gap-1.5 mx-auto px-4 py-1.5 rounded-full bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 text-amber-600 text-xs font-bold">
          <Sparkles size={13} /> Mutaxassislar uchun
        </div>
        <h1 className="text-3xl md:text-4xl font-extrabold text-[var(--text)]">
          Obuna Tariflari
        </h1>
        <p className="text-[var(--text-3)] max-w-lg mx-auto text-sm">
          {user
            ? <>Salom, <b>{user.first_name}</b>! Platformada to&apos;liq ishlash uchun obunani xarid qiling.</>
            : "Platformada to'liq ishlash uchun obunani xarid qiling."
          }
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 text-rose-600 text-sm flex items-center gap-2 max-w-md mx-auto">
          <AlertCircle size={16} /> {error}
        </div>
      )}

      {waiting && !error && (
        <div className="p-4 rounded-xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 text-blue-600 text-sm flex items-center gap-3 max-w-md mx-auto">
          <div className="w-4 h-4 border-2 border-blue-300 border-t-blue-600 rounded-full animate-spin shrink-0" />
          {cardOrder
            ? "To'lov tushishi kutilmoqda. O'tkazma amalga oshgach obuna avtomatik faollashadi."
            : "To'lov tasdiqlanishi kutilmoqda. Payme oynasida to'lovni yakunlang."
          }
        </div>
      )}

      {/* Plan cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5 max-w-3xl mx-auto w-full">
        {PLANS.map(p => {
          const active = plan === p.id;
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => setPlan(p.id)}
              className={`relative text-left p-6 rounded-3xl border-2 transition-all duration-200 flex flex-col gap-4 hover:-translate-y-1 ${
                active
                  ? 'border-blue-500 bg-blue-50 dark:bg-blue-500/10 shadow-xl shadow-blue-500/15'
                  : 'border-[var(--border)] bg-[var(--surface)] hover:border-blue-300'
              }`}
            >
              {p.save && (
                <div className="absolute top-4 right-4 bg-rose-500 text-white text-[10px] font-bold px-2.5 py-1 rounded-full">
                  Tejamkor
                </div>
              )}
              {active && (
                <Check size={18} className="absolute top-4 right-4 text-blue-600" />
              )}

              <div>
                <p className="text-xs font-bold text-[var(--text-3)] uppercase tracking-wider">{p.name} Obuna</p>
                <p className="text-3xl font-black text-[var(--text)] mt-1">
                  {p.price} <span className="text-base font-semibold text-[var(--text-3)]">UZS / {p.period}</span>
                </p>
                {p.save && (
                  <p className="text-xs text-emerald-600 font-bold mt-1">✓ {p.save}</p>
                )}
              </div>

              <ul className="flex flex-col gap-2">
                {p.perks.map(perk => (
                  <li key={perk} className="flex items-start gap-2 text-sm text-[var(--text-2)]">
                    <Check size={14} className="text-emerald-500 mt-0.5 shrink-0" />
                    {perk}
                  </li>
                ))}
              </ul>
            </button>
          );
        })}
      </div>

      {/* Ustunliklar */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 max-w-3xl mx-auto w-full">
        {[
          { icon: Shield,   text: 'Xavfsiz to\'lov' },
          { icon: Zap,      text: 'Tasdiqlangach faollashadi' },
          { icon: Star,     text: 'Istalgan vaqt bekor qilish' },
        ].map(({ icon: Icon, text }) => (
          <div key={text} className="flex items-center gap-2 p-3 rounded-xl bg-[var(--bg-2)] border border-[var(--border)] text-sm font-semibold text-[var(--text-2)]">
            <Icon size={16} className="text-[var(--primary)] shrink-0" />
            {text}
          </div>
        ))}
      </div>

      {/* Kartaga o'tkazma ma'lumotlari (to'lov yaratilgach) */}
      {cardOrder ? (
        <div className="max-w-md mx-auto w-full card rounded-3xl p-6 flex flex-col gap-5">
          <h3 className="font-bold text-[var(--text)] flex items-center gap-2">
            <Building2 size={18} className="text-[var(--primary)]" />
            Kartaga o&apos;tkazma ma&apos;lumotlari
          </h3>

          <div className="flex flex-col gap-3">
            <div className="p-4 rounded-2xl bg-[var(--bg-2)] border border-[var(--border)] flex items-center justify-between gap-3">
              <div>
                <p className="text-[10px] uppercase tracking-wider font-bold text-[var(--text-3)]">Karta raqami</p>
                <p className="font-mono font-extrabold text-lg text-[var(--text)] tracking-wide">{cardOrder.card_number}</p>
                {(cardOrder.card_holder || cardOrder.card_bank) && (
                  <p className="text-xs text-[var(--text-3)] mt-0.5">
                    {cardOrder.card_holder}{cardOrder.card_holder && cardOrder.card_bank ? ' · ' : ''}{cardOrder.card_bank}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => copy(cardOrder.card_number.replace(/\s/g, ''), 'card')}
                className="shrink-0 p-2 rounded-xl border border-[var(--border)] text-[var(--text-3)] hover:text-[var(--primary)] hover:border-[var(--primary)] transition-colors"
                title="Nusxa olish"
              >
                {copied === 'card' ? <Check size={16} className="text-emerald-500" /> : <Copy size={16} />}
              </button>
            </div>

            <div className="p-4 rounded-2xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 flex items-center justify-between gap-3">
              <div>
                <p className="text-[10px] uppercase tracking-wider font-bold text-amber-700 dark:text-amber-400">Aynan shu summani yuboring</p>
                <p className="font-mono font-extrabold text-xl text-amber-700 dark:text-amber-300">{cardOrder.payable_amount} UZS</p>
              </div>
              <button
                type="button"
                onClick={() => copy(cardOrder.payable_amount, 'amount')}
                className="shrink-0 p-2 rounded-xl border border-amber-300 dark:border-amber-500/30 text-amber-600 hover:text-amber-700 transition-colors"
                title="Nusxa olish"
              >
                {copied === 'amount' ? <Check size={16} className="text-emerald-500" /> : <Copy size={16} />}
              </button>
            </div>

            <div className="flex items-start gap-2 text-xs text-[var(--text-3)] p-3 rounded-xl bg-[var(--bg-2)] border border-[var(--border)]">
              <Info size={14} className="text-[var(--primary)] shrink-0 mt-0.5" />
              <span>
                Summani <b>tiyingacha aniq</b> yuboring — tizim to&apos;lovni shu noyob summa bo&apos;yicha
                avtomatik topadi. O&apos;tkazma tushgach obuna avtomatik faollashadi.
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              window.localStorage.removeItem(PENDING_ORDER_KEY);
              setCardOrder(null);
              setWaiting(false);
            }}
            className="btn w-full py-3 rounded-2xl text-sm border border-[var(--border)] text-[var(--text-2)]"
          >
            Boshqa usulni tanlash
          </button>
        </div>
      ) : (
        /* To'lov usuli */
        <div className="max-w-md mx-auto w-full card rounded-3xl p-6 flex flex-col gap-5">
          <h3 className="font-bold text-[var(--text)] flex items-center gap-2">
            <CreditCard size={18} className="text-[var(--primary)]" />
            To&apos;lov usulini tanlang
          </h3>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {[
              { id: 'payme', label: 'Payme', available: true },
              { id: 'card',  label: "Kartaga o'tkazma", available: !!cardInfo?.enabled },
              { id: 'click', label: 'Click', available: false },
            ].map(m => (
              <button
                key={m.id}
                type="button"
                disabled={!m.available}
                title={m.available ? m.label : 'Tez kunda'}
                onClick={() => setMethod(m.id)}
                className={`p-3 rounded-xl border-2 flex flex-col items-center justify-center font-bold text-xs transition-all ${
                  method === m.id
                    ? 'border-blue-500 bg-blue-50 dark:bg-blue-500/10 text-blue-600'
                    : 'border-[var(--border)] text-[var(--text-3)] hover:border-[var(--border-2)]'
                } ${!m.available ? 'opacity-40 cursor-not-allowed' : ''}`}
              >
                {m.label}
                {!m.available && <span className="text-[9px] font-normal">Tez kunda</span>}
              </button>
            ))}
          </div>

          {/* Xulosa */}
          <div className="flex justify-between items-center py-3 border-t border-[var(--border)] text-sm">
            <span className="text-[var(--text-3)]">
              {plan === 'monthly' ? 'Oylik' : 'Yillik'} obuna
            </span>
            <span className="font-extrabold text-[var(--text)]">
              {planPrice} UZS
            </span>
          </div>

          <button
            onClick={handleSubscribe}
            disabled={loading || waiting}
            className="btn btn-primary w-full py-4 rounded-2xl text-sm flex items-center justify-center gap-2 disabled:opacity-60 shadow-lg shadow-blue-600/20"
          >
            {loading || waiting
              ? <><div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" /> {waiting ? "To'lov kutilmoqda..." : 'Amalga oshirilmoqda...'}</>
              : method === 'card'
                ? <>Kartaga o&apos;tkazish ma&apos;lumotlarini olish <ArrowRight size={17} /></>
                : <>Payme orqali to&apos;lash <ArrowRight size={17} /></>
            }
          </button>

          {!user && (
            <p className="text-center text-xs text-rose-500">
              To&apos;lov qilish uchun avval{' '}
              <Link href="/login" className="underline">kirish</Link> kerak
            </p>
          )}
        </div>
      )}
    </div>
  );
}
