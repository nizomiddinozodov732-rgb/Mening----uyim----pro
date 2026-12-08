'use client';

import { useCallback, useEffect, useState } from 'react';
import { api, useStore } from '@/store/useStore';
import {
  Gauge, AlertTriangle, CheckCircle2, CreditCard, Copy, Check,
  Info, Building2, ArrowRight, Layers, CalendarClock, Infinity as InfinityIcon,
  Loader2, History, Bell, Sparkles,
} from 'lucide-react';
import Link from 'next/link';

interface LimitPlan {
  id: number;
  group: string;
  group_display: string;
  name: string;
  plan_type: 'count' | 'time';
  plan_type_display: string;
  quantity: number;
  duration_days: number;
  duration_label: string;
  period_days: number;
  is_recurring: boolean;
  period_label: string;
  price: string;
}

interface LimitInfo {
  id: number;
  name: string;
  plan_type: 'count' | 'time';
  quantity: number;
  used: number;
  remaining: number | null;
  expires_at: string | null;
  days_left: number | null;
}

interface Quota {
  unlimited: boolean;
  group: string;
  has_limit: boolean;
  active: boolean;
  plan_type: 'count' | 'time' | null;
  name?: string;
  quantity: number;
  used: number;
  remaining: number | null;
  expires_at: string | null;
  days_left: number | null;
  unlimited_in_period: boolean;
  near_limit: boolean;
  exhausted: boolean;
  used_listings: number;
  used_materials: number;
  limit: LimitInfo | null;
  plans: LimitPlan[];
}

interface LimitNotification {
  id: number;
  kind: string;
  kind_display: string;
  title: string;
  message: string;
  severity: 'info' | 'warning' | 'critical';
  severity_display: string;
  percent: number | null;
  is_read: boolean;
  created_at: string;
}

interface QuotaLogEntry {
  id: number;
  kind: string;
  action: string;
  action_display: string;
  used: number;
  limit: number;
  detail: string;
  created_at: string;
}

interface Method {
  code: string;
  name: string;
  instructions: string;
  sort_order: number;
}

interface CardOrder {
  order_id: string;
  payable_amount: string;
  card: { number: string; holder: string; bank: string };
}

interface ManualOrder {
  order_id: string;
  instructions: string;
}

// Limit hodisalari jurnali uchun amal belgilari (rang va matn).
const ACTION_META: Record<string, { label: string; cls: string }> = {
  allowed: { label: 'Ruxsat berildi', cls: 'bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600' },
  credit_used: { label: 'Kvota ishlatildi', cls: 'bg-blue-50 dark:bg-blue-500/10 text-blue-600' },
  credits_added: { label: "Kvota qo'shildi", cls: 'bg-violet-50 dark:bg-violet-500/10 text-violet-600' },
  credits_revoked: { label: 'Kvota qaytarildi', cls: 'bg-amber-50 dark:bg-amber-500/10 text-amber-600' },
  blocked: { label: "To'lov talab qilindi", cls: 'bg-rose-50 dark:bg-rose-500/10 text-rose-600' },
  limit_expired: { label: 'Muddati tugadi', cls: 'bg-slate-100 dark:bg-white/10 text-slate-500' },
};

// Xabar turlari uchun belgilar.
const NOTIFICATION_META: Record<string, { cls: string }> = {
  granted: { cls: 'bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600' },
  purchased: { cls: 'bg-violet-50 dark:bg-violet-500/10 text-violet-600' },
  renewed: { cls: 'bg-sky-50 dark:bg-sky-500/10 text-sky-600' },
  adjusted: { cls: 'bg-blue-50 dark:bg-blue-500/10 text-blue-600' },
  low: { cls: 'bg-amber-50 dark:bg-amber-500/10 text-amber-600' },
  warning: { cls: 'bg-amber-50 dark:bg-amber-500/10 text-amber-600' },
  exhausted: { cls: 'bg-rose-50 dark:bg-rose-500/10 text-rose-600' },
  expired: { cls: 'bg-slate-100 dark:bg-white/10 text-slate-500' },
  blocked: { cls: 'bg-rose-50 dark:bg-rose-500/10 text-rose-600' },
  paid: { cls: 'bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600' },
  rejected: { cls: 'bg-rose-50 dark:bg-rose-500/10 text-rose-600' },
};

