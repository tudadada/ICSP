import crypto from "node:crypto";
import fs from "node:fs";

export const VERSION = "0.8";
export const MEDIA_TYPE = "application/vnd.icsp.payload+json";
export const ENV_VERSION = "icsp-env/1";
export const VALID_P_BASIS = ["calibrated", "reweighted", "raw"] as const;

export interface AxisDef {
  id: string;
  label: string;
  unit: string;
  direction: "high" | "low" | "abs";
  center: number;
  scale_low: number;
  scale_high: number;
  steepness: number;
  alias?: string;
}

export interface NetDef {
  id: string;
  label?: string;
  axes: AxisDef[];
}

export interface Registry {
  registry: string;
  nets: NetDef[];
  flips_window?: { n: number; unit?: string };
  levels?: Array<{ id: string; label: string; unit?: string }>;
  _hash: string;
}

export interface PolicyBand {
  level: number;
  label: string;
  p_min?: number;
  p_max?: number;
}

export interface Policy {
  policy: string;
  p_basis_accepted: string[];
  auto_action_allowed: boolean;
  bands: PolicyBand[];
  _hash: string;
}

export function normalizedBytes(raw: Buffer): Buffer {
  let buf = raw;
  if (buf.length >= 3 && buf[0] === 0xef && buf[1] === 0xbb && buf[2] === 0xbf) {
    buf = buf.subarray(3);
  }
  return Buffer.from(buf.toString("utf8").replace(/\r\n/g, "\n"), "utf8");
}

export function fileHash(raw: Buffer, hexLen = 16): string {
  return crypto.createHash("sha256").update(normalizedBytes(raw)).digest("hex").slice(0, hexLen);
}

export function loadRegistry(filePath: string): Registry {
  const raw = fs.readFileSync(filePath);
  const obj = JSON.parse(normalizedBytes(raw).toString("utf8")) as Registry;
  obj._hash = fileHash(raw);
  return obj;
}

export function loadPolicy(filePath: string): Policy {
  const raw = fs.readFileSync(filePath);
  const obj = JSON.parse(normalizedBytes(raw).toString("utf8")) as Policy;
  obj._hash = fileHash(raw);
  return obj;
}

export function isFiniteNum(x: unknown): x is number {
  return typeof x === "number" && Number.isFinite(x);
}

function roundTo(val: number, dp: number): number {
  const factor = Math.pow(10, dp);
  const r = Math.round((val + Number.EPSILON * (val >= 0 ? 1 : -1)) * factor) / factor;
  return Object.is(r, -0) ? 0 : r;
}

export function margin(ax: AxisDef, v: number): number {
  const x = ax.direction === "abs" ? Math.abs(v) : v;
  return ax.direction === "low" ? ax.center - x : x - ax.center;
}

export function membership(ax: AxisDef, v: number): number {
  const m = margin(ax, v);
  const scale =
    ax.direction === "low"
      ? m >= 0 ? ax.scale_low : ax.scale_high
      : m >= 0 ? ax.scale_high : ax.scale_low;
  const z = Math.max(-30, Math.min(30, ax.steepness * (m / scale)));
  return 1 / (1 + Math.exp(-z));
}

export function consistentRound(ax: AxisDef, v: number, state: number, maxDp = 10): number {
  const exact = margin(ax, v) === 0;
  for (let dp = 2; dp <= maxDp; dp++) {
    const r = roundTo(v, dp);
    const m = margin(ax, r);
    if ((state === 1 && m > 0) || (state === 0 && (m < 0 || exact))) {
      return r;
    }
  }
  return roundTo(v, maxDp);
}

export function trigramValue(bits: Array<number | null>): number | null {
  if (bits.length !== 3 || bits.some((b) => b === null)) return null;
  return (bits[0]! << 0) + (bits[1]! << 1) + (bits[2]! << 2);
}

export function trigramsOf(bits: Array<number | null>): Array<number | null> {
  return bits.length > 3 ? [trigramValue(bits.slice(0, 3)), trigramValue(bits.slice(3, 6))] : [trigramValue(bits.slice(0, 3))];
}

