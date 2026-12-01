# ICSP v0.8 ↔ A2A v1.0 Protocol Mapping (`spec/a2a.proto`)

All fields verified directly against `specification/a2a.proto` (downloaded into `spec/a2a.proto`) and `a2a-sdk==1.0.3` (`a2a.types`). Unverified cells: **0**.

## 1. Wire Field Mapping

| ICSP Usage | A2A v1.0 Proto Message & Field | JSON Field | Status |
|---|---|---|---|
| Payload object | `Part.data` (`google.protobuf.Value`, field `4`) | `data` | Verified |
| Media type | `Part.media_type` (`string`, field `7`) | `mediaType` (`application/vnd.icsp.payload+json`) | Verified |
| Part summary metadata | `Part.metadata` (`google.protobuf.Struct`, field `5`) | `metadata` (`icsp`, `registry`, `reg_hash`) | Verified |
| Removed v0.x field | `Part` (`oneof content` replaces `kind`) | *(omitted — no `kind`)* | Verified |
| Message ID | `Message.message_id` (`string`, field `1`, REQUIRED) | `messageId` | Verified |
| Agent sender role | `Message.role` (`enum Role`, field `4`, REQUIRED) | `role` (`"ROLE_AGENT"` = `2`, `"ROLE_USER"` = `1`) | Verified |
| Message content parts | `Message.parts` (`repeated Part`, field `5`, REQUIRED) | `parts` | Verified |
| Per-message extensions | `Message.extensions` (`repeated string`, field `7`) | `extensions` | Verified |
| Card capability slot | `AgentCard.capabilities` -> `AgentCapabilities.extensions` (`field 3`) | `capabilities.extensions` | Verified |
| Extension URI | `AgentExtension.uri` (`string`, field `1`) | `uri` (`https://tuantrong.github.io/icsp/ext/payload/v0.8`) | Verified |
| Extension description | `AgentExtension.description` (`string`, field `2`) | `description` | Verified |
| Extension required flag | `AgentExtension.required` (`bool`, field `3`) | `required` | Verified |
| Extension parameters | `AgentExtension.params` (`google.protobuf.Struct`, field `4`) | `params` (`mediaType`, `registries`, `policies`) | Verified |
| Request activation | HTTP / transport metadata header `A2A-Extensions` | `A2A-Extensions` | Verified |

## 2. Router Route → A2A `TaskState` Mapping

| ICSP Tier-1 Route | A2A `TaskState` Enum | Int | Semantics |
|---|---|---|---|
| `PASS` | `TASK_STATE_COMPLETED` | `3` | All safe; logged and completed without LLM |
| `AUTO_ACTION` | `TASK_STATE_COMPLETED` | `3` | Executed under explicit opt-in policy |
| `LLM_DEEP_INSPECT` | `TASK_STATE_WORKING` | `2` | Escalated to Tier-2 specialist analysis |
| `PROPOSE_ACTION` | `TASK_STATE_INPUT_REQUIRED` | `6` | Proposed action awaiting human approval |
| `ESCALATE_MISSING` | `TASK_STATE_INPUT_REQUIRED` | `6` | Missing observations; operator input required |
| `REJECT_INVALID` | `TASK_STATE_REJECTED` | `7` | Contract violation; rejected with error list |
