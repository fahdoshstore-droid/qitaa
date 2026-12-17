const test = require('node:test');
const assert = require('node:assert/strict');
const dispatch=require('../server/sourcing');
const {PartsAgent}=require('../server/agents/parts-agent');
const part={oem:'123AA',brand:'ABC',weightKg:1.2,qty:2};
const listing={partNumber:'123AA',brand:'ABC',seller:'test',price:15,currency:'GBP',region:'uk',url:'https://www.ebay.co.uk/itm/123'};
const data={parts:[part],region:'uk',commission_rate:0,fx:{GBP:5},selections:[listing]};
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
  for(const changes of [{brand:'xyz'},{partNumber:'123AAX'},{moq:3},{available:1},{url:'https://evil.example'},{region:'usa'}])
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
  const sel={partNumber:'68211488AA',brand:'Mopar',seller:'MoparPartsGiant',price:79.58,currency:'USD',region:'usa',
    url:'https://www.moparpartsgiant.com/parts/mopar-front-disc-brake~68211488aa.html'};
  const r=await dispatch('cart',{parts:[{oem:'68211488AA',brand:'Mopar',qty:1}],region:'usa',selections:[sel]});
  assert.equal(r.items[0].selected.seller,'MoparPartsGiant');assert.equal(r.summary.partsSar,298.43);assert.equal(r.paid,false);
});
