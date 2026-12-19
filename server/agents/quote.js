'use strict';

const money = n => Math.round((n + Number.EPSILON) * 100) / 100;
const key = value => String(value ?? '').trim().toUpperCase().replace(/[-. /]/g, '');
// Literal part-number match (case-insensitive only). Formatting variants need explicit confirmation.
const exact = (a, b) => !!String(a ?? '').trim() && String(a ?? '').trim().toUpperCase()===String(b ?? '').trim().toUpperCase();

// Approved QITAA rates. A customer quote is only produced on these.
const APPROVED = {customsRate:.05, vatRate:.15, commission:.20};
const SHIPPING_HOSTS = ['www.shopandship.com','shopandship.com','www.aramex.com','www.rockauto.com',
  'www.moparpartsgiant.com','www.gmpartsgiant.com','www.ebay.com','www.ebay.co.uk','www.autodoc.co.uk'];
const approvers = () => String(process.env.QITAA_APPROVERS || 'Fahad').split(',').map(s=>s.trim().toLowerCase()).filter(Boolean);
function httpsUrl(value, hosts) {
  try {
    const u = new URL(String(value ?? ''));
    return u.protocol==='https:' && !u.username && !u.password && (!hosts || hosts.includes(u.hostname)) ? u.href : null;
  } catch { return null; }
}
// Structured evidence. Anything malformed or free text counts as missing.
function fitmentEvidence(f) {
  const vin = String(f?.vin ?? '').trim().toUpperCase();
  if (!/^[A-HJ-NPR-Z0-9]{17}$/.test(vin)) return null;
  const catalogUrl = f?.catalogUrl == null || f.catalogUrl==='' ? null : httpsUrl(f.catalogUrl);
  return f?.catalogUrl && !catalogUrl ? null : {vin, catalogUrl};
}
// Dates are Riyadh calendar days (UTC+3, no DST): today back to 30 days ago; never a future day.
const RIYADH_MS = 3 * 3600e3;
const riyadhDay = ms => new Date(ms + RIYADH_MS).toISOString().slice(0,10);
function shippingEvidence(e, now = Date.now()) {
  const url = httpsUrl(e?.url, SHIPPING_HOSTS);
  const day = String(e?.checkedOn ?? '');
  if (!url || !/^\d{4}-\d{2}-\d{2}$/.test(day)) return null;
  const t = Date.parse(day + 'T00:00:00Z');
  if (!Number.isFinite(t) || new Date(t).toISOString().slice(0,10) !== day) return null; // month 13, 30 Feb ...
  const today = riyadhDay(now), oldest = riyadhDay(now - 30 * 864e5);
  return day <= today && day >= oldest ? {url, checkedOn:day} : null;
}
function approvalEvidence(a) {
  const by = String(a?.by ?? '').trim();
  return by && approvers().includes(by.toLowerCase()) && Number.isFinite(a?.totalSar) ? {by, totalSar:a.totalSar} : null;
}
function check(condition, message) {
  if (!condition) throw Object.assign(new Error(message), {status:400});
}
function number(n, label, min=0, max=1e8) {
  check(Number.isFinite(n) && n >= min && n <= max, 'Invalid ' + label);
  return n;
}
function normalize(input, options={}) {
  const req = {...options, ...(Array.isArray(input) ? {parts:input} : input)};
  if (!req.parts && req.oem_number) req.parts = [{oem:req.oem_number}];
  check(Array.isArray(req.parts) && req.parts.length && req.parts.length <= 20, '1–20 parts required');
  const seen = new Set();
  req.parts = req.parts.map(p => {
    const partNumber = String(p?.partNumber ?? p?.oem ?? '').trim();
    const brand = String(p?.brand ?? '').trim();
    check(/^[a-z0-9][a-z0-9 ._/-]{0,63}$/i.test(partNumber) && brand.length <= 80, 'Invalid part number or brand');
    const id = key(brand) + ':' + key(partNumber);
    check(!seen.has(id), 'Combine duplicate part quantities');
    seen.add(id);
    const qty = number(p.qty ?? 1, 'qty', 1, 1000);
    check(Number.isInteger(qty), 'Integer qty required');
    const weightKg = p.weightKg == null ? null : number(p.weightKg, 'kg', .000001, 10000);
    return {partNumber, brand, qty, weightKg, name:String(p.name ?? '').slice(0,180)};
  });
  req.commission = number(req.commission ?? req.commission_rate ?? .2, 'commission', 0, 1);
  req.shippingSar = req.shippingSar ?? req.shipping_sar ?? null;
  for (const k of ['shippingSar','feesSar']) if (req[k]!=null) number(req[k],k);
  // Proven QITAA formula: customs on (parts + shipping), VAT on (base + customs).
  // Evidence the customer text depends on: VIN, a dated shipping source, and Fahad's approval of this exact total.
  req.fitment = fitmentEvidence(req.fitment);
  req.shippingEvidence = shippingEvidence(req.shippingEvidence);
  req.approval = approvalEvidence(req.approval);
  req.customsRate = number(req.customsRate ?? .05, 'customsRate', 0, 1);
  req.vatRate = number(req.vatRate ?? .15, 'vatRate', 0, 1);
  req.fx = {USD:number(req.fx?.USD ?? 3.75,'USD',.0001,1000),SAR:1,
    GBP:req.fx?.GBP ?? null,CNY:req.fx?.CNY ?? null};
  for (const k of ['GBP','CNY']) if (req.fx[k]!=null) number(req.fx[k],k,.0001,1000);
  return req;
}

