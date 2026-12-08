'use client';

import { useCallback, useEffect, useState } from 'react';
import { api, useStore } from '@/store/useStore';
import {
  Gauge, Plus, Pencil, Trash2, Save, Check, X, RefreshCw,
  CreditCard, Layers, Users, AlertCircle, Activity, ShieldAlert,
  TrendingUp, Clock, FileText, Download, SlidersHorizontal, Repeat,
} from 'lucide-react';

interface LimitPlan {
  id: number;
  group: string;
  group_display: string;
  kind: string;
  kind_display: string;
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
  is_active: boolean;
  is_default: boolean;
  sort_order: number;
}

interface PaymentMethod {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
  instructions: string;
  sort_order: number;
}

// Real vaqt kuzatuvi: har bir vaqt oynasi bo'yicha limit hodisalari.
interface QuotaWindow {
  total: number;
  allowed: number;
  blocked: number;
  credits_added: number;
  limit_expired: number;
  limit_renewed: number;
}

interface NearLimitItem {
  user_id: number;
  username: string;
  full_name: string;
  name: string;
  quantity: number;
  used: number;
  remaining: number;
  usage_percent: number;
  auto_renew: boolean;
}

// Eng ko'p limit ishlatgan foydalanuvchilar (top consumers).
interface TopConsumer {
  user_id: number;
  username: string;
  name: string;
  used: number;
  quantity: number;
  usage_percent: number;
}

interface QuotaOverview {
  windows: { '24h': QuotaWindow; '7d': QuotaWindow; '30d': QuotaWindow };
  limits: { active: number; expired: number; renewable: number; total: number };
  near_limit: NearLimitItem[];
  top_consumers: TopConsumer[];
}

interface QuotaLogRow {
  id: number;
  user_id: number;
  username: string;
  kind: string;
  action: string;
  action_display: string;
  used: number;
  limit: number;
  detail: string;
  created_at: string;
}

// Foydalanuvchiga berilgan limit (qo'lda yoki to'lov orqali).
interface UserLimitRow {
  id: number;
  user_id: number;
  username: string;
  full_name: string;
  profession: string;
  name: string;
  plan_type: string;
  quantity: number;
  used: number;
  remaining: number | null;
  usage_percent: number;
  is_active: boolean;
  is_expired: boolean;
  is_valid: boolean;
  expires_at: string | null;
  days_left: number | null;
  auto_renew: boolean;
  period_days: number;
  renewed_count: number;
  last_renewed_at: string | null;
  next_renewal_at: string | null;
  source: string;
  source_display: string;
  note: string;
  created_at: string;
}

interface AdminUserOption {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  profession_display: string;
}

