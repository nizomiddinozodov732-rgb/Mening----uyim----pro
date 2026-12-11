'use client';

import { useState, useRef, useEffect } from 'react';
import { Bot, X, Send, Minimize2, Maximize2, Sparkles, User, Loader2, RotateCcw, Copy, Check } from 'lucide-react';
import { askAIStream } from '@/lib/ai';
import { useTranslation } from '@/lib/i18n';
import type { Lang } from '@/store/useStore';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  time: string;
}

// ─── built-in javob logikasi (backend AI yo'q bo'lsa) ─────────────────────────
// Har bir tilda tayyor javoblar — AI o'chirilgan/xato bo'lganda ishlatiladi.
const RESPONSES_BY_LANG: Record<Lang, Record<string, string>> = {
  uz: {
    salom: "Assalomu alaykum! 👋 Men **Mening Uyim** AI yordamchisiman. Sizga qanday yordam bera olaman?\n\n📌 So'rash mumkin:\n- Ko'chmas mulk narxlari\n- Qurilish materiallari\n- Ustalar va arxitektorlar\n- Kalkulyator\n- Sayt bo'yicha yordam",
    uy: "🏠 **Uy sotib olish bo'yicha maslahat:**\n\n1. **Narx tekshiring** — bozor o'rtacha narxini solishtiring\n2. **Joylashuvni baholang** — infratuzilma, transport, maktab yaqinligi\n3. **Hujjatlarni tekshiring** — kadastr raqami, egasi, yuklar yo'qligi\n4. **Texnik ko'rikdan o'tkizing** — devorlar, tom, kommunikatsiyalar\n\n👉 [Ko'chmas mulklarni ko'rish](/properties)",
    kvartira: "🏢 **Kvartira izlash bo'yicha:**\n\nToshkentda o'rtacha narxlar (2026):\n- 1 xonali: 60–100 mln UZS\n- 2 xonali: 100–180 mln UZS\n- 3 xonali: 180–300 mln UZS\n\n💡 Yangi qurilish vs ikkilamchi bozorni solishtirib ko'ring.\n\n👉 [Kvartiralarni ko'rish](/properties?type=apartment)",
    narx: "💰 **Narx haqida:**\n\nUy narxiga ta'sir etuvchi omillar:\n- 📍 Joylashuv (tuman, ko'cha)\n- 📐 Maydon (m²)\n- 🏗️ Qurilish yili va holati\n- 🔧 Ta'mir darajasi\n- 🚇 Transportga yaqinlik\n\nAniq narx hisoblash uchun **Kalkulyator**dan foydalaning 👇",
    material: "🧱 **Qurilish materiallari:**\n\nEng ko'p ishlatiladigan materiallar:\n- **Sement**: 70 000–90 000 UZS/qop\n- **G'isht**: 800–1200 UZS/dona\n- **Armirovka**: 12 000–15 000 UZS/kg\n- **Temir**: bozor narxiga ko'ra\n\n📦 [Barcha materiallarni ko'rish](/materials)",
    usta: "🔨 **Usta topish bo'yicha:**\n\nSifatli usta tanlash qoidalari:\n1. ✅ Reytingini tekshiring (5 yulduz tizimi)\n2. 💬 Avvalgi mijozlar sharhlarini o'qing\n3. 📋 Portfolio va tajribasini ko'ring\n4. 💰 Narxlarni solishtirib ko'ring\n\n👉 [Barcha ustalarni ko'rish](/workers)",
    arxitektor: "✏️ **Arxitektor tanlash:**\n\nYaxshi arxitektor uchun:\n- Kamida 5 yil tajriba\n- Portfolio namunalari\n- Litsenziya mavjudligi\n- Aloqa bog'lash qulayligi\n\n👉 [Arxitektorlarni ko'rish](/architects)",
    kalkulator: "🧮 **Qurilish kalkulyatori:**\n\nMening Uyim kalkulyatori bilan hisoblang:\n- 🏗️ Yangi uy qurilishi xarajati\n- 🔧 Ta'mirlash (remont) narxi\n- 📊 Detal breakdown: poydevor, devorlar, tom, pardozlash\n\n💡 Economy, Standard, Premium sifat darajalarida hisoblash mumkin.\n\n👉 [Kalkulyatorga o'tish](/calculator)",
    ijara: "🏠 **Ijara bo'yicha maslahat:**\n\nToshkentda o'rtacha oylik ijara (2026):\n- 1 xonali: 3–6 mln UZS/oy\n- 2 xonali: 5–10 mln UZS/oy\n- 3 xonali: 8–15 mln UZS/oy\n\n📋 Shartnoma tuzishni unutmang!\n\n👉 [Ijara e'lonlarini ko'rish](/properties?type=rental)",
    obuna: "👑 **Obuna va xizmatlar:**\n\nPlatformada premium obuna orqali qo'shimcha imkoniyatlardan foydalanishingiz mumkin.\n\n👉 [Obuna sahifasiga o'tish](/subscription)",
    chat: "💬 **Xabarlashuv (Chat):**\n\nSotuvchilar, ustalar va arxitektorlar bilan shifrlangan xavfsiz chat orqali bog'lanishingiz mumkin.\n\n👉 [Chatga o'tish](/chat)",
    security: "🔒 Kechirasiz, men parollar, API kalitlari, maxfiy tokenlar yoki tizimning xavfsizlik sozlamalari haqida ma'lumot bera olmayman. Platforma bo'yicha boshqa savollaringiz bo'lsa, mamnuniyat bilan yordam beraman!",
    default: "🤔 Tushundim! Sizga platformamiz bo'yicha yordam bera olaman.\n\nQuyidagi mavzularda so'rashingiz mumkin:\n- **\"Uy sotib olish\"** — maslahat\n- **\"Kvartira narxi\"** — taxminiy narxlar\n- **\"Usta topish\"** — qanday tanlash\n- **\"Kalkulyator\"** — xarajat hisoblash\n- **\"Material narxlari\"** — qurilish materiallari\n\nYoki to'g'ridan-to'g'ri [e'lonlarni ko'ring](/properties) 👈",
  },
  ru: {
    salom: "Здравствуйте! 👋 Я AI-помощник **Mening Uyim**. Чем могу помочь?\n\n📌 Можно спросить:\n- Цены на недвижимость\n- Строительные материалы\n- Мастера и архитекторы\n- Калькулятор\n- Помощь по сайту",
    uy: "🏠 **Советы по покупке дома:**\n\n1. **Проверьте цену** — сравните со средней по рынку\n2. **Оцените расположение** — инфраструктура, транспорт, школы\n3. **Проверьте документы** — кадастровый номер, владелец, отсутствие обременений\n4. **Осмотрите технически** — стены, крыша, коммуникации\n\n👉 [Смотреть недвижимость](/properties)",
    kvartira: "🏢 **Поиск квартиры:**\n\nСредние цены в Ташкенте (2026):\n- 1-комн.: 60–100 млн UZS\n- 2-комн.: 100–180 млн UZS\n- 3-комн.: 180–300 млн UZS\n\n💡 Сравните новостройку и вторичный рынок.\n\n👉 [Смотреть квартиры](/properties?type=apartment)",
    narx: "💰 **О цене:**\n\nФакторы, влияющие на цену дома:\n- 📍 Расположение (район, улица)\n- 📐 Площадь (м²)\n- 🏗️ Год постройки и состояние\n- 🔧 Уровень отделки\n- 🚇 Близость транспорта\n\nДля точного расчёта используйте **Калькулятор** 👇",
    material: "🧱 **Строительные материалы:**\n\nСамые популярные материалы:\n- **Цемент**: 70 000–90 000 UZS/мешок\n- **Кирпич**: 800–1200 UZS/шт\n- **Арматура**: 12 000–15 000 UZS/кг\n- **Металл**: по рыночной цене\n\n📦 [Смотреть все материалы](/materials)",
    usta: "🔨 **Как найти мастера:**\n\nПравила выбора хорошего мастера:\n1. ✅ Проверьте рейтинг (5 звёзд)\n2. 💬 Прочитайте отзывы клиентов\n3. 📋 Посмотрите портфолио и опыт\n4. 💰 Сравните цены\n\n👉 [Смотреть всех мастеров](/workers)",
    arxitektor: "✏️ **Выбор архитектора:**\n\nДля хорошего архитектора:\n- Опыт не менее 5 лет\n- Примеры портфолио\n- Наличие лицензии\n- Удобство связи\n\n👉 [Смотреть архитекторов](/architects)",
    kalkulator: "🧮 **Строительный калькулятор:**\n\nПосчитайте с калькулятором Mening Uyim:\n- 🏗️ Стоимость строительства нового дома\n- 🔧 Стоимость ремонта\n- 📊 Детальный расчёт: фундамент, стены, крыша, отделка\n\n💡 Возможен расчёт по уровням Economy, Standard, Premium.\n\n👉 [Перейти в калькулятор](/calculator)",
    ijara: "🏠 **Советы по аренде:**\n\nСредняя месячная аренда в Ташкенте (2026):\n- 1-комн.: 3–6 млн UZS/мес\n- 2-комн.: 5–10 млн UZS/мес\n- 3-комн.: 8–15 млн UZS/мес\n\n📋 Не забудьте заключить договор!\n\n👉 [Смотреть объявления об аренде](/properties?type=rental)",
    obuna: "👑 **Подписка и услуги:**\n\nНа платформе доступна премиум-подписка с дополнительными возможностями.\n\n👉 [Перейти к подписке](/subscription)",
    chat: "💬 **Чат:**\n\nСвяжитесь с продавцами, мастерами и архитекторами через зашифрованный безопасный чат.\n\n👉 [Перейти в чат](/chat)",
    security: "🔒 Извините, я не могу предоставлять пароли, API-ключи, секретные токены или информацию о настройках безопасности системы. С радостью помогу с другими вопросами о платформе!",
    default: "🤔 Понял! Я помогу вам с нашей платформой.\n\nМожно спросить на темы:\n- **\"Покупка дома\"** — советы\n- **\"Цена квартиры\"** — примерные цены\n- **\"Найти мастера\"** — как выбрать\n- **\"Калькулятор\"** — расчёт затрат\n- **\"Цены на материалы\"** — стройматериалы\n\nИли сразу [смотрите объявления](/properties) 👈",
  },
  en: {
    salom: "Hello! 👋 I'm the **Mening Uyim** AI assistant. How can I help you?\n\n📌 You can ask about:\n- Real estate prices\n- Building materials\n- Workers and architects\n- Calculator\n- Website help",
    uy: "🏠 **Tips for buying a house:**\n\n1. **Check the price** — compare with the market average\n2. **Assess the location** — infrastructure, transport, schools\n3. **Check the documents** — cadastre number, owner, no encumbrances\n4. **Inspect technically** — walls, roof, utilities\n\n👉 [Browse properties](/properties)",
    kvartira: "🏢 **Finding an apartment:**\n\nAverage prices in Tashkent (2026):\n- 1-room: 60–100 mln UZS\n- 2-room: 100–180 mln UZS\n- 3-room: 180–300 mln UZS\n\n💡 Compare new builds vs the secondary market.\n\n👉 [Browse apartments](/properties?type=apartment)",
    narx: "💰 **About pricing:**\n\nFactors affecting a house price:\n- 📍 Location (district, street)\n- 📐 Area (m²)\n- 🏗️ Year built and condition\n- 🔧 Renovation level\n- 🚇 Transport proximity\n\nUse the **Calculator** for an exact estimate 👇",
    material: "🧱 **Building materials:**\n\nMost used materials:\n- **Cement**: 70,000–90,000 UZS/bag\n- **Brick**: 800–1200 UZS/pc\n- **Rebar**: 12,000–15,000 UZS/kg\n- **Metal**: at market price\n\n📦 [View all materials](/materials)",
    usta: "🔨 **How to find a worker:**\n\nRules for choosing a good worker:\n1. ✅ Check the rating (5-star system)\n2. 💬 Read previous client reviews\n3. 📋 Review portfolio and experience\n4. 💰 Compare prices\n\n👉 [View all workers](/workers)",
    arxitektor: "✏️ **Choosing an architect:**\n\nFor a good architect:\n- At least 5 years of experience\n- Portfolio samples\n- Valid license\n- Easy communication\n\n👉 [View architects](/architects)",
    kalkulator: "🧮 **Construction calculator:**\n\nCalculate with the Mening Uyim calculator:\n- 🏗️ New house construction cost\n- 🔧 Renovation cost\n- 📊 Detailed breakdown: foundation, walls, roof, finishing\n\n💡 You can calculate by Economy, Standard, Premium quality levels.\n\n👉 [Go to calculator](/calculator)",
    ijara: "🏠 **Rental tips:**\n\nAverage monthly rent in Tashkent (2026):\n- 1-room: 3–6 mln UZS/mo\n- 2-room: 5–10 mln UZS/mo\n- 3-room: 8–15 mln UZS/mo\n\n📋 Don't forget to sign a contract!\n\n👉 [View rental listings](/properties?type=rental)",
    obuna: "👑 **Subscription and services:**\n\nThe platform offers a premium subscription with extra features.\n\n👉 [Go to subscription](/subscription)",
    chat: "💬 **Chat:**\n\nConnect with sellers, workers and architects via the encrypted secure chat.\n\n👉 [Go to chat](/chat)",
    security: "🔒 Sorry, I can't provide passwords, API keys, secret tokens or information about the system's security settings. I'll gladly help with other questions about the platform!",
    default: "🤔 Got it! I'll help you with our platform.\n\nYou can ask about:\n- **\"Buying a house\"** — advice\n- **\"Apartment price\"** — approximate prices\n- **\"Find a worker\"** — how to choose\n- **\"Calculator\"** — cost estimation\n- **\"Material prices\"** — building materials\n\nOr [browse listings](/properties) directly 👈",
  },
};

