# تركيبة نظام قطع (QITAA)

## الصورة العامة
```
العميل (واتساب)
     │
     ▼
┌──────────────────────────── bridge (dheeb-ecosystem/bridge/) ───┐
│ whatsapp-listener.js   ← يستقبل رسائل واتساب                    │
│ dheeb-parts-complete.js ← منطق القطع الكامل (التوجيه للبوت/API) │
└─────────────────────────────────────────────────────────────────┘
     │
     ▼
┌── بوتات qitaa (آلة حالات) ──┐     ┌── FastAPI (app/) ──────────────┐
│ INITIAL → CAR_ASKED →        │────▶│ /webhook  /api/parts/search    │
│ PART_ASKED → CONFIRMED       │     │ قاموس اللهجة + كتالوج + leads  │
└──────────────────────────────┘     └───────────────┬────────────────┘
                                                     │ (فرع feature/unified-sourcing)
                                                     ▼
                                ┌── Express / Node (server/) ────────┐
                                │ usa-agent: RockAuto, eBay, GMPG     │
                                │ uk-agent, china-agent (الفرع فقط)  │
                                │ حساب التكلفة الواصلة + رسالة عربية │
                                └───────────────┬─────────────────────┘
                                                ▼
                                   تسعيرة ← موافقة فهد ← العميل
```

## 1) bridge — `~/dheeb-ecosystem/bridge/`
| الملف | الدور المتوقع |
|---|---|
| `whatsapp-listener.js` | يستمع لرسائل واتساب الواردة ويمررها |
| `dheeb-parts-complete.js` | منطق نظام القطع الكامل الذي يربط الرسائل بالبوت والتسعير |

> **لم يُعثر على هذه الملفات.** لا يوجد مجلد `~/dheeb-ecosystem` على الماك، ولا أي ملف بالاسمين أعلاه، ولا إشارة لهما في المستودع. الوثائق القديمة (`~/dheeb-workspace/SYSTEM-ARCHITECTURE.md` و `DHEEB-ECOSYSTEM-MAP.md`، فبراير 2026) تذكر أن `dheeb-ecosystem/bridge/` كان على السيرفر (`/home/ubuntu/`) وملفه الرئيسي `dheeb-bridge.js`، وتذكر في نفس الوقت أنه "غير موجود بالكامل". الأقرب الموجود محلياً هو Orchestrator Bot الموثّق في `dheeb-parts-system/agents/orchestrator/` (واتساب + Redis) — وهو أيضاً على السيرفر وغير موجود محلياً.
>
> الوصف في الجدول مبني على أسماء الملفات والطلب فقط، **لم يُتحقق منه من الكود**.

## 2) بوتات qitaa
| النسخة | المسار | الحالة |
|---|---|---|
| v1 / v2 (Node + Express) | `~/dheeb-workspace/projects/qitaa/scripts/qitaa-bot.js`, `qitaa-bot-v2.js` | السعر **عشوائي** (`generatePrice`)، الحفظ إلى Google Sheets (`saveToSheet`) |
| Python (منقولة من v2) | `app/bot.py` | السعر من الكتالوج (رقم OEM + التوفر)؛ إن لم توجد القطعة يُسجَّل الطلب `sourcing: manual` بدون سعر |

آلة الحالات:
1. `INITIAL` — يطلب "موديل السيارة + القطعة". أي نص أطول من 3 أحرف يُسجَّل كسيارة.
2. `CAR_ASKED` — يستقبل القطعة. إذا كانت أرقام OEM مفصولة بفواصل تُحفظ للمراجعة الإقليمية (`regional_review`)؛ وإلا يبحث في الكتالوج.
3. `PART_ASKED` — ينتظر "نعم" ثم يحفظ الطلب في `data/leads.jsonl`.
4. `CONFIRMED` — "تم التسجيل بالفعل". كلمة `reset` أو `جديد` تبدأ من جديد.

إرسال الرد الفعلي لواتساب Business API **غير موصول** — `/webhook` يرجّع نص الرد فقط.

## 3) FastAPI — `app/`
الموقع: `~/qitaa-unified` ونسخة مطوّرة في فرع `feature/unified-sourcing` (نسخة محلية في `~/Documents/Codex/2026-12-17/new-chat-3/QITAA`، **غير مرفوعة** وليست في `main`).

| المسار | الوظيفة |
|---|---|
| `GET /health` | حالة الخدمة وعدد الجلسات |
| `POST /api/parts/search` | بحث باللهجة (query, brand, condition, origin) |
| `POST /webhook` | `{from, message}` → رد البوت |
| `GET /`, `/pitch`, `/source` | واجهات HTML |
| `app/sourcing.py` (الفرع فقط) | يمرر طلبات التوريد الإقليمي إلى `server/cli.js` |

الملفات: `catalog.py` (القاموس + كتالوج ديمو من 14 قطعة)، `search.py` (بحث ثابت بدون LLM)، `bot.py`، `leads.py` (JSONL مؤقت بدل Sheets/Supabase).

التشغيل: `uvicorn app.main:app --port 8000` (أو `npm run unified` في الفرع على المنفذ 3456).

## 4) خدمة Node — `server/` (هذا المستودع، فرع `main`)
- `server/index.js` — Express على المنفذ 3456.
- `server/routes/api.js` — `POST /api/parts/source`، `GET /api/parts/search/:partNumber`، `POST /api/parts/add-to-cart`، `GET /api/agents`، `GET /api/stats` (يقرأ جدول `qitaa_orders` من Supabase إن كانت متغيرات البيئة موجودة).
- `server/agents/usa-agent.js` — بحث متوازي في RockAuto و eBay و GMPartsGiant، أفضل سعر، التكلفة الواصلة، ورسالة واتساب عربية.
- `server/agents/parts-agent.js` — موجّه حسب المنطقة؛ بريطانيا والصين **TODO** في `main`.
- سكربتات Puppeteer لسلة RockAuto (`open-rockauto.js`, `test-*-cart.js`). السلة دائماً مسودة — الدفع يدوي.

## 5) الدفع
| الطريقة | الحالة |
|---|---|
| تحويل بنكي | مفعّل |
| STC Pay | مفعّل |
| **Tabby** | **موقف حالياً** |
| **Tamara** | **موقف حالياً** |
| مدى، Apple Pay، الدفع عند الاستلام، PayPal | غير مفعّلة |

المصدر: مهارة `us-parts-sourcing-quote` (القسم 6). لا يوجد أي تكامل Tabby/Tamara في الكود.

## 6) ما هو غير موجود (حتى الآن)
- تكامل Shop and Ship / Aramex (لا API ولا حساب في الكود) — الشحن تقديري `$18/kg`.
- كتالوج حقيقي (الموجود 14 قطعة ديمو؛ Supabase مخطط).
- إرسال واتساب فعلي.
- وكلاء أوروبا والصين في `main`.

## الأسرار والإعدادات
الإعدادات عبر متغيرات البيئة (انظر `.env.example` لأسماء المتغيرات فقط). **لا تُكتب أي مفاتيح في التوثيق ولا تُرفع ملفات `.env`.**
