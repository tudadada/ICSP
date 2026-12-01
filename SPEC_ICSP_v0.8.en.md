# ICSP v0.8 — Payload Profile Specification

Date: 2026-12-01 · Status: **Draft (RFC 2119 Normative)** · Inherits: ICSP v0.7 (v0.7 frozen)

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, **RECOMMENDED**, **MAY**, and **OPTIONAL** in this document are to be interpreted as described in RFC 2119.

---

## 0. Summary

ICSP v0.8 specifies **only the state-handoff payload**: summarizing multivariate measurements into a 3-state bit code and a semantically unified decision layer. Transport concerns (sender identity, signatures, anti-replay, and bandwidth-saving numeric aliases) are delegated to an outer envelope: A2A, MQTT/Sparkplug B, or the optional standalone `icsp-env/1` envelope.

```
┌──────────── Envelope (A2A · Sparkplug B · optional icsp-env/1) ────────────┐
│  sender · signature · sequence · TTL · deduplication                       │
│  ┌──────────────── ICSP v0.8 payload (this specification) ───────────────┐ │
│  │  registry + reg_hash -> nets (0/1/? code) -> decision (p, n_danger…)  │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────┘
```

Media type: `application/vnd.icsp.payload+json`.  
Extension URI: `https://tuantrong.github.io/icsp/ext/payload/v0.8`.

---

## 1. Stability Tiers

| Tier | Meaning | Components |
|---|---|---|
| **Stable** | Backed by prior experimental evidence; breaking changes require a major version bump | `0/1/?` code, `moving`, `flips_w`, `trigrams`, `n_danger`, `n_obs`, `n_missing`, `nets_danger`, `worst_net`, `p_event` + provenance (`p_basis`, `base_rate`, `model`), `action_band` + `policy` + `policy_hash`, `reg_hash`, Tier-1 router |
| **Experimental** | Designed post-hoc after observing failures; **not yet independently validated**; isolated under `decision.x` or `mode` | `x.danger_leader`, `x.top_drivers`, `mode: "mnemonic"`, `explicit_missing` |
| **Optional (Envelope)** | Used only in standalone mode without A2A or Sparkplug B | `icsp_payload/envelope/` (HMAC signing, anti-replay guard, numeric aliases) |

An experimental field **MUST NOT** be promoted to Stable until it passes a preregistered evaluation on an unseen holdout set.

---

## 2. Three Contract Artifacts

### 2.1 Registry (`registry/<name>@<version>.json`): Indicator Semantics
Each axis within a net **MUST** define:

| Field | Required | Meaning |
|---|---|---|
| `id` | Yes | Short identifier, unique across the registry |
| `label`, `unit` | Yes | Human-readable name and measurement unit |
| `direction` | Yes | `high` (higher is worse), `low` (lower is worse), or `abs` (larger `|x|` is worse) |
| `center` | Yes | Danger threshold |
| `scale_low`, `scale_high`, `steepness` | Yes | Fuzzy transition widths on both sides of `center` (all **MUST** be `> 0`) |
| `alias` | No | Mnemonic alias for `mode: "mnemonic"` |

A registry **MAY** declare `flips_window` (e.g., `{"n": 12, "unit": "month"}`) and `provenance` (threshold author, lock date, clinical/domain basis, and `independently_validated` flag).

Each net **MUST** contain between `1` and `6` axes, ordered by priority. Systems with `7` or more axes **MUST** be partitioned into multiple functional nets.

### 2.2 Action Policy (`policies/<name>@<version>.json`): Probability-to-Action Mapping
A policy **MUST** declare `policy`, `bands` (`level`, `label`, `p_min`, `p_max`), `p_basis_accepted`, `auto_action_allowed` (default `false`), and `provenance`.

Action policies are decoupled from registries because two deployments can apply different action thresholds to the same physical measurements. A sender **MAY** precompute `action_band`, **MUST** declare `policy` and `policy_hash`, and a receiver **MAY** recompute or override the action band under its own policy.

### 2.3 Digest Calculation (`reg_hash`, `policy_hash`)
`reg_hash` and `policy_hash` **MUST** be the first `16` lowercase hexadecimal characters of SHA-256 computed over the **file bytes** after exactly two normalizations:
1. Strip a leading UTF-8 BOM (`0xEF 0xBB 0xBF`), if present.
2. Normalize `\r\n` to `\n`.

Implementations **MUST NOT** re-serialize JSON or canonicalize numbers before hashing, ensuring identical digests across programming languages.

---

## 3. State Payload Schema

### 3.1 Nets (`nets[]`)

