'use client';

import { useStore, type Lang } from '@/store/useStore';

export const LANGUAGES: { code: Lang; short: string; name: string; nativeName: string }[] = [
  { code: 'uz', short: 'UZ', name: "O'zbek", nativeName: "O'zbekcha" },
  { code: 'ru', short: 'RU', name: 'Русский', nativeName: 'Русский' },
  { code: 'en', short: 'EN', name: 'English', nativeName: 'English' },
];

type TranslationDict = {
  nav: {
    home: string;
    properties: string;
    materials: string;
    workers: string;
    architects: string;
    calculator: string;
    wishlist: string;
    chat: string;
    admin: string;
    profile: string;
    login: string;
    register: string;
    logout: string;
    lightMode: string;
    darkMode: string;
    language: string;
  };
  footer: {
    freeRegister: string;
    ctaTitle: string;
    registerBtn: string;
    viewAdsBtn: string;
    brandDesc: string;
    categories: string;
    propertyTypes: string;
    management: string;
    contact: string;
    workHours: string;
    support247: string;
    rightsReserved: string;
    privacy: string;
    terms: string;
    madeWithLove: string;
    houseCottage: string;
    apartment: string;
    land: string;
    rental: string;
    wishlist: string;
    share: string;
  };
  home: {
    heroBadge: string;
    heroTitle1: string;
    heroTitle2: string;
    heroSubtitle: string;
    searchPlaceholder: string;
    allTypes: string;
    houses: string;
    apartments: string;
    lands: string;
    rentals: string;
    searchBtn: string;
    trustFree: string;
    trustVerified: string;
    trustReliable: string;
    categoriesTitle: string;
    categoriesSubtitle: string;
    featuredTitle: string;
    featuredSubtitle: string;
    viewAll: string;
    whyTitle: string;
    whySubtitle: string;
    mapTitle: string;
    mapSubtitle: string;
    newsTitle: string;
    newsSubtitle: string;
    readMore: string;
    calcCtaTitle: string;
    calcCtaDesc: string;
    calcCtaBtn: string;
    noProperties: string;
    rooms: string;
    baths: string;
    catHouseDesc: string;
    catAptDesc: string;
    catLandDesc: string;
    catRentDesc: string;
    catMatDesc: string;
    catWorkDesc: string;
    catArchDesc: string;
    catCalcDesc: string;
    why1Title: string;
    why1Desc: string;
    why2Title: string;
    why2Desc: string;
    why3Title: string;
    why3Desc: string;
    why4Title: string;
    why4Desc: string;
    why5Title: string;
    why5Desc: string;
    why6Title: string;
    why6Desc: string;
    statAds: string;
    statUsers: string;
    statWorkers: string;
    statCities: string;
  };
  ai: {
    title: string;
    subtitle: string;
    greeting: string;
    placeholder: string;
    suggestions: [string, string, string, string];
    clearTitle: string;
    errorReply: string;
  };
};

