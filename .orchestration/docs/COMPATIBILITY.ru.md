# Совместимость - 2026-12-30

[English](COMPATIBILITY.md) | Русский

| Компонент | Версия в проверке | Требование шаблона | Примечание |
|---|---|---|---|
| GSD Core | 1.26.0 | pin `1.26.0` | установщик `--antigravity --local`; ключи overlay проверяются тестом |
| herdr-core | 0.1.23 | `>= 0.1.16` | `hc run/wait/get/ls/label/kill/rm/connect`, документы, события |
| Herdr App | 0.1.11 (Windows) | необязателен | мод Mission Control и раскладка; ядро в WSL как SSH-машина |
| Antigravity CLI | 1.6.5 | `>= 1.6.5` | Gemini Models, `agy usage --json`, SessionStart |
| Claude Code | 2.1.316 | `>= 2.1.316` | statusline `rate_limits`, наследование доверия папки |
| Codex CLI | 0.180.0 | `>= 0.165.0` | `--no-daemon`, `app-server` RPC квот, `-c 'projects={"<worktree>"={trust_level="trusted"}}'` |
| Node.js | 24.24.0 | `>= 24` | npm 11.21.3 |
| Python | 3.12.3 | `>= 3.11` | `tomllib`, `datetime.UTC` |
| Kimi Code | установлен в `~/.kimi-code/bin`, подписка не оплачена | `candidate` | TUI без начального промпта (`prompt = "send"`); smoke-тест не выполнен |
| OpenCode | 1.19.5 | `candidate` | `--prompt` для начального промпта; smoke-тест воркера пройден на `opencode/deepseek-v4.1-flash-free`; статус herdr-core требует плагина `.orchestration/adapters/opencode/herdr-core-status.js` (OSC 7501), штатный плагин herdr говорит с сокетом прежнего Herdr TUI |
| ZCode | не установлен | `experimental` | адаптер описан, smoke-тест не выполнен |

## Пути

| Путь | Состояние |
|---|---|
| Windows Herdr App -> WSL2 (SSH-машина) | проверен: PoC, воркеры, мод, раскладка |
| Linux без App | проверен частично: `orch.py watch` как терминальный дашборд, офлайн-тесты |
| macOS | не проверен |
