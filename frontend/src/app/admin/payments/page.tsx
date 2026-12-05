'use client';

import { useState, useEffect, useCallback } from 'react';
import { api, useStore } from '@/store/useStore';
import {
  CreditCard, Search, CheckCircle2, XCircle, Clock,
  ArrowUpRight, ArrowDownRight, RefreshCw, Settings,
  Save, Copy, Smartphone, Check, X,
} from 'lucide-react';
import Link from 'next/link';

interface AdminPayment {
  id: number;
  user_id: number;
  user_name: string;
  user_phone: string;
  property_title: string;
  amount: string;
  payable_amount: string;
  plan: string;
  plan_display: string;
  kind: string;
  kind_display: string;
  limit_plan_name: string;
  method: string;
  method_display: string;
  status: string;
  status_display: string;
  transaction_id: string;
  order_id: string;
  payme_state: number;
  confirmed_at: string;
  created_at: string;
}

interface PaymentStats {
  completed_total: number;
  completed_count: number;
  pending_total: number;
  pending_count: number;
  failed_total: number;
  failed_count: number;
  cancelled_total: number;
  cancelled_count: number;
  card_pending_count: number;
}

interface PaymentReportRow {
  label: string;
  count: number;
  total: string;
  completed_count: number;
  completed_total: string;
  pending_count: number;
}

interface PaymentReport {
  range: { date_from: string; date_to: string };
  group_by: string;
  summary: {
    count: number;
    total: string;
    completed_count: number;
    completed_total: string;
    pending_count: number;
    failed_count: number;
  };
  rows: PaymentReportRow[];
}

interface PaymentSettingsData {
  listing_payment_enabled: boolean;
  listing_fee: string;
  card_enabled: boolean;
  card_number: string;
  card_holder: string;
  card_bank: string;
  sms_auto_confirm: boolean;
  sms_token: string;
  sms_webhook_url: string;
  updated_at: string;
}

