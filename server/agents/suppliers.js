'use strict';

const axios = require('axios');
const cheerio = require('cheerio');
const {key, exact} = require('./quote');
const {safeLink} = require('./cart');

const markets = {
  usa:   {country:'US', site:'EBAY_US', domain:'www.ebay.com', name:'USA', icon:'🇺🇸'},
  uk:    {country:'GB', site:'EBAY_GB', domain:'www.ebay.co.uk', name:'UK', icon:'🇬🇧'},
  china: {country:'CN', site:'EBAY_US', domain:'www.ebay.com', name:'China', icon:'🇨🇳'}
};
function searchLinks(region, part) {
  const pn = encodeURIComponent(part.partNumber);
  const q = encodeURIComponent((part.brand+' '+part.partNumber).trim());
  const ebay = 'https://'+markets[region].domain+'/sch/i.html?_nkw='+q+'&LH_BIN=1&LH_ItemCondition=1000'+
    (region==='china'?'&_salic=45&LH_PrefLoc=5':'&LH_PrefLoc=1');
  if (region==='usa') return {ebay,
    rockauto:'https://www.rockauto.com/en/partsearch/?partnum='+pn,
    gmpartsgiant:'https://www.gmpartsgiant.com/oem-parts/'+pn+'.html'};
  if (region==='uk') return {ebay,autodoc:'https://www.autodoc.co.uk/spares-search?keyword='+pn};
  return {ebay,aliexpress:'https://www.aliexpress.com/wholesale?SearchText='+q,
    alibaba:'https://www.alibaba.com/trade/search?SearchText='+q};
}
async function get(url,config={}) {
  const res = await axios.get(url,{timeout:6000,signal:AbortSignal.timeout(8000),
    maxRedirects:0,maxContentLength:4500000,...config});
  return res.data;
}
const many = x => Array.isArray(x) ? x : x==null ? [] : [x];
const same = (a,b) => !!key(a) && key(a)===key(b);
function eligible(o,p,region) {
  return exact(o.partNumber,p.partNumber) && key(o.brand) && (!p.brand || same(o.brand,p.brand)) &&
    o.country===markets[region].country && o.inStock && o.isNew && o.price>0 && Number.isFinite(o.price) &&
    ['USD','SAR','GBP','CNY'].includes(o.currency) && o.moq<=p.qty &&
    (o.available==null || o.available>=p.qty) && safeLink(o.url,region);
}
function structured(html, store, url, region) {
  const $ = cheerio.load(html);
  const rows=[];
  if (/captcha|verify you are human|access denied|robot check/i.test($('title').text())) throw Error('challenge');
  // Do not match cross-reference numbers, title tokens or unrelated page prices.
  if (store==='rockauto') {
    $('tr.listing-line, .listing-container').each((_,el)=>{
      const row=$(el);
      const field=selector=>row.find(selector).text().trim();
      const amount=field('.listing-price, [id^="price-"]').match(/^\$([\d,]+\.\d{2})$/);
      rows.push({partNumber:field('.listing-part-number, [id^="partnum-"]'),
        brand:field('.listing-brand, [id^="brand-"]'),price:amount?Number(amount[1].replaceAll(',','')):null,
        currency:'USD',country:'US',seller:'RockAuto',url,moq:1,
        inStock:/\bin stock\b/i.test(row.text()) && !/out of stock|not in stock/i.test(row.text()),
        isNew:!/\b(remanufactured|refurbished|used|reman)\b/i.test(row.text())});
    });
  }
  const products=[];
  function collect(x) {
    if (!x || typeof x!=='object') return;
    if (Array.isArray(x)) return x.forEach(collect);
    if (many(x['@type']).includes('Product')) products.push(x);
    for (const k of ['@graph','itemListElement','item','mainEntity']) if (x[k]) collect(x[k]);
  }
  $('script[type="application/ld+json"]').each((_,el)=>{
    try {collect(JSON.parse($(el).text()));} catch { /* malformed markup is not evidence */ }
  });
  for (const p of products) for (const o of many(p.offers)) {
    if (!many(o?.['@type']).includes('Offer')) continue;
    const country=o.availableAtOrFrom?.address?.addressCountry ?? o.shippingDetails?.shippingOrigin?.addressCountry;
    const origin=typeof country==='object'?country?.name:country;
    let link;
    try { link=new URL(o.url || p.url, url).href; } catch { continue; }
    if (!o.url && !p.url) continue;
    rows.push({partNumber:p.mpn,brand:p.brand?.name??p.brand,price:Number(o.price),
      currency:o.priceCurrency,moq:Number(o.eligibleQuantity?.minValue??(store==='alibaba'?NaN:1)),
      available:o.inventoryLevel?.value==null?null:Number(o.inventoryLevel.value),
      country:String(origin??'').toUpperCase(),seller:o.seller?.name||store,url:link,
      inStock:/(^|\/)InStock$/.test(o.availability),
      isNew:/(^|\/)NewCondition$/.test(o.itemCondition??p.itemCondition)});
  }
  return rows;
}