export function countFlips(codes: string[]): number {
  let total = 0;
  for (let j = 1; j < codes.length; j++) {
    const a = codes[j - 1], b = codes[j];
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      if ((a[i] === "0" || a[i] === "1") && (b[i] === "0" || b[i] === "1") && a[i] !== b[i]) {
        total++;
      }
    }
  }
  return total;
}

export function resolveBand(policy: Policy, pEvent: number): number {
  for (const band of policy.bands) {
    const lo = band.p_min ?? -Infinity;
    const hi = band.p_max ?? Infinity;
    if (lo <= pEvent && pEvent < hi) return band.level;
  }
  throw new Error(`No action band matches p_event=${pEvent}`);
}

function worstNet(nd: Record<string, number>, nObs: Record<string, number>): string | null {
  const cands = Object.keys(nObs).filter((nid) => nObs[nid] > 0 && nd[nid] > 0);
  if (!cands.length) return null;
  let best = cands[0];
  for (const c of cands.slice(1)) {
    const rC = nd[c] / nObs[c], rB = nd[best] / nObs[best];
    if (rC > rB || (rC === rB && nd[c] > nd[best])) best = c;
  }
  return best;
}

function dangerLeader(nd: Record<string, number>): string {
  const top = Math.max(...Object.values(nd));
  const leaders = Object.entries(nd).filter(([, c]) => c === top).map(([k]) => k);
  return leaders.length === 1 ? leaders[0] : "tie";
}

export function encode(
  reg: Registry,
  values: Record<string, number | null | undefined>,
  opts: {
    model?: { name?: string; p_event?: number; p_basis?: string; base_rate?: number } | null;
    policy?: Policy | null;
    as_of?: string;
    prev_codes?: Record<string, string[]> | null;
    experimental?: boolean;
  } = {}
): Record<string, any> {
  const window = reg.flips_window?.n ?? 12;
  const experimental = opts.experimental ?? true;
  const nd: Record<string, number> = {};
  const nObsMap: Record<string, number> = {};
  const netsOut: any[] = [];
  const driverRows: Array<{ negMu: number; pos: number; aid: string }> = [];
  let axisPos = 0;

  for (const net of reg.nets) {
    const bits: Array<number | null> = [];
    const moving: number[] = [];
    const body: Record<string, number[]> = {};
    for (let idx = 0; idx < net.axes.length; idx++) {
      const ax = net.axes[idx];
      const raw = values[ax.id];
      if (!isFiniteNum(raw)) {
        bits.push(null);
      } else {
        const v = roundTo(raw, 10);
        const m = margin(ax, v);
        const mu = membership(ax, v);
        const st = m > 0 ? 1 : 0;
        bits.push(st);
        if (mu > 0.3 && mu < 0.7) moving.push(idx + 1);
        const dispMu = roundTo(mu, 2);
        body[ax.id] = [consistentRound(ax, v, st), roundTo(m, 3), dispMu, st];
        if (st === 1) driverRows.push({ negMu: -dispMu, pos: axisPos, aid: ax.id });
      }
      axisPos++;
    }
    const code = bits.map((b) => (b === null ? "?" : String(b))).join("");
    nd[net.id] = bits.filter((b) => b === 1).length;
    nObsMap[net.id] = bits.filter((b) => b !== null).length;
    const no: Record<string, any> = { id: net.id, code, trigrams: trigramsOf(bits) };
    if (moving.length) no.moving = moving;
    const hist = opts.prev_codes?.[net.id];
    if (hist && hist.length) no.flips_w = countFlips([...hist.slice(-window), code]);
    if (Object.keys(body).length) no.body = body;
    netsOut.push(no);
  }

  const nDanger = Object.values(nd).reduce((a, b) => a + b, 0);
  const nObs = Object.values(nObsMap).reduce((a, b) => a + b, 0);
  const kTotal = reg.nets.reduce((s, n) => s + n.axes.length, 0);
  const nMissing = kTotal - nObs;
  const dec: Record<string, any> = {};
  if (opts.model && isFiniteNum(opts.model.p_event)) {
    let basis = opts.model.p_basis ?? "raw";
    if (!VALID_P_BASIS.includes(basis as any)) throw new Error(`Invalid p_basis: ${basis}`);
    const br = opts.model.base_rate;
    if ((basis === "calibrated" || basis === "reweighted") && !isFiniteNum(br)) basis = "raw";
    let mName = String(opts.model.name ?? "unknown");
    if (!mName.includes("@")) mName = `${mName}@unversioned`;
    dec.p_event = Number(opts.model.p_event);
    dec.p_basis = basis;
    if (basis !== "raw") dec.base_rate = Number(br);
    dec.model = mName;
    if (opts.policy && opts.policy.p_basis_accepted.includes(basis)) {
      dec.action_band = resolveBand(opts.policy, dec.p_event);
      dec.policy = opts.policy.policy;
      dec.policy_hash = opts.policy._hash;
    }
  }
  dec.n_danger = nDanger;
  dec.n_obs = nObs;
  if (nMissing) {
    dec.n_missing = nMissing;
    dec.nets_obs = nObsMap;
  }
  dec.nets_danger = nd;
  dec.worst_net = worstNet(nd, nObsMap);
  if (experimental) {
    const x: Record<string, any> = {};
    if (netsOut.length > 1) x.danger_leader = dangerLeader(nd);
    driverRows.sort((a, b) => (a.negMu !== b.negMu ? a.negMu - b.negMu : a.pos - b.pos));
    if (driverRows.length) x.top_drivers = driverRows.slice(0, 3).map((d) => d.aid);
    if (Object.keys(x).length) dec.x = x;
  }
  return {
    icsp: VERSION,
    registry: reg.registry,
    reg_hash: reg._hash,
    as_of: opts.as_of ?? "T",
    decision: dec,
    nets: netsOut,
  };
}

