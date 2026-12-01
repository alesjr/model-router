# English documentation and locale-aware interfaces

Preserve existing changes and data interfaces. Translate active product documentation,
license copies, and developer instructions into English without changing their meaning.
Select Portuguese for `pt` locales using the first nonempty value of `LC_ALL`,
`LC_MESSAGES`, and `LANG`; use English for other or missing values. Apply the same
selection to installation messages, command output, the status bar, and offline HTML.
Historical documents remain unchanged.

Resolved implementation contract:

```json
{
  "id": "english_locale",
  "task_type": "implementation",
  "complexity": "high",
  "profile": "strong",
  "model": "gpt-6-astra",
  "reasoning_effort": "high",
  "reason": "Broad translation and functional localization",
  "instructions": "Translate active documentation and licenses; implement Portuguese/English user interfaces while preserving existing changes and data interfaces. Do not write or execute tests, lint, builds, Docker, or services.",
  "acceptance_criteria": [
    "English licenses preserve all existing terms",
    "Active documentation is in English",
    "Visible interfaces select pt/en from locale with English fallback",
    "Existing changes and data interfaces are preserved"
  ]
}
```

Requested model/effort: `gpt-6-astra` / `high`. Effective backend verification:
not independently available. The coordinator must delegate validation separately.
No installation, global configuration changes, or commits are part of this contract.