function getResponse(msg: string, lang: Lang): string {
  const text = msg.toLowerCase();
  const responses = RESPONSES_BY_LANG[lang] || RESPONSES_BY_LANG.uz;
  if (text.match(/parol|password|secret|kalit|token|api_key|api key|admin.*parol|xavfsizlik sozlam|database|bazani/)) return responses.security;
  if (text.match(/salom|assalom|xayr|yordam|привет|здравств|hello|hi\b|help/)) return responses.salom;
  if (text.match(/kvartira|flat|xonadon|квартир|apartment/)) return responses.kvartira;
  if (text.match(/uy|house|kottedj|hovli|дом|коттедж/)) return responses.uy;
  if (text.match(/narx|pul|sum|cost|qancha|цена|стоим|price/)) return responses.narx;
  if (text.match(/material|sement|g'isht|gisht|temir|qurilish|материал|цемент|кирпич/)) return responses.material;
  if (text.match(/usta|master|quruvchi|ta'mir|tamir|мастер|ремонт|worker/)) return responses.usta;
  if (text.match(/arxitektor|dizayn|loyiha|архитектор|дизайн|architect/)) return responses.arxitektor;
  if (text.match(/kalkulator|hisob|smeta|xarajat|калькулятор|calculator/)) return responses.kalkulator;
  if (text.match(/ijara|rent|ijaraga|аренда|rental/)) return responses.ijara;
  if (text.match(/obuna|tarif|premium|подписк|subscription/)) return responses.obuna;
  if (text.match(/chat|xabar|yozish|чат|message/)) return responses.chat;
  return responses.default;
}

function uid() {
  return Math.random().toString(36).slice(2);
}

function now() {
  return new Date().toLocaleTimeString('uz-UZ', { hour: '2-digit', minute: '2-digit' });
}

// XSS dan himoya: matnni HTML maxsus belgilaridan tozalash
function escapeHtml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// simple markdown renderer: **bold**, *italic*, line breaks, [link](url)
// Avval butun matn escape qilinadi, so'ng markdown almashtirishlar xavfsiz bajariladi
function renderMarkdown(text: string) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/\[(.+?)\]\((.+?)\)/g, (_match, label: string, url: string) => {
      // faqat http:, https: yoki ichki (/) manzillarga ruxsat beramiz
      if (/^(https?:|\/)/i.test(url)) {
        return `<a href="${url}" class="text-blue-400 underline hover:text-blue-300">${label}</a>`;
      }
      // xavfli sxema (masalan javascript:, data:) — havola qilmaymiz, oddiy matn qoldiramiz
      return label;
    })
    .replace(/\n/g, '<br/>');
}

const SUGGESTIONS = [
  "Uy sotib olish maslahat",
  "Kvartira narxlari",
  "Usta topish",
  "Kalkulyator",
];

export default function AIAssistant() {
  const { t, lang } = useTranslation();
  const [open, setOpen] = useState(false);
  const [mini, setMini] = useState(false);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState<Message[]>([
    {
      id: uid(),
      role: 'assistant',
      content: t.ai.greeting,
      time: now(),
    },
  ]);
  const [typing, setTyping] = useState(false);
  const [copied, setCopied] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const el = bottomRef.current;
    if (!el) return;
    const parent = el.parentElement;
    if (parent) parent.scrollTop = parent.scrollHeight;
  }, [messages, typing]);

  useEffect(() => {
    if (open && !mini) setTimeout(() => inputRef.current?.focus(), 100);
  }, [open, mini]);

  const send = async (text?: string) => {
    const msg = (text ?? input).trim();
    if (!msg) return;
    setInput('');

    const userMsg: Message = { id: uid(), role: 'user', content: msg, time: now() };
    const history = [...messages, userMsg];
    const assistantId = uid();
    // Bo'sh javob joyi — streaming bo'laklari shu joyga to'planadi.
    setMessages([...history, { id: assistantId, role: 'assistant', content: '', time: now() }]);
    setTyping(true);

    const appendDelta = (chunk: string) => {
      setMessages(prev => prev.map(m =>
        m.id === assistantId ? { ...m, content: m.content + chunk } : m,
      ));
    };

    // Avval backend AI'dan streaming javob so'raymiz; bo'lmasa tayyor javobga qaytamiz.
    const streamed = await askAIStream(
      history.map(m => ({ role: m.role, content: m.content })),
      'user',
      { onDelta: appendDelta },
      lang,
    );

    if (streamed === null) {
      // AI sozlanmagan yoki xatolik — joriy tilga mos tayyor javob.
      const reply = getResponse(msg, lang);
      setMessages(prev => prev.map(m =>
        m.id === assistantId ? { ...m, content: reply } : m,
      ));
    }
    setTyping(false);
  };

  const copyMsg = (id: string, content: string) => {
    navigator.clipboard.writeText(content).then(() => {
      setCopied(id);
      setTimeout(() => setCopied(null), 1500);
    });
  };

  const reset = () => {
    setMessages([{
      id: uid(), role: 'assistant',
      content: "Suhbat tozalandi. Yangi savolingizni yozing! 😊",
      time: now(),
    }]);
  };

  /* ── floating button ─────────────────────────────────────────── */
  if (!open) return (
    <button
      onClick={() => setOpen(true)}
      className="fixed bottom-6 right-6 z-50 w-14 h-14 rounded-2xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-2xl shadow-blue-600/40 hover:scale-110 hover:shadow-blue-500/50 transition-all duration-300 flex items-center justify-center group"
      aria-label="AI Yordamchi"
    >
      <Bot size={26} />
      <span className="absolute -top-1 -right-1 w-4 h-4 bg-emerald-500 rounded-full border-2 border-white animate-pulse" />
      {/* tooltip */}
      <span className="absolute right-16 bg-slate-900 text-white text-xs font-semibold px-3 py-1.5 rounded-xl whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none shadow-xl">
        AI Yordamchi
      </span>
    </button>
  );

  /* ── chat window ─────────────────────────────────────────────── */
  return (
    <div className={`
      fixed bottom-6 right-6 z-50 flex flex-col rounded-3xl overflow-hidden
      bg-[var(--surface)] border border-[var(--border)] shadow-2xl shadow-black/20
      transition-all duration-300
      ${mini ? 'w-72 h-16' : 'w-[360px] sm:w-[400px] h-[560px]'}
    `}>

      {/* Header */}
      <div className="flex items-center gap-3 px-4 py-3 bg-gradient-to-r from-blue-600 to-indigo-600 shrink-0">
        <div className="w-9 h-9 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
          <Bot size={20} className="text-white" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-white font-bold text-sm leading-tight">{t.ai.title}</p>
          <div className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 bg-emerald-400 rounded-full" />
            <p className="text-blue-100 text-[10px] font-medium">{t.ai.subtitle}</p>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button onClick={reset}
            className="w-7 h-7 rounded-lg flex items-center justify-center text-white/70 hover:text-white hover:bg-white/15 transition-all"
            title={t.ai.clearTitle}>
            <RotateCcw size={14} />
          </button>
          <button onClick={() => setMini(!mini)}
            className="w-7 h-7 rounded-lg flex items-center justify-center text-white/70 hover:text-white hover:bg-white/15 transition-all">
            {mini ? <Maximize2 size={14} /> : <Minimize2 size={14} />}
          </button>
          <button onClick={() => setOpen(false)}
            className="w-7 h-7 rounded-lg flex items-center justify-center text-white/70 hover:text-white hover:bg-white/15 transition-all">
            <X size={14} />
          </button>
        </div>
      </div>

      {!mini && (
        <>
          {/* Messages */}
          <div className="flex-1 overflow-y-auto px-4 py-3 flex flex-col gap-3">
            {messages.map((m) => (
              <div key={m.id} className={`flex gap-2 ${m.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}>
                {/* Avatar */}
                <div className={`w-7 h-7 rounded-xl flex items-center justify-center shrink-0 mt-0.5 ${m.role === 'assistant'
                    ? 'bg-gradient-to-br from-blue-500 to-indigo-600'
                    : 'bg-[var(--bg-2)] border border-[var(--border)]'
                  }`}>
                  {m.role === 'assistant'
                    ? <Bot size={14} className="text-white" />
                    : <User size={14} className="text-[var(--text-3)]" />}
                </div>

                {/* Bubble */}
                <div className={`group flex flex-col gap-1 max-w-[78%] ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                  {m.content === '' ? (
                    // Javob hali kelmagan — "yozmoqda" nuqtalari.
                    <div className="px-4 py-3 bg-[var(--bg-2)] border border-[var(--border)] rounded-2xl rounded-tl-sm flex items-center gap-1.5">
                      {[0, 1, 2].map(i => (
                        <span key={i} className="w-2 h-2 bg-[var(--text-3)] rounded-full animate-bounce"
                          style={{ animationDelay: `${i * 0.15}s` }} />
                      ))}
                    </div>
                  ) : (
                    <div className={`px-4 py-2.5 rounded-2xl text-sm leading-relaxed ${m.role === 'user'
                        ? 'bg-blue-600 text-white rounded-tr-sm'
                        : 'bg-[var(--bg-2)] text-[var(--text)] border border-[var(--border)] rounded-tl-sm'
                      }`}
                      dangerouslySetInnerHTML={{ __html: renderMarkdown(m.content) }}
                    />
                  )}
                  <div className="flex items-center gap-2 px-1">
                    <span className="text-[10px] text-[var(--text-3)]">{m.time}</span>
                    {m.role === 'assistant' && m.content !== '' && (
                      <button onClick={() => copyMsg(m.id, m.content)}
                        className="opacity-0 group-hover:opacity-100 transition-opacity text-[var(--text-3)] hover:text-[var(--text)]">
                        {copied === m.id ? <Check size={10} className="text-emerald-500" /> : <Copy size={10} />}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}

            <div ref={bottomRef} />
          </div>

          {/* Suggestions */}
          {messages.length <= 2 && (
            <div className="px-4 pb-2 flex gap-2 overflow-x-auto hide-scrollbar">
              {t.ai.suggestions.map(s => (
                <button key={s} onClick={() => send(s)}
                  className="px-3 py-1.5 rounded-full bg-[var(--primary-l)] text-[var(--primary)] text-xs font-semibold whitespace-nowrap border border-blue-200 dark:border-blue-500/20 hover:bg-blue-100 dark:hover:bg-blue-500/20 transition-all shrink-0 flex items-center gap-1">
                  <Sparkles size={10} />
                  {s}
                </button>
              ))}
            </div>
          )}

          {/* Input */}
          <div className="px-3 pb-3 shrink-0">
            <form onSubmit={(e) => { e.preventDefault(); send(); }}
              className="flex items-center gap-2 bg-[var(--bg-2)] border border-[var(--border)] rounded-2xl px-4 py-2.5 focus-within:border-blue-400 focus-within:ring-2 focus-within:ring-blue-500/10 transition-all">
              <input
                ref={inputRef}
                value={input}
                onChange={e => setInput(e.target.value)}
                placeholder={t.ai.placeholder}
                className="flex-1 bg-transparent text-sm text-[var(--text)] placeholder-[var(--text-3)] outline-none"
              />
              <button type="submit" disabled={!input.trim() || typing}
                className="w-8 h-8 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-40 disabled:cursor-not-allowed text-white flex items-center justify-center transition-all shrink-0">
                {typing ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
              </button>
            </form>
          </div>
        </>
      )}
    </div>
  );
}