| Field | Rule |
|---|---|
| `id` | **MUST** match the corresponding registry net `id` in exact registry order |
| `code` | String of length `k`: `'1'` (exceeds threshold), `'0'` (safe or on threshold), `'?'` (missing) |
| `trigrams` | `[lower, upper]` integers `0..7` for axes `1..3` and `4..6` (axis 1 is LSB); `null` if a trigram contains `'?'` or fewer than `3` axes (nets with `4..5` axes always have `upper = null`). Nets with `k <= 3` emit a 1-element array `[lower]` |
| `moving` | 1-indexed axis positions with fuzzy membership `0.3 < mu < 0.7` (near threshold) |
| `flips_w` | Count of `0 <-> 1` transitions within `flips_window`; transitions involving `'?'` **MUST** be ignored |
| `body` | Optional map from axis key to `[value, margin, mu, state]`. Missing axes **MUST** be omitted unless `explicit_missing: true`, in which case missing axes **MUST** be present with value `null` |

**Display Invariant:** Displayed `value` in `body` **MUST** remain consistent with `state` after rounding (a rounded value **MUST NEVER** contradict its binary `state`).

### 3.2 Decision Layer (`decision`)

| Field | Rule |
|---|---|
| `n_danger`, `n_obs` | Total exceeding axes and total observed axes (**REQUIRED**) |
| `n_missing`, `nets_obs` | **MUST** be present if and only if at least one axis is missing (`n_missing > 0`) |
| `nets_danger` | Map of `net_id -> danger_count` (**REQUIRED**) |
| `worst_net` | Net with highest `n_danger / n_obs` ratio (ties broken by `n_danger`, then registry order); `null` when `n_danger == 0` (**REQUIRED**) |
| `p_event` | Sender model probability in `[0, 1]` (optional) |
| `p_basis` | **REQUIRED** when `p_event` is present: `calibrated`, `reweighted`, or `raw` |
| `base_rate` | **REQUIRED** when `p_basis` is `calibrated` or `reweighted` |
| `model` | **REQUIRED** when `p_event` is present (`name@version`) |
| `action_band`, `policy`, `policy_hash` | **MUST** appear together as a triple; `action_band` **MUST** match `p_event` under `policy` |
| `x` | Experimental namespace (`danger_leader`, `top_drivers`) |

Receivers **MUST** ignore unknown fields inside `decision.x` and **MUST NOT** use `decision.x` for `AUTO_ACTION`.

### 3.3 Other Top-Level Fields
- `levels`: optional raw reference levels (not used to compute codes).
- `mode`: `"ids"` (default) or `"mnemonic"` (experimental).
- `label`: optional reference hexagram/trigram names; **MUST NOT** be used for decision-making.

---

## 4. Tier-1 Deterministic Router (`O(1)`)

Evaluation order:
1. Contract failure → **`REJECT_INVALID`**.
2. Observation ratio `< 50%` → **`ESCALATE_MISSING`**.
3. Any uncertainty/conflict trigger → **`LLM_DEEP_INSPECT`** (with `body`), triggered when:
   - `p_basis != "calibrated"` (when `p_event` is present);
   - `moving` is non-empty;
   - `p_event` lies near a policy band boundary;
   - model probability conflicts with net danger counts;
   - `flips_w >= 4`.
4. `n_danger == 0`, `action_band == 0` (or absent), and low `p_event` → **`PASS`**.
5. Otherwise → **`PROPOSE_ACTION`** (awaiting human approval).

**`AUTO_ACTION` Safety Gate:** `AUTO_ACTION` **MUST NOT** execute unless **both** router configuration `allow_auto_action == true` **and** `policy.auto_action_allowed == true`. Both default to `false`.

---

## 5. Envelope Wrapping

| Envelope | Mapping |
|---|---|
| **A2A v1.0** | Wrapped as an A2A `Part` `{"data": <payload>, "mediaType": "application/vnd.icsp.payload+json", "metadata": {...}}`. AgentCard declares `{"uri": "https://tuantrong.github.io/icsp/ext/payload/v0.8", "params": {registries, policies, mediaType}}`. |
| **Sparkplug B** | Full payload in `icsp/payload` (String metric) alongside numeric SCADA metrics (`icsp/n_danger`, `icsp/p_event`, `icsp/action_band`). Numeric ICSP aliases **MUST NOT** be layered over Sparkplug aliases. |
| **icsp-env/1** (optional) | Standalone JSON envelope signed with HMAC-SHA256 over `sender\nseq\nts\nttl\npayload` using exact raw serialized bytes (no float re-canonicalization). |

---

## 6. Non-Claims

- ICSP does not improve raw predictive accuracy (`AUC`/`Brier`) beyond the sender model.
- No preregistered claim is made yet that ICSP outperforms raw JSON carrying identical provenance and policy (pending Experiment A).
- Inherited thresholds in `@4` registries are not yet independently clinically/industrially validated.
