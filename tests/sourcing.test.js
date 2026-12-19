const test = require('node:test');
const assert = require('node:assert/strict');
const dispatch=require('../server/sourcing');
const {PartsAgent}=require('../server/agents/parts-agent');
const part={oem:'123AA',brand:'ABC',weightKg:1.2,qty:2};
const riyadhToday=new Date(Date.now()+3*3600e3).toISOString().slice(0,10);
const listing={partNumber:'123AA',brand:'ABC',seller:'test',price:15,currency:'GBP',region:'uk',url:'https://www.ebay.co.uk/itm/123',isNew:true,inStock:true};
const data={parts:[part],region:'uk',commission_rate:0,fx:{GBP:5},selections:[listing],
  shippingEvidence:{url:'https://www.ebay.co.uk/itm/123',checkedOn:riyadhToday}};
test('quantity, weight, zero commission and explicit free shipping',async()=>{
  const r=await dispatch('cart',{...data,shipping_sar:0,feesSar:0});
  assert.equal(r.summary.weightKg,2.4);assert.equal(r.cost.sellingPrice.sar,150);
  assert.equal(r.addedCount,0);assert.equal(r.whatsapp,null);
});
test('unknown shipping does not become free',async()=>{
  const r=await dispatch('cart',data);assert.equal(r.cost,null);assert.equal(r.summary.partsSar,150);
});
test('unknown FX stays unresolved',async()=>assert.equal((await dispatch('cart',{...data,fx:{}})).summary.partsSar,null));
test('reject substitution, MOQ, invalid links, qty and region',async()=>{
  for(const changes of [{brand:'xyz'},{partNumber:'123AAX'},{moq:3},{available:1},{url:'https://evil.example'},{region:'usa'},{isNew:false},{inStock:false},{isNew:undefined},{inStock:undefined}])
    await assert.rejects(dispatch('cart',{...data,selections:[{...listing,...changes}]}));
  for(const changes of [{region:'xx'},{parts:[{...part,qty:0}]},{mode:'rockauto'}])
    await assert.rejects(dispatch('cart',{...data,...changes}));
});
test('regional API, country filters, exact MPN and FX',async()=>{
  const countries=new Set();
  const read=async(url,config)=>{
    if(!config)return '<html>No products $1.00</html>';
    if(config.params){
      const id=config.params.filter.match(/Country:([A-Z]+)/)[1];countries.add(id);
      return {itemSummaries:[{itemId:id,itemLocation:{country:id}}]};
    }
    const id=url.split('/').pop();
    return {itemLocation:{country:id},mpn:id==='US'?'123AAX':'123AA',brand:'ABC',
      price:{value:id==='CN'?'20':'15',currency:id==='CN'?'CNY':'GBP'},itemWebUrl:id==='GB'?listing.url:'https://www.ebay.com/itm/123',
      conditionId:'1000',buyingOptions:['FIXED_PRICE'],estimatedAvailabilities:[{estimatedAvailabilityStatus:'IN_STOCK'}]};
  };
  const agent=new PartsAgent({read,token:'fixture'});
  const r=await agent.execute({parts:[part],region:'all',fx:{GBP:5,CNY:.5}});
  assert.equal(countries.size,3);assert.equal(r.parts[0].selected.region,'china');
  assert.equal(r.summary.partsSar,20);assert.equal(r.regions.usa.matches,0);assert.equal(r.parts[0].offers.length,2);
});
test('network failure is not a price',async()=>{
  const agent=new PartsAgent({read:async()=>{throw Error('offline')},token:''});
  const r=await agent.execute({parts:[part],region:'asia'});
  assert.equal(r.regions.china.status,'unavailable');assert.equal(r.cost,null);
});
test('structured site offer requires origin and MPN',async()=>{
  const product={'@type':'Product',brand:'ABC',mpn:'123AA',offers:{'@type':'Offer',price:15,priceCurrency:'GBP',url:listing.url,
    itemCondition:'NewCondition',availability:'InStock',availableAtOrFrom:{address:{addressCountry:'GB'}}}};
  const agent=new PartsAgent({read:async()=>'<script type="application/ld+json">'+JSON.stringify(product)+'</script>',token:''});
  assert.equal((await agent.searchPart('123AA','uk','ABC')).ebay.found,true);
  assert.equal((await agent.searchPart('123AA','uk','AAA')).ebay.found,false);
  delete product.offers.availableAtOrFrom;
  assert.equal((await agent.searchPart('123AA','uk','ABC')).ebay.found,false);
});
test('genuine Mopar dealer listing is accepted for a US draft',async()=>{
  const sel={partNumber:'68211488AA',brand:'Mopar',seller:'MoparPartsGiant',price:79.58,currency:'USD',region:'usa',isNew:true,inStock:true,
    url:'https://www.moparpartsgiant.com/parts/mopar-front-disc-brake~68211488aa.html'};
  const r=await dispatch('cart',{parts:[{oem:'68211488AA',brand:'Mopar',qty:1}],region:'usa',selections:[sel]});
  assert.equal(r.items[0].selected.seller,'MoparPartsGiant');assert.equal(r.summary.partsSar,298.43);assert.equal(r.paid,false);
});
const fiat={request_id:'T-1',car:'Test car',region:'usa',commission_rate:0.2,shippingSar:400,
  shippingEvidence:{url:'https://www.shopandship.com/ar/ratecalculator',checkedOn:riyadhToday},
  parts:[{oem:'68211488AA',brand:'Mopar',qty:1},{oem:'68211493AA',brand:'Mopar',qty:1}],
  selections:[{partNumber:'68211488AA',brand:'Mopar',seller:'MoparPartsGiant',price:79.58,currency:'USD',region:'usa',isNew:true,inStock:true,url:'https://www.moparpartsgiant.com/parts/mopar-front-disc-brake~68211488aa.html'},
    {partNumber:'68211493AA',brand:'Mopar',seller:'MoparPartsGiant',price:73.57,currency:'USD',region:'usa',isNew:true,inStock:true,url:'https://www.moparpartsgiant.com/parts/mopar-rear-disc-brake~68211493aa.html'}]};