// Muhimlik darajasiga mos ramka rangi (real vaqtli ogohlantirishlar uchun).
const SEVERITY_BORDER: Record<string, string> = {
  info: 'border-l-[var(--primary)]',
  warning: 'border-l-amber-400',
  critical: 'border-l-rose-500',
};

export default function QuotaPage() {
  const { user } = useStore();
  const [quota, setQuota] = useState<Quota | null>(null);
  const [notifications, setNotifications] = useState<LimitNotification[]>([]);
  const [unread, setUnread] = useState(0);
  const [methods, setMethods] = useState<Method[]>([]);
  const [cardEnabled, setCardEnabled] = useState(false);
  const [loading, setLoading] = useState(true);

  const [buyingPlanId, setBuyingPlanId] = useState<number | null>(null);
  const [method, setMethod] = useState('payme');
  const [paying, setPaying] = useState(false);
  const [error, setError] = useState('');
  const [cardOrder, setCardOrder] = useState<CardOrder | null>(null);
  const [manualOrder, setManualOrder] = useState<ManualOrder | null>(null);
  const [copied, setCopied] = useState('');
  const [pollingOrder, setPollingOrder] = useState<string | null>(null);
  const [history, setHistory] = useState<QuotaLogEntry[]>([]);

  const loadNotifications = useCallback(async () => {
    try {
      const res = await api.get('/payments/limit-notifications/', { params: { limit: 20 } });
      setNotifications(res.data?.results || []);
      setUnread(res.data?.unread || 0);
    } catch { /* ignore */ }
  }, []);

  const loadHistory = useCallback(async () => {
    try {
      const res = await api.get('/payments/quota/history/', { params: { limit: 10 } });
      setHistory(res.data?.results || []);
    } catch { /* ignore */ }
  }, []);

  const loadQuota = useCallback(async () => {
    try {
      const res = await api.get('/payments/quota/');
      setQuota(res.data);
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const [q, n, m, c, h] = await Promise.all([
          api.get('/payments/quota/'),
          api.get('/payments/limit-notifications/', { params: { limit: 20 } }),
          api.get('/payments/methods/'),
          api.get('/payments/card-info/'),
          api.get('/payments/quota/history/', { params: { limit: 10 } }),
        ]);
        setQuota(q.data);
        setNotifications(n.data?.results || []);
        setUnread(n.data?.unread || 0);
        setMethods(m.data);
        setCardEnabled(!!c.data.enabled);
        setHistory(h.data?.results || []);
      } catch { /* ignore */ }
      finally { setLoading(false); }
    })();
  }, []);

  // To'lov holatini kuzatish — tasdiqlangach limit yangilanadi.
  useEffect(() => {
    if (!pollingOrder) return;
    const t = setInterval(async () => {
      try {
        const res = await api.get(`/payments/status/${pollingOrder}/`);
        if (res.data?.status === 'completed') {
          setPollingOrder(null);
          setCardOrder(null);
          setManualOrder(null);
          setBuyingPlanId(null);
          await Promise.all([loadQuota(), loadHistory(), loadNotifications()]);
        } else if (['cancelled', 'failed'].includes(res.data?.status)) {
          setPollingOrder(null);
        }
      } catch { /* ignore */ }
    }, 3000);
    return () => clearInterval(t);
  }, [pollingOrder, loadQuota, loadHistory, loadNotifications]);

  const copy = async (value: string, key: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(key);
      setTimeout(() => setCopied(''), 1500);
    } catch { /* clipboard mavjud emas */ }
  };

  const markAllRead = async () => {
    try {
      await api.post('/payments/limit-notifications/read/');
      await loadNotifications();
    } catch { /* ignore */ }
  };

  const startBuy = async (plan: LimitPlan) => {
    setError('');
    setCardOrder(null);
    setManualOrder(null);
    setPaying(true);
    try {
      const res = await api.post('/payments/buy-plan/', {
        plan_id: plan.id, method,
      });
      const d = res.data;
      setPollingOrder(d.order_id);
      if (method === 'card' && d.card) {
        setCardOrder({
          order_id: d.order_id,
          payable_amount: d.payable_amount,
          card: d.card,
        });
      } else if (d.pay_link) {
        window.open(d.pay_link, '_blank', 'noopener');
      } else if (d.manual) {
        setManualOrder({ order_id: d.order_id, instructions: d.instructions || '' });
      }
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      setError(e.response?.data?.error || "To'lovni boshlashda xatolik");
    } finally {
      setPaying(false);
    }
  };

  if (!user) {
    return (
      <div className="py-20 text-center flex flex-col items-center gap-4">
        <h2 className="text-xl font-bold text-[var(--text)]">Limit holatini ko&apos;rish uchun tizimga kiring</h2>
        <Link href="/login" className="btn btn-primary px-6 py-3 rounded-xl text-sm">Tizimga kirish</Link>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="max-w-3xl mx-auto py-10 px-4">
        <div className="h-48 bg-[var(--bg-2)] rounded-3xl animate-pulse" />
      </div>
    );
  }

  // Admin / cheksiz foydalanuvchi
  if (quota?.unlimited) {
    return (
      <div className="max-w-3xl mx-auto py-16 px-4 flex flex-col items-center text-center gap-4">
        <div className="w-16 h-16 rounded-full bg-emerald-100 dark:bg-emerald-500/10 flex items-center justify-center">
          <CheckCircle2 size={32} className="text-emerald-500" />
        </div>
        <h1 className="text-2xl font-extrabold text-[var(--text)]">Limitsiz hisob</h1>
        <p className="text-[var(--text-3)]">Sizga e&apos;lon va mahsulot yuklashga cheklov qo&apos;llanmaydi.</p>
        <Link href="/" className="btn btn-primary px-6 py-3 rounded-xl text-sm">Bosh sahifaga qaytish</Link>
      </div>
    );
  }

  const plans = quota?.plans || [];
  const unlimitedInPeriod = !!quota?.unlimited_in_period;
  const remaining = quota?.remaining ?? 0;
  const quantity = quota?.quantity ?? 0;
  const used = quota?.used ?? 0;
  const pct = quantity > 0
    ? Math.min(100, Math.round((used / quantity) * 100))
    : 0;
  const needsPayment = !quota?.has_limit || !quota?.active;

  return (
    <div className="max-w-3xl mx-auto py-10 px-4 flex flex-col gap-8">
      {/* Header */}
      <div className="flex flex-col gap-2">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-violet-50 dark:bg-violet-500/10 border border-violet-200 dark:border-violet-500/20 text-violet-600 text-xs font-bold w-fit">
          <Gauge size={13} /> Limitlar
        </div>
        <h1 className="text-2xl md:text-3xl font-extrabold text-[var(--text)]">Yuklash limitlaringiz</h1>
        <p className="text-[var(--text-3)] text-sm">
          Limit tugagach yoki faol limit bo&apos;lmaganda, o&apos;zingizga mos paketni tanlab sotib oling.
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/20 text-rose-600 text-sm flex items-center gap-2">
          <AlertTriangle size={16} /> {error}
        </div>
      )}

      {/* Joriy limit holati */}
      <div className={`card rounded-3xl p-6 flex flex-col gap-5 ${needsPayment ? 'border-2 border-rose-200 dark:border-rose-500/30' : ''}`}>
        <div className="flex items-center justify-between gap-3">
          <h2 className="font-bold text-[var(--text)] flex items-center gap-2">
            <Layers size={18} className="text-[var(--primary)]" /> Joriy limit
          </h2>
          {quota?.unlimited_in_period ? (
            <span className="px-3 py-1 rounded-full bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600 text-[11px] font-bold flex items-center gap-1">
              <InfinityIcon size={12} /> Muddatsiz cheksiz
            </span>
          ) : !quota?.has_limit ? (
            <span className="px-3 py-1 rounded-full bg-slate-100 dark:bg-white/10 text-slate-500 text-[11px] font-bold">
              Faol limit yo&apos;q
            </span>
          ) : quota?.exhausted ? (
            <span className="px-3 py-1 rounded-full bg-rose-50 dark:bg-rose-500/10 text-rose-600 text-[11px] font-bold">
              Limit tugadi
            </span>
          ) : quota?.near_limit ? (
            <span className="px-3 py-1 rounded-full bg-amber-50 dark:bg-amber-500/10 text-amber-600 text-[11px] font-bold flex items-center gap-1">
              <AlertTriangle size={12} /> Tugash arafasida
            </span>
          ) : (
            <span className="px-3 py-1 rounded-full bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600 text-[11px] font-bold">
              Faol
            </span>
          )}
        </div>

        {needsPayment ? (
          <p className="text-sm text-[var(--text-3)]">
            Sizda hozir faol limit mavjud emas. Yangi e&apos;lon yoki mahsulot qo&apos;shish uchun
            quyidagi paketlardan birini sotib oling.
          </p>
        ) : (
          <>
            <div className="flex flex-col gap-1">
              <p className="text-base font-extrabold text-[var(--text)]">{quota?.name || 'Limit'}</p>
              <p className="text-xs text-[var(--text-3)] flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="inline-flex items-center gap-1">
                  {quota?.plan_type === 'time'
                    ? <CalendarClock size={12} /> : <Layers size={12} />}
                  {quota?.plan_type === 'time' ? 'Vaqt asosida' : "E'lonlar soni asosida"}
                </span>
                {quota?.expires_at && (
                  <span className="inline-flex items-center gap-1">
                    <CalendarClock size={12} />
                    {quota.days_left != null
                      ? `${quota.days_left} kun qoldi`
                      : `Muddat: ${new Date(quota.expires_at).toLocaleDateString()}`}
                  </span>
                )}
                {!quota?.expires_at && <span>Muddatsiz</span>}
              </p>
            </div>

            {!unlimitedInPeriod && (
              <>
                <div className="grid grid-cols-3 gap-3">
                  <div className="p-3 rounded-2xl bg-[var(--bg-2)] border border-[var(--border)]">
                    <p className="text-[10px] uppercase tracking-wider font-bold text-[var(--text-3)]">Jami joy</p>
                    <p className="text-lg font-black text-[var(--text)]">{quantity}</p>
                  </div>
                  <div className="p-3 rounded-2xl bg-[var(--bg-2)] border border-[var(--border)]">
                    <p className="text-[10px] uppercase tracking-wider font-bold text-[var(--text-3)]">Ishlatilgan</p>
                    <p className="text-lg font-black text-[var(--text)]">{used}</p>
                  </div>
                  <div className="p-3 rounded-2xl bg-[var(--bg-2)] border border-[var(--border)]">
                    <p className="text-[10px] uppercase tracking-wider font-bold text-[var(--text-3)]">Qolgan</p>
                    <p className={`text-lg font-black ${quota?.exhausted ? 'text-rose-500' : 'text-emerald-600'}`}>
                      {remaining}
                    </p>
                  </div>
                </div>

                <div className="h-2.5 rounded-full bg-[var(--bg-2)] overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${quota?.exhausted ? 'bg-rose-500' : quota?.near_limit ? 'bg-amber-500' : 'bg-emerald-500'}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </>
            )}

            {unlimitedInPeriod && (
              <p className="text-sm text-[var(--text-3)]">
                Ushbu paket muddati ichida cheksiz e&apos;lon joylashtirishingiz mumkin.
                {quota?.expires_at && ` Muddat ${quota.days_left ?? 0} kundan keyin tugaydi.`}
              </p>
            )}
          </>
        )}
      </div>

      {/* Paketlar — sotib olish */}
      <div className="flex flex-col gap-4">
        <h2 className="font-bold text-[var(--text)] flex items-center gap-2">
          <Sparkles size={18} className="text-[var(--primary)]" /> Limit paketlari
        </h2>

        {plans.length === 0 ? (
          <div className="card rounded-3xl p-6 text-sm text-[var(--text-3)]">
            Sizning guruhingiz uchun hozircha paket mavjud emas. Administrator bilan bog&apos;laning.
          </div>
        ) : (
          plans.map((plan) => {
            const isBuying = buyingPlanId === plan.id;
            return (
              <div key={plan.id} className="card rounded-3xl p-5 flex flex-col gap-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex flex-col gap-1">
                    <p className="font-bold text-[var(--text)]">{plan.name}</p>
                    <p className="text-xs text-[var(--text-3)] flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className="inline-flex items-center gap-1">
                        {plan.plan_type === 'time'
                          ? <CalendarClock size={12} /> : <Layers size={12} />}
                        {plan.plan_type_display}
                      </span>
                      <span>
                        {plan.is_recurring
                          ? (plan.quantity === 0
                              ? `${plan.period_label}: cheksiz`
                              : `${plan.period_label}: ${plan.quantity} ta amal`)
                          : (plan.quantity === 0 ? 'Cheksiz joy' : `${plan.quantity} ta joy`)}
                      </span>
                      <span>
                        {plan.is_recurring
                          ? 'Avtomatik yangilanadi'
                          : `Muddat: ${plan.duration_label}`}
                      </span>
                    </p>
                  </div>
                  <p className="text-right shrink-0">
                    <span className="text-lg font-black text-[var(--text)]">
                      {Number(plan.price).toLocaleString()}
                    </span>
                    <span className="text-xs text-[var(--text-3)]"> so&apos;m</span>
                  </p>
                </div>

                {isBuying ? (
                  <div className="rounded-2xl bg-[var(--bg-2)] border border-[var(--border)] p-4 flex flex-col gap-3">
                    {/* To'lov usuli tanlash */}
                    <div className="flex flex-wrap gap-2">
                      {[{ code: 'payme', name: 'Payme' }]
                        .concat(cardEnabled ? [{ code: 'card', name: "Kartaga o'tkazma" }] : [])
                        .concat(methods.filter(m => m.code !== 'payme' && m.code !== 'card'))
                        .map((m) => (
                          <button
                            key={m.code}
                            type="button"
                            onClick={() => setMethod(m.code)}
                            className={`px-3 py-1.5 rounded-lg border text-xs font-bold transition-all ${
                              method === m.code
                                ? 'border-[var(--primary)] bg-[var(--primary)]/10 text-[var(--primary)]'
                                : 'border-[var(--border)] text-[var(--text-3)]'
                            }`}
                          >
                            {m.name}
                          </button>
                        ))}
                    </div>

                    {/* Karta ma'lumotlari */}
                    {cardOrder && (
                      <div className="p-4 rounded-2xl bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/20 flex flex-col gap-2">
                        <p className="text-xs font-bold text-amber-700 dark:text-amber-400 flex items-center gap-1">
                          <Building2 size={13} /> Kartaga aniq <b>{Number(cardOrder.payable_amount).toLocaleString()} UZS</b> o&apos;tkazing
                        </p>
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-extrabold text-[var(--text)]">{cardOrder.card.number}</span>
                          <button onClick={() => copy(cardOrder.card.number.replace(/\s/g, ''), 'card')}
                            className="p-1.5 rounded-lg border border-amber-300 text-amber-600">
                            {copied === 'card' ? <Check size={14} className="text-emerald-500" /> : <Copy size={14} />}
                          </button>
                        </div>
                        <p className="text-xs text-[var(--text-3)]">{cardOrder.card.holder} • {cardOrder.card.bank}</p>
                        <p className="text-[11px] text-amber-600 font-semibold flex items-center gap-1">
                          <Loader2 size={12} className="animate-spin" /> To&apos;lov tasdiqlanishi kutilmoqda...
                        </p>
                      </div>
                    )}

                    {/* Qo'lda tasdiqlanadigan usul */}
                    {manualOrder && (
                      <div className="p-4 rounded-2xl bg-blue-50 dark:bg-blue-500/10 border border-blue-200 dark:border-blue-500/20 flex flex-col gap-2">
                        <p className="text-xs font-bold text-blue-700 dark:text-blue-400 flex items-center gap-1">
                          <Info size={13} /> To&apos;lov ko&apos;rsatmalari
                        </p>
                        <p className="text-xs text-[var(--text-2)]">
                          {manualOrder.instructions || "Ko'rsatmalar uchun admin bilan bog'laning."}
                        </p>
                        <p className="text-[11px] text-blue-600 font-semibold flex items-center gap-1">
                          <Loader2 size={12} className="animate-spin" /> Admin tasdiqlashi kutilmoqda...
                        </p>
                      </div>
                    )}

                    {!cardOrder && !manualOrder && (
                      <button
                        onClick={() => startBuy(plan)}
                        disabled={paying}
                        className="btn btn-primary w-full py-3 rounded-2xl text-sm flex items-center justify-center gap-2 disabled:opacity-60"
                      >
                        {paying
                          ? <><Loader2 size={16} className="animate-spin" /> Amalga oshirilmoqda...</>
                          : <>To&apos;lash <ArrowRight size={16} /></>}
                      </button>
                    )}

                    <button
                      onClick={() => { setBuyingPlanId(null); setCardOrder(null); setManualOrder(null); setPollingOrder(null); }}
                      className="text-xs text-[var(--text-3)] hover:underline self-start"
                    >
                      Yopish
                    </button>
                  </div>
                ) : (
                  <button
                    onClick={() => { setBuyingPlanId(plan.id); setError(''); }}
                    className="btn btn-outline w-full py-3 rounded-2xl text-sm flex items-center justify-center gap-2"
                  >
                    <CreditCard size={16} /> Sotib olish
                  </button>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Limit xabarlari */}
      {notifications.length > 0 && (
        <div className="card rounded-3xl p-6 flex flex-col gap-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-bold text-[var(--text)] flex items-center gap-2">
              <Bell size={18} className="text-[var(--primary)]" /> Xabarlar
              {unread > 0 && (
                <span className="px-2 py-0.5 rounded-full bg-rose-500 text-white text-[10px] font-bold">
                  {unread}
                </span>
              )}
            </h2>
            {unread > 0 && (
              <button onClick={markAllRead} className="text-xs text-[var(--primary)] hover:underline">
                Hammasini o&apos;qilgan deb belgilash
              </button>
            )}
          </div>
          <div className="flex flex-col divide-y divide-[var(--border)]">
            {notifications.map((n) => {
              const meta = NOTIFICATION_META[n.kind] || { cls: 'bg-[var(--bg-2)] text-[var(--text-3)]' };
              return (
                <div key={n.id} className={`py-3 pl-3 pr-0 flex items-start justify-between gap-3 border-l-2 ${SEVERITY_BORDER[n.severity] || SEVERITY_BORDER.info}`}>
                  <div className="flex flex-col gap-0.5 min-w-0">
                    <p className="text-sm font-semibold text-[var(--text)] flex items-center gap-2">
                      {!n.is_read && <span className="w-1.5 h-1.5 rounded-full bg-rose-500 shrink-0" />}
                      {n.title}
                    </p>
                    {n.message && (
                      <p className="text-xs text-[var(--text-3)]">{n.message}</p>
                    )}
                    <p className="text-[11px] text-[var(--text-3)]">
                      {new Date(n.created_at).toLocaleString()}
                      {n.percent != null ? ` • ${n.percent}% ishlatildi` : ''}
                    </p>
                  </div>
                  <span className={`px-3 py-1 rounded-full text-[11px] font-bold shrink-0 ${meta.cls}`}>
                    {n.kind_display}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Limit hodisalari tarixi */}
      <div className="card rounded-3xl p-6 flex flex-col gap-4">
        <h2 className="font-bold text-[var(--text)] flex items-center gap-2">
          <History size={18} className="text-[var(--primary)]" /> Oxirgi harakatlar
        </h2>
        {history.length === 0 ? (
          <p className="text-sm text-[var(--text-3)]">Hozircha limit bilan bog&apos;liq harakat yo&apos;q.</p>
        ) : (
          <div className="flex flex-col divide-y divide-[var(--border)]">
            {history.map((h) => {
              const meta = ACTION_META[h.action]
                || { label: h.action_display, cls: 'bg-[var(--bg-2)] text-[var(--text-3)]' };
              return (
                <div key={h.id} className="py-3 flex items-center justify-between gap-3">
                  <div className="flex flex-col gap-0.5 min-w-0">
                    <p className="text-sm font-semibold text-[var(--text)] truncate">
                      {h.limit ? `${h.used}/${h.limit}` : h.action_display}
                    </p>
                    <p className="text-[11px] text-[var(--text-3)] truncate">
                      {new Date(h.created_at).toLocaleString()}
                      {h.detail ? ` • ${h.detail}` : ''}
                    </p>
                  </div>
                  <span className={`px-3 py-1 rounded-full text-[11px] font-bold shrink-0 ${meta.cls}`}>
                    {meta.label}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <Link href="/subscription" className="text-center text-sm text-[var(--primary)] hover:underline">
        Yoki to&apos;liq obuna imkoniyatlarini ko&apos;ring →
      </Link>
    </div>
  );
}