export const TRANSLATIONS: Record<Lang, TranslationDict> = {
  uz: {
    nav: {
      home: 'Bosh sahifa',
      properties: "Ko'chmas mulk",
      materials: 'Materiallar',
      workers: 'Ustalar',
      architects: 'Arxitektorlar',
      calculator: 'Kalkulyator',
      wishlist: 'Sevimlilar',
      chat: 'Xabarlar',
      admin: 'Admin',
      profile: 'Profil',
      login: 'Kirish',
      register: "Ro'yxatdan o'tish",
      logout: 'Chiqish',
      lightMode: 'Yorqin rejim',
      darkMode: "Qorong'u rejim",
      language: 'Til',
    },
    footer: {
      freeRegister: "Bepul ro'yxatdan o'ting",
      ctaTitle: "E'lon joylash, mijoz toping!",
      registerBtn: "Ro'yxatdan o'tish",
      viewAdsBtn: "E'lonlarni ko'rish",
      brandDesc: "O'zbekistonning eng yirik ko'chmas mulk va qurilish platformasi. 12 000+ e'lon, ishonchli sotuvchilar.",
      categories: 'Kategoriyalar',
      propertyTypes: 'Mulk turlari',
      management: 'Boshqaruv',
      contact: 'Aloqa',
      workHours: 'Du-Ju: 09:00–18:00',
      support247: '24/7 javob beramiz',
      rightsReserved: 'Barcha huquqlar himoyalangan.',
      privacy: 'Maxfiylik',
      terms: 'Shartlar',
      madeWithLove: 'Sevgi bilan yasalgan',
      houseCottage: 'Hovli / Kottedj',
      apartment: 'Kvartira',
      land: 'Yer maydoni',
      rental: 'Ijara',
      wishlist: 'Sevimlilar',
      share: 'Ulashish',
    },
    home: {
      heroBadge: "O'zbekiston №1 Ko'chmas Mulk Platformasi",
      heroTitle1: 'Orzuyingizdagi uyni',
      heroTitle2: 'oson va tez toping',
      heroSubtitle: "Uy, kvartira, qurilish materiallari, tajribali ustalar va arxitektorlar — barchasi bitta ishonchli platformada.",
      searchPlaceholder: 'Shahar, tuman yoki kalit so‘z...',
      allTypes: 'Barcha turlar',
      houses: 'Uylar',
      apartments: 'Kvartiralar',
      lands: 'Yer maydonlari',
      rentals: 'Ijara',
      searchBtn: 'Qidirish',
      trustFree: "Bepul ro'yxatdan o'tish",
      trustVerified: "Tasdiqlangan e'lonlar",
      trustReliable: 'Ishonchli sotuvchilar',
      categoriesTitle: "Yo'nalishlar",
      categoriesSubtitle: "Kerakli bo'limni tanlang",
      featuredTitle: "So'nggi e'lonlar",
      featuredSubtitle: "Eng yangi va tekshirilgan ko'chmas mulklar",
      viewAll: "Barchasini ko'rish",
      whyTitle: 'Nega aynan Mening Uyim?',
      whySubtitle: "Platformamizning asosiy afzalliklari",
      mapTitle: "O'zbekiston bo'ylab xarita",
      mapSubtitle: "E'lonlarni xarita orqali ko'ring",
      newsTitle: 'So‘nggi yangiliklar',
      newsSubtitle: "Qurilish va ko'chmas mulk bozoridagi muhim xabarlar",
      readMore: "Batafsil o'qish",
      calcCtaTitle: 'Qurilish xarajatlarini hisoblang',
      calcCtaDesc: "Yangi uy qurish yoki ta'mirlash smetasini bir necha soniyada bepul hisoblab chiqing.",
      calcCtaBtn: 'Kalkulyatorni ochish',
      noProperties: "Hozircha e'lonlar topilmadi.",
      rooms: 'xona',
      baths: 'hammom',
      catHouseDesc: 'Hovli, kottedj',
      catAptDesc: 'Yangi va ikkilamchi',
      catLandDesc: 'Qurilish uchun',
      catRentDesc: 'Oylik va kunlik',
      catMatDesc: "Qurilish do'konlari",
      catWorkDesc: "Ta'mirlash, qurilish",
      catArchDesc: 'Loyiha va dizayn',
      catCalcDesc: 'Xarajat hisoblash',
      why1Title: "Tasdiqlangan e'lonlar",
      why1Desc: "Barcha e'lonlar moderatsiyadan o'tadi. Soxta e'lonlarga yo'l qo'yilmaydi.",
      why2Title: 'Tezkor qidiruv',
      why2Desc: "Ilg'or filtrlar va interaktiv xarita orqali daqiqada toping.",
      why3Title: 'Reyting tizimi',
      why3Desc: 'Har bir sotuvchi, usta va arxitektor foydalanuvchilar tomonidan baholanadi.',
      why4Title: 'Xarita integratsiyasi',
      why4Desc: "Barcha e'lonlar O'zbekiston xaritasida ko'rsatiladi.",
      why5Title: 'Bepul kalkulyator',
      why5Desc: "Qurilish va ta'mirlash xarajatlarini aniq va tez hisoblang.",
      why6Title: 'Katta hamjamiyat',
      why6Desc: "8 500+ faol foydalanuvchi, 1 200+ usta va me'mor bir platformada.",
      statAds: "Faol e'lonlar",
      statUsers: 'Foydalanuvchilar',
      statWorkers: "Ustalar va me'morlar",
      statCities: 'Shahar va viloyatlar',
    },
    ai: {
      title: 'Mening Uyim AI',
      subtitle: 'Onlayn yordamchi',
      greeting: "Assalomu alaykum! 👋 Men **Mening Uyim** AI yordamchisiman.\n\nKo'chmas mulk, qurilish, ustalar yoki sayt bo'yicha savollaringizga javob beraman!",
      placeholder: 'Savolingizni yozing...',
      suggestions: ['Uy sotib olish maslahat', 'Kvartira narxlari', 'Usta topish', 'Kalkulyator'],
      clearTitle: 'Chatni tozalash',
      errorReply: "Kechirasiz, javob olishda xatolik yuz berdi. Qayta urinib ko'ring.",
    },
  },
  ru: {
    nav: {
      home: 'Главная',
      properties: 'Недвижимость',
      materials: 'Материалы',
      workers: 'Мастера',
      architects: 'Архитекторы',
      calculator: 'Калькулятор',
      wishlist: 'Избранное',
      chat: 'Сообщения',
      admin: 'Админ',
      profile: 'Профиль',
      login: 'Войти',
      register: 'Регистрация',
      logout: 'Выйти',
      lightMode: 'Светлая тема',
      darkMode: 'Тёмная тема',
      language: 'Язык',
    },
    footer: {
      freeRegister: 'Бесплатная регистрация',
      ctaTitle: 'Разместите объявление, найдите клиентов!',
      registerBtn: 'Регистрация',
      viewAdsBtn: 'Смотреть объявления',
      brandDesc: 'Крупнейшая платформа недвижимости и строительства в Узбекистане. 12 000+ объявлений, проверенные продавцы.',
      categories: 'Категории',
      propertyTypes: 'Типы недвижимости',
      management: 'Управление',
      contact: 'Контакты',
      workHours: 'Пн-Пт: 09:00–18:00',
      support247: 'Отвечаем 24/7',
      rightsReserved: 'Все права защищены.',
      privacy: 'Конфиденциальность',
      terms: 'Условия',
      madeWithLove: 'Сделано с любовью',
      houseCottage: 'Дом / Коттедж',
      apartment: 'Квартира',
      land: 'Участок',
      rental: 'Аренда',
      wishlist: 'Избранное',
      share: 'Поделиться',
    },
    home: {
      heroBadge: 'Платформа недвижимости №1 в Узбекистане',
      heroTitle1: 'Найдите дом вашей мечты',
      heroTitle2: 'быстро и легко',
      heroSubtitle: 'Дома, квартиры, стройматериалы, опытные мастера и архитекторы — всё на одной надёжной платформе.',
      searchPlaceholder: 'Город, район или ключевое слово...',
      allTypes: 'Все типы',
      houses: 'Дома',
      apartments: 'Квартиры',
      lands: 'Участки',
      rentals: 'Аренда',
      searchBtn: 'Поиск',
      trustFree: 'Бесплатная регистрация',
      trustVerified: 'Проверенные объявления',
      trustReliable: 'Надёжные продавцы',
      categoriesTitle: 'Направления',
      categoriesSubtitle: 'Выберите нужный раздел',
      featuredTitle: 'Последние объявления',
      featuredSubtitle: 'Новые и проверенные объекты недвижимости',
      viewAll: 'Смотреть все',
      whyTitle: 'Почему Mening Uyim?',
      whySubtitle: 'Основные преимущества нашей платформы',
      mapTitle: 'Карта по Узбекистану',
      mapSubtitle: 'Просматривайте объявления на карте',
      newsTitle: 'Последние новости',
      newsSubtitle: 'Важные новости рынка строительства и недвижимости',
      readMore: 'Подробнее',
      calcCtaTitle: 'Рассчитайте расходы на строительство',
      calcCtaDesc: 'Бесплатно рассчитайте смету на строительство нового дома или ремонт за несколько секунд.',
      calcCtaBtn: 'Открыть калькулятор',
      noProperties: 'Объявления пока не найдены.',
      rooms: 'комн.',
      baths: 'санузел',
      catHouseDesc: 'Частные дома, коттеджи',
      catAptDesc: 'Новостройки и вторичка',
      catLandDesc: 'Под строительство',
      catRentDesc: 'Помесячно и посуточно',
      catMatDesc: 'Строительные магазины',
      catWorkDesc: 'Ремонт и строительство',
      catArchDesc: 'Проекты и дизайн',
      catCalcDesc: 'Расчёт сметы',
      why1Title: 'Проверенные объявления',
      why1Desc: 'Все объявления проходят модерацию. Фейковые объявления не допускаются.',
      why2Title: 'Быстрый поиск',
      why2Desc: 'Находите нужное за минуту с помощью фильтров и интерактивной карты.',
      why3Title: 'Система рейтинга',
      why3Desc: 'Каждый продавец, мастер и архитектор оценивается пользователями.',
      why4Title: 'Интеграция с картой',
      why4Desc: 'Все объявления отображаются на карте Узбекистана.',
      why5Title: 'Бесплатный калькулятор',
      why5Desc: 'Точный и быстрый расчёт стоимости строительства и ремонта.',
      why6Title: 'Большое сообщество',
      why6Desc: '8 500+ активных пользователей, 1 200+ мастеров и архитекторов на одной платформе.',
      statAds: 'Активных объявлений',
      statUsers: 'Пользователей',
      statWorkers: 'Мастеров и архитекторов',
      statCities: 'Городов и областей',
    },
    ai: {
      title: 'Mening Uyim AI',
      subtitle: 'Онлайн-помощник',
      greeting: 'Здравствуйте! 👋 Я AI-помощник **Mening Uyim**.\n\nОтвечу на вопросы о недвижимости, строительстве, мастерах и работе сайта!',
      placeholder: 'Напишите ваш вопрос...',
      suggestions: ['Советы по покупке дома', 'Цены на квартиры', 'Найти мастера', 'Калькулятор'],
      clearTitle: 'Очистить чат',
      errorReply: 'Извините, произошла ошибка. Попробуйте ещё раз.',
    },
  },
  en: {
    nav: {
      home: 'Home',
      properties: 'Properties',
      materials: 'Materials',
      workers: 'Workers',
      architects: 'Architects',
      calculator: 'Calculator',
      wishlist: 'Wishlist',
      chat: 'Messages',
      admin: 'Admin',
      profile: 'Profile',
      login: 'Log in',
      register: 'Sign up',
      logout: 'Log out',
      lightMode: 'Light mode',
      darkMode: 'Dark mode',
      language: 'Language',
    },
    footer: {
      freeRegister: 'Register for free',
      ctaTitle: 'Post a listing and find clients!',
      registerBtn: 'Sign up',
      viewAdsBtn: 'Browse listings',
      brandDesc: "Uzbekistan's largest real estate and construction platform. 12,000+ listings and trusted sellers.",
      categories: 'Categories',
      propertyTypes: 'Property types',
      management: 'Management',
      contact: 'Contact',
      workHours: 'Mon-Fri: 09:00–18:00',
      support247: '24/7 support',
      rightsReserved: 'All rights reserved.',
      privacy: 'Privacy',
      terms: 'Terms',
      madeWithLove: 'Made with love',
      houseCottage: 'House / Cottage',
      apartment: 'Apartment',
      land: 'Land plot',
      rental: 'Rental',
      wishlist: 'Wishlist',
      share: 'Share',
    },
    home: {
      heroBadge: '#1 Real Estate Platform in Uzbekistan',
      heroTitle1: 'Find your dream home',
      heroTitle2: 'fast and effortlessly',
      heroSubtitle: 'Houses, apartments, building materials, skilled workers, and architects — all on one trusted platform.',
      searchPlaceholder: 'City, district, or keyword...',
      allTypes: 'All types',
      houses: 'Houses',
      apartments: 'Apartments',
      lands: 'Land plots',
      rentals: 'Rentals',
      searchBtn: 'Search',
      trustFree: 'Free registration',
      trustVerified: 'Verified listings',
      trustReliable: 'Trusted sellers',
      categoriesTitle: 'Categories',
      categoriesSubtitle: 'Choose the section you need',
      featuredTitle: 'Latest Listings',
      featuredSubtitle: 'Newest and verified real estate properties',
      viewAll: 'View all',
      whyTitle: 'Why Mening Uyim?',
      whySubtitle: 'Key advantages of our platform',
      mapTitle: 'Map across Uzbekistan',
      mapSubtitle: 'Explore listings on the interactive map',
      newsTitle: 'Latest News',
      newsSubtitle: 'Key updates in construction and real estate',
      readMore: 'Read more',
      calcCtaTitle: 'Estimate construction costs',
      calcCtaDesc: 'Calculate the budget for building a new home or renovating in seconds for free.',
      calcCtaBtn: 'Open calculator',
      noProperties: 'No listings found yet.',
      rooms: 'rooms',
      baths: 'baths',
      catHouseDesc: 'Houses & cottages',
      catAptDesc: 'New & resale',
      catLandDesc: 'For construction',
      catRentDesc: 'Monthly & daily',
      catMatDesc: 'Building stores',
      catWorkDesc: 'Repair & building',
      catArchDesc: 'Projects & design',
      catCalcDesc: 'Cost estimation',
      why1Title: 'Verified listings',
      why1Desc: 'Every listing goes through moderation. Fake listings are not allowed.',
      why2Title: 'Fast search',
      why2Desc: 'Find what you need in a minute using advanced filters and an interactive map.',
      why3Title: 'Rating system',
      why3Desc: 'Every seller, worker, and architect is rated by real users.',
      why4Title: 'Map integration',
      why4Desc: 'All listings are displayed on the map of Uzbekistan.',
      why5Title: 'Free calculator',
      why5Desc: 'Calculate construction and renovation expenses accurately and quickly.',
      why6Title: 'Large community',
      why6Desc: '8,500+ active users, 1,200+ workers and architects on one platform.',
      statAds: 'Active listings',
      statUsers: 'Users',
      statWorkers: 'Workers & architects',
      statCities: 'Cities & regions',
    },
    ai: {
      title: 'Mening Uyim AI',
      subtitle: 'Online assistant',
      greeting: "Hello! 👋 I'm the **Mening Uyim** AI assistant.\n\nAsk me anything about real estate, construction, workers, or using the platform!",
      placeholder: 'Type your question...',
      suggestions: ['Home buying tips', 'Apartment prices', 'Find a worker', 'Calculator'],
      clearTitle: 'Clear chat',
      errorReply: 'Sorry, something went wrong. Please try again.',
    },
  },
};

export function useTranslation() {
  const lang = useStore((s) => s.lang) || 'uz';
  const setLang = useStore((s) => s.setLang);
  const dict = TRANSLATIONS[lang] || TRANSLATIONS.uz;
  return { lang, setLang, t: dict };
}

