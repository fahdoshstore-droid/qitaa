'use strict';

const money = n => Math.round((n + Number.EPSILON) * 100) / 100;
const key = value => String(value ?? '').trim().toUpperCase().replace(/[-. /]/g, '');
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
  // Evidence the review text depends on: VIN/catalog check, where the shipping figure came from, Fahad's approval.
  for (const k of ['fitmentReference','shippingSource','approvedBy']) req[k] = String(req[k] ?? '').trim().slice(0,300);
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
  const deliveredRaw = partsRaw==null || shippingSar==null ? null : partsRaw+shippingSar;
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
  const pending = [];
  if (partsSar==null) pending.push('parts_or_fx');
  if (shippingSar==null) pending.push('shipping');
  else if (!req.shippingSource) pending.push('shipping_source');
  if (feesSar==null) pending.push('fees_and_taxes');
  if (!req.fitmentReference) pending.push('fitment');
  if (!req.approvedBy) pending.push('approval');
  const {shippingSource,approvedBy} = req;
  const summary = {weightKg,partsSar,shippingSar,shippingSource,deliveredSar,feesSar,landedSar,commission,duties,approvedBy,pending};
  const pair = sar => ({sar,usd:money(sar/req.fx.USD)});
  const fee = landedSar==null ? null : money(landedSar*commission);
  const cost = landedSar==null ? null : {
    currency:'SAR',exchangeRate:req.fx.USD,weight:{totalKg:weightKg},
    parts:pair(partsSar),shipping:pair(shippingSar),fees:{...pair(feesSar),...duties},
    landedCost:pair(landedSar),commission:{rate:commission,...pair(fee)},
    sellingPrice:pair(money(landedSar+fee))
  };
  return {summary,cost,whatsapp: pending.length ? null :
    [String(req.car??''),...lines.map(l=>l.brand+' '+l.partNumber+' × '+l.qty),
     'الإجمالي شامل الشحن والجمارك والضريبة '+cost.sellingPrice.sar.toFixed(2)+' ريال'].join('\n')};
}
module.exports = {money, key, check, normalize, summarize};
