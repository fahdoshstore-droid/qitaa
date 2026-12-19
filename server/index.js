/**
 * ═══════════════════════════════════════════════════════════════
 *  QITAA — Car Parts Sourcing Agent (Open Source)
 *
 *  Express server exposing the parts-sourcing REST API.
 *  Port: process.env.PORT || 3456
 * ═══════════════════════════════════════════════════════════════
 */
const express = require('express');
const cors = require('cors');


const app = express();

const { corsOrigins } = require('./security');

app.use(cors({ origin: corsOrigins() })); // closed by default; set CORS_ORIGINS for browsers
app.use(express.json({ limit: '100kb' }));

// ── Parts Sourcing API ─────────────────────────────────────────
const apiRoutes = require('./routes/api');
app.use('/api', apiRoutes);

// ── Health check ───────────────────────────────────────────────
app.get('/health', (req, res) => {
  res.json({ status: 'ok', service: 'qitaa' });
});

// ── Start ──────────────────────────────────────────────────────
const PORT = process.env.PORT || 3456;
if (require.main === module) {
  app.listen(PORT, () => console.log('QITAA on port ' + PORT));
}
module.exports = app;
