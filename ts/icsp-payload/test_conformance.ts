import fs from "node:fs";
import path from "node:path";
import { encode, loadPolicy, loadRegistry, routeMessage, unwrapEnvelope, validateMessage, wrapEnvelope } from "./src/index.ts";

const ROOT = path.resolve(import.meta.dirname, "..", "..");
const regs = {
  "usgs_estuary@4": loadRegistry(path.join(ROOT, "registry", "usgs_estuary@4.json")),
  "icu_sepsis@4": loadRegistry(path.join(ROOT, "registry", "icu_sepsis@4.json")),
  "skab_pump@4": loadRegistry(path.join(ROOT, "registry", "skab_pump@4.json")),
  "us_macro@4": loadRegistry(path.join(ROOT, "registry", "us_macro@4.json")),
};
const pols: Record<string, any> = {
  "usgs_estuary_actions@1": loadPolicy(path.join(ROOT, "policies", "usgs_estuary_actions@1.json")),
  "icu_sepsis_actions@1": loadPolicy(path.join(ROOT, "policies", "icu_sepsis_actions@1.json")),
  "skab_pump_actions@1": loadPolicy(path.join(ROOT, "policies", "skab_pump_actions@1.json")),
};

// 1. Verify registry hashes
const pyHashes = JSON.parse(fs.readFileSync(path.join(ROOT, "conformance", "reg_hashes.json"), "utf8"));
for (const [k, h] of Object.entries(pyHashes)) {
  if (regs[k as keyof typeof regs]._hash !== h) throw new Error(`Hash mismatch for ${k}`);
}
console.log("TS PASS reg_hash 4/4 match Python");

// 2. Run >= 2000 valid conformance vectors
const validLines = fs.readFileSync(path.join(ROOT, "conformance", "valid_vectors.jsonl"), "utf8").trim().split("\n");
let codeDiffs = 0;
let muDiffs = 0;
let routeDiffs = 0;
for (const line of validLines) {
  const rec = JSON.parse(line);
  const reg = regs[rec.registry as keyof typeof regs];
  const pol = rec.policy ? pols[rec.policy] : null;
  const msg = encode(reg, rec.vals, { model: rec.model, policy: pol, prev_codes: rec.prev });
  const errs = validateMessage(msg, reg, pol);
  if (errs.length) throw new Error(`TS validator rejected valid case: ${errs.join("; ")}`);
  const rr = routeMessage(msg, reg, pol);
  if (rr.route !== rec.expected_route) routeDiffs++;
  for (let i = 0; i < msg.nets.length; i++) {
    if (msg.nets[i].code !== rec.expected_payload.nets[i].code) codeDiffs++;
    const bTs = msg.nets[i].body || {};
    const bPy = rec.expected_payload.nets[i].body || {};
    for (const ax of Object.keys(bPy)) {
      if (!bTs[ax] || bTs[ax][3] !== bPy[ax][3]) codeDiffs++;
      if (bTs[ax] && Math.abs(bTs[ax][2] - bPy[ax][2]) > 0.01) muDiffs++;
    }
  }
}
if (codeDiffs !== 0 || routeDiffs !== 0) {
  throw new Error(`TS valid mismatch: codeDiffs=${codeDiffs}, routeDiffs=${routeDiffs}, muDiffs=${muDiffs}`);
}
console.log(`TS PASS valid_vectors (${validLines.length}/${validLines.length}, codeDiffs=0, muDiffs=${muDiffs}, routeDiffs=0)`);

// 3. Run >= 300 invalid conformance vectors and check exact error code
const invalidLines = fs.readFileSync(path.join(ROOT, "conformance", "invalid_vectors.jsonl"), "utf8").trim().split("\n");
for (const line of invalidLines) {
  const rec = JSON.parse(line);
  const reg = regs[rec.registry as keyof typeof regs];
  const pol = rec.policy ? pols[rec.policy] : null;
  const errs = validateMessage(rec.payload, reg, pol);
  if (!errs.length) throw new Error(`TS failed to reject ${rec.expected_error_code}`);
  if (!errs.some((e) => e.startsWith(`[${rec.expected_error_code}]`))) {
    throw new Error(`TS expected [${rec.expected_error_code}] got ${errs.join("; ")}`);
  }
}
console.log(`TS PASS invalid_vectors (${invalidLines.length}/${invalidLines.length} exact error codes)`);

// 4. Cross-verify 1000 Python-signed envelopes & emit 1000 TS-signed envelopes
const key = Buffer.from("cross-lang-hmac-key-2026");
const pyEnvs = fs.readFileSync(path.join(ROOT, "conformance", "py_signed_1000.jsonl"), "utf8").trim().split("\n");
for (const line of pyEnvs) {
  const env = JSON.parse(line);
  unwrapEnvelope(env, key);
  const bad = { ...env, seq: env.seq + 1 };
  let failed = false;
  try { unwrapEnvelope(bad, key); } catch { failed = true; }
  if (!failed) throw new Error("Tampered Python envelope accepted");
}
const tsOut: string[] = [];
for (let i = 0; i < 1000; i++) {
  const env = wrapEnvelope({ icsp: "0.8", seq_check: i, tiny: 1e-7 }, key, "ts-agent", i + 1, 1700000000 + i);
  tsOut.push(JSON.stringify(env));
}
fs.writeFileSync(path.join(ROOT, "conformance", "ts_signed_1000.jsonl"), tsOut.join("\n") + "\n", "utf8");
console.log(`TS PASS cross-signing (verified ${pyEnvs.length} Python + signed ${tsOut.length} TS envelopes)`);
