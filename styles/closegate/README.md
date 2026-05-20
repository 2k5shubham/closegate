# closegate vale style

Custom prose-linting rules for the closegate documentation site.
Empty intentionally — we lint with `BasedOnStyles = Vale, closegate`
in `.vale.ini`; the project-specific rules grow as we identify
patterns we want to enforce.

Common rule shapes to consider adding:

- **Banned phrases**: "easy", "simple", "just" — words that minimise
  user difficulty.
- **Tone consistency**: enforce "your team" vs "the team" / "you" in
  finance-team-facing pages.
- **Decimal-discipline**: catch JSON examples with float-looking
  amounts in code blocks (`amount: 1250.00` without quotes).

See https://vale.sh/docs/topics/styles/ for the full reference.
