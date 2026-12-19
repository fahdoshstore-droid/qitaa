'use strict';

const {normalize, check, key, exact, summarize} = require('./quote');

const hosts = {
  usa:['www.ebay.com','www.rockauto.com','www.gmpartsgiant.com','parts.moparoriginalparts.com','store.mopar.com','www.moparpartsgiant.com'],
  uk:['www.ebay.co.uk','www.autodoc.co.uk'],
  china:['www.ebay.com','www.aliexpress.com','www.alibaba.com','detail.1688.com']
};

function safeLink(url, region) {
  try {
    const u = new URL(url);
    return u.protocol==='https:' && !u.username && !u.password && !u.port &&
      hosts[region]?.includes(u.hostname);
  } catch { return false; }
}

// A user-selected listing is evidence for review only, never proof of a store cart.
function draft(input, region) {
  const req = normalize(input);
  const selections = req.selections ?? [];
  check(Array.isArray(selections) && selections.length <= req.parts.length, 'Unexpected selections');
  const used = new Set();
  const items = req.parts.map(p => {
    const matches = selections.filter(s=>s && key(s.partNumber)===key(p.partNumber) &&
      key(s.brand) && (!p.brand || key(s.brand)===key(p.brand)));
    check(matches.length<=1,'Choose a single seller per part');
    const s = matches[0];
    if (!s) return {...p,selected:null,added:false};
    check(exact(s.partNumber,p.partNumber) || s.confirmedEquivalent===true,
      'Part number '+s.partNumber+' differs from '+p.partNumber+'; confirm the equivalence explicitly');
    check(!used.has(s) && (region==='all'||s.region===region) && safeLink(s.url,s.region), 'Invalid market or URL');
    check(typeof s.seller==='string' && s.seller.trim() && typeof s.brand==='string' &&
      Number.isFinite(s.price) && s.price>0 && s.price<=1e7 &&
      Object.hasOwn(req.fx,s.currency),'Invalid listing');
    check(s.moq == null || (Number.isInteger(s.moq) && s.moq>0 && s.moq<=p.qty),'Minimum quantity not met');
    check(s.available == null || (Number.isInteger(s.available) && s.available>=p.qty),'Insufficient stock');
    check(s.isNew===true && s.inStock===true,'Listing must be confirmed new and in stock');
    used.add(s);
    const {seller,price,currency,url,brand,region:market} = s;
    return {...p,brand,selected:{seller,price,currency,url,brand,region:market,isNew:true,inStock:true},added:false};
  });
  check(used.size===selections.length,'Part number or brand mismatch');
  const parcels = [];
  for (const item of items.filter(p=>p.selected)) {
    const {seller,region:market} = item.selected;
    let group = parcels.find(g=>g.seller===seller && g.region===market);
    if (!group) parcels.push(group={seller,region:market,parts:[],goodsKg:0});
    group.parts.push(item.partNumber);
    group.goodsKg = group.goodsKg==null || item.weightKg==null ? null :
      Number((group.goodsKg+item.weightKg*item.qty).toFixed(5));
  }
  return {request_id:req.request_id??null,car:req.car??'',status:'draft',region,items,parcels,
    addedCount:0,totalCount:items.length,cartUrl:null,paid:false,
    ...summarize(items,req)};
}
module.exports={draft,safeLink};
