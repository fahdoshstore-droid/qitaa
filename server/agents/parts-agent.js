'use strict';

const BaseAgent = require('./base-agent');
const {markets, search, searchLinks, researchLinks} = require('./suppliers');
const {draft} = require('./cart');
const {check, normalize, summarize, money} = require('./quote');

const aliases = new Map([
  ['us','usa'],['usa','usa'],['america','usa'],['gb','uk'],['uk','uk'],
  ['europe','uk'],['britain','uk'],['china','china'],['cn','china'],['asia','china'],['all','all']
]);
function market(value='usa') {
  const region=aliases.get(String(value).toLowerCase().trim());
  check(region,'Invalid region');
  return region;
}
const expand = region=>region==='all'?Object.keys(markets):[region];

class RegionalAgent extends BaseAgent {
  constructor(region,io) {
    const config=markets[region];
    super(region,config.name,config.icon,'Source new parts from '+config.country);
    this.io=io;
    this.active=0;
  }
  async searchPart(partNumber,brand='') {
    const part=normalize([{partNumber,brand}]).parts[0];
    this.active++;
    this.setStatus('working');
    try { return await search(part,this.id,this.io); }
    finally { if (!--this.active) this.setStatus('idle'); }
  }
  execute(input,options={}) {
    return this.parent.execute({...normalize(input,options),region:this.id});
  }
  addToCart(input,options={}) {
    const req={...normalize(input,options),region:this.id};
    // Preserve the local RockAuto CLI. HTTP requests always default to drafts.
    if (this.id==='usa' && options.headless!=null && !req.mode && !req.selections) {
      req.mode='rockauto';
    }
    return this.parent.addToCart(req);
  }
}
class PartsAgent extends BaseAgent {
  constructor(io) {
    super('parts','QITAA','🦎','Regional supplier search and local order drafts');
    this.active=0;
    this.regional={};
    for (const id of Object.keys(markets)) {
      const agent=this.regional[id]=new RegionalAgent(id,io);
      Object.defineProperty(agent,'parent',{value:this});
    }
  }
  async searchPart(partNumber,region='usa',brand='') {
    const id=market(region);
    const entries=await Promise.all(expand(id).map(async r=>[r,await this.regional[r].searchPart(partNumber,brand)]));
    return id==='all'?Object.fromEntries(entries):entries[0][1];
  }
  async execute(input,options={}) {
    const req=normalize(input,options);
    const region=market(req.region);
    const ids=expand(region);
    this.active++;
    this.setStatus('working');
    try {
      const parts=[];
      // Limit concurrent lookups even for a multi-part request.
      for (const p of req.parts) {
        const stores=await this.searchPart(p.partNumber,region,p.brand);
        const byRegion=region==='all'?stores:{[region]:stores};
        const offers=Object.values(byRegion).flatMap(group=>Object.values(group).flatMap(s=>s.results));
        const comparable=offers.filter(o=>req.fx[o.currency]!=null);
        const sar=o=>o.price*req.fx[o.currency];
        comparable.sort((a,b)=>sar(a)-sar(b));
        const selected=comparable[0]??null;
        parts.push({...p,stores,offers,allResults:offers.length,selected,
          bestPrice:selected?.price??null,bestCurrency:selected?.currency??null,
          bestSar:selected?money(sar(selected)):null,bestStore:selected?.store??null,bestUrl:selected?.url??null,
          missingFx:[...new Set(offers.filter(o=>!req.fx[o.currency]).map(o=>o.currency))],
          research:researchLinks(p,req.car)});
      }
      const regions={};
      for(const id of ids) {
        const lookups=parts.flatMap(p=>Object.values(region==='all'?p.stores[id]:p.stores));
        const failed=lookups.filter(x=>x.status==='unavailable'||x.partial).length;
        const matches=lookups.filter(x=>x.found).length;
        regions[id]={matches,failed,checked:lookups.length,
          status:failed===lookups.length?'unavailable':failed?'partial':matches?'matched':
            lookups.some(x=>x.status==='manual_review')?'manual_review':'no_exact_match'};
      }
      return {request_id:req.request_id??null,region,regions,car:req.car??'',parts,
        ...summarize(parts,req),timestamp:new Date().toISOString()};
    } finally { if (!--this.active) this.setStatus('idle'); }
  }
  async addToCart(input,options={}) {
    const req=normalize(input,options);
    const region=market(req.region);
    if (req.mode==='rockauto') {
      check(region==='usa' && !req.selections?.length && req.parts.every(p=>p.brand),
        'RockAuto requires US parts with brands and no other seller selection');
      return require('./rockauto-cart')(req.parts,req);
    }
    check(req.mode==null || req.mode==='draft','Unsupported cart mode');
    const cart=draft(req,region);
    for(const p of cart.items) {
      if (!p.selected) p.search=Object.fromEntries(expand(region).map(id=>[id,searchLinks(id,p)]));
      p.research=researchLinks(p,req.car);
    }
    return cart;
  }
}
module.exports=new PartsAgent();
module.exports.PartsAgent=PartsAgent;