// Native unit prices before freight. Fees are explicit (feesSar) or computed from the proven formula.
function summarize(lines, req) {
  const weightKg = lines.every(p=>p.weightKg != null)
    ? Number(lines.reduce((t,p)=>t+p.weightKg*p.qty,0).toFixed(5)) : null;
  const totals = lines.map(p => {
    const unit = p.selected?.price, rate = req.fx[p.selected?.currency];
    return unit > 0 && rate > 0 ? unit*rate*p.qty : null;
  });
  const partsRaw = totals.includes(null) ? null : totals.reduce((a,b)=>a+b,0);
  const partsSar = partsRaw==null ? null : money(partsRaw);
  const {shippingSar,commission,customsRate,vatRate} = req;
  // A shipping figure without valid, unexpired evidence is treated as unknown: no total at all.
  const deliveredRaw = partsRaw==null || shippingSar==null || !req.shippingEvidence ? null : partsRaw+shippingSar;
  const deliveredSar = deliveredRaw==null ? null : money(deliveredRaw);
  let duties = null, feesRaw = req.feesSar ?? null;
  if (feesRaw != null) duties = {source:'manual'};
  else if (deliveredRaw != null) {
    const customs = deliveredRaw*customsRate, vat = (deliveredRaw+customs)*vatRate;
    feesRaw = customs+vat;
    duties = {source:'formula',customsRate,vatRate,customsSar:money(customs),vatSar:money(vat)};
  }
  const feesSar = feesRaw==null ? null : money(feesRaw);
  const landedSar = deliveredRaw==null || feesRaw==null ? null : money(deliveredRaw+feesRaw);
  const pair = sar => ({sar,usd:money(sar/req.fx.USD)});
  const fee = landedSar==null ? null : money(landedSar*commission);
  const cost = landedSar==null ? null : {
    currency:'SAR',exchangeRate:req.fx.USD,weight:{totalKg:weightKg},
    parts:pair(partsSar),shipping:pair(shippingSar),fees:{...pair(feesSar),...duties},
    landedCost:pair(landedSar),commission:{rate:commission,...pair(fee)},
    sellingPrice:pair(money(landedSar+fee))
  };
  const standardRates = commission===APPROVED.commission && customsRate===APPROVED.customsRate &&
    vatRate===APPROVED.vatRate && duties?.source!=='manual';
  const {fitment,shippingEvidence:shipping,approval} = req;
  const approvedTotal = !!(approval && cost && Math.abs(approval.totalSar-cost.sellingPrice.sar) < .005);
  const pending = [];
  if (partsSar==null) pending.push('parts_or_fx');
  if (shippingSar==null) pending.push('shipping');
  else if (!shipping) pending.push('shipping_source');
  if (feesSar==null) pending.push('fees_and_taxes');
  if (!standardRates) pending.push('rates');
  if (!fitment) pending.push('fitment');
  if (!approvedTotal) pending.push('approval');
  const summary = {weightKg,partsSar,shippingSar,deliveredSar,feesSar,landedSar,commission,duties,
    standardRates,fitment,shippingEvidence:shipping,approval,approvedTotal,pending};
  return {summary,cost,whatsapp: pending.length ? null :
    [String(req.car??''),...lines.map(l=>l.brand+' '+l.partNumber+' × '+l.qty),
     'الإجمالي شامل الشحن والجمارك والضريبة '+cost.sellingPrice.sar.toFixed(2)+' ريال'].join('\n')};
}
module.exports = {money, key, exact, check, normalize, summarize, APPROVED, SHIPPING_HOSTS, shippingEvidence, riyadhDay};
