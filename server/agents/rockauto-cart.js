'use strict';

// Local operator only. Never enter an address, pay, or report success from a button click.
const {searchLinks} = require('./suppliers');
const {key} = require('./quote');
const cartUrl = 'https://www.rockauto.com/en/cart/';
const go = (page,url)=>page.goto(url,{waitUntil:'domcontentloaded',timeout:20000});
const settle = page=>page.waitForNetworkIdle({idleTime:700,timeout:6000}).catch(()=>{});

async function clickExact(page,part) {
  await go(page,searchLinks('usa',part).rockauto);
  await settle(page);
  return page.evaluate(({brand,partNumber})=>{
    const clean = v=>v.trim().toUpperCase().replace(/[-. /]/g,'');
    const matches=[];
    for(const row of document.querySelectorAll('tbody, .listing-container')) {
      const pn=row.querySelectorAll('.listing-part-number, [id^="partnum-"]');
      const brands=row.querySelectorAll('.listing-brand, [id^="brand-"]');
      if (pn.length!==1 || brands.length!==1 ||
          clean(pn[0].textContent)!==partNumber || clean(brands[0].textContent)!==brand) continue;
      const links=row.querySelectorAll('a[onclick*="addpart["]');
      const buttons=links.length?links:row.querySelectorAll('input[id^="addpart["]');
      if(buttons.length===1 && !buttons[0].disabled) matches.push(buttons[0]);
    }
    if(new Set(matches).size!==1) return false;
    matches[0].click();
    return true;
  },{brand:key(part.brand),partNumber:key(part.partNumber)});
}

// Ambiguous rows fail closed. Never write quantities to an unrelated row.
function cartRows({parts,update}) {
  const clean=v=>v.trim().toUpperCase().replace(/[-. /]/g,'');
  const inputs=[...document.querySelectorAll('input[name^="raquantity"]')];
  const rows=parts.map(p=>{
    const hits=inputs.filter(el=>{
      const row=el.closest('tbody')||el.closest('tr');
      if (!row || row.querySelectorAll('input[name^="raquantity"]').length!==1) return false;
      const pn=row.querySelectorAll('.listing-part-number,.cart-part-number,[id^="partnum-"]');
      const brand=row.querySelectorAll('.listing-brand,.cart-brand,[id^="brand-"]');
      return pn.length===1 && brand.length===1 &&
        clean(pn[0].textContent)===clean(p.partNumber) && clean(brand[0].textContent)===clean(p.brand);
    });
    if (hits.length!==1) return false;
    if(update && Number(hits[0].value)!==p.qty) {
      hits[0].value=String(p.qty);
      hits[0].dispatchEvent(new Event('change',{bubbles:true}));
    }
    return Number(hits[0].value)===p.qty;
  });
  if(update) document.getElementById('updatecart_maincart')?.click();
  const subtotal=document.body.innerText.match(/Subtotal\s*\$([\d,]+\.\d{2})/i);
  return {rows,subtotal:subtotal?Number(subtotal[1].replaceAll(',','')):null};
}

module.exports=async function rockautoCart(parts,req) {
  const headless=req.headless!==false;
  const puppeteer=require('puppeteer');
  const browser=await puppeteer.launch({headless,defaultViewport:null});
  let keep=false;
  try {
    const page=await browser.newPage();
    const clicked=[];
    for(const p of parts) {
      clicked.push(await clickExact(page,p).catch(()=>false));
      await settle(page);
    }
    await go(page,cartUrl);
    await settle(page);
    if(parts.some(p=>p.qty>1)) {
      await page.evaluate(cartRows,{parts,update:true});
      await settle(page);
      await go(page,cartUrl);
      await settle(page);
    }
    const proof=await page.evaluate(cartRows,{parts,update:false});
    const items=parts.map((p,i)=>({...p,added:clicked[i]&&proof.rows[i],
      reason:!clicked[i]?'No unique brand and MPN':!proof.rows[i]?'Cart quantity unverified':null}));
    const addedCount=items.filter(p=>p.added).length;
    keep=!headless;
    return {items,addedCount,totalCount:parts.length,subtotal:proof.subtotal,currency:'USD',
      status:headless?'session_closed':addedCount===parts.length?'verified':'review_required',
      browserOpen:keep,cartUrl:keep?cartUrl:null,paid:false};
  } finally { if(!keep) await browser.close(); }
};
