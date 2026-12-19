'use strict';

const dispatch=require('./sourcing');
const fs=require('node:fs');

async function main() {
  const action=process.argv[2];
  const text=fs.readFileSync(0,'utf8').trim();
  const body=text?JSON.parse(text):{};
  const result=await dispatch(action,body);
  process.stdout.write(JSON.stringify(result,null,2)+'\n');
}
main().catch(e=>{
  process.stderr.write((e.status===400 || e instanceof SyntaxError ? e.message:'Sourcing failed')+'\n');
  process.exitCode=e.status===400 || e instanceof SyntaxError ? 2 : 1;
});