test('customs 5% and VAT 15% are computed when fees are not entered',async()=>{
  const r=await dispatch('cart',fiat);
  assert.equal(r.summary.duties.source,'formula');assert.equal(r.summary.duties.customsSar,48.72);
  assert.equal(r.summary.duties.vatSar,153.45);assert.equal(r.summary.landedSar,1176.48);
  assert.equal(r.cost.sellingPrice.sar,1411.78);assert.deepEqual(r.summary.pending,['fitment','approval']);
  assert.equal(r.whatsapp,null);
});
test('entered fees override the formula and unknown shipping keeps fees pending',async()=>{
  const manual=await dispatch('cart',{...fiat,feesSar:0});
  assert.equal(manual.summary.duties.source,'manual');assert.equal(manual.summary.landedSar,974.31);
  const noShip=await dispatch('cart',{...fiat,shippingSar:null});
  assert.equal(noShip.summary.feesSar,null);assert.equal(noShip.cost,null);
  assert.ok(noShip.summary.pending.includes('shipping') && noShip.summary.pending.includes('fees_and_taxes'));
  await assert.rejects(dispatch('cart',{...fiat,vatRate:2}));
});
test('research links (Google AI, Facebook, Muse) are attached but never priced',async()=>{
  const r=await dispatch('cart',fiat);
  const x=r.items[0].research;
  assert.match(x.googleAi,/^https:\/\/www\.google\.com\/search\?udm=50&q=.*68211488AA/);
  assert.match(x.facebookMarketplace,/^https:\/\/www\.facebook\.com\/marketplace\/search\/\?query=Mopar%2068211488AA$/);
  assert.match(x.musePrompt,/68211488AA/);assert.match(x.musePrompt,/لا تتواصل/);
  assert.equal(r.items[0].selected.seller,'MoparPartsGiant');
  const {researchLinks,searchLinks}=require('../server/agents/suppliers');
  assert.ok(!('googleAi' in searchLinks('usa',{partNumber:'X',brand:'Y'})));
  assert.equal(researchLinks({partNumber:'X',brand:''}).facebookMarketplace,'https://www.facebook.com/marketplace/search/?query=X');
});
const today=new Date().toISOString().slice(0,10);
const evidence={fitment:{vin:'1HGCM82633A004352'},
  shippingEvidence:{url:'https://www.shopandship.com/ar/ratecalculator',checkedOn:today},
  approval:{by:'Fahad',totalSar:1411.78}};
