const test = require('node:test');
const assert = require('node:assert/strict');
const app = require('../server/index');
const { _buckets } = require('../server/security');

async function withServer(fn) {
  const server = app.listen(0);
  await new Promise(r => server.once('listening', r));
  const base = 'http://127.0.0.1:' + server.address().port;
  try { await fn(base); } finally { server.close(); _buckets.clear(); }
}
const cartBody = JSON.stringify({parts:[{oem:'68211488AA',brand:'Mopar',qty:1}],region:'usa',selections:[]});

test('API key is required only when QITAA_API_KEY is set', async () => {
  await withServer(async base => {
    process.env.QITAA_API_KEY = 'k-123';
    const post = h => fetch(base + '/api/parts/add-to-cart', {method:'POST', headers:{'content-type':'application/json',...h}, body:cartBody});
    assert.equal((await post({})).status, 401);
    assert.equal((await post({'x-api-key':'wrong'})).status, 401);
    assert.equal((await post({'x-api-key':'k-123'})).status, 200);
    assert.equal((await fetch(base + '/api/stats')).status, 401);
    assert.equal((await fetch(base + '/health')).status, 200);
    delete process.env.QITAA_API_KEY;
    assert.equal((await post({})).status, 200);
  });
});

test('rate limit, body limit, closed CORS and no default Supabase URL', async () => {
  await withServer(async base => {
    process.env.RATE_LIMIT_PER_MINUTE = '3';
    const codes = [];
    for (let i = 0; i < 4; i++) codes.push((await fetch(base + '/api/agents')).status);
    assert.deepEqual(codes, [200, 200, 200, 429]);
    delete process.env.RATE_LIMIT_PER_MINUTE; _buckets.clear();
    const big = await fetch(base + '/api/parts/source', {method:'POST', headers:{'content-type':'application/json'}, body: JSON.stringify({x:'a'.repeat(120000)})});
    assert.equal(big.status, 413);
    const cors = await fetch(base + '/health', {headers:{Origin:'https://evil.example'}});
    assert.equal(cors.headers.get('access-control-allow-origin'), null);
    const stats = await (await fetch(base + '/api/stats')).json();
    assert.match(stats.note, /not configured/);
  });
});