// Moslashuvchan limit qoidasi (dinamik, stsenariy asosidagi boshqaruv).
interface LimitRule {
  id: number;
  name: string;
  group: string;
  group_display: string;
  rule_type: 'auto_grant' | 'threshold' | 'auto_renew' | 'max_quantity';
  rule_type_display: string;
  kind: 'any' | 'listing' | 'material';
  kind_display: string;
  threshold_percent: number;
  severity: 'info' | 'warning' | 'critical';
  severity_display: string;
  quantity: number;
  period_days: number;
  auto_renew: boolean;
  priority: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

// Limitlardan foydalanish hisoboti (guruhlangan qatorlar).
interface QuotaReportRow {
  label: string;
  total: number;
  allowed: number;
  blocked: number;
  credits_added: number;
  credits_revoked: number;
  limit_expired: number;
  limit_renewed: number;
  adjusted: number;
  users: number;
}

interface QuotaReport {
  range: { date_from: string; date_to: string };
  group_by: string;
  summary: Omit<QuotaReportRow, 'label'>;
  rows: QuotaReportRow[];
}

const EMPTY_METHOD = { code: '', name: '', instructions: '', sort_order: 0, is_active: true };

// Backend `LimitPlan.GROUP_CHOICES` bilan bir xil.
const GROUP_OPTIONS = [
  { value: 'customer', label: 'Oddiy mijoz' },
  { value: 'seller', label: 'Sotuvchi' },
  { value: 'builder', label: 'Quruvchi' },
  { value: 'repairman', label: "Ta'mirlovchi usta" },
  { value: 'architect', label: "Me'mor" },
];

// Limit (kontent) turlari — backend `LimitPlan.KIND_CHOICES` bilan bir xil.
// Super admin har bir foydalanuvchi turi va har bir limit turi uchun alohida
// narx belgilashi mumkin.
const KIND_OPTIONS = [
  { value: 'listing', label: "Uy e'lonlari" },
  { value: 'material', label: 'Qurilish materiallari' },
  { value: 'service', label: "Usta/arxitektor xizmatlari" },
];

// Guruh (foydalanuvchi turi) uchun sukut bo'yicha limit turi.
// Backend `LimitPlan.GROUP_DEFAULT_KIND` bilan bir xil.
const GROUP_DEFAULT_KIND: Record<string, string> = {
  customer: 'listing',
  seller: 'listing',
  builder: 'material',
  repairman: 'service',
  architect: 'service',
};

// Kontent turidan limit turini aniqlash (xizmat — vaqt, qolganlar — son).
const kindPlanType = (kind: string): 'count' | 'time' =>
  kind === 'service' ? 'time' : 'count';

// Vaqt oralig'i (davr) variantlari: 0 — davrsiz (e'lonlar soni bo'yicha),
// 1 — kuniga, 7 — haftasiga, 30 — oyiga. Tanlangan davr boshida hisob
// nolga tushadi va paketdagi amal soni qaytadan ruxsat etiladi.
const PERIOD_OPTIONS = [
  { value: 0, label: "Davrsiz (e'lonlar soni bo'yicha)" },
  { value: 1, label: 'Kuniga' },
  { value: 7, label: 'Haftasiga' },
  { value: 30, label: 'Oyiga' },
];

const EMPTY_PLAN = {
  group: 'customer',
  kind: 'listing',
  name: '',
  quantity: 1,
  duration_days: 0,
  period_days: 0,
  price: '50000',
  sort_order: 0,
  is_active: true,
  is_default: false,
};

// Backend `LimitRule.RULE_TYPE_CHOICES` bilan bir xil.
const RULE_TYPE_OPTIONS = [
  { value: 'auto_grant', label: 'Avtomatik limit berish' },
  { value: 'threshold', label: 'Ogohlantirish chegarasi' },
  { value: 'auto_renew', label: 'Avtomatik yangilash' },
  { value: 'max_quantity', label: 'Maksimal miqdor chegarasi' },
];

// Backend `LimitRule.GROUP_CHOICES` (yangi `all` qiymati bilan).
const RULE_GROUP_OPTIONS = [
  { value: 'all', label: 'Barcha guruhlar' },
  ...GROUP_OPTIONS,
];

const RULE_KIND_OPTIONS = [
  { value: 'any', label: 'Barcha turlar' },
  { value: 'listing', label: "E'lonlar" },
  { value: 'material', label: 'Mahsulotlar' },
];

const RULE_SEVERITY_OPTIONS = [
  { value: 'info', label: "Ma'lumot" },
  { value: 'warning', label: 'Ogohlantirish' },
  { value: 'critical', label: 'Muhim' },
];

const EMPTY_RULE = {
  name: '',
  group: 'all',
  rule_type: 'threshold' as LimitRule['rule_type'],
  kind: 'any' as LimitRule['kind'],
  threshold_percent: 80,
  severity: 'warning' as LimitRule['severity'],
  quantity: 0,
  period_days: 0,
  auto_renew: false,
  priority: 0,
  is_active: true,
};

// Hisobotni guruhlash variantlari (backend `GROUP_FIELDS` bilan bir xil).
const REPORT_GROUP_OPTIONS = [
  { value: 'day', label: 'Kun bo\'yicha' },
  { value: 'month', label: 'Oy bo\'yicha' },
  { value: 'group', label: 'Guruh (rol) bo\'yicha' },
  { value: 'user', label: 'Foydalanuvchi bo\'yicha' },
  { value: 'kind', label: 'Tur bo\'yicha' },
  { value: 'action', label: 'Amal bo\'yicha' },
];

// Hisobot qatorlari uchun metrikalar (sarlavha + rang).
const REPORT_METRICS: { key: keyof Omit<QuotaReportRow, 'label'>; label: string }[] = [
  { key: 'total', label: 'Jami' },
  { key: 'allowed', label: 'Ruxsat' },
  { key: 'blocked', label: 'Blok' },
  { key: 'credits_added', label: "Qo'shildi" },
  { key: 'credits_revoked', label: 'Olindi' },
  { key: 'limit_expired', label: 'Tugadi' },
  { key: 'limit_renewed', label: 'Yangilandi' },
  { key: 'adjusted', label: "O'zgartirildi" },
  { key: 'users', label: 'Foydalanuvchilar' },
];

// Bo'sh vaqt oynasi (API maydonni bermasa ham sahifa ishlashi uchun).
const EMPTY_WINDOW: QuotaWindow = {
  total: 0, allowed: 0, blocked: 0, credits_added: 0, limit_expired: 0, limit_renewed: 0,
};

// API javobini har doim massivga keltiradi (sahifalangan `{results}` yoki oddiy ro'yxat).
function toList<T>(data: unknown): T[] {
  if (Array.isArray(data)) return data as T[];
  const results = (data as { results?: unknown } | null)?.results;
  return Array.isArray(results) ? (results as T[]) : [];
}

// Overview javobini xavfsiz shaklga keltiradi — maydon yo'q/eskirgan bo'lsa ham yiqilmaydi.
function normalizeOverview(data: unknown): QuotaOverview {
  const raw = (data ?? {}) as Partial<QuotaOverview>;
  const windows = (raw.windows ?? {}) as Partial<QuotaOverview['windows']>;
  return {
    windows: {
      '24h': { ...EMPTY_WINDOW, ...(windows['24h'] ?? {}) },
      '7d': { ...EMPTY_WINDOW, ...(windows['7d'] ?? {}) },
      '30d': { ...EMPTY_WINDOW, ...(windows['30d'] ?? {}) },
    },
    limits: raw.limits ?? { active: 0, expired: 0, renewable: 0, total: 0 },
    near_limit: Array.isArray(raw.near_limit) ? raw.near_limit : [],
    top_consumers: Array.isArray(raw.top_consumers) ? raw.top_consumers : [],
  };
}

// Hisobot javobini xavfsiz shaklga keltiradi.
function normalizeReport(data: unknown): QuotaReport {
  const raw = (data ?? {}) as Partial<QuotaReport>;
  return {
    range: raw.range ?? { date_from: '', date_to: '' },
    group_by: raw.group_by ?? '',
    summary: raw.summary ?? {
      total: 0, allowed: 0, blocked: 0, credits_added: 0, credits_revoked: 0,
      limit_expired: 0, limit_renewed: 0, adjusted: 0, users: 0,
    },
    rows: Array.isArray(raw.rows) ? raw.rows : [],
  };
}

export default function AdminLimitsPage() {
  const { user } = useStore();
  const isSuperAdmin = !!user?.is_super_admin || !!(user as any)?.is_superuser;

  const [plans, setPlans] = useState<LimitPlan[]>([]);
  const [methods, setMethods] = useState<PaymentMethod[]>([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState('');

  // Real vaqt kuzatuvi (limit hodisalari + yaqin limitlar)
  const [overview, setOverview] = useState<QuotaOverview | null>(null);
  const [logs, setLogs] = useState<QuotaLogRow[]>([]);
  const [logAction, setLogAction] = useState('');
  const [logKind, setLogKind] = useState('');
  const [lastUpdate, setLastUpdate] = useState('');

  // Foydalanuvchi limitlarini boshqarish (qo'lda berish / bekor qilish / sozlash)
  const [userLimits, setUserLimits] = useState<UserLimitRow[]>([]);
  const [users, setUsers] = useState<AdminUserOption[]>([]);
  const [ulQuery, setUlQuery] = useState('');
  const [ulActiveOnly, setUlActiveOnly] = useState(true);
  const [grantForm, setGrantForm] = useState({
    user_id: '', name: '', quantity: 1, duration_days: 0,
    auto_renew: false, period_days: 0, note: '',
  });
  const [granting, setGranting] = useState(false);
  // Mavjud limitni moslashtirish (PATCH) uchun tahrir holati.
  const [editingLimit, setEditingLimit] = useState<UserLimitRow | null>(null);
  const [savingLimit, setSavingLimit] = useState(false);

  // Dinamik limit qoidalari (stsenariy asosidagi boshqaruv).
  const [rules, setRules] = useState<LimitRule[]>([]);
  const [ruleTypeFilter, setRuleTypeFilter] = useState('');
  const [showRuleForm, setShowRuleForm] = useState(false);
  const [ruleForm, setRuleForm] = useState({ ...EMPTY_RULE });
  const [editingRuleId, setEditingRuleId] = useState<number | null>(null);
  const [savingRule, setSavingRule] = useState(false);

  // Limitlardan foydalanish hisoboti.
  const [report, setReport] = useState<QuotaReport | null>(null);
  const [reportGroupBy, setReportGroupBy] = useState('day');
  const [reportFrom, setReportFrom] = useState('');
  const [reportTo, setReportTo] = useState('');
  const [reportLoading, setReportLoading] = useState(false);

  // Limit paketi tahriri (id -> qiymatlar)
  const [editingPlan, setEditingPlan] = useState<LimitPlan | null>(null);
  const [savingPlan, setSavingPlan] = useState(false);

  // Yangi limit paketi qo'shish formasi
  const [showPlanForm, setShowPlanForm] = useState(false);
  const [planForm, setPlanForm] = useState({ ...EMPTY_PLAN });
  const [creatingPlan, setCreatingPlan] = useState(false);

  // To'lov usuli formasi
  const [methodForm, setMethodForm] = useState<typeof EMPTY_METHOD & { id?: number }>(EMPTY_METHOD);
  const [showMethodForm, setShowMethodForm] = useState(false);
  const [savingMethod, setSavingMethod] = useState(false);

  const load = useCallback(async () => {
    if (!isSuperAdmin) { setLoading(false); return; }
    try {
      const [limitsRes, methodsRes] = await Promise.all([
        api.get('/dashboard/limits/'),
        api.get('/dashboard/payment-methods/'),
      ]);
      setPlans(toList<LimitPlan>(limitsRes.data));
      setMethods(toList<PaymentMethod>(methodsRes.data));
    } catch (err) {
      console.error('Error loading limits:', err);
    } finally {
      setLoading(false);
    }
  }, [isSuperAdmin]);

  useEffect(() => { load(); }, [load]);

  // Limit tizimining real vaqt holatini yuklaymiz (overview + jurnal).
  const fetchMonitor = useCallback(async () => {
    if (!isSuperAdmin) return;
    try {
      const params: Record<string, string> = { limit: '20' };
      if (logAction) params.action = logAction;
      if (logKind) params.kind = logKind;
      const [ovRes, logsRes] = await Promise.all([
        api.get('/dashboard/quota/overview/'),
        api.get('/dashboard/quota-logs/', { params }),
      ]);
      setOverview(normalizeOverview(ovRes.data));
      setLogs(toList<QuotaLogRow>(logsRes.data));
      setLastUpdate(new Date().toLocaleTimeString('uz-UZ', { hour: '2-digit', minute: '2-digit', second: '2-digit' }));
    } catch (err) {
      console.error('Error fetching quota monitor:', err);
    }
  }, [isSuperAdmin, logAction, logKind]);

  useEffect(() => {
    fetchMonitor();
    // Real vaqt kuzatuvi: har 30 sekundda avtomatik yangilanadi.
    const interval = setInterval(fetchMonitor, 30000);
    return () => clearInterval(interval);
  }, [fetchMonitor]);

  // Foydalanuvchi limitlari ro'yxati (filtr bilan).
  const fetchUserLimits = useCallback(async () => {
    if (!isSuperAdmin) return;
    try {
      const params: Record<string, string> = { limit: '50' };
      if (ulActiveOnly) params.active = '1';
      if (ulQuery.trim()) params.q = ulQuery.trim();
      const res = await api.get('/dashboard/user-limits/', { params });
      setUserLimits(toList<UserLimitRow>(res.data));
    } catch (err) {
      console.error('Error fetching user limits:', err);
    }
  }, [isSuperAdmin, ulActiveOnly, ulQuery]);

  useEffect(() => { fetchUserLimits(); }, [fetchUserLimits]);

  // Limit berish uchun foydalanuvchilar ro'yxati (bir marta yuklanadi).
  useEffect(() => {
    if (!isSuperAdmin) return;
    api.get('/auth/admin/users/')
      .then((res) => setUsers(toList<AdminUserOption>(res.data)))
      .catch((err) => console.error('Error fetching users:', err));
  }, [isSuperAdmin]);

  // Dinamik limit qoidalari ro'yxati (tur bo'yicha filtr bilan).
  const fetchRules = useCallback(async () => {
    if (!isSuperAdmin) return;
    try {
      const params: Record<string, string> = {};
      if (ruleTypeFilter) params.rule_type = ruleTypeFilter;
      const res = await api.get('/dashboard/limit-rules/', { params });
      setRules(toList<LimitRule>(res.data));
    } catch (err) {
      console.error('Error fetching limit rules:', err);
    }
  }, [isSuperAdmin, ruleTypeFilter]);

  useEffect(() => { fetchRules(); }, [fetchRules]);

  // Limitlardan foydalanish hisoboti (guruhlangan).
  const fetchReport = useCallback(async () => {
    if (!isSuperAdmin) return;
    setReportLoading(true);
    try {
      const params: Record<string, string> = { group_by: reportGroupBy };
      if (reportFrom) params.date_from = reportFrom;
      if (reportTo) params.date_to = reportTo;
      const res = await api.get('/dashboard/quota/report/', { params });
      setReport(normalizeReport(res.data));
    } catch (err) {
      console.error('Error fetching quota report:', err);
    } finally {
      setReportLoading(false);
    }
  }, [isSuperAdmin, reportGroupBy, reportFrom, reportTo]);

  useEffect(() => { fetchReport(); }, [fetchReport]);

  // Hisobotni CSV fayl sifatida yuklab olish.
  const downloadReportCsv = async () => {
    if (!isSuperAdmin) return;
    try {
      const params: Record<string, string> = { group_by: reportGroupBy, export: 'csv' };
      if (reportFrom) params.date_from = reportFrom;
      if (reportTo) params.date_to = reportTo;
      const res = await api.get('/dashboard/quota/report/', { params, responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'text/csv;charset=utf-8' }));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'limit-hisoboti.csv');
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      flash('Hisobot yuklab olindi');
    } catch (err: unknown) {
      flashError(err, 'Hisobotni yuklab olishda xatolik');
    }
  };

  const grantLimit = async () => {
    if (granting || !grantForm.user_id) return;
    setGranting(true);
    try {
      await api.post('/dashboard/user-limits/', {
        user_id: Number(grantForm.user_id),
        name: grantForm.name.trim() || 'Admin limiti',
        quantity: Number(grantForm.quantity),
        duration_days: Number(grantForm.duration_days),
        auto_renew: grantForm.auto_renew,
        period_days: grantForm.auto_renew ? Number(grantForm.period_days) : 0,
        note: grantForm.note.trim(),
      });
      setGrantForm({ user_id: '', name: '', quantity: 1, duration_days: 0, auto_renew: false, period_days: 0, note: '' });
      await fetchUserLimits();
      await fetchMonitor();
      flash('Limit berildi');
    } catch (err: unknown) {
      flashError(err, 'Limit berishda xatolik');
    } finally {
      setGranting(false);
    }
  };

  const revokeLimit = async (ul: UserLimitRow) => {
    if (!confirm(`«${ul.name || 'Limit'}» (${ul.username}) bekor qilinsinmi?`)) return;
    try {
      await api.delete(`/dashboard/user-limits/${ul.id}/`);
      await fetchUserLimits();
      await fetchMonitor();
      flash("Limit bekor qilindi");
    } catch (err: unknown) {
      flashError(err, 'Bekor qilishda xatolik');
    }
  };

  const flash = (text: string) => {
    setMsg(text);
    setTimeout(() => setMsg(''), 2500);
  };

  const flashError = (err: unknown, fallback: string) => {
    const e = err as { response?: { data?: { error?: string } } };
    alert(e.response?.data?.error || fallback);
  };

  // Mavjud limitni moslashtirish (`PATCH /dashboard/user-limits/`).
  const adjustLimit = async () => {
    if (!editingLimit || savingLimit) return;
    setSavingLimit(true);
    try {
      const payload: Record<string, unknown> = {
        id: editingLimit.id,
        quantity: Number(editingLimit.quantity),
        used: Number(editingLimit.used),
        name: editingLimit.name,
        auto_renew: editingLimit.auto_renew,
        period_days: editingLimit.auto_renew ? Number(editingLimit.period_days) : 0,
        is_active: editingLimit.is_active,
      };
      const res = await api.patch('/dashboard/user-limits/', payload);
      setUserLimits((prev) => prev.map((x) => (x.id === res.data.id ? res.data : x)));
      setEditingLimit(null);
      await fetchMonitor();
      flash('Limit moslashtirildi');
    } catch (err: unknown) {
      flashError(err, "Moslashtirishda xatolik");
    } finally {
      setSavingLimit(false);
    }
  };

  // Yangi qoida yaratish yoki mavjudini tahrirlash.
  const submitRule = async () => {
    if (savingRule) return;
    if (!ruleForm.name.trim()) { alert('Qoida nomi majburiy.'); return; }
    setSavingRule(true);
    try {
      const payload = {
        name: ruleForm.name.trim(),
        group: ruleForm.group,
        rule_type: ruleForm.rule_type,
        kind: ruleForm.kind,
        threshold_percent: Number(ruleForm.threshold_percent),
        severity: ruleForm.severity,
        quantity: Number(ruleForm.quantity),
        period_days: Number(ruleForm.period_days),
        auto_renew: ruleForm.auto_renew,
        priority: Number(ruleForm.priority),
        is_active: ruleForm.is_active,
      };
      if (editingRuleId != null) {
        const res = await api.put(`/dashboard/limit-rules/${editingRuleId}/`, payload);
        setRules((prev) => prev.map((r) => (r.id === res.data.id ? res.data : r)));
        flash('Qoida yangilandi');
      } else {
        const res = await api.post('/dashboard/limit-rules/', payload);
        setRules((prev) => [...prev, res.data]);
        flash('Yangi qoida qo\'shildi');
      }
      setRuleForm({ ...EMPTY_RULE });
      setEditingRuleId(null);
      setShowRuleForm(false);
    } catch (err: unknown) {
      flashError(err, 'Qoidani saqlashda xatolik');
    } finally {
      setSavingRule(false);
    }
  };

  const editRule = (r: LimitRule) => {
    setRuleForm({
      name: r.name,
      group: r.group,
      rule_type: r.rule_type,
      kind: r.kind,
      threshold_percent: r.threshold_percent,
      severity: r.severity,
      quantity: r.quantity,
      period_days: r.period_days,
      auto_renew: r.auto_renew,
      priority: r.priority,
      is_active: r.is_active,
    });
    setEditingRuleId(r.id);
    setShowRuleForm(true);
  };

  const deleteRule = async (r: LimitRule) => {
    if (!confirm(`«${r.name}» qoidasi o'chirilsinmi?`)) return;
    try {
      await api.delete(`/dashboard/limit-rules/${r.id}/`);
      setRules((prev) => prev.filter((x) => x.id !== r.id));
      flash("Qoida o'chirildi");
    } catch (err: unknown) {
      flashError(err, "O'chirishda xatolik");
    }
  };

  const savePlan = async () => {
    if (!editingPlan || savingPlan) return;
    setSavingPlan(true);
    try {
      const isTime = kindPlanType(editingPlan.kind) === 'time';
      const periodDays = Number(editingPlan.period_days) || 0;
      const res = await api.put(`/dashboard/limits/${editingPlan.id}/`, {
        kind: editingPlan.kind,
        name: editingPlan.name,
        quantity: Number(editingPlan.quantity),
        duration_days: periodDays ? periodDays : (isTime ? Number(editingPlan.duration_days) : 0),
        period_days: periodDays,
        price: String(editingPlan.price),
        sort_order: Number(editingPlan.sort_order),
        is_active: editingPlan.is_active,
        is_default: editingPlan.is_default,
      });
      if (editingPlan.is_default) await load();
      else setPlans((prev) => prev.map((p) => (p.id === res.data.id ? res.data : p)));
      setEditingPlan(null);
      flash('Limit paketi saqlandi');
    } catch (err: unknown) {
      flashError(err, 'Saqlashda xatolik');
    } finally {
      setSavingPlan(false);
    }
  };

  const createPlan = async () => {
    if (creatingPlan) return;
    setCreatingPlan(true);
    try {
      const isTime = kindPlanType(planForm.kind) === 'time';
      const periodDays = Number(planForm.period_days) || 0;
      const res = await api.post('/dashboard/limits/', {
        group: planForm.group,
        kind: planForm.kind,
        name: planForm.name,
        quantity: Number(planForm.quantity),
        duration_days: periodDays ? periodDays : (isTime ? Number(planForm.duration_days) : 0),
        period_days: periodDays,
        price: String(planForm.price),
        sort_order: Number(planForm.sort_order),
        is_active: planForm.is_active,
        is_default: planForm.is_default,
      });
      // Standart paket boshqasining standartligini olib tashlashi mumkin —
      // shu sababli ro'yxatni serverdan qayta yuklaymiz.
      if (planForm.is_default) await load(); else setPlans((prev) => [...prev, res.data]);
      setPlanForm({ ...EMPTY_PLAN });
      setShowPlanForm(false);
      flash('Yangi limit paketi qo\'shildi');
    } catch (err: unknown) {
      flashError(err, "Qo'shishda xatolik");
    } finally {
      setCreatingPlan(false);
    }
  };

  const deletePlan = async (p: LimitPlan) => {
    if (!confirm(`"${p.name}" limit paketi o'chirilsinmi?`)) return;
    try {
      await api.delete(`/dashboard/limits/${p.id}/`);
      setPlans((prev) => prev.filter((x) => x.id !== p.id));
      flash("Limit paketi o'chirildi");
    } catch (err: unknown) {
      flashError(err, "O'chirishda xatolik");
    }
  };

  const submitMethod = async () => {
    if (savingMethod) return;
    setSavingMethod(true);
    try {
      if (methodForm.id) {
        const res = await api.put(`/dashboard/payment-methods/${methodForm.id}/`, {
          name: methodForm.name,
          instructions: methodForm.instructions,
          sort_order: Number(methodForm.sort_order),
          is_active: methodForm.is_active,
        });
        setMethods((prev) => prev.map((m) => (m.id === res.data.id ? res.data : m)));
      } else {
        const res = await api.post('/dashboard/payment-methods/', {
          code: methodForm.code,
          name: methodForm.name,
          instructions: methodForm.instructions,
          sort_order: Number(methodForm.sort_order),
          is_active: methodForm.is_active,
        });
        setMethods((prev) => [...prev, res.data]);
      }
      setMethodForm(EMPTY_METHOD);
      setShowMethodForm(false);
      flash("To'lov usuli saqlandi");
    } catch (err: unknown) {
      flashError(err, 'Saqlashda xatolik');
    } finally {
      setSavingMethod(false);
    }
  };

  const deleteMethod = async (m: PaymentMethod) => {
    if (!confirm(`"${m.name}" to'lov usuli o'chirilsinmi?`)) return;
    try {
      await api.delete(`/dashboard/payment-methods/${m.id}/`);
      setMethods((prev) => prev.filter((x) => x.id !== m.id));
      flash("To'lov usuli o'chirildi");
    } catch (err: unknown) {
      flashError(err, "O'chirishda xatolik");
    }
  };

  if (!isSuperAdmin) {
    return (
      <div className="p-10 text-center text-slate-500">
        Bu sahifa faqat super admin uchun.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex flex-col gap-6">
        <div className="h-28 bg-white dark:bg-white/5 rounded-2xl animate-pulse" />
        <div className="h-64 bg-white dark:bg-white/5 rounded-2xl animate-pulse" />
      </div>
    );
  }

  const planFormType = kindPlanType(planForm.kind);

  // Jurnaldagi amal turiga mos rang.
  const actionColor = (action: string) => {
    if (action === 'blocked') return 'bg-rose-50 dark:bg-rose-500/10 text-rose-600';
    if (action === 'credits_added') return 'bg-sky-50 dark:bg-sky-500/10 text-sky-600';
    if (action === 'credits_revoked') return 'bg-amber-50 dark:bg-amber-500/10 text-amber-600';
    if (action === 'limit_expired') return 'bg-slate-100 dark:bg-white/5 text-slate-500';
    return 'bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600';
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl md:text-3xl font-extrabold text-slate-900 dark:text-white flex items-center gap-2">
            <Gauge className="text-violet-500" size={28} /> Limit paketlari va To&apos;lov usullari
          </h1>
          <p className="text-slate-500 text-sm">
            Foydalanuvchi guruhlari uchun limit paketlarini va to&apos;lov usullarini boshqaring
          </p>
        </div>
        <div className="flex items-center gap-3">
          {msg && (
            <span className="text-xs font-bold text-emerald-600 flex items-center gap-1">
              <Check size={13} /> {msg}
            </span>
          )}
          <button
            onClick={() => { load(); fetchMonitor(); fetchUserLimits(); fetchRules(); fetchReport(); }}
            className="p-2 rounded-xl hover:bg-slate-100 dark:hover:bg-white/5 text-slate-500"
            title="Yangilash"
          >
            <RefreshCw size={16} />
          </button>
        </div>
      </div>

      {/* Real vaqt kuzatuvi */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <Activity size={18} className="text-violet-500" /> Limit tizimi — real vaqt kuzatuvi
          </h2>
          <div className="flex items-center gap-3 text-xs text-slate-400">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" /> Jonli
            </span>
            <span>Oxirgi yangilanish: {lastUpdate || '—'}</span>
            <button onClick={fetchMonitor} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-white/5" title="Yangilash">
              <RefreshCw size={14} />
            </button>
          </div>
        </div>

        {!overview ? (
          <div className="h-32 rounded-2xl bg-slate-50 dark:bg-white/5 animate-pulse" />
        ) : (
          <>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {(['24h', '7d', '30d'] as const).map((key) => {
                const w = overview.windows[key];
                const label = key === '24h' ? "So'nggi 24 soat" : key === '7d' ? "So'nggi 7 kun" : "So'nggi 30 kun";
                return (
                  <div key={key} className="rounded-xl border border-slate-100 dark:border-white/5 p-4 flex flex-col gap-2">
                    <span className="text-xs font-bold text-slate-500">{label}</span>
                    <div className="flex items-baseline gap-2">
                      <span className="text-2xl font-black text-slate-800 dark:text-white">{w.total}</span>
                      <span className="text-[11px] text-slate-400">hodisa</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5 text-[11px] font-bold">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600">Ruxsat {w.allowed}</span>
                      <span className="px-2 py-0.5 rounded-full bg-rose-50 dark:bg-rose-500/10 text-rose-600">Blok {w.blocked}</span>
                      <span className="px-2 py-0.5 rounded-full bg-sky-50 dark:bg-sky-500/10 text-sky-600">+Limit {w.credits_added}</span>
                      <span className="px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-500/10 text-amber-600">Tugadi {w.limit_expired}</span>
                      <span className="px-2 py-0.5 rounded-full bg-violet-50 dark:bg-violet-500/10 text-violet-600">Yangilandi {w.limit_renewed}</span>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex items-center gap-3">
                <TrendingUp size={20} className="text-emerald-500" />
                <div className="flex flex-col">
                  <span className="text-xl font-black text-slate-800 dark:text-white">{overview.limits.active}</span>
                  <span className="text-[11px] text-slate-500">Faol limitlar</span>
                </div>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex items-center gap-3">
                <Clock size={20} className="text-amber-500" />
                <div className="flex flex-col">
                  <span className="text-xl font-black text-slate-800 dark:text-white">{overview.limits.expired}</span>
                  <span className="text-[11px] text-slate-500">Muddati o&apos;tgan</span>
                </div>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex items-center gap-3">
                <Repeat size={20} className="text-sky-500" />
                <div className="flex flex-col">
                  <span className="text-xl font-black text-slate-800 dark:text-white">{overview.limits.renewable}</span>
                  <span className="text-[11px] text-slate-500">Yangilanadigan</span>
                </div>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex items-center gap-3">
                <Layers size={20} className="text-violet-500" />
                <div className="flex flex-col">
                  <span className="text-xl font-black text-slate-800 dark:text-white">{overview.limits.total}</span>
                  <span className="text-[11px] text-slate-500">Jami limit</span>
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-2">
              <span className="text-xs font-bold text-slate-500 flex items-center gap-1.5">
                <ShieldAlert size={14} className="text-amber-500" /> Tugash arafasidagi limitlar (≤ 1 qoldi)
              </span>
              {overview.near_limit.length === 0 ? (
                <span className="text-xs text-slate-400">Hozircha bunday limitlar yo&apos;q.</span>
              ) : (
                <div className="overflow-x-auto rounded-xl border border-slate-100 dark:border-white/5">
                  <table className="w-full text-sm text-left">
                    <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
                      <tr>
                        <th className="px-4 py-2.5">Foydalanuvchi</th>
                        <th className="px-4 py-2.5">Limit</th>
                        <th className="px-4 py-2.5 text-center">Ishlatildi</th>
                        <th className="px-4 py-2.5 text-center">Qoldi</th>
                        <th className="px-4 py-2.5 text-center">Ishlatilish</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-50 dark:divide-white/5">
                      {overview.near_limit.map((n) => (
                        <tr key={`${n.user_id}-${n.name}-${n.quantity}`}>
                          <td className="px-4 py-2.5">
                            <div className="flex flex-col">
                              <span className="font-semibold text-slate-800 dark:text-white flex items-center gap-1.5">
                                {n.full_name}
                                {n.auto_renew && (
                                  <span className="px-1.5 py-0.5 rounded-full text-[9px] font-bold bg-sky-50 dark:bg-sky-500/10 text-sky-600">Auto</span>
                                )}
                              </span>
                              <span className="text-[11px] text-slate-400">@{n.username}</span>
                            </div>
                          </td>
                          <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">{n.name || '—'}</td>
                          <td className="px-4 py-2.5 text-center font-mono text-slate-600 dark:text-slate-300">{n.used}/{n.quantity}</td>
                          <td className="px-4 py-2.5 text-center">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              n.remaining === 0
                                ? 'bg-rose-50 dark:bg-rose-500/10 text-rose-600'
                                : 'bg-amber-50 dark:bg-amber-500/10 text-amber-600'
                            }`}>
                              {n.remaining}
                            </span>
                          </td>
                          <td className="px-4 py-2.5">
                            <div className="flex items-center gap-2">
                              <div className="flex-1 h-1.5 rounded-full bg-slate-100 dark:bg-white/10 overflow-hidden min-w-[60px]">
                                <div
                                  className={`h-full rounded-full ${n.usage_percent >= 100 ? 'bg-rose-500' : n.usage_percent >= 80 ? 'bg-amber-500' : 'bg-emerald-500'}`}
                                  style={{ width: `${Math.min(n.usage_percent, 100)}%` }}
                                />
                              </div>
                              <span className="text-[10px] font-bold text-slate-500 w-8 text-right">{n.usage_percent}%</span>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Eng ko'p ishlatilgan limitlar (top consumers) */}
            {overview.top_consumers.length > 0 && (
              <div className="flex flex-col gap-2">
                <span className="text-xs font-bold text-slate-500 flex items-center gap-1.5">
                  <TrendingUp size={14} className="text-emerald-500" /> Eng ko&apos;p ishlatilgan limitlar
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
                  {overview.top_consumers.map((t, i) => (
                    <div key={`${t.user_id}-${i}`} className="rounded-xl border border-slate-100 dark:border-white/5 p-3 flex flex-col gap-1.5">
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-xs font-bold text-slate-700 dark:text-slate-200 truncate">@{t.username}</span>
                        <span className="text-[10px] font-black text-violet-600">{t.usage_percent}%</span>
                      </div>
                      <span className="text-[10px] text-slate-400 truncate" title={t.name}>{t.name || '—'}</span>
                      <div className="h-1.5 rounded-full bg-slate-100 dark:bg-white/10 overflow-hidden">
                        <div className="h-full rounded-full bg-violet-500" style={{ width: `${Math.min(t.usage_percent, 100)}%` }} />
                      </div>
                      <span className="text-[10px] text-slate-500 font-mono">{t.used}/{t.quantity}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Limit hodisalari jurnali */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <Activity size={18} className="text-violet-500" /> Limit hodisalari jurnali
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={logKind}
              onChange={(e) => setLogKind(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-xs font-bold text-slate-600 dark:text-slate-300 outline-none"
            >
              <option value="">Barcha turlar</option>
              <option value="listing">E&apos;lon</option>
              <option value="material">Mahsulot</option>
              <option value="limit">Limit</option>
            </select>
            <select
              value={logAction}
              onChange={(e) => setLogAction(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-xs font-bold text-slate-600 dark:text-slate-300 outline-none"
            >
              <option value="">Barcha amallar</option>
              <option value="allowed">Ruxsat berildi</option>
              <option value="credit_used">Limit ishlatildi</option>
              <option value="blocked">Bloklandi</option>
              <option value="credits_added">Limit qo&apos;shildi</option>
              <option value="credits_revoked">Limit bekor qilindi</option>
              <option value="limit_expired">Muddati o&apos;tdi</option>
              <option value="limit_renewed">Avtomatik yangilandi</option>
              <option value="adjusted">O&apos;zgartirildi</option>
            </select>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-100 dark:border-white/5">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
              <tr>
                <th className="px-4 py-2.5">Vaqt</th>
                <th className="px-4 py-2.5">Foydalanuvchi</th>
                <th className="px-4 py-2.5">Tur</th>
                <th className="px-4 py-2.5">Amal</th>
                <th className="px-4 py-2.5 text-center">Holat</th>
                <th className="px-4 py-2.5">Izoh</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50 dark:divide-white/5">
              {logs.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">Jurnal yozuvlari topilmadi.</td></tr>
              ) : logs.map((l) => (
                <tr key={l.id} className="hover:bg-slate-50 dark:hover:bg-white/[0.02]">
                  <td className="px-4 py-2.5 text-[11px] text-slate-500 whitespace-nowrap">{l.created_at}</td>
                  <td className="px-4 py-2.5 font-semibold text-slate-700 dark:text-slate-200">@{l.username}</td>
                  <td className="px-4 py-2.5 text-slate-500 text-xs">{l.kind}</td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${actionColor(l.action)}`}>
                      {l.action_display}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-center font-mono text-xs text-slate-500">
                    {l.used != null && l.limit ? `${l.used}/${l.limit}` : '—'}
                  </td>
                  <td className="px-4 py-2.5 text-slate-500 text-xs max-w-[280px] truncate" title={l.detail}>{l.detail || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Foydalanuvchi limitlari (qo'lda berish / bekor qilish) */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <Users size={18} className="text-violet-500" /> Foydalanuvchi limitlari
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={ulQuery}
              onChange={(e) => setUlQuery(e.target.value)}
              placeholder="Foydalanuvchini qidirish..."
              className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-xs text-slate-600 dark:text-slate-300 outline-none w-52"
            />
            <label className="flex items-center gap-1.5 text-xs font-bold text-slate-500 cursor-pointer">
              <input type="checkbox" checked={ulActiveOnly} onChange={(e) => setUlActiveOnly(e.target.checked)} className="w-4 h-4 accent-violet-600" />
              Faqat faol
            </label>
          </div>
        </div>

        {/* Qo'lda limit berish */}
        <div className="rounded-2xl border border-violet-200 dark:border-violet-500/20 bg-violet-50/60 dark:bg-violet-500/5 p-4 flex flex-col gap-3">
          <span className="text-xs font-bold text-slate-600 dark:text-slate-300">Foydalanuvchiga qo&apos;lda limit berish (to&apos;lovsiz)</span>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-[11px] font-bold text-slate-500">Foydalanuvchi</span>
              <select
                value={grantForm.user_id}
                onChange={(e) => setGrantForm({ ...grantForm, user_id: e.target.value })}
                className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm"
              >
                <option value="">— Tanlang —</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.first_name || u.last_name ? `${u.first_name} ${u.last_name}` : u.username} (@{u.username}) — {u.profession_display}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-[11px] font-bold text-slate-500">Limit nomi</span>
              <input
                value={grantForm.name}
                onChange={(e) => setGrantForm({ ...grantForm, name: e.target.value })}
                placeholder="Maxsus limit"
                className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-[11px] font-bold text-slate-500">Joy soni (0 = cheksiz)</span>
              <input type="number" min={0} value={grantForm.quantity}
                onChange={(e) => setGrantForm({ ...grantForm, quantity: Number(e.target.value) })}
                className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-[11px] font-bold text-slate-500">Muddat (kun, 0 = muddatsiz)</span>
              <input type="number" min={0} value={grantForm.duration_days}
                onChange={(e) => setGrantForm({ ...grantForm, duration_days: Number(e.target.value) })}
                className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-[11px] font-bold text-slate-500">Izoh (ixtiyoriy)</span>
              <input
                value={grantForm.note}
                onChange={(e) => setGrantForm({ ...grantForm, note: e.target.value })}
                placeholder="Masalan: aksiya doirasida"
                className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">
              <input type="checkbox" checked={grantForm.auto_renew}
                onChange={(e) => setGrantForm({ ...grantForm, auto_renew: e.target.checked })}
                className="w-4 h-4 accent-violet-600" /> Avtomatik yangilansin
            </label>
            {grantForm.auto_renew && (
              <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">
                <span className="text-[11px] font-bold text-slate-500">Yangilanish davri (kun)</span>
                <input type="number" min={1} value={grantForm.period_days}
                  onChange={(e) => setGrantForm({ ...grantForm, period_days: Number(e.target.value) })}
                  className="w-24 px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
            )}
          </div>
          <button
            onClick={grantLimit}
            disabled={granting || !grantForm.user_id}
            className="self-start inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold disabled:opacity-50"
          >
            <Plus size={13} /> {granting ? 'Berilmoqda...' : 'Limit berish'}
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
              <tr>
                <th className="px-4 py-2.5">Foydalanuvchi</th>
                <th className="px-4 py-2.5">Limit</th>
                <th className="px-4 py-2.5">Manba</th>
                <th className="px-4 py-2.5 text-center">Ishlatildi</th>
                <th className="px-4 py-2.5 text-center">Qoldi</th>
                <th className="px-4 py-2.5 text-center">Muddat</th>
                <th className="px-4 py-2.5 text-center">Yangilanish</th>
                <th className="px-4 py-2.5 text-center">Holat</th>
                <th className="px-4 py-2.5 text-right">Amallar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50 dark:divide-white/5">
              {userLimits.length === 0 ? (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-400">Limitlar topilmadi.</td></tr>
              ) : userLimits.map((ul) => {
                const isEditing = editingLimit?.id === ul.id;
                const row = isEditing ? editingLimit! : ul;
                const inputCls = 'px-2 py-1 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm';
                return (
                <tr key={ul.id} className="hover:bg-slate-50 dark:hover:bg-white/[0.02]">
                  <td className="px-4 py-2.5">
                    <div className="flex flex-col">
                      <span className="font-semibold text-slate-800 dark:text-white">{ul.full_name}</span>
                      <span className="text-[11px] text-slate-400">@{ul.username}</span>
                    </div>
                  </td>
                  <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">
                    {isEditing ? (
                      <input value={row.name}
                        onChange={(e) => setEditingLimit({ ...row, name: e.target.value })}
                        className={`${inputCls} w-32`} />
                    ) : (ul.name || '—')}
                  </td>
                  <td className="px-4 py-2.5">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 dark:bg-white/5 text-slate-500 whitespace-nowrap">
                      {ul.source_display}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-center font-mono text-slate-600 dark:text-slate-300">
                    {isEditing ? (
                      <div className="flex items-center justify-center gap-1">
                        <input type="number" min={0} value={row.used}
                          onChange={(e) => setEditingLimit({ ...row, used: Number(e.target.value) })}
                          className={`${inputCls} w-16`} />
                        <span className="text-slate-400">/</span>
                        <input type="number" min={0} value={row.quantity}
                          onChange={(e) => setEditingLimit({ ...row, quantity: Number(e.target.value) })}
                          className={`${inputCls} w-16`} />
                      </div>
                    ) : (
                      ul.quantity === 0 ? `${ul.used} / ∞` : `${ul.used}/${ul.quantity}`
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-center font-mono text-slate-600 dark:text-slate-300">
                    {ul.quantity === 0 ? '∞' : ul.remaining}
                  </td>
                  <td className="px-4 py-2.5 text-center text-[11px] text-slate-500">
                    {ul.expires_at
                      ? `${String(ul.expires_at).substring(0, 10)}${ul.days_left != null ? ` (${ul.days_left} kun)` : ''}`
                      : 'Muddatsiz'}
                  </td>
                  <td className="px-4 py-2.5 text-center">
                    {isEditing ? (
                      <div className="flex flex-col items-center gap-1">
                        <label className="flex items-center gap-1 text-[10px] font-semibold text-slate-500">
                          <input type="checkbox" checked={row.auto_renew}
                            onChange={(e) => setEditingLimit({ ...row, auto_renew: e.target.checked })}
                            className="w-3.5 h-3.5 accent-sky-600" /> Auto
                        </label>
                        {row.auto_renew && (
                          <input type="number" min={1} value={row.period_days}
                            onChange={(e) => setEditingLimit({ ...row, period_days: Number(e.target.value) })}
                            className={`${inputCls} w-16`} />
                        )}
                      </div>
                    ) : ul.auto_renew ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-sky-50 dark:bg-sky-500/10 text-sky-600">
                        <Repeat size={10} /> {ul.period_days} kun
                      </span>
                    ) : (
                      <span className="text-xs text-slate-300 dark:text-slate-600">—</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-center">
                    {isEditing ? (
                      <label className="flex items-center gap-1 justify-center text-[10px] font-semibold text-slate-500">
                        <input type="checkbox" checked={row.is_active}
                          onChange={(e) => setEditingLimit({ ...row, is_active: e.target.checked })}
                          className="w-4 h-4 accent-violet-600" /> Faol
                      </label>
                    ) : ul.is_valid ? (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600">Faol</span>
                    ) : ul.is_expired ? (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 dark:bg-amber-500/10 text-amber-600">Muddati o&apos;tgan</span>
                    ) : (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 dark:bg-white/5 text-slate-500">Nofaol</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    {isEditing ? (
                      <div className="flex items-center justify-end gap-2">
                        <button onClick={adjustLimit} disabled={savingLimit}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold disabled:opacity-50">
                          <Save size={12} /> Saqlash
                        </button>
                        <button onClick={() => setEditingLimit(null)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300 text-xs font-bold">
                          <X size={12} /> Bekor
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => setEditingLimit(ul)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-violet-50 dark:bg-violet-500/10 text-violet-600 text-xs font-bold hover:bg-violet-100"
                        >
                          <SlidersHorizontal size={12} /> Sozlash
                        </button>
                        {ul.is_active && (
                          <button
                            onClick={() => revokeLimit(ul)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-50 dark:bg-rose-500/10 text-rose-600 text-xs font-bold hover:bg-rose-100"
                          >
                            <Trash2 size={12} /> Bekor qilish
                          </button>
                        )}
                      </div>
                    )}
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Moslashuvchan limit qoidalari */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <SlidersHorizontal size={18} className="text-violet-500" /> Moslashuvchan limit qoidalari
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={ruleTypeFilter}
              onChange={(e) => setRuleTypeFilter(e.target.value)}
              className="px-3 py-2 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-white/5 text-xs font-bold text-slate-600 dark:text-slate-300 outline-none"
            >
              <option value="">Barcha turlar</option>
              {RULE_TYPE_OPTIONS.map((t) => (
                <option key={t.value} value={t.value}>{t.label}</option>
              ))}
            </select>
            <button
              onClick={() => { setRuleForm({ ...EMPTY_RULE }); setEditingRuleId(null); setShowRuleForm(true); }}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-xs font-bold"
            >
              <Plus size={14} /> Yangi qoida
            </button>
          </div>
        </div>
        <p className="text-xs text-slate-500 -mt-2">
          Qoidalar limitlarni turli stsenariylarda avtomatik boshqaradi: <b>avtomatik berish</b> (guruhga birinchi
          kirishda limit), <b>ogohlantirish chegarasi</b> (foydalanish belgilangan foizga yetganda xabar),{' '}
          <b>avtomatik yangilash</b> (vaqt asosidagi limitlar uchun davr) va <b>maksimal miqdor chegarasi</b>{' '}
          (qo&apos;lda berishda ham qo&apos;llanadi). Yuqoriroq <b>priority</b> egasi ustuvor qo&apos;llaniladi.
        </p>

        {/* Qoida formasi */}
        {showRuleForm && (
          <div className="rounded-2xl border border-violet-200 dark:border-violet-500/20 bg-violet-50/60 dark:bg-violet-500/5 p-4 flex flex-col gap-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Qoida nomi</span>
                <input value={ruleForm.name}
                  onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })}
                  placeholder="Masalan: 80% ogohlantirish"
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Qoida turi</span>
                <select value={ruleForm.rule_type}
                  onChange={(e) => setRuleForm({ ...ruleForm, rule_type: e.target.value as LimitRule['rule_type'] })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                  {RULE_TYPE_OPTIONS.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Guruh (rol)</span>
                <select value={ruleForm.group}
                  onChange={(e) => setRuleForm({ ...ruleForm, group: e.target.value })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                  {RULE_GROUP_OPTIONS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Kontent turi</span>
                <select value={ruleForm.kind}
                  onChange={(e) => setRuleForm({ ...ruleForm, kind: e.target.value as LimitRule['kind'] })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                  {RULE_KIND_OPTIONS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
                </select>
              </label>

              {ruleForm.rule_type === 'threshold' && (
                <>
                  <label className="flex flex-col gap-1">
                    <span className="text-[11px] font-bold text-slate-500">Chegara (foiz, 1-100)</span>
                    <input type="number" min={1} max={100} value={ruleForm.threshold_percent}
                      onChange={(e) => setRuleForm({ ...ruleForm, threshold_percent: Number(e.target.value) })}
                      className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span className="text-[11px] font-bold text-slate-500">Muhimlik darajasi</span>
                    <select value={ruleForm.severity}
                      onChange={(e) => setRuleForm({ ...ruleForm, severity: e.target.value as LimitRule['severity'] })}
                      className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                      {RULE_SEVERITY_OPTIONS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                    </select>
                  </label>
                </>
              )}

              {(ruleForm.rule_type === 'auto_grant' || ruleForm.rule_type === 'max_quantity') && (
                <label className="flex flex-col gap-1">
                  <span className="text-[11px] font-bold text-slate-500">
                    {ruleForm.rule_type === 'max_quantity' ? 'Maksimal miqdor (0 = cheklovsiz)' : 'Joy soni (0 = cheksiz)'}
                  </span>
                  <input type="number" min={0} value={ruleForm.quantity}
                    onChange={(e) => setRuleForm({ ...ruleForm, quantity: Number(e.target.value) })}
                    className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                </label>
              )}

              {(ruleForm.rule_type === 'auto_grant' || ruleForm.rule_type === 'auto_renew') && (
                <label className="flex flex-col gap-1">
                  <span className="text-[11px] font-bold text-slate-500">Davr (kun, 0 = davrsiz)</span>
                  <input type="number" min={0} value={ruleForm.period_days}
                    onChange={(e) => setRuleForm({ ...ruleForm, period_days: Number(e.target.value) })}
                    className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                </label>
              )}

              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Priority (yuqoriroq — muhimroq)</span>
                <input type="number" value={ruleForm.priority}
                  onChange={(e) => setRuleForm({ ...ruleForm, priority: Number(e.target.value) })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
            </div>
            <div className="flex items-center gap-3 flex-wrap">
              {(ruleForm.rule_type === 'auto_grant' || ruleForm.rule_type === 'auto_renew') && (
                <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">
                  <input type="checkbox" checked={ruleForm.auto_renew}
                    onChange={(e) => setRuleForm({ ...ruleForm, auto_renew: e.target.checked })}
                    className="w-4 h-4 accent-violet-600" /> Avtomatik yangilansin
                </label>
              )}
              <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">
                <input type="checkbox" checked={ruleForm.is_active}
                  onChange={(e) => setRuleForm({ ...ruleForm, is_active: e.target.checked })}
                  className="w-4 h-4 accent-violet-600" /> Faol
              </label>
              <button onClick={submitRule} disabled={savingRule || !ruleForm.name.trim()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold disabled:opacity-50">
                <Save size={13} /> {savingRule ? 'Saqlanmoqda...' : editingRuleId != null ? 'Yangilash' : "Qo'shish"}
              </button>
              <button onClick={() => { setShowRuleForm(false); setRuleForm({ ...EMPTY_RULE }); setEditingRuleId(null); }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300 text-xs font-bold">
                <X size={13} /> Bekor qilish
              </button>
            </div>
          </div>
        )}

        {/* Qoidalar ro'yxati */}
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
              <tr>
                <th className="px-4 py-3">Nomi</th>
                <th className="px-4 py-3">Turi</th>
                <th className="px-4 py-3">Guruh</th>
                <th className="px-4 py-3">Kontent</th>
                <th className="px-4 py-3">Qiymat</th>
                <th className="px-4 py-3 text-center">Priority</th>
                <th className="px-4 py-3 text-center">Holat</th>
                <th className="px-4 py-3 text-right">Amallar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50 dark:divide-white/5">
              {rules.length === 0 ? (
                <tr><td colSpan={8} className="px-4 py-10 text-center text-slate-400">Qoidalar topilmadi.</td></tr>
              ) : rules.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50 dark:hover:bg-white/[0.02]">
                  <td className="px-4 py-3 font-semibold text-slate-800 dark:text-white">{r.name}</td>
                  <td className="px-4 py-3">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-violet-50 dark:bg-violet-500/10 text-violet-600">
                      {r.rule_type_display}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-600 dark:text-slate-300">{r.group_display}</td>
                  <td className="px-4 py-3 text-slate-500 text-xs">{r.kind_display}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-600 dark:text-slate-300">
                    {r.rule_type === 'threshold'
                      ? `≥ ${r.threshold_percent}% (${r.severity_display})`
                      : r.rule_type === 'max_quantity'
                        ? (r.quantity === 0 ? 'Cheklovsiz' : `≤ ${r.quantity}`)
                        : `Miqdor ${r.quantity === 0 ? '∞' : r.quantity}${r.period_days ? ` · ${r.period_days} kun` : ''}`}
                  </td>
                  <td className="px-4 py-3 text-center font-mono text-slate-500">{r.priority}</td>
                  <td className="px-4 py-3 text-center">
                    {r.is_active ? (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600">Faol</span>
                    ) : (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 dark:bg-white/5 text-slate-500">Nofaol</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button onClick={() => editRule(r)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-violet-50 dark:bg-violet-500/10 text-violet-600 text-xs font-bold hover:bg-violet-100">
                        <Pencil size={12} /> Tahrirlash
                      </button>
                      <button onClick={() => deleteRule(r)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-50 dark:bg-rose-500/10 text-rose-600 text-xs font-bold hover:bg-rose-100">
                        <Trash2 size={12} /> O&apos;chirish
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Limit paketlari */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex items-center justify-between gap-3">
          <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <Layers size={18} className="text-violet-500" /> Limit paketlari (guruh bo&apos;yicha)
          </h2>
          <button
            onClick={() => {
              setPlanForm({ ...EMPTY_PLAN, group: 'customer' });
              setShowPlanForm(true);
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-xs font-bold"
          >
            <Plus size={14} /> Yangi paket
          </button>
        </div>
        <p className="text-xs text-slate-500 -mt-2">
          Har bir paket ma&apos;lum <b>foydalanuvchi turi (guruh)</b> va <b>limit turiga</b> mo&apos;ljallanadi.
          Usta va arxitektor xizmatlari uchun <b>vaqt asosida</b> (kunlik/oylik/yillik muddat), uy va qurilish
          materiallari uchun <b>e&apos;lonlar soni asosida</b> (muddatsiz) bo&apos;ladi. Bir guruhga turli limit
          turlari va muddatlar uchun alohida paket va <b>alohida narx</b> qo&apos;shish mumkin.
          <b>Standart</b> belgilangan paket foydalanuvchi birinchi kirishida avtomatik beriladi.
        </p>

        {/* Yangi paket formasi */}
        {showPlanForm && (
          <div className="rounded-2xl border border-violet-200 dark:border-violet-500/20 bg-violet-50/60 dark:bg-violet-500/5 p-4 flex flex-col gap-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Guruh</span>
                <select value={planForm.group}
                  onChange={(e) => {
                    const group = e.target.value;
                    setPlanForm({ ...planForm, group, kind: GROUP_DEFAULT_KIND[group] ?? 'listing' });
                  }}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                  {GROUP_OPTIONS.map((g) => (
                    <option key={g.value} value={g.value}>{g.label}</option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Limit turi (kontent)</span>
                <select value={planForm.kind}
                  onChange={(e) => {
                    const kind = e.target.value;
                    const isTime = kindPlanType(kind) === 'time';
                    setPlanForm({
                      ...planForm, kind,
                      duration_days: isTime ? (planForm.duration_days || 30) : 0,
                    });
                  }}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                  {KIND_OPTIONS.map((k) => (
                    <option key={k.value} value={k.value}>{k.label}</option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Paket nomi</span>
                <input value={planForm.name}
                  onChange={(e) => setPlanForm({ ...planForm, name: e.target.value })}
                  placeholder={planFormType === 'time' ? '1 oylik usta' : '10 ta e\'lon'}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Limit mezoni (vaqt oralig&apos;i)</span>
                <select value={planForm.period_days}
                  onChange={(e) => {
                    const period_days = Number(e.target.value);
                    setPlanForm({
                      ...planForm, period_days,
                      duration_days: period_days
                        ? period_days
                        : (planFormType === 'time' ? (planForm.duration_days || 30) : 0),
                    });
                  }}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                  {PERIOD_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">
                  {planForm.period_days
                    ? 'Bir davrdagi amal soni (0 = cheksiz)'
                    : planFormType === 'time'
                      ? 'Joy soni (0 = muddat ichida cheksiz)'
                      : "E'lon/mahsulot soni (0 = cheksiz)"}
                </span>
                <input type="number" min={0} value={planForm.quantity}
                  onChange={(e) => setPlanForm({ ...planForm, quantity: Number(e.target.value) })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
              {planFormType === 'time' && !planForm.period_days && (
                <label className="flex flex-col gap-1">
                  <span className="text-[11px] font-bold text-slate-500">Muddat (kun)</span>
                  <input type="number" min={1} value={planForm.duration_days}
                    onChange={(e) => setPlanForm({ ...planForm, duration_days: Number(e.target.value) })}
                    className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                </label>
              )}
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Narx (so&apos;m)</span>
                <input type="number" min={0} step="1000" value={planForm.price}
                  onChange={(e) => setPlanForm({ ...planForm, price: e.target.value })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Tartib raqami</span>
                <input type="number" value={planForm.sort_order}
                  onChange={(e) => setPlanForm({ ...planForm, sort_order: Number(e.target.value) })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
            </div>
            <div className="flex items-center gap-3 flex-wrap">
              <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">
                <input type="checkbox" checked={planForm.is_active}
                  onChange={(e) => setPlanForm({ ...planForm, is_active: e.target.checked })}
                  className="w-4 h-4 accent-violet-600" /> Faol
              </label>
              <label className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">
                <input type="checkbox" checked={planForm.is_default}
                  onChange={(e) => setPlanForm({ ...planForm, is_default: e.target.checked })}
                  className="w-4 h-4 accent-violet-600" /> Standart (birinchi kirishda avtomatik beriladi)
              </label>
              <button onClick={createPlan} disabled={creatingPlan || !planForm.name.trim()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold disabled:opacity-50">
                <Save size={13} /> {creatingPlan ? 'Saqlanmoqda...' : "Qo'shish"}
              </button>
              <button onClick={() => { setShowPlanForm(false); setPlanForm({ ...EMPTY_PLAN }); }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300 text-xs font-bold">
                <X size={13} /> Bekor qilish
              </button>
            </div>
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
              <tr>
                <th className="px-4 py-3">Paket</th>
                <th className="px-4 py-3">Guruh</th>
                <th className="px-4 py-3">Limit turi</th>
                <th className="px-4 py-3">Turi</th>
                <th className="px-4 py-3">Joy soni</th>
                <th className="px-4 py-3">Muddat</th>
                <th className="px-4 py-3">Davr</th>
                <th className="px-4 py-3">Narx</th>
                <th className="px-4 py-3 text-center">Holat</th>
                <th className="px-4 py-3 text-right">Amallar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50 dark:divide-white/5">
              {plans.length === 0 ? (
                <tr><td colSpan={10} className="px-4 py-10 text-center text-slate-400">Limit paketlari topilmadi.</td></tr>
              ) : plans.map((p) => {
                const isEditing = editingPlan?.id === p.id;
                const row = isEditing ? editingPlan! : p;
                const isTime = kindPlanType(isEditing ? editingPlan!.kind : p.kind) === 'time';
                return (
                  <tr key={p.id} className="hover:bg-slate-50 dark:hover:bg-white/[0.02]">
                    <td className="px-4 py-3 font-semibold text-slate-800 dark:text-white">
                      {isEditing ? (
                        <input value={row.name}
                          onChange={(e) => setEditingPlan({ ...row, name: e.target.value })}
                          className="w-40 px-2 py-1 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                      ) : (
                        <span className="inline-flex items-center gap-2">
                          {p.name}
                          {p.is_default && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-violet-100 dark:bg-violet-500/15 text-violet-600">Standart</span>
                          )}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
                        <Users size={13} className="text-slate-400" /> {p.group_display}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {isEditing ? (
                        <select value={row.kind}
                          onChange={(e) => {
                            const kind = e.target.value;
                            setEditingPlan({
                              ...row, kind,
                              duration_days: kindPlanType(kind) === 'time'
                                ? (row.duration_days || 30) : 0,
                            });
                          }}
                          className="px-2 py-1 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                          {KIND_OPTIONS.map((k) => (
                            <option key={k.value} value={k.value}>{k.label}</option>
                          ))}
                        </select>
                      ) : (
                        <span className={p.kind === 'service'
                          ? 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-violet-50 dark:bg-violet-500/10 text-violet-600'
                          : p.kind === 'material'
                            ? 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-cyan-50 dark:bg-cyan-500/10 text-cyan-600'
                            : 'px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-50 dark:bg-blue-500/10 text-blue-600'}>
                          {p.kind_display}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        isTime
                          ? 'bg-sky-50 dark:bg-sky-500/10 text-sky-600'
                          : 'bg-amber-50 dark:bg-amber-500/10 text-amber-600'
                      }`}>
                        {isTime ? 'Vaqt asosida' : "E'lonlar soni"}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {isEditing ? (
                        <input type="number" min={0} value={row.quantity}
                          onChange={(e) => setEditingPlan({ ...row, quantity: Number(e.target.value) })}
                          className="w-20 px-2 py-1 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                      ) : (
                        <span className="font-mono">{p.quantity === 0 ? 'Cheksiz' : p.quantity}</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {isEditing ? (
                        row.period_days ? (
                          <span className="text-slate-400 text-xs">Har davrda yangilanadi</span>
                        ) : isTime ? (
                          <input type="number" min={1} value={row.duration_days}
                            onChange={(e) => setEditingPlan({ ...row, duration_days: Number(e.target.value) })}
                            className="w-20 px-2 py-1 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                        ) : <span className="text-slate-400 text-xs">Muddatsiz</span>
                      ) : p.duration_label}
                    </td>
                    <td className="px-4 py-3">
                      {isEditing ? (
                        <select value={row.period_days}
                          onChange={(e) => {
                            const period_days = Number(e.target.value);
                            setEditingPlan({
                              ...row, period_days,
                              duration_days: period_days
                                ? period_days
                                : (kindPlanType(row.kind) === 'time' ? (row.duration_days || 30) : 0),
                            });
                          }}
                          className="px-2 py-1 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
                          {PERIOD_OPTIONS.map((o) => (
                            <option key={o.value} value={o.value}>{o.label}</option>
                          ))}
                        </select>
                      ) : p.is_recurring ? (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-50 dark:bg-indigo-500/10 text-indigo-600">
                          <Repeat size={10} className="inline mr-1" />{p.period_label}
                        </span>
                      ) : (
                        <span className="text-slate-400 text-xs">Davrsiz</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {isEditing ? (
                        <input type="number" min={0} step="1000" value={row.price}
                          onChange={(e) => setEditingPlan({ ...row, price: e.target.value })}
                          className="w-28 px-2 py-1 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
                      ) : (
                        <span className="font-mono">{Number(p.price).toLocaleString()} UZS</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {isEditing ? (
                        <div className="flex flex-col items-center gap-1">
                          <label className="flex items-center gap-1 text-[10px] font-semibold text-slate-500">
                            <input type="checkbox" checked={row.is_active}
                              onChange={(e) => setEditingPlan({ ...row, is_active: e.target.checked })}
                              className="w-4 h-4 accent-violet-600" /> Faol
                          </label>
                          <label className="flex items-center gap-1 text-[10px] font-semibold text-slate-500">
                            <input type="checkbox" checked={row.is_default}
                              onChange={(e) => setEditingPlan({ ...row, is_default: e.target.checked })}
                              className="w-4 h-4 accent-violet-600" /> Standart
                          </label>
                        </div>
                      ) : p.is_active ? (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600">Faol</span>
                      ) : (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 dark:bg-white/5 text-slate-500">O&apos;chirilgan</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {isEditing ? (
                        <div className="flex items-center justify-end gap-2">
                          <button onClick={savePlan} disabled={savingPlan}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold disabled:opacity-50">
                            <Save size={12} /> Saqlash
                          </button>
                          <button onClick={() => setEditingPlan(null)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300 text-xs font-bold">
                            <X size={12} /> Bekor
                          </button>
                        </div>
                      ) : (
                        <div className="flex items-center justify-end gap-2">
                          <button onClick={() => setEditingPlan(p)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-violet-50 dark:bg-violet-500/10 text-violet-600 text-xs font-bold hover:bg-violet-100">
                            <Pencil size={12} /> Tahrirlash
                          </button>
                          <button onClick={() => deletePlan(p)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-50 dark:bg-rose-500/10 text-rose-600 text-xs font-bold hover:bg-rose-100">
                            <Trash2 size={12} /> O&apos;chirish
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* To'lov usullari */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex items-center justify-between gap-3">
          <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <CreditCard size={18} className="text-violet-500" /> To&apos;lov usullari
          </h2>
          <button
            onClick={() => { setMethodForm(EMPTY_METHOD); setShowMethodForm(true); }}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-xs font-bold"
          >
            <Plus size={14} /> Yangi usul
          </button>
        </div>
        <p className="text-xs text-slate-500 -mt-2">
          Faol usullar foydalanuvchilarga limit paketini sotib olishda ko&apos;rsatiladi.
        </p>

        {/* Forma */}
        {showMethodForm && (
          <div className="rounded-2xl border border-violet-200 dark:border-violet-500/20 bg-violet-50/60 dark:bg-violet-500/5 p-4 flex flex-col gap-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Kod (lotin)</span>
                <input value={methodForm.code} disabled={!!methodForm.id}
                  onChange={(e) => setMethodForm({ ...methodForm, code: e.target.value })}
                  placeholder="uzum"
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm disabled:opacity-60" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Nomi</span>
                <input value={methodForm.name}
                  onChange={(e) => setMethodForm({ ...methodForm, name: e.target.value })}
                  placeholder="Uzum Bank"
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[11px] font-bold text-slate-500">Tartib raqami</span>
                <input type="number" value={methodForm.sort_order}
                  onChange={(e) => setMethodForm({ ...methodForm, sort_order: Number(e.target.value) })}
                  className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
              </label>
              <label className="flex items-center gap-2 mt-5 text-sm font-semibold text-slate-600 dark:text-slate-300">
                <input type="checkbox" checked={methodForm.is_active}
                  onChange={(e) => setMethodForm({ ...methodForm, is_active: e.target.checked })}
                  className="w-4 h-4 accent-violet-600" /> Faol
              </label>
            </div>
            <label className="flex flex-col gap-1">
              <span className="text-[11px] font-bold text-slate-500">Ko&apos;rsatmalar (ixtiyoriy)</span>
              <input value={methodForm.instructions}
                onChange={(e) => setMethodForm({ ...methodForm, instructions: e.target.value })}
                placeholder="To'lovni qanday amalga oshirish haqida qisqa izoh"
                className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
            </label>
            <div className="flex items-center gap-2">
              <button onClick={submitMethod} disabled={savingMethod}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold disabled:opacity-50">
                <Save size={13} /> {savingMethod ? 'Saqlanmoqda...' : 'Saqlash'}
              </button>
              <button onClick={() => { setShowMethodForm(false); setMethodForm(EMPTY_METHOD); }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300 text-xs font-bold">
                <X size={13} /> Bekor qilish
              </button>
            </div>
          </div>
        )}

        {/* Ro'yxat */}
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
              <tr>
                <th className="px-4 py-3">Kod</th>
                <th className="px-4 py-3">Nomi</th>
                <th className="px-4 py-3">Ko&apos;rsatmalar</th>
                <th className="px-4 py-3 text-center">Tartib</th>
                <th className="px-4 py-3 text-center">Holat</th>
                <th className="px-4 py-3 text-right">Amallar</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50 dark:divide-white/5">
              {methods.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-10 text-center text-slate-400">To&apos;lov usullari topilmadi.</td></tr>
              ) : methods.map((m) => (
                <tr key={m.id} className="hover:bg-slate-50 dark:hover:bg-white/[0.02]">
                  <td className="px-4 py-3 font-mono text-xs font-bold text-slate-700 dark:text-slate-300">{m.code}</td>
                  <td className="px-4 py-3 font-semibold text-slate-800 dark:text-white">{m.name}</td>
                  <td className="px-4 py-3 text-slate-500 max-w-[260px] truncate" title={m.instructions}>
                    {m.instructions || '—'}
                  </td>
                  <td className="px-4 py-3 text-center font-mono">{m.sort_order}</td>
                  <td className="px-4 py-3 text-center">
                    {m.is_active ? (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 dark:bg-emerald-500/10 text-emerald-600">Faol</span>
                    ) : (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 dark:bg-white/5 text-slate-500">Nofaol</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button
                        onClick={() => { setMethodForm({ ...m }); setShowMethodForm(true); }}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-violet-50 dark:bg-violet-500/10 text-violet-600 text-xs font-bold hover:bg-violet-100"
                      >
                        <Pencil size={12} /> Tahrirlash
                      </button>
                      <button onClick={() => deleteMethod(m)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-50 dark:bg-rose-500/10 text-rose-600 text-xs font-bold hover:bg-rose-100">
                        <Trash2 size={12} /> O&apos;chirish
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-start gap-2 text-xs text-slate-400">
          <AlertCircle size={14} className="shrink-0 mt-0.5" />
          <span>
            Payme va Kartaga o&apos;tkazma tizimda alohida ishlaydi. Bu yerga qo&apos;shilgan boshqa usullar
            foydalanuvchi to&apos;lovni amalga oshirgach admin tomonidan qo&apos;lda tasdiqlanadi.
          </span>
        </div>
      </div>

      {/* Limitlardan foydalanish hisoboti */}
      <div className="bg-white dark:bg-[#10101f] border border-slate-100 dark:border-white/5 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
            <FileText size={18} className="text-violet-500" /> Limitlardan foydalanish hisoboti
          </h2>
          <button
            onClick={downloadReportCsv}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-white text-xs font-bold"
          >
            <Download size={14} /> CSV yuklab olish
          </button>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1">
            <span className="text-[11px] font-bold text-slate-500">Guruhlash</span>
            <select value={reportGroupBy}
              onChange={(e) => setReportGroupBy(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm">
              {REPORT_GROUP_OPTIONS.map((g) => <option key={g.value} value={g.value}>{g.label}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-[11px] font-bold text-slate-500">Boshlanish sanasi</span>
            <input type="date" value={reportFrom}
              onChange={(e) => setReportFrom(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-[11px] font-bold text-slate-500">Tugash sanasi</span>
            <input type="date" value={reportTo}
              onChange={(e) => setReportTo(e.target.value)}
              className="px-3 py-2 rounded-lg border border-slate-200 dark:border-white/10 bg-white dark:bg-black/30 text-sm" />
          </label>
          <button onClick={fetchReport} disabled={reportLoading}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-xs font-bold disabled:opacity-50">
            <RefreshCw size={13} className={reportLoading ? 'animate-spin' : ''} /> Ko&apos;rsatish
          </button>
        </div>

        {reportLoading && !report ? (
          <div className="h-32 rounded-2xl bg-slate-50 dark:bg-white/5 animate-pulse" />
        ) : report ? (
          <>
            <span className="text-xs text-slate-400">
              Davr: {report.range.date_from} — {report.range.date_to}
            </span>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex flex-col">
                <span className="text-xl font-black text-slate-800 dark:text-white">{report.summary.total}</span>
                <span className="text-[11px] text-slate-500">Jami hodisa</span>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex flex-col">
                <span className="text-xl font-black text-emerald-600">{report.summary.allowed}</span>
                <span className="text-[11px] text-slate-500">Ruxsat berilgan</span>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex flex-col">
                <span className="text-xl font-black text-rose-600">{report.summary.blocked}</span>
                <span className="text-[11px] text-slate-500">Bloklangan</span>
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-white/5 p-4 flex flex-col">
                <span className="text-xl font-black text-violet-600">{report.summary.users}</span>
                <span className="text-[11px] text-slate-500">Noyob foydalanuvchi</span>
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-100 dark:border-white/5">
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-50 dark:bg-white/5 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
                  <tr>
                    <th className="px-4 py-2.5">Guruh</th>
                    {REPORT_METRICS.map((m) => (
                      <th key={m.key} className="px-4 py-2.5 text-center">{m.label}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-50 dark:divide-white/5">
                  {report.rows.length === 0 ? (
                    <tr><td colSpan={REPORT_METRICS.length + 1} className="px-4 py-8 text-center text-slate-400">Ma&apos;lumot topilmadi.</td></tr>
                  ) : report.rows.map((row, i) => (
                    <tr key={`${row.label}-${i}`} className="hover:bg-slate-50 dark:hover:bg-white/[0.02]">
                      <td className="px-4 py-2.5 font-semibold text-slate-700 dark:text-slate-200">{row.label}</td>
                      {REPORT_METRICS.map((m) => (
                        <td key={m.key} className="px-4 py-2.5 text-center font-mono text-xs text-slate-600 dark:text-slate-300">
                          {row[m.key]}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <span className="text-xs text-slate-400">Hisobot ma&apos;lumotlari mavjud emas.</span>
        )}
      </div>
    </div>
  );
}
