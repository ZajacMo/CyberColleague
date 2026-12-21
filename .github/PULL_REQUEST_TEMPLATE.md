## Summary

- **What user problem or bug does this solve?**
- **Which layer changed?** (`cybercolleague/` Python core · `stage3-app/` desktop workbench · `examples/` · `website/` · docs/CI)

## Verification Checklist

- [ ] Python checks pass (`uv run ruff check cybercolleague scripts` & `uv run pytest -q`)
- [ ] Desktop checks pass if `stage3-app/` changed (`pnpm i18n:check`, `pnpm typecheck`, relevant Vitest suites)
- [ ] No `.env` credentials, local `data/`, screenshots, or build artifacts are included
