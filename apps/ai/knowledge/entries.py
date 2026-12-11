"""AI yordamchi dastlabki (seed) bilim bazasi.

Har bir yozuv bitta mantiqiy mavzuni bildiradi va uch tilda (uz/ru/en)
matnga ega. `loader.iter_seed_entries()` uni har til uchun alohida
`KnowledgeEntry` qatori sifatida yuklaydi.

Eslatma:
  * Narx va muddat ko'rsatkichlari **indikativ** — hudud, bozor va vaqtga
    qarab o'zgaradi; foydalanuvchi ularni mustaqil tekshirishi lozim.
  * `source` maydonida ma'lumot turi ko'rsatilgan (manba/ishonchlilik izi).
"""

# Manba turlari (qisqa yorliqlar)
SRC_GUIDE = "Amaliy qo'llanma (platforma)"
SRC_MARKET = "Indikativ bozor ma'lumoti — tekshirish tavsiya etiladi"
SRC_LEGAL = "Qonunchilik amaliyoti — rasmiy manbalar bilan tekshiring"
SRC_PLATFORM = "Platforma qo'llanmasi"

KB_ENTRIES = [
    {
        "key": "price-factors",
        "category": "pricing",
        "tags": ["narx", "price", "цена", "baholash", "omillar"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Uy-joy narxiga ta'sir etuvchi omillar",
            "ru": "Факторы, влияющие на цену недвижимости",
            "en": "Factors that affect property price",
        },
        "content": {
            "uz": (
                "Narxga asosan quyidagilar ta'sir qiladi: joylashuv (tuman, ko'cha, "
                "markazga yaqinlik), maydon (m²), qurilish yili va holati, ta'mir "
                "darajasi, qavat va lift mavjudligi, kommunikatsiyalar (gaz, suv, "
                "elektr), infratuzilma (maktab, bog'cha, transport) va hujjatlarning "
                "to'liqligi. Bir xil maydondagi ikki uy narxi joylashuv va holatga "
                "qarab 1,5–2 barobargacha farq qilishi mumkin."
            ),
            "ru": (
                "На цену влияют: расположение (район, улица, близость к центру), "
                "площадь (м²), год постройки и состояние, уровень ремонта, этаж и "
                "наличие лифта, коммуникации (газ, вода, электричество), "
                "инфраструктура (школа, садик, транспорт) и полнота документов. Два "
                "дома одинаковой площади могут отличаться в цене в 1,5–2 раза."
            ),
            "en": (
                "Price depends mainly on: location (district, street, proximity to "
                "center), area (m²), year built and condition, renovation level, "
                "floor and elevator, utilities (gas, water, electricity), "
                "infrastructure (school, kindergarten, transport) and document "
                "completeness. Two homes of the same area can differ 1.5–2x in price."
            ),
        },
    },
    {
        "key": "apartment-prices",
        "category": "pricing",
        "tags": ["kvartira", "apartment", "квартира", "narx", "toshkent"],
        "source": SRC_MARKET,
        "title": {
            "uz": "Toshkentda kvartira narxlari (indikativ)",
            "ru": "Цены на квартиры в Ташкенте (ориентировочно)",
            "en": "Apartment prices in Tashkent (indicative)",
        },
        "content": {
            "uz": (
                "Toshkentda o'rtacha narxlar (indikativ): 1 xonali — ~60–110 mln so'm, "
                "2 xonali — ~100–190 mln so'm, 3 xonali — ~180–330 mln so'm. Narx "
                "tumanga (Chilonzor, Yunusobod, Mirzo Ulug'bek), qavatga va ta'mirga "
                "qarab sezilarli farq qiladi. Joriy narxni saytdagi e'lonlardan "
                "tekshiring."
            ),
            "ru": (
                "Средние цены в Ташкенте (ориентировочно): 1-комн. — ~60–110 млн сум, "
                "2-комн. — ~100–190 млн сум, 3-комн. — ~180–330 млн сум. Цена сильно "
                "зависит от района (Чиланзар, Юнусабад, Мирзо-Улугбек), этажа и "
                "ремонта. Актуальные цены проверяйте в объявлениях на сайте."
            ),
            "en": (
                "Average prices in Tashkent (indicative): 1-room — ~60–110 mln UZS, "
                "2-room — ~100–190 mln UZS, 3-room — ~180–330 mln UZS. Price varies "
                "greatly by district (Chilanzar, Yunusabad, Mirzo Ulugbek), floor and "
                "renovation. Verify current prices from listings on the site."
            ),
        },
    },
    {
        "key": "house-buying-checklist",
        "category": "legal",
        "tags": ["sotib olish", "checklist", "tekshirish", "ko'chmas mulk"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Uy sotib olishdan oldin tekshirish ro'yxati",
            "ru": "Чек-лист перед покупкой дома",
            "en": "Checklist before buying a home",
        },
        "content": {
            "uz": (
                "1) Kadastr hujjatlari va egasini tekshiring. 2) Yuridik tozalikni "
                "(garov, nizo, sud ishlari yo'qligi) aniqlang. 3) Kommunikatsiyalar "
                "(gaz, suv, elektr) ishlashini sinang. 4) Devor, tom va poydevor "
                "holatini ko'zdan kechiring. 5) Qo'shnilar va mahallani o'rganing. "
                "6) To'lovlarni faqat rasmiy shartnoma orqali amalga oshiring."
            ),
            "ru": (
                "1) Проверьте кадастровые документы и собственника. 2) Убедитесь в "
                "юридической чистоте (нет залога, споров, судов). 3) Проверьте работу "
                "коммуникаций (газ, вода, свет). 4) Осмотрите стены, крышу, фундамент. "
                "5) Изучите соседей и район. 6) Все платежи проводите только по "
                "официальному договору."
            ),
            "en": (
                "1) Verify cadastre documents and the owner. 2) Check legal cleanliness "
                "(no mortgage, dispute, litigation). 3) Test utilities (gas, water, "
                "electricity). 4) Inspect walls, roof, foundation. 5) Study neighbors "
                "and the neighborhood. 6) Make all payments only via an official "
                "contract."
            ),
        },
    },
    {
        "key": "legal-documents",
        "category": "legal",
        "tags": ["hujjat", "document", "kadastr", "dalolatnoma", "notarius"],
        "source": SRC_LEGAL,
        "title": {
            "uz": "Oldi-sotdi uchun zarur yuridik hujjatlar",
            "ru": "Необходимые документы для сделки",
            "en": "Legal documents required for a sale",
        },
        "content": {
            "uz": (
                "Odatda kerak: kadastr pasporti, mulk egasining shaxsni tasdiqlovchi "
                "hujjati, mulkka bo'lgan huquqni tasdiqlovchi hujjat (dalolatnoma), "
                "kerak bo'lsa turmush o'rtoqning roziligi va voyaga yetmaganlar ulushi "
                "bo'lsa — vasiylik organining ruxsati. Shartnomani ko'p hollarda "
                "notarial tasdiqlash talab qilinadi."
            ),
            "ru": (
                "Как правило нужны: кадастровый паспорт, документ, удостоверяющий "
                "личность собственника, правоустанавливающий документ, при "
                "необходимости согласие супруга(и), а при доле несовершеннолетних — "
                "разрешение органа опеки. Договор часто требует нотариального "
                "удостоверения."
            ),
            "en": (
                "Usually required: cadastre passport, owner ID, title document, "
                "spouse consent if applicable, and guardianship permission if minors "
                "hold a share. The contract often must be notarized."
            ),
        },
    },
    {
        "key": "purchase-steps",
        "category": "legal",
        "tags": ["bitim", "transaction", "bosqich", "shartnoma"],
        "source": SRC_LEGAL,
        "title": {
            "uz": "Oldi-sotdi bitimi bosqichlari",
            "ru": "Этапы сделки купли-продажи",
            "en": "Steps of a purchase transaction",
        },
        "content": {
            "uz": (
                "Kelishuv va shartnoma loyihasi → hujjatlarni tekshirish → oldindan "
                "to'lov (depozit) → notarial shartnoma imzolash → huquqni davlat "
                "ro'yxatidan o'tkazish → to'liq hisob-kitob. To'lovni huquq "
                "ro'yxatga olinganidan keyin (yoki escrow orqali) qilish xavfsizroq."
            ),
            "ru": (
                "Согласование и проект договора → проверка документов → задаток → "
                "нотариальный договор → государственная регистрация права → полный "
                "расчёт. Безопаснее платить после регистрации права (или через "
                "эскроу)."
            ),
            "en": (
                "Agreement and draft contract → document verification → deposit → "
                "notarized contract → state registration of title → full payment. Paying "
                "after title registration (or via escrow) is safer."
            ),
        },
    },
    {
        "key": "cadastre",
        "category": "legal",
        "tags": ["kadastr", "cadastre", "kadastr raqami", "tekshirish"],
        "source": SRC_LEGAL,
        "title": {
            "uz": "Kadastr raqami va uni tekshirish",
            "ru": "Кадастровый номер и его проверка",
            "en": "Cadastre number and how to verify it",
        },
        "content": {
            "uz": (
                "Kadastr raqami har bir obyektga beriladigan unikal identifikator. U "
                "orqali obyektning maydoni, manzili va egasi haqidagi ma'lumotlarni "
                "tekshirish mumkin. Kadastr ma'lumotlari e'lon yoki bitimdagi "
                "ma'lumotlarga mos kelishi shart — nomuvofiqlik ro'yxatdan o'tkazishda "
                "muammo keltirib chiqaradi."
            ),
            "ru": (
                "Кадастровый номер — уникальный идентификатор объекта. По нему можно "
                "проверить площадь, адрес и собственника. Кадастровые данные должны "
                "совпадать с объявлением и договором — расхождение создаёт проблемы "
                "при регистрации."
            ),
            "en": (
                "The cadastre number is a unique identifier for each object. It lets "
                "you verify area, address and owner. Cadastre data must match the "
                "listing and the contract — mismatches cause problems at registration."
            ),
        },
    },
    {
        "key": "taxes-property",
        "category": "tax",
        "tags": ["soliq", "tax", "mol-mulk", "yer solig'i"],
        "source": SRC_LEGAL,
        "title": {
            "uz": "Ko'chmas mulk va yer soliqlari",
            "ru": "Налоги на недвижимость и землю",
            "en": "Property and land taxes",
        },
        "content": {
            "uz": (
                "Jismoniy shaxslar mol-mulk solig'i va yer solig'ini to'laydi. Mol-mulk "
                "solig'i kadastr (inventarizatsiya) qiymatidan kelib chiqib hisoblanadi; "
                "stavkalar va imtiyozlar qonunchilik bilan belgilanadi. Bitimda davlat "
                "boji va (foyda bo'lsa) daromad solig'i ham hisobga olinadi. Aniq "
                "summani soliq organidan aniqlang."
            ),
            "ru": (
                "Физлица платят налог на имущество и земельный налог. Налог на "
                "имущество рассчитывается от кадастровой (инвентаризационной) "
                "стоимости; ставки и льготы определяются законодательством. При сделке "
                "учитываются также госпошлина и налог на доход (при прибыли). Точную "
                "сумму уточняйте в налоговом органе."
            ),
            "en": (
                "Individuals pay property tax and land tax. Property tax is based on "
                "cadastre (inventory) value; rates and exemptions are set by law. A deal "
                "also involves state duty and (if there is profit) income tax. Confirm "
                "the exact amount with the tax authority."
            ),
        },
    },
    {
        "key": "mortgage",
        "category": "finance",
        "tags": ["ipoteka", "mortgage", "ипотека", "kredit", "bank"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Ipoteka: asosiy shartlar va talablar",
            "ru": "Ипотека: основные условия и требования",
            "en": "Mortgage: key terms and requirements",
        },
        "content": {
            "uz": (
                "Ipoteka odatda dastlabki to'lov (10–30%), yillik foiz stavkasi, "
                "muddat (ko'pincha 5–20 yil) va oylik annuitet to'lovidan iborat. "
                "Talablar: rasmiy daromad, kredit tarixi, ba'zan kafil yoki sug'urta. "
                "Shartlar banklar bo'yicha farq qiladi — bir nechtasini solishtiring. "
                "Oylik to'lov daromadning ~40–50%idan oshmasligi tavsiya etiladi."
            ),
            "ru": (
                "Ипотека обычно включает первоначальный взнос (10–30%), годовую "
                "ставку, срок (часто 5–20 лет) и ежемесячный аннуитетный платёж. "
                "Требования: официальный доход, кредитная история, иногда поручитель "
                "или страховка. Условия различаются по банкам — сравните несколько. "
                "Платёж желательно не более ~40–50% дохода."
            ),
            "en": (
                "A mortgage usually includes a down payment (10–30%), annual rate, term "
                "(often 5–20 years) and a monthly annuity payment. Requirements: formal "
                "income, credit history, sometimes guarantor or insurance. Terms differ "
                "by bank — compare several. Keep payment within ~40–50% of income."
            ),
        },
    },
    {
        "key": "mortgage-subsidy",
        "category": "finance",
        "tags": ["subsidiya", "yordam", "davlat", "yoshlar", "ipoteka"],
        "source": SRC_LEGAL,
        "title": {
            "uz": "Davlat uy-joy yordami va subsidiya dasturlari",
            "ru": "Господдержка и субсидии на жильё",
            "en": "State housing support and subsidy programs",
        },
        "content": {
            "uz": (
                "Yoshlar, yosh oilalar va ayrim toifalar uchun imtiyozli ipoteka hamda "
                "subsidiya (dastlabki to'lov yoki foizning bir qismini qoplash) "
                "dasturlari mavjud. Shartlar har yili yangilanadi. Dolzarb dasturlar va "
                "talablarni vakolatli bankdan yoki davlat xizmatlari portallaridan "
                "tekshiring."
            ),
            "ru": (
                "Есть программы льготной ипотеки и субсидий (компенсация "
                "первоначального взноса или части процентов) для молодёжи, молодых "
                "семей и отдельных категорий. Условия обновляются ежегодно. Актуальные "
                "программы уточняйте в уполномоченном банке или на госпорталах."
            ),
            "en": (
                "There are programs of preferential mortgage and subsidies (covering "
                "part of the down payment or interest) for youth, young families and "
                "certain categories. Terms update yearly. Check current programs with an "
                "authorized bank or government portals."
            ),
        },
    },
    {
        "key": "construction-cost",
        "category": "construction",
        "tags": ["qurilish", "xarajat", "smeta", "construction", "стройка"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Uy qurilishi xarajatini hisoblash",
            "ru": "Расчёт стоимости строительства дома",
            "en": "Estimating construction cost",
        },
        "content": {
            "uz": (
                "Xarajat asosan: poydevor, devorlar, tom, deraza-eshik, "
                "kommunikatsiyalar, ichki/tashqi pardozlash va ish haqidan iborat. 1 m² "
                "uchun o'rtacha xarajat materiallar sifati va hududga qarab katta farq "
                "qiladi. Aniq smeta uchun loyiha va materiallar ro'yxati kerak — saytdagi "
                "kalkulyator orqali taxminiy hisoblashingiz mumkin."
            ),
            "ru": (
                "Затраты включают: фундамент, стены, крышу, окна-двери, коммуникации, "
                "отделку и оплату работ. Средняя стоимость за 1 м² сильно зависит от "
                "качества материалов и региона. Для точной сметы нужны проект и "
                "перечень материалов — ориентировочно можно посчитать в калькуляторе "
                "на сайте."
            ),
            "en": (
                "Costs cover: foundation, walls, roof, windows-doors, utilities, "
                "finishing and labor. Average cost per m² varies greatly with material "
                "quality and region. A precise estimate needs a project and material "
                "list — use the site calculator for an approximate figure."
            ),
        },
    },
    {
        "key": "construction-stages",
        "category": "construction",
        "tags": ["bosqich", "stages", "qurilish", "loyiha"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Uy qurilishining asosiy bosqichlari",
            "ru": "Основные этапы строительства дома",
            "en": "Main stages of building a house",
        },
        "content": {
            "uz": (
                "1) Loyiha va ruxsatnomalar. 2) Geologiya va uchastkani tayyorlash. "
                "3) Poydevor. 4) Devorlar va karkas. 5) Tom. 6) Kommunikatsiyalar "
                "(yashirin ishlar). 7) Pardozlash. 8) Obodonlashtirish. Yashirin "
                "ishlarni (quvur, elektr) har bosqichda foto/video bilan qayd eting."
            ),
            "ru": (
                "1) Проект и разрешения. 2) Геология и подготовка участка. "
                "3) Фундамент. 4) Стены и каркас. 5) Крыша. 6) Коммуникации (скрытые "
                "работы). 7) Отделка. 8) Благоустройство. Скрытые работы (трубы, "
                "электрика) фиксируйте фото/видео на каждом этапе."
            ),
            "en": (
                "1) Project and permits. 2) Geology and site prep. 3) Foundation. "
                "4) Walls and frame. 5) Roof. 6) Utilities (hidden works). "
                "7) Finishing. 8) Landscaping. Record hidden works (pipes, wiring) with "
                "photos/video at each stage."
            ),
        },
    },
    {
        "key": "materials-prices",
        "category": "materials",
        "tags": ["material", "sement", "g'isht", "narx", "materials"],
        "source": SRC_MARKET,
        "title": {
            "uz": "Asosiy qurilish materiallari va narxlari (indikativ)",
            "ru": "Основные стройматериалы и цены (ориентировочно)",
            "en": "Key construction materials and prices (indicative)",
        },
        "content": {
            "uz": (
                "Eng ko'p ishlatiladigan materiallar: sement (qop ~70–95 ming so'm), "
                "g'isht (dona ~800–1500 so'm), armatura (kg ~12–16 ming so'm), beton "
                "(m³ ~450–650 ming so'm), gipsokarton, metall cherepitsa va shifer. "
                "Narxlar bozor va partiya hajmiga qarab o'zgaradi — dolzarb narxni "
                "saytdagi «Materiallar» bo'limidan aniqlang."
            ),
            "ru": (
                "Частые материалы: цемент (мешок ~70–95 тыс. сум), кирпич (шт ~800–1500 "
                "сум), арматура (кг ~12–16 тыс. сум), бетон (м³ ~450–650 тыс. сум), "
                "гипсокартон, металлочерепица, шифер. Цены зависят от рынка и объёма "
                "партии — актуальные уточняйте в разделе «Материалы» на сайте."
            ),
            "en": (
                "Common materials: cement (bag ~70–95k UZS), brick (pc ~800–1500 UZS), "
                "rebar (kg ~12–16k UZS), concrete (m³ ~450–650k UZS), drywall, metal "
                "tile, slate. Prices vary by market and batch size — check current "
                "prices in the site 'Materials' section."
            ),
        },
    },
    {
        "key": "materials-quality",
        "category": "materials",
        "tags": ["sifat", "quality", "material", "sertifikat"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Material sifatini qanday tanlash",
            "ru": "Как выбрать качественный материал",
            "en": "How to choose quality materials",
        },
        "content": {
            "uz": (
                "Sertifikat va markirovkani tekshiring, ishlab chiqaruvchi va partiya "
                "sanasini so'rang, namuna (prob) oling, g'isht/sementda mustahkamlikni "
                "sinab ko'ring, yirik partiyani oldindan shartnoma bilan oling. Arzon "
                "narx har doim sifat degani emas — ishlab chiqaruvchi kafolati muhim."
            ),
            "ru": (
                "Проверьте сертификат и маркировку, уточните производителя и дату "
                "партии, возьмите образец, проверьте прочность кирпича/цемента, крупную "
                "партию берите по договору. Дешёвая цена не всегда значит качество — "
                "важна гарантия производителя."
            ),
            "en": (
                "Check certificates and marking, ask for manufacturer and batch date, "
                "take a sample, test brick/cement strength, and order large batches by "
                "contract. A low price doesn't always mean quality — manufacturer "
                "warranty matters."
            ),
        },
    },
    {
        "key": "renovation-cost",
        "category": "renovation",
        "tags": ["remont", "ta'mirlash", "renovation", "xarajat"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Ta'mirlash (remont) xarajatlari",
            "ru": "Стоимость ремонта",
            "en": "Renovation costs",
        },
        "content": {
            "uz": (
                "Ta'mirlash ikki turga bo'linadi: kosmetik (bo'yash, oboy, pol) va "
                "kapital (elektr, santexnika, deraza almashtirish, devorlarni qayta "
                "qurish). 1 m² uchun xarajat sifat darajasiga (ekonom/standart/premium) "
                "qarab bir necha barobar farq qiladi. Smetada ish haqi va materialni "
                "alohida ko'rsating."
            ),
            "ru": (
                "Ремонт делится на косметический (покраска, обои, пол) и капитальный "
                "(электрика, сантехника, замена окон, перепланировка). Стоимость за 1 м² "
                "может отличаться в разы в зависимости от уровня (эконом/стандарт/"
                "премиум). В смете разделяйте оплату работ и материалы."
            ),
            "en": (
                "Renovation splits into cosmetic (painting, wallpaper, flooring) and "
                "capital (wiring, plumbing, window replacement, walls rework). Cost per "
                "m² differs several times by grade (economy/standard/premium). Separate "
                "labor and materials in the estimate."
            ),
        },
    },
    {
        "key": "energy-efficiency",
        "category": "renovation",
        "tags": ["izolyatsiya", "energiya", "insulation", "issiqlik"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Energiya samaradorligi va issiqlik izolyatsiyasi",
            "ru": "Энергоэффективность и теплоизоляция",
            "en": "Energy efficiency and insulation",
        },
        "content": {
            "uz": (
                "Issiqlikni tejash uchun: devor va tomni izolyatsiya qilish, ikki "
                "kamerali energiya tejovchi derazalar, zamonaviy isitish qozoni va "
                "termoregulyatorlar, chodir/podval izolyatsiyasi qo'llaniladi. To'g'ri "
                "izolyatsiya isitish xarajatini 20–40% gacha kamaytirishi mumkin. "
                "Izolyatsiyani qurilish bosqichida qilish arzonroqqa tushadi."
            ),
            "ru": (
                "Для экономии тепла: изоляция стен и крыши, двухкамерные "
                "энергосберегающие окна, современный котёл и терморегуляторы, изоляция "
                "чердака/подвала. Правильная изоляция может снизить расходы на "
                "отопление на 20–40%. Делать изоляцию на этапе строительства дешевле."
            ),
            "en": (
                "To save heat: insulate walls and roof, use double-glazed energy-saving "
                "windows, modern boiler and thermostats, insulate attic/basement. Proper "
                "insulation can cut heating costs by 20–40%. Insulating during "
                "construction is cheaper."
            ),
        },
    },
    {
        "key": "utilities",
        "category": "construction",
        "tags": ["kommunikatsiya", "gaz", "suv", "elektr", "utilities"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Kommunikatsiyalarga ulanish (gaz, suv, elektr)",
            "ru": "Подключение коммуникаций (газ, вода, свет)",
            "en": "Connecting utilities (gas, water, power)",
        },
        "content": {
            "uz": (
                "Elektr, gaz, suv va kanalizatsiya ulash uchun tegishli tashkilotlardan "
                "texnik shart (texshart) olish zarur. Jarayon: ariza → texshart → loyiha "
                "→ ishlarni bajarish → hisoblagich o'rnatish → shartnoma. Gaz va elektr "
                "uchun xavfsizlik talablari qat'iy — ishlarni litsenziyali mutaxassis "
                "bajarsin."
            ),
            "ru": (
                "Для подключения света, газа, воды и канализации нужны технические "
                "условия от соответствующих организаций. Процесс: заявка → техусловия → "
                "проект → работы → установка счётчика → договор. По газу и электрике "
                "требования безопасности строгие — работы должен выполнять "
                "лицензированный специалист."
            ),
            "en": (
                "Connecting power, gas, water and sewerage requires technical conditions "
                "from the relevant organizations. Process: application → tech conditions "
                "→ design → works → meter installation → contract. Safety rules for gas "
                "and electricity are strict — use a licensed specialist."
            ),
        },
    },
    {
        "key": "seismic-safety",
        "category": "safety",
        "tags": ["zilzila", "seysmika", "xavfsizlik", "safety"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Zilzila xavfsizligi (seysmika)",
            "ru": "Сейсмическая безопасность",
            "en": "Earthquake (seismic) safety",
        },
        "content": {
            "uz": (
                "Mintaqamiz seysmik faol hududda. Uy tanlash yoki qurishda seysmik "
                "mustahkamlik darajasi, yaxlit temir-beton karkas, sifatli bog'lanishlar "
                "va poydevor hisobga olinadi. Eski uylardagi devor yoriqlari, qo'shimcha "
                "yuk va ruxsatsiz qayta qurishlar xavf tug'diradi. Shubha bo'lsa mustaqil "
                "ekspertiza o'tkazing."
            ),
            "ru": (
                "Наш регион сейсмически активен. При выборе/строительстве учитывают "
                "уровень сейсмостойкости, цельный железобетонный каркас, качественные "
                "соединения и фундамент. Трещины в стенах старых домов, доп. нагрузки и "
                "неразрешённые перепланировки опасны. При сомнениях закажите "
                "независимую экспертизу."
            ),
            "en": (
                "Our region is seismically active. When choosing/building, consider "
                "seismic rating, a solid reinforced-concrete frame, quality joints and "
                "foundation. Wall cracks in old homes, extra loads and unauthorized "
                "rework are risky. If in doubt, get an independent inspection."
            ),
        },
    },
    {
        "key": "fraud-protection",
        "category": "safety",
        "tags": ["firibgarlik", "fraud", "xavfsizlik", "himoya"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Firibgarlikdan himoyalanish",
            "ru": "Защита от мошенничества",
            "en": "Protecting against fraud",
        },
        "content": {
            "uz": (
                "Belgilar: bozor narxidan keskin past taklif, shoshiltirish («bugun "
                "to'lasangiz arzon»), oldindan katta summani naqd talab qilish, "
                "hujjatlarni ko'rsatishdan qochish, aloqa faqat messenjerda bo'lishi. "
                "Himoya: to'lovni rasmiy yo'l bilan (bank/notarial), hujjatlarni "
                "tekshirish, shaxsni tasdiqlash, mustaqil mutaxassis bilan maslahatlashish."
            ),
            "ru": (
                "Признаки: цена сильно ниже рынка, давление («сегодня дешевле»), "
                "требование крупной предоплаты наличными, уклонение от показа "
                "документов, общение только в мессенджере. Защита: оплата официально "
                "(банк/нотариус), проверка документов, подтверждение личности, "
                "консультация независимого специалиста."
            ),
            "en": (
                "Red flags: price far below market, pressure («cheaper today»), demand "
                "for large cash prepayment, avoiding documents, contact only via "
                "messenger. Protection: pay officially (bank/notary), verify documents, "
                "confirm identity, consult an independent expert."
            ),
        },
    },
    {
        "key": "choosing-builder",
        "category": "construction",
        "tags": ["usta", "builder", "quruvchi", "tanlash"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Quruvchi yoki usta tanlash",
            "ru": "Как выбрать строителя или мастера",
            "en": "Choosing a builder or craftsman",
        },
        "content": {
            "uz": (
                "Reyting va mijozlar sharhlarini o'rganing, tugallangan obyektlardan "
                "namunani ko'ring, yozma shartnoma va smeta tuzing, to'lovni bosqichlar "
                "bo'yicha (avans — ish bajarilishi) kelishing, kafolat muddatini yozib "
                "qo'ying. Bir nechta nomzoddan smeta oling va solishtiring."
            ),
            "ru": (
                "Изучите рейтинг и отзывы, посмотрите завершённые объекты, заключите "
                "письменный договор и смету, договоритесь об оплате по этапам (аванс — "
                "за выполненную работу), зафиксируйте гарантийный срок. Соберите сметы "
                "у нескольких кандидатов и сравните."
            ),
            "en": (
                "Study ratings and reviews, view completed projects, make a written "
                "contract and estimate, agree on staged payment (advance per completed "
                "work), and fix a warranty period. Get estimates from several candidates "
                "and compare."
            ),
        },
    },
    {
        "key": "architect-services",
        "category": "construction",
        "tags": ["arxitektor", "architect", "loyiha", "chizma"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Arxitektor xizmatlari",
            "ru": "Услуги архитектора",
            "en": "Architect services",
        },
        "content": {
            "uz": (
                "Arxitektor loyiha hujjatlari (chizmalar, rejalar, konstruktiv va "
                "muhandislik yechimlari) tayyorlaydi, ruxsatnoma uchun hujjatlarda "
                "yordam beradi va qurilishni mualliflik nazorati bilan kuzatadi. Xizmat "
                "narxi obyekt murakkabligi va maydoniga qarab belgilanadi. Tajriba, "
                "litsenziya va portfolioni tekshiring."
            ),
            "ru": (
                "Архитектор готовит проектную документацию (чертежи, планы, "
                "конструктивные и инженерные решения), помогает с документами для "
                "разрешений и ведёт авторский надзор. Стоимость зависит от сложности и "
                "площади. Проверьте опыт, лицензию и портфолио."
            ),
            "en": (
                "An architect prepares project documentation (drawings, plans, "
                "structural and engineering solutions), helps with permit documents and "
                "does author supervision. Price depends on complexity and area. Check "
                "experience, license and portfolio."
            ),
        },
    },
    {
        "key": "rental-market",
        "category": "market",
        "tags": ["ijara", "rent", "аренда", "depozit", "shartnoma"],
        "source": SRC_GUIDE,
        "title": {
            "uz": "Ijara bozori bo'yicha maslahat",
            "ru": "Советы по аренде жилья",
            "en": "Rental market advice",
        },
        "content": {
            "uz": (
                "Ijara shartnomasini yozma tuzing: muddat, to'lov summasi va sanasi, "
                "kommunal to'lovlar kim to'lashi, depozit (kafolat to'lovi) va uyni "
                "qaytarish shartlari. Uy holatini rasmlar bilan qayd eting, hisoblagich "
                "ko'rsatkichlarini egasi bilan yozib oling. Oldindan ko'rmasdan to'lov "
                "talab qilinsa — firibgarlik bo'lishi mumkin."
            ),
            "ru": (
                "Составьте письменный договор аренды: срок, сумма и дата оплаты, кто "
                "платит коммунальные, депозит и условия возврата. Зафиксируйте "
                "состояние жилья фото, спишите показания счётчиков с собственником. "
                "Если просят оплату без осмотра — это может быть мошенничество."
            ),
            "en": (
                "Make a written lease: term, amount and payment date, who pays "
                "utilities, deposit and return conditions. Record the condition with "
                "photos and note meter readings with the owner. Payment demanded without "
                "viewing may be fraud."
            ),
        },
    },
    {
        "key": "market-trends",
        "category": "market",
        "tags": ["bozor", "market", "tendensiya", "trend"],
        "source": SRC_MARKET,
        "title": {
            "uz": "Ko'chmas mulk bozori tendensiyalari",
            "ru": "Тенденции рынка недвижимости",
            "en": "Real estate market trends",
        },
        "content": {
            "uz": (
                "Bozorga aholi o'sishi, kredit shartlari (ipoteka stavkalari), "
                "infratuzilma rivoji (metrolar, yo'llar), materiallar narxi va davlat "
                "dasturlari ta'sir qiladi. Narxlar hudud bo'yicha bir tekis o'zgarmaydi. "
                "Qaror qabul qilishdan oldin bir necha oylik dinamikani va o'xshash "
                "e'lonlarni kuzating."
            ),
            "ru": (
                "На рынок влияют рост населения, условия кредитов (ставки ипотеки), "
                "развитие инфраструктуры (метро, дороги), цены на материалы и "
                "госпрограммы. Цены меняются неравномерно по районам. Перед решением "
                "понаблюдайте за динамикой за несколько месяцев и похожими "
                "объявлениями."
            ),
            "en": (
                "The market is driven by population growth, credit conditions (mortgage "
                "rates), infrastructure development (metro, roads), material prices and "
                "state programs. Prices change unevenly by district. Before deciding, "
                "watch dynamics over months and similar listings."
            ),
        },
    },
    {
        "key": "land-plot",
        "category": "legal",
        "tags": ["yer", "uchastka", "land", "plot", "kadastr"],
        "source": SRC_LEGAL,
        "title": {
            "uz": "Yer uchastkasi tanlash va tekshirish",
            "ru": "Выбор и проверка земельного участка",
            "en": "Choosing and verifying a land plot",
        },
        "content": {
            "uz": (
                "Yer tanlashda maqsadli vazifasi (qurilishga mosligi), kadastr "
                "hujjatlari, elektr/gaz/suv yaqinligi, yo'l va infratuzilma, suv "
                "toshqin/ko'chki xavfi hisobga olinadi. Yer toifasi (qishloq xo'jaligi "
                "yoki qurilish) qurilish ruxsatiga bevosita ta'sir qiladi — oldindan "
                "aniqlang."
            ),
            "ru": (
                "При выборе участка учитывают его назначение (пригодность под "
                "строительство), кадастровые документы, близость света/газа/воды, дороги "
                "и инфраструктуру, риск затопления/оползня. Категория земли "
                "(сельхоз или строительство) напрямую влияет на разрешение — уточните "
                "заранее."
            ),
            "en": (
                "When choosing a plot, consider its purpose (suitability for "
                "construction), cadastre documents, proximity of power/gas/water, roads "
                "and infrastructure, flood/landslide risk. Land category (agricultural "
                "vs construction) directly affects permits — confirm in advance."
            ),
        },
    },
    {
        "key": "platform-listing",
        "category": "platform",
        "tags": ["e'lon", "listing", "sayt", "joylashtirish"],
        "source": SRC_PLATFORM,
        "title": {
            "uz": "Saytda e'lon joylashtirish",
            "ru": "Размещение объявления на сайте",
            "en": "Posting a listing on the site",
        },
        "content": {
            "uz": (
                "Hisobingizga kirib, «E'lon berish» tugmasini bosib, obyekt "
                "ma'lumotlarini (tur, narx, maydon, manzil, tavsif, rasmlar) "
                "to'ldirasiz. Sifatli va haqiqiy rasmlar qo'shsangiz, e'lon ko'proq "
                "e'tibor tortadi. Har bir e'lon admin tomonidan tekshirilishi mumkin."
            ),
            "ru": (
                "Войдите в аккаунт, нажмите «Подать объявление» и заполните данные "
                "объекта (тип, цена, площадь, адрес, описание, фото). Качественные и "
                "реальные фото привлекают больше внимания. Объявление может проверяться "
                "администратором."
            ),
            "en": (
                "Log in, press 'Post listing' and fill in the object details (type, "
                "price, area, address, description, photos). Quality, real photos "
                "attract more attention. Each listing may be reviewed by an admin."
            ),
        },
    },
    {
        "key": "platform-subscription",
        "category": "platform",
        "tags": ["obuna", "subscription", "tarif", "xizmat"],
        "source": SRC_PLATFORM,
        "title": {
            "uz": "Obuna va imkoniyatlar",
            "ru": "Подписка и возможности",
            "en": "Subscription and features",
        },
        "content": {
            "uz": (
                "Obuna orqali qo'shimcha imkoniyatlar (ko'proq e'lon joylashtirish, "
                "ustuvor ko'rsatish, statistika) ochiladi. Obuna turlari va narxlari "
                "«Obuna» sahifasida ko'rsatilgan. To'lov platforma kabineti orqali "
                "amalga oshiriladi."
            ),
            "ru": (
                "Подписка открывает дополнительные возможности (больше объявлений, "
                "приоритетный показ, статистика). Виды и цены подписки указаны на "
                "странице «Подписка». Оплата производится в кабинете платформы."
            ),
            "en": (
                "A subscription unlocks extra features (more listings, priority "
                "display, statistics). Types and prices are shown on the 'Subscription' "
                "page. Payment is made in the platform dashboard."
            ),
        },
    },
    {
        "key": "platform-chat",
        "category": "platform",
        "tags": ["chat", "aloqa", "xabar", "contact"],
        "source": SRC_PLATFORM,
        "title": {
            "uz": "Xavfsiz chat orqali aloqa",
            "ru": "Связь через безопасный чат",
            "en": "Contact via secure chat",
        },
        "content": {
            "uz": (
                "Sotuvchi, usta va arxitektorlar bilan platforma ichidagi shifrlangan "
                "chat orqali bog'lanishingiz mumkin. Chatda shaxsiy ma'lumotlarni (karta "
                "raqami, parol) yubormang. Uchrashuvni ochiq joyda belgilang. Shubhali "
                "foydalanuvchi haqida adminga shikoyat qilishingiz mumkin."
            ),
            "ru": (
                "Связывайтесь с продавцами, мастерами и архитекторами через встроенный "
                "защищённый чат. Не отправляйте личные данные (номер карты, пароль). "
                "Встречи назначайте в людном месте. На подозрительного пользователя "
                "можно пожаловаться администратору."
            ),
            "en": (
                "Contact sellers, craftsmen and architects via the built-in secure "
                "chat. Never send personal data (card number, password). Meet in public "
                "places. You can report a suspicious user to the admin."
            ),
        },
    },
    {
        "key": "platform-ai-assistant",
        "category": "platform",
        "tags": ["ai", "yordamchi", "assistant", "imkoniyat"],
        "source": SRC_PLATFORM,
        "title": {
            "uz": "AI yordamchi imkoniyatlari",
            "ru": "Возможности AI-помощника",
            "en": "AI assistant capabilities",
        },
        "content": {
            "uz": (
                "AI yordamchi ko'chmas mulk, qurilish, materiallar, ipoteka, huquqiy va "
                "soliq masalalari hamda saytdan foydalanish bo'yicha savollarga javob "
                "beradi. U bilim bazasi va manbalarga tayanadi, lekin rasmiy "
                "yuridik/moliya xulosasini almashtirmaydi — muhim qarorlardan oldin "
                "mutaxassis bilan maslahatlashing."
            ),
            "ru": (
                "AI-помощник отвечает на вопросы о недвижимости, строительстве, "
                "материалах, ипотеке, юридических и налоговых аспектах, а также о "
                "работе сайта. Он опирается на базу знаний и источники, но не заменяет "
                "официальное юридическое/финансовое заключение — перед важными "
                "решениями консультируйтесь со специалистом."
            ),
            "en": (
                "The AI assistant answers questions about real estate, construction, "
                "materials, mortgage, legal and tax matters, and how to use the site. It "
                "relies on a knowledge base and sources but does not replace official "
                "legal/financial advice — consult a specialist before important "
                "decisions."
            ),
        },
    },
]