export default function AdminPaymentsPage() {
  const { user } = useStore();
  const isSuperAdmin = !!user?.is_super_admin;

  const [payments, setPayments] = useState<AdminPayment[]>([]);
  const [stats, setStats] = useState<PaymentStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('');
  const [methodFilter, setMethodFilter] = useState('');
  const [kindFilter, setKindFilter] = useState('');
  const [search, setSearch] = useState('');
  const [lastUpdate, setLastUpdate] = useState('');

  // Hisobotlar (davr / guruh kesimida)
  const [report, setReport] = useState<PaymentReport | null>(null);
  const [reportFrom, setReportFrom] = useState('');
  const [reportTo, setReportTo] = useState('');
  const [reportGroupBy, setReportGroupBy] = useState('day');
  const [loadingReport, setLoadingReport] = useState(false);

  // To'lov sozlamalari (karta + SMS)
  const [ps, setPs] = useState<PaymentSettingsData | null>(null);
  const [savingSettings, setSavingSettings] = useState(false);
  const [settingsMsg, setSettingsMsg] = useState('');
  const [copied, setCopied] = useState('');
  const [actingId, setActingId] = useState<number | null>(null);

  const fetchPayments = useCallback(async () => {
    try {
      const params: any = {};
      if (statusFilter) params.status = statusFilter;
      if (methodFilter) params.method = methodFilter;
      if (kindFilter) params.kind = kindFilter;
      if (search.trim()) params.q = search.trim();

      const res = await api.get('/dashboard/payments/', { params });
      setPayments(res.data.payments);
      setStats(res.data.stats);
      setLastUpdate(new Date().toLocaleTimeString('uz-UZ', { hour: '2-digit', minute: '2-digit', second: '2-digit' }));
    } catch (err) {
      console.error('Error fetching payments:', err);
    } finally {
      setLoading(false);
    }
    setSettingsMsg((m) => m === 'saved' ? '' : m);
  }, [statusFilter, methodFilter, kindFilter, search]);

  const fetchReport = useCallback(async () => {
    setLoadingReport(true);
    try {
      const params: Record<string, string> = { group_by: reportGroupBy };
      if (reportFrom) params.date_from = reportFrom;
      if (reportTo) params.date_to = reportTo;
      const res = await api.get('/dashboard/payments/report/', { params });
      setReport(res.data);
    } catch (err) {
      console.error('Error fetching report:', err);
    } finally {
      setLoadingReport(false);
    }
  }, [reportGroupBy, reportFrom, reportTo]);

  const exportReportCsv = async () => {
    try {
      const params: Record<string, string> = { group_by: reportGroupBy, export: 'csv' };
      if (reportFrom) params.date_from = reportFrom;
      if (reportTo) params.date_to = reportTo;
      const res = await api.get('/dashboard/payments/report/', { params, responseType: 'blob' });
      const url = URL.createObjectURL(new Blob([res.data], { type: 'text/csv;charset=utf-8' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = `tolovlar-hisoboti-${reportGroupBy}.csv`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Error exporting report:', err);
      alert('Hisobotni yuklab olishda xatolik');
    }
  };

  const fetchSettings = useCallback(async () => {
    if (!isSuperAdmin) return;
    try {
      const res = await api.get('/dashboard/payments/settings/');
      setPs(res.data);
    } catch (err) {
      console.error('Error fetching payment settings:', err);
    }
  }, [isSuperAdmin]);

  useEffect(() => {
    fetchPayments();
    // Auto-refresh every 30 seconds
    const interval = setInterval(fetchPayments, 30000);
    return () => clearInterval(interval);
  }, [fetchPayments]);

  useEffect(() => { fetchSettings(); }, [fetchSettings]);

  useEffect(() => { fetchReport(); }, [fetchReport]);

  const saveSettings = async (extra: Record<string, unknown> = {}) => {
    if (!ps || savingSettings) return;
    setSavingSettings(true);
    setSettingsMsg('');
    try {
      const res = await api.put('/dashboard/payments/settings/', {
        listing_payment_enabled: ps.listing_payment_enabled,
        listing_fee: ps.listing_fee,
        card_enabled: ps.card_enabled,
        card_number: ps.card_number,
        card_holder: ps.card_holder,
        card_bank: ps.card_bank,
        sms_auto_confirm: ps.sms_auto_confirm,
        ...extra,
      });
      setPs(res.data);
      setSettingsMsg('saved');
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      setSettingsMsg(e.response?.data?.error || 'Saqlashda xatolik yuz berdi');
    } finally {
      setSavingSettings(false);
    }
  };

  const copy = async (value: string, key: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(key);
      setTimeout(() => setCopied(''), 1500);
    } catch { /* clipboard mavjud emas */ }
  };

  const actOnPayment = async (id: number, action: 'approve' | 'reject' | 'cancel') => {
    if (action === 'cancel' && !confirm('Ushbu to\'lov bekor qilinsinmi? Berilgan limit/obuna ham bekor qilinadi.')) {
      return;
    }
    setActingId(id);
    try {
      await api.post(`/dashboard/payments/${id}/action/`, { action });
      await fetchPayments();
      await fetchReport();
    } catch (err: unknown) {
      const e = err as { response?: { data?: { error?: string } } };
      alert(e.response?.data?.error || 'Amalni bajarishda xatolik');
    } finally {
      setActingId(null);
    }
  };

  const statuses = [
    { code: '', label: 'Barcha holatlar' },
    { code: 'completed', label: 'Muvaffaqiyatli' },
    { code: 'pending', label: 'Kutilmoqda' },
    { code: 'failed', label: 'Xato' },
    { code: 'cancelled', label: 'Bekor qilingan' },
  ];

  const kinds = [
    { code: '', label: 'Barcha xizmatlar' },
    { code: 'limit', label: 'Limit / paket' },
    { code: 'listing', label: 'E\'lon joylash' },
    { code: 'subscription', label: 'Obuna' },
  ];

  const reportGroups = [
    { code: 'day', label: 'Kun kesimida' },
    { code: 'week', label: 'Hafta kesimida' },
    { code: 'month', label: 'Oy kesimida' },
    { code: 'method', label: 'To\'lov usuli' },
    { code: 'kind', label: 'Xizmat turi' },
    { code: 'status', label: 'Holat' },
    { code: 'plan', label: 'Tarif' },
  ];

  const methods = [
    { code: '', label: 'Barcha usullar' },
    { code: 'card', label: "Kartaga o'tkazma" },
    { code: 'payme', label: 'Payme' },
    { code: 'click', label: 'Click' },
    { code: 'uzum', label: 'Uzum Bank' },
    { code: 'visa', label: 'Visa' },
    { code: 'mastercard', label: 'MasterCard' },
  ];

  if (loading && !stats) {
    return (
      <div className="flex flex-col gap-6">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {[1,2,3].map(n => <div key={n} className="h-28 bg-white dark:bg-white/5 rounded-2xl animate-pulse"></div>)}
        </div>
        <div className="h-96 bg-white dark:bg-white/5 rounded-2xl animate-pulse"></div>
      </div>
    );
  }

  const statCards = [
    {
      title: 'Muvaffaqiyatli To\'lovlar',
      amount: stats?.completed_total || 0,
      count: stats?.completed_count || 0,
      icon: CheckCircle2,
      color: 'text-emerald-500'
    },
    {
      title: 'Kutilayotgan',
      amount: stats?.pending_total || 0,
      count: stats?.pending_count || 0,
      icon: Clock,
      color: 'text-amber-500'
    },
    {
      title: 'Bekor Qilingan',
      amount: stats?.failed_total || 0,
      count: stats?.failed_count || 0,
      icon: XCircle,
      color: 'text-rose-500'
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white flex items-center gap-2">
            <CreditCard className="text-violet-500" size={28} /> To&apos;lovlar
          </h1>
          <p className="text-slate-500 text-sm">Platformadagi barcha moliyaviy tranzaksiyalar tarixi</p>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <button onClick={fetchPayments} className="hover:text-blue-500 transition-colors p-1" title="Yangilash">
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </button>
          <span>Oxirgi yangilanish: {lastUpdate}</span>
        </div>
      </div>

      {/* To'lov sozlamalari (faqat super admin) */}
      {isSuperAdmin && ps && (
        <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-5">
          <div className="flex items-center justify-between gap-3">
            <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
              <Settings size={18} className="text-violet-500" />
              To&apos;lov sozlamalari
            </h2>
            {settingsMsg === 'saved' && (
              <span className="text-xs font-bold text-emerald-600 flex items-center gap-1">
                <Check size={13} /> Saqlandi
              </span>
            )}
            {settingsMsg && settingsMsg !== 'saved' && (
              <span className="text-xs font-bold text-rose-500">{settingsMsg}</span>
            )}
          </div>

          {/* E'lon joylashtirish to'lovi (Global Superadmin nazorati) */}
          <div className={`rounded-2xl border p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 ${
            ps.listing_payment_enabled
              ? 'bg-amber-50/70 dark:bg-amber-500/10 border-amber-200 dark:border-amber-500/25'
              : 'bg-emerald-50/70 dark:bg-emerald-500/10 border-emerald-200 dark:border-emerald-500/25'
          }`}>
            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-2">
                <span className="text-sm font-extrabold text-slate-800 dark:text-white">
                  E&apos;lon joylashtirish to&apos;lovi (Global)
                </span>
                <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                  ps.listing_payment_enabled
                    ? 'bg-amber-500/20 text-amber-700 dark:text-amber-300'
                    : 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                }`}>
                  {ps.listing_payment_enabled ? 'Pullik (Yoqilgan)' : 'Bepul (O\'chirilgan)'}
                </span>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Yoqilsa, barcha foydalanuvchilar yangi e&apos;lon joylashtirishda belgilangan to&apos;lovni amalga oshiradi. O&apos;chirilsa — bepul.
              </p>
            </div>
            <div className="flex items-center gap-3 flex-wrap">
              <label className="flex items-center gap-2 text-xs font-bold text-slate-600 dark:text-slate-300">
                <span>Narx (so&apos;m):</span>
                <input
                  type="number"
                  min="0"
                  step="1000"
                  value={ps.listing_fee}
                  onChange={(e) => setPs({ ...ps, listing_fee: e.target.value })}
                  className="w-32 px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm font-bold text-slate-800 dark:text-white outline-none focus:border-violet-500"
                />
              </label>
              <label className="flex items-center gap-2 text-sm font-bold text-slate-700 dark:text-slate-200 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={ps.listing_payment_enabled}
                  onChange={(e) => setPs({ ...ps, listing_payment_enabled: e.target.checked })}
                  className="w-5 h-5 accent-violet-600"
                />
                To&apos;lovni yoqish
              </label>
            </div>
          </div>

          {/* Kartaga o'tkazma */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-xs font-bold text-slate-500">Karta raqami (Humo/Uzcard)</span>
              <input
                value={ps.card_number}
                onChange={(e) => setPs({ ...ps, card_number: e.target.value })}
                placeholder="8600 1234 5678 9012"
                className="px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-slate-700 dark:text-slate-200 outline-none focus:border-violet-500"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-xs font-bold text-slate-500">Karta egasi (F.I.Sh)</span>
              <input
                value={ps.card_holder}
                onChange={(e) => setPs({ ...ps, card_holder: e.target.value })}
                placeholder="ALI VALIYEV"
                className="px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-slate-700 dark:text-slate-200 outline-none focus:border-violet-500"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-xs font-bold text-slate-500">Bank nomi</span>
              <input
                value={ps.card_bank}
                onChange={(e) => setPs({ ...ps, card_bank: e.target.value })}
                placeholder="Xalq banki"
                className="px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-slate-700 dark:text-slate-200 outline-none focus:border-violet-500"
              />
            </label>
            <div className="flex flex-col gap-2 justify-end">
              <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={ps.card_enabled}
                  onChange={(e) => setPs({ ...ps, card_enabled: e.target.checked })}
                  className="w-4 h-4 accent-violet-500"
                />
                Kartaga o&apos;tkazmani yoqish
              </label>
              <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={ps.sms_auto_confirm}
                  onChange={(e) => setPs({ ...ps, sms_auto_confirm: e.target.checked })}
                  className="w-4 h-4 accent-violet-500"
                />
                SMS orqali avtomatik tasdiqlash
              </label>
            </div>
          </div>

          {/* SMS forwarder ma'lumotlari */}
          <div className="rounded-xl bg-slate-50 dark:bg-white/5 border border-slate-100 dark:border-white/5 p-4 flex flex-col gap-3">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-700 dark:text-slate-200">
              <Smartphone size={16} className="text-violet-500" />
              SMS-forwarder (bankdagi telefonda o&apos;rnatiladi)
            </div>
            <p className="text-xs text-slate-500 leading-relaxed">
              Telefonga SMS-forwarder ilova o&apos;rnating (masalan, &laquo;SMS Forwarder&raquo;) va bank
              xabarlarini quyidagi manzilga <b>POST</b> qilib yuboring. Sarlavha:{' '}
              <code className="px-1 rounded bg-slate-200 dark:bg-white/10">X-SMS-Token</code>,
              tana (body): <code className="px-1 rounded bg-slate-200 dark:bg-white/10">{'{'} &quot;text&quot;: &quot;SMS matni&quot; {'}'}</code>.
            </p>
            <div className="flex flex-col gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-slate-400 w-24 shrink-0">Webhook URL</span>
                <code className="flex-1 text-xs px-2 py-1.5 rounded bg-white dark:bg-black/30 border border-slate-200 dark:border-white/10 truncate">
                  {ps.sms_webhook_url}
                </code>
                <button
                  onClick={() => copy(ps.sms_webhook_url, 'url')}
                  className="p-2 rounded-lg hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500"
                  title="Nusxa olish"
                >
                  {copied === 'url' ? <Check size={14} className="text-emerald-500" /> : <Copy size={14} />}
                </button>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-slate-400 w-24 shrink-0">SMS token</span>
                <code className="flex-1 text-xs px-2 py-1.5 rounded bg-white dark:bg-black/30 border border-slate-200 dark:border-white/10 truncate">
                  {ps.sms_token}
                </code>
                <button
                  onClick={() => copy(ps.sms_token, 'token')}
                  className="p-2 rounded-lg hover:bg-slate-200 dark:hover:bg-white/10 text-slate-500"
                  title="Nusxa olish"
                >
                  {copied === 'token' ? <Check size={14} className="text-emerald-500" /> : <Copy size={14} />}
                </button>
              </div>
            </div>
            <button
              onClick={() => { if (confirm('Yangi token yaratilsinmi? Eskisi ishlamaydi.')) saveSettings({ regenerate_sms_token: true }); }}
              className="self-start text-xs font-bold text-rose-500 hover:underline"
            >
              Tokenni yangilash
            </button>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => saveSettings()}
              disabled={savingSettings}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-sm font-bold disabled:opacity-60"
            >
              <Save size={15} /> {savingSettings ? 'Saqlanmoqda...' : 'Saqlash'}
            </button>
            {ps.updated_at && <span className="text-xs text-slate-400">Oxirgi o&apos;zgarish: {ps.updated_at}</span>}
          </div>
        </div>
      )}

      {/* Stats Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {statCards.map((card, idx) => {
          const Icon = card.icon;
          return (
            <div key={idx} className="bg-white dark:bg-[#10101f] p-5 rounded-2xl border border-slate-100 dark:border-white/5 flex items-center gap-4">
              <div className={`w-12 h-12 rounded-xl bg-slate-50 dark:bg-white/5 flex items-center justify-center flex-shrink-0 ${card.color}`}>
                <Icon size={24} />
              </div>
              <div className="flex flex-col min-w-0">
                <span className="text-[13px] font-semibold text-slate-500 truncate">{card.title}</span>
                <span className="text-xl font-black text-slate-800 dark:text-white truncate">
                  {card.amount.toLocaleString()} UZS
                </span>
                <span className="text-[11px] text-slate-400 font-medium">{card.count} ta tranzaksiya</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Qidirish: ism, telefon, tranzaksiya ID..."
            className="w-full pl-9 pr-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-slate-600 dark:text-slate-300 outline-none focus:border-violet-500 focus:ring-2 focus:ring-violet-100 dark:focus:ring-violet-500/20"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-slate-600 dark:text-slate-300 outline-none focus:border-violet-500 focus:ring-2 focus:ring-violet-100 dark:focus:ring-violet-500/20"
        >
          {statuses.map(s => <option key={s.code} value={s.code}>{s.label}</option>)}
        </select>
        <select
          value={kindFilter}
          onChange={(e) => setKindFilter(e.target.value)}
          className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-slate-600 dark:text-slate-300 outline-none focus:border-violet-500 focus:ring-2 focus:ring-violet-100 dark:focus:ring-violet-500/20"
        >
          {kinds.map(k => <option key={k.code} value={k.code}>{k.label}</option>)}
        </select>
        <select
          value={methodFilter}
          onChange={(e) => setMethodFilter(e.target.value)}
          className="flex-1 px-4 py-2.5 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-sm text-slate-600 dark:text-slate-300 outline-none focus:border-violet-500 focus:ring-2 focus:ring-violet-100 dark:focus:ring-violet-500/20"
        >
          {methods.map(m => <option key={m.code} value={m.code}>{m.label}</option>)}
        </select>
      </div>

      {/* Table */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider border-b border-slate-100 dark:border-white/5">
              <tr>
                <th className="px-6 py-3">Tranzaksiya / Sana</th>
                <th className="px-6 py-3">To&apos;lovchi</th>
                <th className="px-6 py-3">Xizmat turi</th>
                <th className="px-6 py-3">Usul</th>
                <th className="px-6 py-3">Miqdor</th>
                <th className="px-6 py-3 text-right">Holat</th>
                <th className="px-6 py-3 text-right">Amallar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50 dark:divide-white/5">
              {loading && payments.length === 0 ? (
                <tr><td colSpan={7} className="px-6 py-12 text-center text-slate-400">Yuklanmoqda...</td></tr>
              ) : payments.length === 0 ? (
                <tr><td colSpan={7} className="px-6 py-12 text-center text-slate-400">To&apos;lovlar topilmadi.</td></tr>
              ) : (
                payments.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50 dark:hover:bg-white/[0.02] transition-colors">
                    <td className="px-6 py-4">
                      <div className="flex flex-col">
                        <span className="font-mono text-xs font-bold text-slate-700 dark:text-slate-300" title={p.transaction_id}>
                          {p.transaction_id ? `${p.transaction_id.substring(0, 13)}...` : `#${p.id}`}
                        </span>
                        <span className="text-[10px] text-slate-400 mt-1 flex items-center gap-1">
                          <Clock size={10} /> {p.created_at}
                        </span>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex flex-col">
                        <span className="font-semibold text-slate-800 dark:text-white text-sm">{p.user_name}</span>
                        <span className="text-xs text-slate-500">{p.user_phone || 'Telefon yo\'q'}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4 text-slate-600 dark:text-slate-400 font-medium">
                      {p.plan_display ? (
                        <div className="flex flex-col">
                          <span className="text-xs font-bold">{p.plan_display} obuna</span>
                          {p.payable_amount && (
                            <span className="text-[10px] text-slate-400">
                              Kutilgan: {parseFloat(p.payable_amount).toLocaleString()} UZS
                            </span>
                          )}
                        </div>
                      ) : p.property_title !== '—' ? (
                        <div className="max-w-[200px] truncate" title={p.property_title}>E&apos;lon: {p.property_title}</div>
                      ) : (
                        <span>Balans to&apos;ldirish</span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-2">
                        <div className={`w-8 h-6 rounded flex items-center justify-center font-black text-[9px] uppercase
                          ${p.method === 'payme' ? 'bg-[#33cccc] text-white' :
                            p.method === 'card' ? 'bg-violet-600 text-white' :
                            p.method === 'click' ? 'bg-[#00a1ff] text-white' :
                            p.method === 'uzum' ? 'bg-[#7000ff] text-white' :
                            'bg-slate-800 text-white'}`}
                        >
                          {p.method === 'card' ? 'karta' : p.method}
                        </div>
                        <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">{p.method_display}</span>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <span className="font-black text-slate-800 dark:text-white whitespace-nowrap">
                        {parseFloat(p.amount).toLocaleString()} UZS
                      </span>
                    </td>
                    <td className="px-6 py-4 text-right">
                      {p.status === 'completed' ? (
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600 text-xs font-bold">
                          <CheckCircle2 size={12} /> {p.status_display}
                        </span>
                      ) : p.status === 'pending' ? (
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-amber-50 dark:bg-amber-500/10 text-amber-600 text-xs font-bold">
                          <Clock size={12} /> {p.status_display}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-rose-50 dark:bg-rose-500/10 text-rose-600 text-xs font-bold">
                          <XCircle size={12} /> {p.status_display}
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-right">
                      {p.method === 'card' && p.status === 'pending' ? (
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => actOnPayment(p.id, 'approve')}
                            disabled={actingId === p.id}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold disabled:opacity-50"
                            title="To'lovni tasdiqlash"
                          >
                            <Check size={12} /> Tasdiqlash
                          </button>
                          <button
                            onClick={() => actOnPayment(p.id, 'reject')}
                            disabled={actingId === p.id}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-500 hover:bg-rose-600 text-white text-xs font-bold disabled:opacity-50"
                            title="Rad etish"
                          >
                            <X size={12} /> Rad
                          </button>
                        </div>
                      ) : p.status === 'completed' ? (
                        <button
                          onClick={() => actOnPayment(p.id, 'cancel')}
                          disabled={actingId === p.id}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-white/10 hover:bg-rose-500 hover:text-white text-slate-600 dark:text-slate-300 text-xs font-bold disabled:opacity-50 transition-colors"
                          title="To'lovni bekor qilish (limit/obuna ham bekor qilinadi)"
                        >
                          <XCircle size={12} /> Bekor qilish
                        </button>
                      ) : (
                        <span className="text-xs text-slate-300 dark:text-slate-600">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Moliyaviy hisobot (davr / guruh kesimida) */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-col gap-0.5">
            <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
              <ArrowUpRight size={18} className="text-violet-500" />
              Moliyaviy hisobot
            </h2>
            {report && (
              <span className="text-xs text-slate-400">
                Davr: {report.range.date_from} — {report.range.date_to}
              </span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs font-bold text-slate-500">
              Dan
              <input
                type="date"
                value={reportFrom}
                onChange={(e) => setReportFrom(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-xs text-slate-600 dark:text-slate-300 outline-none focus:border-violet-500"
              />
            </label>
            <label className="flex items-center gap-1.5 text-xs font-bold text-slate-500">
              Gacha
              <input
                type="date"
                value={reportTo}
                onChange={(e) => setReportTo(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-xs text-slate-600 dark:text-slate-300 outline-none focus:border-violet-500"
              />
            </label>
            <select
              value={reportGroupBy}
              onChange={(e) => setReportGroupBy(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-xs font-bold text-slate-600 dark:text-slate-300 outline-none focus:border-violet-500"
            >
              {reportGroups.map(g => <option key={g.code} value={g.code}>{g.label}</option>)}
            </select>
            <button
              onClick={fetchReport}
              disabled={loadingReport}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-xs font-bold disabled:opacity-60"
            >
              <RefreshCw size={13} className={loadingReport ? 'animate-spin' : ''} /> Hisoblash
            </button>
            <button
              onClick={exportReportCsv}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-slate-200 dark:border-white/10 hover:bg-slate-50 dark:hover:bg-white/5 text-slate-600 dark:text-slate-300 text-xs font-bold"
            >
              <ArrowDownRight size={13} /> CSV
            </button>
          </div>
        </div>

        {/* Yakuniy ko'rsatkichlar */}
        {report && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-3 flex flex-col gap-1">
              <span className="text-[11px] font-bold text-slate-400 uppercase">Jami to&apos;lovlar</span>
              <span className="text-lg font-black text-slate-800 dark:text-white">{report.summary.total}</span>
              <span className="text-[10px] text-slate-400">{report.summary.count} ta tranzaksiya</span>
            </div>
            <div className="rounded-xl bg-emerald-50/70 dark:bg-emerald-500/10 p-3 flex flex-col gap-1">
              <span className="text-[11px] font-bold text-emerald-600 uppercase">Muvaffaqiyatli</span>
              <span className="text-lg font-black text-emerald-700 dark:text-emerald-300">{report.summary.completed_total}</span>
              <span className="text-[10px] text-emerald-600/70">{report.summary.completed_count} ta</span>
            </div>
            <div className="rounded-xl bg-amber-50/70 dark:bg-amber-500/10 p-3 flex flex-col gap-1">
              <span className="text-[11px] font-bold text-amber-600 uppercase">Kutilmoqda</span>
              <span className="text-lg font-black text-amber-700 dark:text-amber-300">{report.summary.pending_count} ta</span>
            </div>
            <div className="rounded-xl bg-rose-50/70 dark:bg-rose-500/10 p-3 flex flex-col gap-1">
              <span className="text-[11px] font-bold text-rose-600 uppercase">Amalga oshmagan</span>
              <span className="text-lg font-black text-rose-700 dark:text-rose-300">{report.summary.failed_count} ta</span>
            </div>
          </div>
        )}

        {/* Guruhlangan jadval */}
        <div className="overflow-x-auto rounded-xl border border-slate-100 dark:border-white/5">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider border-b border-slate-100 dark:border-white/5">
              <tr>
                <th className="px-6 py-3">Ko&apos;rsatkich</th>
                <th className="px-6 py-3 text-right">Tranzaksiya</th>
                <th className="px-6 py-3 text-right">Jami summa</th>
                <th className="px-6 py-3 text-right">Muvaffaqiyatli</th>
                <th className="px-6 py-3 text-right">Kutilmoqda</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50 dark:divide-white/5">
              {loadingReport && !report ? (
                <tr><td colSpan={5} className="px-6 py-8 text-center text-slate-400">Hisoblanmoqda...</td></tr>
              ) : !report || report.rows.length === 0 ? (
                <tr><td colSpan={5} className="px-6 py-8 text-center text-slate-400">Ma&apos;lumot topilmadi.</td></tr>
              ) : (
                report.rows.map((r, i) => (
                  <tr key={i} className="hover:bg-slate-50 dark:hover:bg-white/[0.02] transition-colors">
                    <td className="px-6 py-3 font-semibold text-slate-700 dark:text-slate-200">{r.label}</td>
                    <td className="px-6 py-3 text-right text-slate-600 dark:text-slate-300">{r.count}</td>
                    <td className="px-6 py-3 text-right font-black text-slate-800 dark:text-white">{r.total}</td>
                    <td className="px-6 py-3 text-right text-emerald-600 font-semibold">
                      {r.completed_count} <span className="text-slate-400 font-normal">/ {r.completed_total}</span>
                    </td>
                    <td className="px-6 py-3 text-right text-amber-600 font-semibold">{r.pending_count}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
