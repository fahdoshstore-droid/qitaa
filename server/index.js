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

app.use(cors({
  origin: process.env.CORS_ORIGINS
    ? process.env.CORS_ORIGINS.split(',').map(s => s.trim())
    : true, // allow all in dev
}));
app.use(express.json());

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