test('customer text needs VIN, a dated shipping source and approval of the same total',async()=>{
  for (const [k,flag] of [['fitment','fitment'],['shippingEvidence','shipping_source'],['approval','approval']]) {
    const r=await dispatch('cart',{...fiat,...evidence,[k]:null});
    assert.equal(r.whatsapp,null);assert.ok(r.summary.pending.includes(flag));
    if (k==='shippingEvidence') assert.equal(r.cost,null); // no verified shipping, no total shown
  }
  const ok=await dispatch('cart',{...fiat,...evidence});
  assert.deepEqual(ok.summary.pending,[]);assert.match(ok.whatsapp,/1411\.78/);assert.equal(ok.summary.approvedTotal,true);
});
test('free text, wrong hosts, stale dates and a changed total do not count as evidence',async()=>{
  const cases=[
    [{fitment:'VIN checked'},'fitment'],[{fitment:{vin:'SHORT'}},'fitment'],
    [{shippingEvidence:'Shop and Ship'},'shipping_source'],
    [{shippingEvidence:{url:'https://evil.example/x',checkedOn:today}},'shipping_source'],
    [{shippingEvidence:{url:'https://www.shopandship.com/ar/ratecalculator',checkedOn:'2020-01-01'}},'shipping_source'],
    [{shippingEvidence:{url:'https://www.shopandship.com/ar/ratecalculator',checkedOn:require('../server/agents/quote').riyadhDay(Date.now()+864e5)}},'shipping_source'],
    [{approval:'Fahad'},'approval'],[{approval:{by:'Someone',totalSar:1411.78}},'approval'],
    [{approval:{by:'Fahad',totalSar:1300}},'approval'],[{shippingSar:450},'approval'],
  ];
  for (const [change,expected] of cases) {
    const r=await dispatch('cart',{...fiat,...evidence,...change});
    assert.equal(r.whatsapp,null,JSON.stringify(change));assert.ok(r.summary.pending.includes(expected),JSON.stringify(change));
  }
});
test('zero or changed rates never produce a customer quote, even when approved',async()=>{
  for (const change of [{commission_rate:0},{customsRate:0},{vatRate:0},{feesSar:0},{commission_rate:0.1}]) {
    const probe=await dispatch('cart',{...fiat,...evidence,...change});
    const r=await dispatch('cart',{...fiat,...evidence,...change,approval:{by:'Fahad',totalSar:probe.cost.sellingPrice.sar}});
    assert.equal(r.summary.standardRates,false);assert.ok(r.summary.pending.includes('rates'));assert.equal(r.whatsapp,null);
  }
});
test('part numbers must match literally unless the equivalence is confirmed',async()=>{
  const dashed={...fiat.selections[0],partNumber:'68211488-AA'};
  const one={...fiat,parts:[fiat.parts[0]]};
  await assert.rejects(dispatch('cart',{...one,selections:[dashed]}),/confirm the equivalence/);
  const ok=await dispatch('cart',{...one,selections:[{...dashed,confirmedEquivalent:true}]});
  assert.equal(ok.items[0].selected.seller,'MoparPartsGiant');
  const {eligible}=require('../server/agents/suppliers');
  const offer={partNumber:'68211488-AA',brand:'Mopar',country:'US',inStock:true,isNew:true,price:79,currency:'USD',moq:1,
    url:'https://www.ebay.com/itm/1'};
  assert.equal(eligible(offer,{partNumber:'68211488AA',brand:'Mopar',qty:1},'usa'),false);
  assert.equal(eligible({...offer,partNumber:'68211488aa'},{partNumber:'68211488AA',brand:'Mopar',qty:1},'usa'),true);
});
test('a listing not confirmed new and in stock is refused',async()=>{
  const bare={...fiat.selections[0]};delete bare.isNew;delete bare.inStock;
  await assert.rejects(dispatch('cart',{...fiat,parts:[fiat.parts[0]],selections:[bare]}),/new and in stock/);
});
test('shipping check date: Riyadh today back to 30 days, never a future day',()=>{
  const {shippingEvidence,riyadhDay}=require('../server/agents/quote');
  const url='https://www.shopandship.com/ar/ratecalculator', now=Date.UTC(2026,11,19,22,30); // 01:30 on 20 Dec in Riyadh
  const ok=d=>!!shippingEvidence({url,checkedOn:d},now);
  assert.equal(riyadhDay(now),'2026-12-20');
  assert.equal(ok('2026-12-20'),true);assert.equal(ok('2026-12-21'),false);
  assert.equal(ok('2026-11-20'),true);assert.equal(ok('2026-11-19'),false);assert.equal(ok('2026-02-30'),false);
  for (const bad of ['2026-13-01','2026-00-10','2026-12-32','9999-99-99']) assert.equal(ok(bad),false);
});
test('an invalid shipping date is reported as missing evidence, not an error',async()=>{
  const r=await dispatch('cart',{...fiat,...evidence,shippingEvidence:{url:'https://www.shopandship.com/ar/ratecalculator',checkedOn:'2026-13-01'}});
  assert.ok(r.summary.pending.includes('shipping_source'));assert.equal(r.whatsapp,null);
});
test('expired shipping evidence hides the selling total',async()=>{
  const r=await dispatch('cart',{...fiat,shippingEvidence:{url:'https://www.shopandship.com/ar/ratecalculator',checkedOn:'2020-01-01'}});
  assert.equal(r.cost,null);assert.equal(r.summary.landedSar,null);assert.ok(r.summary.pending.includes('shipping_source'));
});