export function validateMessage(msg: any, reg: Registry, policy?: Policy | null): string[] {
  const errs: string[] = [];
  if (!msg || typeof msg !== "object" || Array.isArray(msg)) return ["[E_TYPE] Payload must be an object"];
  if (msg.icsp !== VERSION) return [`[E_VERSION] Unsupported ICSP version: ${msg.icsp}`];
  if (msg.registry !== reg.registry) errs.push(`[E_REGISTRY] Registry mismatch`);
  if (msg.reg_hash !== reg._hash) errs.push(`[E_REG_HASH] reg_hash mismatch`);
  if (typeof msg.as_of === "string" && (msg.as_of.length > 128 || msg.as_of.includes("```") || /[\x00-\x1f\x7f]/.test(msg.as_of))) {
    errs.push(`[E_METADATA] Unsafe as_of`);
  }
  const mode = msg.mode ?? "ids";
  if (mode !== "ids" && mode !== "mnemonic") return [...errs, `[E_MODE] Unknown mode ${mode}`];
  if (!Array.isArray(msg.nets) || msg.nets.length !== reg.nets.length) return [...errs, `[E_NET_COUNT] Net count mismatch`];

  const window = reg.flips_window?.n ?? 12;
  const nd: Record<string, number> = {};
  const nobs: Record<string, number> = {};
  let kTotal = 0;

  for (let ni = 0; ni < reg.nets.length; ni++) {
    const nm = msg.nets[ni], nr = reg.nets[ni];
    if (nm?.id !== nr.id) { errs.push(`[E_NET_ID] Net id mismatch`); continue; }
    const k = nr.axes.length;
    kTotal += k;
    const code = nm.code;
    if (typeof code !== "string" || code.length !== k || /[^01?]/.test(code)) {
      errs.push(`[E_CODE_BIT] Invalid code`); continue;
    }
    const bits = [...code].map((c) => (c === "?" ? null : Number(c)));
    if (JSON.stringify(nm.trigrams) !== JSON.stringify(trigramsOf(bits))) errs.push(`[E_TRIGRAMS] Trigrams mismatch`);
    const mv = nm.moving ?? [];
    if (!Array.isArray(mv) || mv.some((i: any) => !Number.isInteger(i) || i < 1 || i > k || bits[i - 1] === null)) {
      errs.push(`[E_MOVING] Invalid moving`);
    }
    if ("flips_w" in nm && (!Number.isInteger(nm.flips_w) || nm.flips_w < 0 || nm.flips_w > window * k)) {
      errs.push(`[E_FLIPS] Invalid flips_w`);
    }
    nd[nr.id] = bits.filter((b) => b === 1).length;
    nobs[nr.id] = bits.filter((b) => b !== null).length;

    const body = nm.body;
    if (body !== undefined) {
      if (!body || typeof body !== "object" || Array.isArray(body)) { errs.push(`[E_BODY_FORMAT] Body must be object`); continue; }
      const axById = new Map(nr.axes.map((a, idx) => [a.id, { a, idx }]));
      for (const [aid, row] of Object.entries<any>(body)) {
        const entry = axById.get(aid);
        if (!entry) { errs.push(`[E_BODY_AXIS] Unknown axis ${aid}`); continue; }
        if (bits[entry.idx] === null) {
          if (!(msg.explicit_missing && row === null)) errs.push(`[E_BODY_MISSING] Missing axis ${aid}`);
          continue;
        }
        if (!Array.isArray(row) || row.length !== 4 || !row.every(isFiniteNum)) {
          errs.push(`[E_BODY_FORMAT] Bad body row`); continue;
        }
        const [val, , mu, st] = row;
        if ((st !== 0 && st !== 1) || st !== bits[entry.idx]) errs.push(`[E_BODY_STATE] State contradicts bit`);
        else if ((st === 1) !== (margin(entry.a, val) > 0)) errs.push(`[E_BODY_VALUE] Value contradicts state`);
        if (mu < 0 || mu > 1) errs.push(`[E_BODY_MU] mu out of [0,1]`);
      }
      if (msg.explicit_missing) {
        for (let idx = 0; idx < k; idx++) {
          if (bits[idx] === null && !(nr.axes[idx].id in body)) errs.push(`[E_BODY_MISSING] Missing axis omitted`);
        }
      }
    }
  }

  const dec = msg.decision;
  if (!dec || typeof dec !== "object") return [...errs, `[E_COUNTS] Missing decision`];
  const nD = Object.values(nd).reduce((a, b) => a + b, 0);
  const nO = Object.values(nobs).reduce((a, b) => a + b, 0);
  if (dec.n_danger !== nD || dec.n_obs !== nO || (dec.n_missing ?? 0) !== kTotal - nO) errs.push(`[E_COUNTS] Count mismatch`);
  if (JSON.stringify(dec.nets_danger) !== JSON.stringify(nd)) errs.push(`[E_COUNTS] nets_danger mismatch`);
  if (kTotal - nO > 0 && JSON.stringify(dec.nets_obs) !== JSON.stringify(nobs)) errs.push(`[E_COUNTS] nets_obs mismatch`);
  if (dec.worst_net !== worstNet(nd, nobs)) errs.push(`[E_COUNTS] worst_net mismatch`);

  if ("p_event" in dec) {
    if (!isFiniteNum(dec.p_event) || dec.p_event < 0 || dec.p_event > 1) errs.push(`[E_PROVENANCE] Invalid p_event`);
    if (!VALID_P_BASIS.includes(dec.p_basis)) errs.push(`[E_PROVENANCE] Invalid p_basis`);
    if ((dec.p_basis === "calibrated" || dec.p_basis === "reweighted") && !isFiniteNum(dec.base_rate)) errs.push(`[E_PROVENANCE] Missing base_rate`);
    if (typeof dec.model !== "string" || !dec.model.includes("@")) errs.push(`[E_PROVENANCE] Invalid model`);
  } else {
    for (const f of ["p_basis", "base_rate", "model", "action_band"]) {
      if (f in dec) errs.push(`[E_PROVENANCE] ${f} without p_event`);
    }
  }

  const bf = ["action_band", "policy", "policy_hash"].filter((f) => f in dec);
  if (bf.length > 0 && bf.length !== 3) errs.push(`[E_BAND] Incomplete band provenance`);
  else if (bf.length === 3) {
    if (!policy) errs.push(`[E_BAND] Policy not supplied`);
    else if (dec.policy !== policy.policy || dec.policy_hash !== policy._hash || !policy.p_basis_accepted.includes(dec.p_basis) || dec.action_band !== resolveBand(policy, dec.p_event)) {
      errs.push(`[E_BAND] action_band mismatch`);
    }
  }
  if (dec.x !== undefined) {
    if (!dec.x || typeof dec.x !== "object") errs.push(`[E_X] Invalid x`);
    else if ("danger_leader" in dec.x && (reg.nets.length < 2 || dec.x.danger_leader !== dangerLeader(nd))) {
      errs.push(`[E_X] Invalid danger_leader`);
    }
  }
  return errs;
}

