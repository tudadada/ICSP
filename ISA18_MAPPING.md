# ICSP v0.8/v0.9 ↔ ANSI/ISA-18.2 Alarm Management Mapping

> **Status:** Draft engineering mapping prepared from ICSP v0.8/v0.9 specification. **Pending independent review by a licensed process-automation engineer** (no independent sign-off claimed yet).

## 1. Concept & Priority Mapping

| ICSP Component | ANSI/ISA-18.2 Concept | Notes |
|---|---|---|
| `decision.action_band = 0` | **Journal / Log-Only** (below alarm priority) | Normal operating envelope; recorded for audit without operator interruption |
| `decision.action_band = 1` | **Low / Medium Alarm Priority** | Advisory / prepare intervention (`PROPOSE_ACTION`) |
| `decision.action_band = 2` | **High / Critical Alarm Priority** | Immediate operator response required (`PROPOSE_ACTION`) |
| `ops.StatefulRouter` hysteresis (`inspect_cooldown_ticks`) | **Alarm Deadband & Off-Delay (Debouncing)** | Prevents chattering / fleeting alarms near threshold boundaries |
| `ops.StatefulRouter` `stuck_ticks` | **Instrument Fault / Bad-PV Diagnostic** | Flags frozen sensor streams (`LLM_DEEP_INSPECT` / maintenance alert) |
| `moving` (`0.3 < mu < 0.7`) | **Pre-Alarm / Early Warning Band** | Signals approach to threshold before hard trip |
| `flips_w` (`>= 4`) | **Chattering Alarm Metric** | Counts rapid `0 <-> 1` transitions across `flips_window` |

## 2. Router Output → Operator Display Tier

| ICSP Router Route | ISA-18.2 Operator Notification Tier |
|---|---|
| `PASS` | Suppressed from active alarm summary (logged only) |
| `LLM_DEEP_INSPECT` | Diagnostic / Engineering Advisory (Tier-2 review) |
| `PROPOSE_ACTION` | Active Operator Alarm (sorted by `action_band` priority) |
| `ESCALATE_MISSING` | Instrument / Bad-Measurement Maintenance Alert |
| `REJECT_INVALID` | Telemetry Contract Quarantine (system diagnostic, not process alarm) |

## 3. Explicit Boundary: Alarm Lifecycle Stays Outside Payload

Per ISA-18.2 alarm state machine (`Normal`, `Unacknowledged`, `Acknowledged`, `RTN-Unacknowledged`, `Shelved`, `Suppressed-by-Design`, `Out-of-Service`), **ICSP payloads MUST NOT carry operator lifecycle states**.  
- An ICSP payload describes **only the physical/process state at `as_of`**.  
- Acknowledgment, shelving, and suppression belong strictly to the **receiving SCADA / Alarm Management System**.
