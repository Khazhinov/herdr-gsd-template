# Herdr + GSD template

[Открытие файлов и папок WSL в Проводнике по Ctrl+клику](docs/wsl-links.ru.md). Формат ссылок у агентов можно настроить отдельно.

[English](README.md) | Русский

Публичный шаблон оркестрации разработки по схеме **GSD + herdr-core + несколько coding-агентов**.

В репозитории нет прикладного кода и готового `.planning/`. Два сценария применения:

1. начать новый проект;
2. наложить слой оркестрации на существующий Git-репозиторий.

Владелец (по умолчанию **Antigravity CLI**) ведёт жизненный цикл GSD и единственный пишет canonical `.planning/`.
Остальная работа (ревью, исполнение планов, исследование, отладка) уходит **одноразовым воркерам**,
которых планировщик выбирает по возможностям, живым квотам подписок, резервам и независимости ревью.
**Codex** первым получает задания на планирование, исполнение, ревью, исследование и отладку.
Планировщик учитывает резерв, занятость и независимость ревью. Claude остаётся запасным вариантом.
Для владельца выберите модель Gemini в `agy`. Шаблон учитывает меньший остаток за 5 часов и за неделю.
Квоты Claude/GPT и кредиты Flow в этот остаток не входят.

> Репозиторий вырос из доклада **«Разработка (почти) непрерывного цикла с блэк-джеком и GSD»**.
> Контекст выступления и анонс: [Мысли и байты - пост о конференции](https://t.me/thoughts_and_bytes/27).
> Канал автора: [Мысли и байты](https://t.me/thoughts_and_bytes/).

## Используемые проекты

- [Open GSD / GSD Core](https://github.com/open-gsd/gsd-core) - жизненный цикл проекта, артефакты планирования, верификация.
- [herdr-core](https://github.com/herdrdev/herdr-core) (`hc`) - живущие терминалы для программ и агентов, связи родитель-потомок, события, машины.
- [Herdr App](https://github.com/herdrdev/herdr-app) - необязательный нативный интерфейс; здесь в нём работает дашборд Mission Control.
- Antigravity CLI (`agy`) - владелец по умолчанию.
- [Claude Code](https://github.com/anthropics/claude-code) - дополнительный владелец и резервный исполнитель.
- [OpenAI Codex](https://github.com/openai/codex) - приоритетный исполнитель и независимый ревьюер.

Шаблон не является частью этих проектов и не аффилирован с их разработчиками.

## Проверенный baseline

Базовые требования проверены **2026-11-02** (Windows 11, Herdr App 0.1.11 и WSL2 Ubuntu 24.04). GSD Core 1.26.0 отдельно проверен **2026-12-30**.

| Компонент | Baseline |
|---|---:|
| GSD Core | `1.26.0` (pin в bootstrap) |
| herdr-core `hc` | `>= 0.1.16` |
| Antigravity CLI | `>= 1.6.5` |
| Claude Code (необязательно) | `>= 2.1.316` |
| Codex CLI | `>= 0.165.0` |
| Node.js / npm | `>= 24` / `>= 10` (требование GSD) |
| Python | `>= 3.11` (`tomllib`) |

Старый терминальный мультиплексор Herdr (`herdr agent|pane|tab|workspace`) не используется: любая инструкция с командой
`herdr ...` устарела, требуется только herdr-core `hc`. Переход с v0.1 - [MIGRATION](.orchestration/docs/MIGRATION.ru.md).

```bash
./scripts/version-check.py --strict
./scripts/doctor.sh
```

[Совместимость сред и порядок обновления](docs/compatibility.ru.md)

## Быстрый старт

### Для человека

1. Установить Git, Python, Node.js, herdr-core (`hc`), Antigravity CLI (`agy`) и Codex CLI
   (версии - раздел «Проверенный baseline»). Herdr App необязателен: с ним каждый воркер получает свою вкладку.
2. Создать проект (раздел «Новый проект») или наложить шаблон на репозиторий (раздел «Существующий репозиторий»);
   оба пути заканчиваются `./scripts/bootstrap.sh`.
3. Открыть в Herdr App терминал внутри проекта и запустить в нём `agy`; первый запрос - в разделе «Новый проект».
   Терминал, открытый из App, несёт метку `herdr.space`, поэтому воркеры попадают в тот же space.
4. Воркеры появляются вкладками `w-<id>` рядом с владельцем (правила выбора space - [OPERATIONS 3.2](.orchestration/docs/OPERATIONS.ru.md)).
   Без App: `hc ls`, `hc attach w-<id>`, `python3 scripts/orch.py watch`.
5. Воркер, ожидающий человека (`blocked` или `startup.ok: false` после `dispatch`), показывает диалог в своей вкладке:
   ответ даётся там. Владелец не подтверждает диалоги разрешений за человека.
6. Результаты собирает владелец командой `orch.py collect <id>`; путь отчёта указан в контракте задачи,
   копия сохраняется в `.orchestration/runtime/reports/`.

### Для агента-владельца

1. Выполнить стартовые шаги `AGENTS.md` (проверка владельца, скиллы, `doctor`, `hub start`, `status`).
2. Проверить среду: `$HC_TERMINAL_ID` задан, `hc get "$HC_TERMINAL_ID"` показывает метку `herdr.space`;
   без метки воркеры уходят в space проекта.
3. Запускать воркеров только через `orch.py dispatch`, без прямого `hc run` и без `herdr ...`. `dispatch`
   уже выполняет требования herdr-core: фоновый запуск под терминалом владельца, `--outlive-parent`,
   окружение вызывающего через `env`, `codex --no-daemon`, метку space и проверку запуска.
4. Ждать через `orch.py wait` (обёртка над `hc wait --children any`); тайм-аут - контрольная точка, ожидание повторяется.
   `sleep` и опрос через `hc get`, `ps`, `tail` не применяются.
5. `orch.py collect <id>`: успех - маркер отчёта и, для исполнения, коммиты на чистой ветке;
   статус воркера `done` или `idle` успехом не является. Полный цикл - [orch-workers](.agents/skills/orch-workers/SKILL.md).

Общая схема запуска агентов через `hc` вне шаблона (проверка среды, выбор space и вкладки, флаги запуска,
проверка запуска, ожидание, очистка) описана один раз в herdr-agent-kit:
[Запуск агентов в herdr-core](https://github.com/Khazhinov/herdr-agent-kit/blob/main/concepts/herdr-launch.ru.md).

## Архитектура

```text
Human ── Herdr App (Windows/macOS/Linux) ── Mission Control (мод + раскладка)
                    │ SSH-машина или локальное ядро
                    ▼
               herdr-core (hc)
                    │
   Owner (agy) ─────┤ scripts/orch.py: route / dispatch / wait / collect
     GSD lifecycle  │      │
     .planning/     │      ├─ квоты: Gemini + 3P, Codex RPC, Claude statusline, static, unknown
                    │      ├─ политика: .orchestration/routing.toml (цепочки, резервы, независимость)
                    │      └─ реестр: .orchestration/agents.toml (antigravity, codex, claude, ...)
                    │
                    ├── w-<id>  Codex   execute  (worktree orch/<id>)
                    ├── w-<id>  Codex   review   (корень, только чтение)
                    ├── orch-<project>  hub: публикует состояние для дашборда
                    └── tool-<module>   tool-агенты (herdr-agent-kit)
```

| Слой | Отвечает за |
|---|---|
| GSD | жизненный цикл, планы, верификатор, `planning.inspect` для дашборда |
| `scripts/orch.py` | квоты, маршрутизацию, контракт задачи, worktree, доказательства завершения |
| herdr-core | процессы, терминалы, родитель-потомок, OSC-статусы, события, документы, машины |
| Herdr App | человеческий интерфейс: вкладки воркеров, Mission Control |
| Git | доказательства исполнения: ветка, коммиты, чистое дерево |

Подробно: [ARCHITECTURE](.orchestration/docs/ARCHITECTURE.ru.md), решения - [DECISIONS](.orchestration/docs/DECISIONS.ru.md).

## Инварианты

- Устойчивое состояние = артефакты GSD + отчёты `docs/orch/` + записи задач + Git, а не история чата.
- Canonical `.planning/` меняет только `owner` из `routing.toml`.
- Статус воркера (`working/blocked/done/idle`) - сигнал среды выполнения, а не успех задачи.
- Успех задачи = отчёт с маркером в последней строке + (для исполнения) коммиты на ветке при чистом дереве.
- Неизвестная или устаревшая квота не становится «доступной»: тяжёлая работа уходит дальше по цепочке.
- Пересечение резерва не переносит уже идущую задачу.
- Резерв должен сохраниться после задачи: планировщик вычитает измеренный расход задачи и ожидаемый расход уже идущих задач той же учётной записи.
- Worktree не удаляется, пока внутри работает живой терминал (`orch.py` проверяет через `hc ls`).
- Worktree изолирует файлы, но не БД, порты, кэши и внешние API (`.orchestration/hooks/worktree-env`).
- Публичные значения по умолчанию не включают неограниченные права и автоподтверждение.

## Новый проект

```bash
git clone https://github.com/Khazhinov/herdr-gsd-template.git my-project
cd my-project
git remote set-url origin <your-repository-url>
./scripts/bootstrap.sh
```

Откройте папку в Herdr App (или любом терминале с `hc`), запустите `agy`. Первый запрос:

```text
Initialize this repository according to AGENTS.md: run doctor,
start the orchestration hub, show quotas and routing, then wait for my GSD command.
```

Далее `/gsd-new-project`, затем `./scripts/apply-gsd-policy.py`.

## Существующий репозиторий

```bash
/path/to/herdr-gsd-template/scripts/install-into-repo.sh /path/to/repo
cd /path/to/repo
# разрешить конфликты из .orchestration/merge-required/, если они есть
./scripts/bootstrap.sh
```

Существующие файлы не перезаписываются: шаблонная версия кладётся в `.orchestration/merge-required/`,
bootstrap отказывается работать, пока конфликты не разрешены. Затем `/gsd-onboard` и `./scripts/apply-gsd-policy.py`.

## Рабочий цикл владельца

Для Gate 2 запустите проверку планов командой `python3 scripts/orch.py dispatch review.md --role review --id plans-14 --gate-phase 14`.
Соберите отчёт и после независимого одобрения остановитесь. Покажите `/clear` и `/gsd-execute-phase 14`.
Только по запросу пользователя на выполнение вызовите `python3 scripts/orch.py gate resume 14 --confirmed`.
При изменении планов повторите ревью. Обычные ревью эту проверку не включают.

В корне проекта запустите `node scripts/phase-state.cjs`. При установленном локальном GSD
владелец может добавить `--repair --plans 4` для фазы из четырёх планов. Команда добавит
пропущенное поле и обновит устаревший снимок. Проверьте и зафиксируйте изменения планирования вместе.

Для соседнего репозитория задайте `extra_write_roots = ["../peer"]` в секции `[agents.codex]`
файла `.orchestration/agents.local.toml`. Передавайте `--write-root ../peer` только нужным
задачам execute. Другим CLI нужен соответствующий `write_root_flag`.
С Agent Kit 0.2.0+ вызовите `tool-ask MODULE "запрос" --async`, затем
`tool-wait MODULE ID --timeout 1800`. После таймаута продолжайте ожидание по ID.

```bash
python3 scripts/orch.py quota                      # живые квоты всех агентов
python3 scripts/orch.py route execute              # кто получит тяжёлую задачу и почему
python3 scripts/orch.py dispatch task.md --role execute --id 14-01
python3 scripts/orch.py wait                       # следующее событие воркеров
python3 scripts/orch.py collect 14-01              # доказательства, коммит, остановка воркера
python3 scripts/orch.py worktree merge 14-01
```

Mission Control связывает задачи execute с ID `14-01`, `14-01-api` и `p14-01-api` с планом `14-01`.
Чтобы задать план явно, укажите `--id api --plan 14-01`. Этот параметр имеет приоритет над префиксом ID.
Для collect и merge используйте ID задачи. Проверка с `--role review --of api` наследует план
задачи execute с ID `api`. Mission Control показывает ход последней попытки от запуска до конца
проверки. Если задача не завершена или проверяющий нашёл серьёзную проблему, панель показывает
«needs fix». Начатые планы исчезают из Up next. Галочка появляется только после записи
`*-SUMMARY.md`. Панель не меняет файлы GSD.

Пошаговый протокол для агента-владельца, включая точки GSD: [orch-workers](.agents/skills/orch-workers/SKILL.md).

### Квоты

| Агент | Источник | Достоверность |
|---|---|---|
| Codex | `codex app-server` -> `account/rateLimits/read` (окна 5ч/7д, кредиты сброса) | `official-rpc`; запасной путь - журналы сессий |
| Antigravity | `agy usage --json` (Gemini Models, 5h/7d) | `official-cli` |
| Antigravity 3P | `agy usage --json` (Claude and GPT models, 5h/7d) | `official-cli` |
| Claude | данные `rate_limits` из statusline, сохраняемые `orch.py statusline-tap` и, если установлена, глобальной обёрткой herdr-agent-kit (любая сессия) | `official-statusline`, устаревает через 30 мин |
| Прочие | `quota = "static"` с бюджетом в `agents.local.toml` или `none` | `configured-static` / `unknown` |

Стратегии ролей: `ordered` (первый подходящий по цепочке), `cheapest` (по `cost_tier`),
`use-or-lose` (подписка, чья квота сгорит раньше: остаток в процентах на час до сброса самого узкого окна).

### Исследования через Opus и подписи агентов

Первым исследователем остаётся Codex. Если он недоступен, шаблон может выбрать
`antigravity-opus` и запустить `agy --model claude-opus-5-5-high`. Проверьте доступ
командой `agy models`. Если модель недоступна или не нужна, удалите её из цепочки
исследований. Для приоритета Opus объедините пример с `.orchestration/routing.local.toml`.

```toml
[roles.research]
chain = ["antigravity-opus", "codex", "claude"]
```

Один вызов `agy usage --json` даёт два отдельных бюджета. Владелец использует Gemini.
Для Opus берётся меньший остаток за 5 часов и за неделю в группе `Claude and GPT models`.
Квоты Claude Code, Codex и кредиты Flow считаются отдельно. У неиспользованного окна
со 100% остатка может отсутствовать время сброса. Без свежих данных Opus пропускается
даже для лёгких задач (`require_known_quota = true`). Проверить выбор можно командой
`python3 scripts/orch.py route research`.

Mission Control показывает подписи из настроек. Смену модели в работающем терминале
панель не отслеживает. Выберите модель и уровень усилий в каждой среде. Соответствующие
подписи укажите в `.orchestration/agents.local.toml`. Пример меняет только подписи.

```toml
[agents.antigravity]
model_label = "neon 4"
strength = "xhigh"

[agents.codex]
model_label = "astra 6.3"
strength = "high"
```

Примеры дают `agy(neon 4 ●)` и `codex(astra 6.3 ◕)`. Для Opus задано `agy(opus 5.5 ◕)`.
Символ отражает заданный уровень усилий (low ◔, medium ◑, high ◕, xhigh или max ●).
Поля `runtime_label` и `strength_icon` меняют имя среды и значок, а `display` заменяет
всю подпись. Для старых публикаторов сохраняется показ идентификаторов.

### Mission Control

В первой строке `<objective>` каждого PLAN.md кратко опишите результат без разметки,
например `Восстановить сохранённые фильтры после входа`. Дайте задачам короткие
названия в `<name>`. Подробности выполнения перенесите на следующие строки.
В старых планах панель убирает распространённую разметку Markdown и префиксы Wave
и Slot. Если в первой строке только такая пометка, панель берёт название первой
задачи, у которой оно есть.

Если установка или обновление завершились в уже открытой сессии владельца, один раз выполните
`python3 scripts/session-start.py` из корня проекта. Проверьте, что ответ содержит `"status": "ready"`.
В новой сессии это делает хук SessionStart. Команда запускает публикатор или обновляет устаревший
процесс. Перед переустановкой мода сохраните свои изменения в нём.

В WSL панель сверяет сокращённый путь с идентификатором терминала на той же машине.
После `cd` приоритет имеет текущая папка. В Recent попадают инструменты проекта, включая
внешние инструменты Kit с известной вкладкой вызова. Одного короткого имени проекта недостаточно.
[Пресет перекрёстного ревью и строгий запрет саморевью](.orchestration/docs/REVIEW.ru.md#3-независимость).

```bash
python3 scripts/orch.py hub start        # публикатор состояния в отдельном терминале hc
./scripts/herdr-app-install.sh           # мод + раскладка "GSD Mission Control" в Herdr App
```

Установщик строит раскладку заново из `main` приложения и сохраняет блоки боковой панели,
изменённые или добавленные другими установщиками (например, группы spaces и лимиты агентов из
herdr-agent-kit).
При переустановке сохраняются вкладка и панель Git Graph. В панели файлов можно копировать путь,
создавать и переименовывать файлы и папки, удалять их с подтверждением и перетаскивать.
В Windows выбранный элемент можно открыть в Проводнике.

Панель показывается только в пространстве App, чьи терминалы работают внутри проекта с запущенным hub;
в остальных пространствах она сворачивается. Обновление реактивное: hub меняет метки своего терминала
при каждом изменении, App перерисовывает мод, статусы воркеров берутся напрямую из OSC 7501.

| Блок | Содержание |
|---|---|
| Заголовок | проект, владелец, веха, фаза, статус и точка остановки GSD; кнопка Restart для hub |
| Advice | подсказки владельцу: сжатие или очистка контекста, передача роли, обновление шаблона; щелчок по команде копирует её |
| Active | работающие воркеры: статус, сообщение агента, время работы; Open, Peek, Stop |
| Up next | ближайшие незапущенные планы |
| Plan | весь план вехи: фазы ROADMAP, внутри волны, планы и задачи, насколько GSD их уже знает |
| Limits | квоты по группам (Gemini, Antigravity 3P, Codex, Claude) по окнам с точным временем сброса в формате системы; пока на экране мод `agent-limits` из herdr-agent-kit, здесь остаётся только расход квоты на задачу |
| Routing | агент следующей задачи каждой роли, причина во всплывающей подсказке |
| Recent | последние завершённые задачи и tool-агенты |

![Mission Control в Herdr App](docs/images/mission-control-app.png)

| Подсказки и воркеры | План, квоты, маршрутизация |
|---|---|
| ![Подсказки и работающие воркеры](docs/images/mission-control-top.png) | ![План, квоты и маршрутизация](docs/images/mission-control-plan.png) |

На снимках вымышленный демопроект; квоты реальные.

Hub завершается сам, если в проекте час нет живого терминала (OPERATIONS, раздел 4).

Без Herdr App тот же снимок: `python3 scripts/orch.py watch` в любом терминале.

## Политика GSD

`apply-gsd-policy.py` накладывает `.orchestration/gsd-policy.overlay.json` на `.planning/config.json`:
встроенные `plan_check` и `code_review` выключены (их выполняют независимые воркеры),
`verifier` включён, `cross_ai_command` указывает на мост `orch.py gsd-cross-ai` (выключен по умолчанию),
`review.default_reviewers = ["codex"]` для строгого профиля через `/gsd-review`. Обоснование - [REVIEW](.orchestration/docs/REVIEW.ru.md).

## Многоагентность

Агент добавляется записью в `.orchestration/agents.toml` и именем в цепочках ролей `routing.toml`.
Код планировщика не содержит идентификаторов агентов (это проверяет тест).
Kimi Code, OpenCode и ZCode описаны как `candidate` / `experimental` и не выбираются автоматически
(`auto_stability` в `routing.toml`); вызов `--agent <id>` допустим. OpenCode прошёл smoke-тест
роли `research` (COMPATIBILITY), Kimi Code и ZCode его ещё не проходили. Без API квоты вендора им задаётся
`static` бюджет в `agents.local.toml`, иначе тяжёлая работа к ним не попадает.

Владелец сменяем: `orch.py owner set <agent> --launch` после `/gsd-pause-work` (OPERATIONS, раздел 5).
`orch.py advice` и Mission Control подсказывают, когда сжать или очистить контекст владельца,
когда передать роль и когда вышла новая версия шаблона.

## Стек оптимизации

Стек уровня машины (граф кода, фильтр вывода оболочки, песочница выводов, стиль ответов, правила
минимального кода, профиль прав Codex) настраивается для агента, а не для проекта. Его описание,
примеры конфигурации с обоснованием, установщики и журнал - в отдельном репозитории
[agent-token-stack](https://github.com/Khazhinov/agent-token-stack). Шаблон добавляет часть уровня
проекта, описанную ниже.

Правила экономии контекста одинаковы для владельца и воркеров и описаны в
`.agents/skills/gsd-context-discipline/SKILL.md`: поиск по графу кода или `rg` до широкого чтения,
чтение диапазонов, без повторного чтения неизменённых файлов, повторное ревью только по разнице,
детерминированные проверки пакетом с выводом только итога, крупные журналы в файлах, а не в чате.
Контракт задачи (`.orchestration/templates/task.md`) добавляет правила расхода квоты: длинная команда -
один вызов с максимальным ожиданием, без опроса `ps`/`tail`. Гигиена контекста самого владельца -
`orch.py advice` (OPERATIONS, раздел 5.1).

`.mcp.example.json` - заготовка подключения MCP графа кода или поиска по репозиторию на уровне проекта.
`.orchestration/versions.env` фиксирует проверенные версии GSD, herdr-core, CLI агентов, Node.js и
Python; `scripts/version-check.py` сверяет с ними установленные версии, порядок обновления -
OPERATIONS, раздел 7.

## Безопасность

- Агенты запускаются без флагов обхода песочницы и подтверждений; локальные послабления -
  только в git-игнорируемом `.orchestration/agents.local.toml`.
- Codex-воркер получает запись в общий `.git` (`--add-dir`) и доверие только к созданному worktree.
- Воркер не подтверждает диалоги разрешений сам: `blocked` виден в App и дашборде.
- Tool-агенты держат секреты в своём окружении; владелец получает возможность, а не токен.

## Проверки

```bash
./scripts/test-template.sh     # статические проверки, overlay, reconcile, маршрутизация, квоты, жизненный цикл
```

CI (`.github/workflows/template-self-check.yml`) выполняет офлайн-набор и установку закреплённой версии GSD
с проверкой ключей overlay по манифесту схемы GSD.

## Сопутствующий репозиторий

[herdr-agent-kit](https://github.com/Khazhinov/herdr-agent-kit) (прежнее название herdr-tool-agents) - реестр MCP-папок
и служебных репозиториев машины с видимыми агентами-исполнителями, переиспользуемый из
любого проекта: `orch.py tools`, `orch.py tools-link`, `orch.py tool-ask`; функции служебных репозиториев вызывайте
через `orch.py tool-call MODULE FUNCTION --arg NAME=VALUE`. Для каждого параметра повторяйте `--arg`.
Для долгих вызовов используйте `--async` и `tool-wait`. Таймаут по умолчанию задаёт сервис.
Если Kit поддерживает автоматическое закрытие, используйте `orch.py tool-ask --keep-open` только
для промежуточных запросов. Последний вызов закроет исполнителя.

## License

MIT. См. [LICENSE](LICENSE).
