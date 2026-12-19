'use strict';
/**
 * Optional API protection, ported from the qitaa-fixed review (19 Dec 2026).
 * QITAA_API_KEY empty  -> no key required (local use).
 * QITAA_API_KEY set    -> x-api-key header must match (timing-safe).
 * RATE_LIMIT_PER_MINUTE -> per-IP limit (default 60).
 * Values are read on each request so a restart is not needed in tests.
 */
const crypto = require('crypto');

function apiKey() { return process.env.QITAA_API_KEY || ''; }

function limitPerMinute() {
  const raw = Number(process.env.RATE_LIMIT_PER_MINUTE || 60);
  return Number.isInteger(raw) && raw >= 1 && raw <= 10000 ? raw : 60;
}

function requireApiKey(req, res, next) {
  const expected = apiKey();
  if (!expected) return next();
  const supplied = Buffer.from(String(req.get('x-api-key') || ''));
  const wanted = Buffer.from(expected);
  if (supplied.length !== wanted.length || !crypto.timingSafeEqual(supplied, wanted)) {
    return res.status(401).json({ error: 'Valid x-api-key header required' });
  }
  return next();
}

const buckets = new Map();
function rateLimit(req, res, next) {
  const now = Date.now();
  const key = req.ip || req.socket?.remoteAddress || 'unknown';
  const hits = (buckets.get(key) || []).filter(t => t > now - 60_000);
  if (hits.length >= limitPerMinute()) {
    buckets.set(key, hits);
    return res.status(429).json({ error: 'Rate limit exceeded. Try again in a minute.' });
  }
  hits.push(now);
  buckets.set(key, hits);
  if (buckets.size > 10_000) buckets.clear();
  return next();
}

function corsOrigins() {
  const list = String(process.env.CORS_ORIGINS || '').split(',').map(s => s.trim()).filter(Boolean);
  return list.length ? list : false; // closed by default; set CORS_ORIGINS for browsers on other origins
}

module.exports = { requireApiKey, rateLimit, corsOrigins, _buckets: buckets };