async function browse(part,region,read,token) {
  const {site,country}=markets[region];
  const root='https://api.ebay.com/buy/browse/v1';
  const headers={Authorization:'Bearer '+token,'X-EBAY-C-MARKETPLACE-ID':site};
  const data=await read(root+'/item_summary/search',{headers,params:{
    q:(part.brand+' '+part.partNumber).trim(),limit:5,
    filter:'itemLocationCountry:'+country+',buyingOptions:{FIXED_PRICE},conditionIds:{1000}'}});
  if (!Array.isArray(data?.itemSummaries) && data?.total!==0) throw Error('bad response');
  const hits=many(data.itemSummaries).filter(x=>x.itemId && x.itemLocation?.country===country).slice(0,3);
  const details=await Promise.allSettled(hits.map(x=>read(root+'/item/'+encodeURIComponent(x.itemId),{headers})));
  const rows=[];
  for (const result of details) {
    if (result.status!=='fulfilled') continue;
    const d=result.value;
    const aspect = regex => many(d.localizedAspects).find(a=>regex.test(a.name))?.value;
    const inventory=many(d.estimatedAvailabilities).find(a=>a.estimatedAvailabilityStatus==='IN_STOCK');
    rows.push({partNumber:d.mpn||aspect(/^(mpn|manufacturer part number)$/i),
      brand:d.brand||aspect(/^brand$/i),price:Number(d.price?.value),currency:d.price?.currency,
      url:d.itemWebUrl,country:d.itemLocation?.country,seller:d.seller?.username||'eBay',moq:1,
      available:inventory?.estimatedAvailableQuantity??null,
      inStock:!!inventory && many(d.buyingOptions).includes('FIXED_PRICE'),isNew:String(d.conditionId)==='1000'});
  }
  if (hits.length && !rows.length) throw Error('item details unavailable');
  return {rows, partial:details.some(r=>r.status==='rejected')};
}

// Assistant research sources (Google AI Mode, Meta Muse on Facebook). Leads only:
// never fetched by the engine, never priced, never auto-selected.
function researchLinks(part, car='') {
  const e=encodeURIComponent, item=[part.brand,part.partNumber].filter(Boolean).join(' ').trim();
  const q=[car,item].filter(Boolean).join(' ').trim();
  return {
    googleAi:'https://www.google.com/search?udm=50&q='+e(q+' OEM part number price'),
    facebookMarketplace:'https://www.facebook.com/marketplace/search/?query='+e(item),
    musePrompt:'ابحث في فيسبوك (Marketplace والمجموعات) عن '+item+' أصلي جديد'+(car?' لسيارة '+car:'')+
      ' في المنطقة الشرقية والسعودية. أعطني رابط كل إعلان والسعر والمدينة وتاريخ النشر. لا تتواصل مع أي بائع ولا تشتري شيئًا.',
  };
}
async function lookup(part,region,store,url,{read=get,token=process.env.EBAY_ACCESS_TOKEN}={}) {
  const api=store==='ebay' && !!token;
  const base={region,store,url,found:false,results:[],method:api?'browse':'web'};
  try {
    const {rows,partial}=api ? await browse(part,region,read,token) :
      {rows:structured(await read(url),store,url,region)};
    const results=rows.filter(o=>eligible(o,part,region)).map(o=>({...o,region,store}));
    const status=results.length?'matched':partial?'partial':!api?'manual_review':'no_exact_match';
    return {...base,results,status,partial:!!partial,found:results.length>0};
  } catch (e) {
    return {...base,status:'unavailable',reason:String(e.response?.status || e.code || 'unreadable')};
  }
}
async function search(part,region,opts) {
  const entries=Object.entries(searchLinks(region,part));
  const found=await Promise.all(entries.map(([k,url])=>lookup(part,region,k,url,opts)));
  return Object.fromEntries(found.map(r=>[r.store,r]));
}
module.exports={markets,searchLinks,researchLinks,search,lookup,eligible,structured};
