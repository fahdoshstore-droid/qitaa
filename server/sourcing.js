'use strict';

const agents=require('./agents');
const {check}=require('./agents/quote');

module.exports=async function dispatch(action,body={}) {
  switch (action) {
    case 'source': return agents.parts.execute(body);
    case 'search': return agents.parts.searchPart(body.partNumber,body.region,body.brand);
    case 'cart':
      check(body?.mode==null || body.mode==='draft','Browser cart is a local CLI operation');
      return agents.parts.addToCart(body);
    case 'agents':
      return Object.fromEntries(Object.entries(agents).map(([k,{id,name,description,icon,status}])=>
        [k,{id,name,description,icon,status}]));
    default: check(false,'Unknown operation');
  }
};
