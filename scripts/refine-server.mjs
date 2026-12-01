#!/usr/bin/env node
/**
 * refine-server.mjs — local Claude proxy for dashboard note refinement
 * ====================================================================
 * Zero-dependency Node server (built-in http + fetch) that holds the
 * ANTHROPIC_API_KEY server-side and exposes POST /api/refine-notes.
 *
 * The browser NEVER sees the key. In dev, vite proxies /api -> here
 * (see web/vite.config.ts). The same relative path becomes a Vercel
 * function later with zero frontend changes.
 *
 * Run:
 *   ANTHROPIC_API_KEY=sk-ant-... node scripts/refine-server.mjs
 *   # then, separately:  cd web && npm run dev
 *
 * Env:
 *   ANTHROPIC_API_KEY  (required)
 *   REFINE_PORT        (default 8787)
 *   REFINE_MODEL       (default claude-haiku-4-5-20251001)
 */

import http from "node:http";

const PORT = parseInt(process.env.REFINE_PORT || "8787", 10);
const MODEL = process.env.REFINE_MODEL || "claude-haiku-4-5-20251001";
const API_KEY = process.env.ANTHROPIC_API_KEY;

// System prompt is stable across requests -> mark it cacheable (prompt caching).
const SYSTEM_PROMPT = `You are an assistant to an archaeological remote-sensing survey of the Hajar Mountains (UAE/Oman). Your sole task is to rewrite a reviewer's rough field notes into clear, professional, publication-quality prose suitable for a site record.

STRICT RULES:
- Preserve every fact, measurement, location, period, and interpretation the reviewer wrote. Do not add, infer, or embellish any fact not present in their text.
- You MAY use the supplied detection context (coordinates, model confidence, flagged-area size, nearest known site) ONLY to phrase the notes more precisely — never to introduce new claims the reviewer did not make.
- Do not invent site names, dates, cultures, dimensions, or certainty. If the reviewer was tentative, stay tentative.
- Keep it concise (2-5 sentences), in a neutral archaeological register. No headings, no bullet points, no preamble — return ONLY the rewritten note text.`;

function send(res, status, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  });
  res.end(body);
}

function buildUserMessage(notes, context) {
  const c = context || {};
  const lines = [];
  if (c.id) lines.push(`Candidate: ${c.id}`);
  if (c.lat != null && c.lng != null) lines.push(`Location: ${c.lat}, ${c.lng}`);
  if (c.confidence != null) lines.push(`Model confidence: ${Math.round(c.confidence * 100)}%`);
  if (c.flagged_bbox) {
    const b = c.flagged_bbox;
    lines.push(`Flagged area: ${Math.round(b.width_m)}x${Math.round(b.height_m)}m (${b.n_cells} cells, peak P=${b.max_probability})`);
  }
  if (c.nearest_site) {
    const n = c.nearest_site;
    lines.push(`Nearest known site: ${n.category_name || n.category} "${n.name}" at ${Math.round(n.distance_m)}m`);
  }
  const ctx = lines.length ? `Detection context (for phrasing only, do not add as new claims):\n${lines.join("\n")}\n\n` : "";
  return `${ctx}Reviewer's notes to rewrite professionally:\n"""\n${notes}\n"""`;
}

async function refine(notes, context) {
  const resp = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "x-api-key": API_KEY,
      "anthropic-version": "2023-06-01",
      "content-type": "application/json",
    },
    body: JSON.stringify({
      model: MODEL,
      max_tokens: 400,
      system: [{ type: "text", text: SYSTEM_PROMPT, cache_control: { type: "ephemeral" } }],
      messages: [{ role: "user", content: buildUserMessage(notes, context) }],
    }),
  });
  if (!resp.ok) {
    const detail = await resp.text();
    throw new Error(`Anthropic API ${resp.status}: ${detail.slice(0, 500)}`);
  }
  const data = await resp.json();
  const text = (data.content || []).filter((b) => b.type === "text").map((b) => b.text).join("").trim();
  if (!text) throw new Error("Empty response from model");
  return { refined: text, usage: data.usage };
}

const server = http.createServer((req, res) => {
  if (req.method === "OPTIONS") return send(res, 204, {});
  if (req.method !== "POST" || !req.url.startsWith("/api/refine-notes")) {
    return send(res, 404, { error: "POST /api/refine-notes only" });
  }
  if (!API_KEY) {
    return send(res, 500, { error: "ANTHROPIC_API_KEY not set on the server" });
  }
  let body = "";
  req.on("data", (chunk) => {
    body += chunk;
    if (body.length > 1e6) req.destroy(); // 1MB guard
  });
  req.on("end", async () => {
    try {
      const { notes, context } = JSON.parse(body || "{}");
      if (!notes || !String(notes).trim()) {
        return send(res, 400, { error: "No notes provided to refine" });
      }
      const out = await refine(String(notes), context);
      send(res, 200, out);
    } catch (err) {
      console.error("[refine] error:", err.message);
      send(res, 502, { error: err.message });
    }
  });
});

server.listen(PORT, () => {
  console.log(`refine-server listening on http://localhost:${PORT}  (model: ${MODEL})`);
  if (!API_KEY) console.warn("WARNING: ANTHROPIC_API_KEY not set — requests will 500 until it is.");
});
