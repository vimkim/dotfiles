---
trigger: always_on
description: Keep agy context small by filtering dumps and delegating bulk edits
---
- Keep context small: filter logs, patches, and JSON with rg/jq or line ranges instead of reading whole dumps; delegate edits spanning 10+ files to subagents and return only summaries.
