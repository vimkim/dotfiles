---
trigger: always_on
description: Ban Gemini Carbon and Helium across subagent, swarm, and CLI model choices
---
- Never select Gemini Carbon or Gemini Helium (including `Orchestrator (Carbon)`, `gemini-4-carbon-*`, `gemini-helium-*`, and `gemini-pro-orchestrator`) in `invoke_subagent`, `swarm`, CLI commands, or configs.
- Allowed model families: Gemini Neon, Gemini Hydrogen, Claude Opus, Claude Sonnet, and `Orchestrator (Neon)` (with a non-Helium executor).
- In `invoke_subagent`, do not use abstract tiers (`flash`, `flash_lite`, `pro`); pass `inherit` or an explicit allowed model (e.g., `Gemini Hydrogen (High)`, `Gemini Neon (High)`).