export function routeMessage(msg: any, reg: Registry, policy?: Policy | null): { route: string; action_band: number | null } {
  const errs = validateMessage(msg, reg, policy);
  if (errs.length) return { route: "REJECT_INVALID", action_band: null };
  const dec = msg.decision;
  const kTotal = reg.nets.reduce((s, n) => s + n.axes.length, 0);
  const obsRatio = kTotal ? dec.n_obs / kTotal : 0;
  const dangerFrac = dec.n_obs ? dec.n_danger / dec.n_obs : 0;
  const band = dec.action_band ?? null;
  if (dec.n_obs === 0 || obsRatio < 0.5) return { route: "ESCALATE_MISSING", action_band: band };
  const moving = msg.nets.reduce((s: number, n: any) => s + (n.moving?.length ?? 0), 0);
  const maxFlips = Math.max(0, ...msg.nets.map((n: any) => n.flips_w ?? 0));
  const p = dec.p_event;
  let nearBound = false;
  if (policy && isFiniteNum(p)) {
    for (const b of policy.bands) {
      if ((b.p_min !== undefined && Math.abs(p - b.p_min) <= 0.05) || (b.p_max !== undefined && Math.abs(p - b.p_max) <= 0.05)) nearBound = true;
    }
  }
  const reasons: string[] = [];
  if (dec.p_basis !== "calibrated") reasons.push("p_not_calibrated");
  if (moving > 0) reasons.push("moving");
  if (nearBound) reasons.push("borderline");
  if (band === 0 && dangerFrac >= 0.5) reasons.push("conflict_low_high");
  else if (band === 2 && dec.n_danger === 0) reasons.push("conflict_high_zero");
  if (maxFlips >= 4) reasons.push("high_flips");
  if (reasons.length) return { route: "LLM_DEEP_INSPECT", action_band: band };
  if (dec.n_danger === 0 && (band === 0 || band === null) && (!isFiniteNum(p) || p < 0.15)) {
    return { route: "PASS", action_band: band ?? 0 };
  }
  return { route: "PROPOSE_ACTION", action_band: band };
}

export function wrapEnvelope(msg: any, secretKey: Buffer, sender: string, seq: number, ts: number, ttl = 300) {
  const payload = JSON.stringify(msg);
  const input = `${sender}\n${seq}\n${ts}\n${ttl}\n${payload}`;
  const sig = crypto.createHmac("sha256", secretKey).update(input, "utf8").digest("hex");
  return { env: ENV_VERSION, sender, seq, ts, ttl, payload, sig };
}

export function unwrapEnvelope(env: any, secretKey: Buffer): any {
  const input = `${env.sender}\n${env.seq}\n${env.ts}\n${env.ttl}\n${env.payload}`;
  const expected = crypto.createHmac("sha256", secretKey).update(input, "utf8").digest("hex");
  const a = Buffer.from(expected, "hex"), b = Buffer.from(String(env.sig), "hex");
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) throw new Error("Signature verification failed");
  return JSON.parse(env.payload);
}
