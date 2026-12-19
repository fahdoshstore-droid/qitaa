# QITAA | التوريد الإقليمي

## الحالة وطريقة العمل المثبتة (ديسمبر 2026)

- [docs/STATUS.md](docs/STATUS.md): ما بُني وما ثبت وما زال نموذجًا أوليًا
- [docs/WORKFLOW.md](docs/WORKFLOW.md): طريقة العمل المثبتة ومعادلة التسعير
- [docs/SOURCING_SOP.md](docs/SOURCING_SOP.md): إجراء التوريد والتسعير خطوة بخطوة

معادلة التسعير المعتمدة: الأساس = (القطع + الشحن) بالريال، الجمارك 5% من الأساس، الضريبة 15% من (الأساس + الجمارك)، العمولة 20% من التكلفة الواصلة. المحرك يحسب الجمارك والضريبة تلقائيًا بهذه المعادلة إذا لم يُدخل `feesSar`. المبلغ المُدخل يدويًا (حتى صفر) يُحترم. النسب قابلة للتعديل عبر `customsRate` و`vatRate`.


تشغيل محلي على Node 22.12+ وPython 3.9+ مع مكتبات المشروع.

```sh
npm ci
python3 -m pip install -r requirements.txt -r requirements-dev.txt
npm test
python3 -m pytest -q
npm run unified
```

افتح [التوريد](http://127.0.0.1:3456/source) أو [الكتالوج التجريبي](http://127.0.0.1:3456/). اختر ملف JSON لطلب واحد أو أدخل رقم المصنع والعلامة والكمية. احفظ المسودة من زر الاحتساب، أو احفظها في [سجل الطلبات](http://127.0.0.1:3456/orders). خدمة Express المستقلة عبر `npm start` تحتفظ بمسار الإحصاءات. لا تشغّل الخدمتين على نفس المنفذ.

## Integration

FastAPI keeps the dialect catalog, webhook and JSONL leads. An OEM list separated by commas can be confirmed in the webhook and imported as a single record for operator review. The UI, Express, FastAPI and CLI use server/sourcing.js. A new process handles each FastAPI sourcing call. This is a local pilot without public authentication. Do not expose it publicly.

- POST /api/parts/source accepts parts with partNumber or oem, brand, qty and optional weightKg per unit. Region accepts usa, uk, china or all. GET /api/parts/search/{number} accepts region and brand.
- POST /api/parts/add-to-cart validates selections and returns a draft grouped by seller. A draft is never a purchase or a verified merchant cart. The local RockAuto script requires exact brand and a verifiable row. Store sessions and payment require a human.
- Run `node server/cli.js source < request.json` or `node server/cli.js cart < request.json`. Never commit customer input.
- Optional EBAY_ACCESS_TOKEN enables Browse search and item detail by item location US, GB or CN. Export it in the process environment. Website results require structured evidence. Missing markup, HTTP failures and no matching listings have different states. Product identifiers and seller statements do not authenticate a part or guarantee fitment. Results rank merchandise only. Confirm inventory and fitment before checkout.
- Set fx.GBP and fx.CNY in SAR per unit. USD defaults to 3.75. Explicit commission 0 is respected. API defaults to 0.20 if omitted. The UI starts at 20%. Supply shippingSar including domestic and international shipments. Customs (5%) and VAT (15%) are computed when feesSar is omitted; an explicit feesSar, including 0, overrides them. Unknown amounts prevent a final total. A fitmentReference is required to generate a review text. Nothing is sent.
- [Shop & Ship](https://www.shopandship.com/ar/ratecalculator) requires the real packed weight per shipment. The UI takes manual rates.

## Open source review

[ebay-api](https://github.com/hendt/ebay-api) documents Browse. The existing axios integration uses Browse directly. [ae_sdk](https://github.com/moh3a/ae_sdk) is an option when AliExpress credentials and scope are available. [rockauto-mcp](https://github.com/BrianLeishman/rockauto-mcp) is a catalog research option. No new SDK was installed. Live seller and shipping tests require connectivity. The automated supplier tests use fixtures.

## سجل الطلبات

سجل واحد لكل الطلبات في `data/orders.json` (خارج git). لا يحفظ أسماء العملاء ولا أرقامهم.

- `POST /api/orders` يحفظ طلبًا أو قائمة طلبات. إذا احتوى الطلب على `parts` تُحسب مبالغه بنفس محرك `/api/parts/add-to-cart`.
- `GET /api/orders` يعرض الطلبات مع المحصّل وعدد كل حالة. `GET /api/orders/{id}` لطلب واحد.
- `PATCH /api/orders/{id}` يغيّر الحالة، أو مدخلات طلب المحرك (`inputs`) فيُعاد حسابه من المحرك. إجماليات طلبات المحرك لا تُعدَّل يدويًا، وكل تغيير حالة يُسجَّل في `history`. الطلبات اليدوية للتاريخ فقط ولا تُعتمد من السجل.
- الحالات بالترتيب: draft، approved، quoted، invoiced، paid، purchased، shipped، delivered، cancelled.
- الحالة تتقدم خطوة واحدة فقط (الحقل `next` في `GET /api/orders` يبيّن المسموح). لا تتقدم وفي `pending` شيء، والخروج من draft يحتاج `approvedBy` و`approvedTotalSar` مساوياً لسعر البيع، وسعر بيع لا يقل عن التكلفة الواصلة. بعد الاعتماد تُقفل المبالغ إلا `collectedSar`.
- صفحة [/orders](http://127.0.0.1:3456/orders) تعرض السجل وتغيّر الحالة.

## الحماية

مأخوذة من مراجعة qitaa-fixed (19 ديسمبر 2026)، ومطبقة على الخدمتين (FastAPI وExpress).

- `QITAA_API_KEY`: إذا ضُبط، مسارات القطع والسلة والسجل والإحصاءات تطلب الترويسة `x-api-key`. صفحتا `/source` و`/orders` تطلبان المفتاح مرة واحدة وتحفظانه في المتصفح. إذا تُرك فارغًا تعمل الخدمة محليًا بلا مفتاح.
- `RATE_LIMIT_PER_MINUTE`: حد الطلبات لكل عنوان IP في الدقيقة (الافتراضي 60)، ويشمل `/webhook`.
- حجم الطلب 100 كيلوبايت كحد أقصى. CORS مغلق افتراضيًا، وتُفتح النطاقات عبر `CORS_ORIGINS`.
- إحصاءات Supabase تعمل فقط مع `QITAA_SUPABASE_URL` و`QITAA_SUPABASE_ANON_KEY`، بلا عنوان افتراضي.
- لم يُنقل تقدير الشحن بـ 18 دولار للكيلو من تلك المراجعة: السعر النهائي يبقى مشروطًا بالشحن الفعلي من السلة.
