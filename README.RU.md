# LoomRoute: Универсальный каркас изолированных сред для ИИ-агентов v2.0.0

Легковесный каркас для маршрутизации контекста и передачи задач между разными ИИ-помощниками — как **консольными** (**Claude Code**, **Codex**, **OpenCode**, **Antigravity CLI**, **Hermes**, **FreeBuff** и любыми другими), так и **редакторами с окном** (**Cursor**, **Windsurf**, **Antigravity App**, **VS Code**).

После установки LoomRoute содержит две чистые базовые среды (`work` и `individual`), а любые дополнительные среды пользователь добавляет под себя. Каркас удерживает контекст ИИ в границах выбранного проекта, защищает файлы от смешивания и позволяет переключаться между разными моделями и агентами без потери состояния.

---

## Двуязычный репозиторий / Bilingual Repository

Документация (`README*.md`, `docs/*.md`) доступна на русском и английском языках. Ненужный язык можно удалить:
- **Оставить только русский:** удалите `README.md`, `docs/USAGE.md`, `docs/ARCHITECTURE.md` и `docs/METHOD_KARPATI.md`, затем переименуйте файлы `*.RU.md` в `*.md`.
- **Оставить только английский:** удалите `README.RU.md`, `docs/USAGE.RU.md`, `docs/ARCHITECTURE.RU.md` и `docs/METHOD_KARPATI.RU.md`.

> **Важно:** рабочие файлы (`AGENTS.md`, `CLAUDE.md`, `registry.md`, `skills/*`, `templates/*`) написаны на английском — не удаляйте их.

---

## Что нового в v2.0.0

- **Единый стандарт `AGENTS.md`:** корневые и средовые файлы `AGENTS.md` работают в современных консольных агентах и редакторах (рядом лежат `CLAUDE.md` для Claude Code и `.cursor/rules/loomroute.mdc` для Cursor).
- **Программный навигатор (`skills/loomroute.py`):** точный выбор среды и проекта командой `route` на Python 3.13+ (только стандартная библиотека, без сторонних пакетов и жёстко вшитых проектов).
- **Общая память передачи дел (`skills/loomroute_memory.py`):** локальный журнал состояний (`checkpoint`, `resume`, `recent`) со сверкой изменённых файлов по SHA-256, фильтром секретов, защитой от конфликтов версий и корректным наследованием прав Windows NTFS между разными агентами.
- **Гибкое подключение любых агентов (`skills/agents.json` + `skills/agents.local.json`):** автопоиск установленных программ (`-List` / `--list`), добавление своих консольных агентов без правки кода и универсальный вывод стартовой строки (`-Print` / `--print`) для вообще любого помощника.
- **Автопроверка и тесты (`skills/lint.ps1` / `skills/lint.sh`):** проверка структуры, реестров, псевдонимов, инструкций, профилей агентов и полный набор автотестов (`-Full` / `--full`).

---

## Быстрый старт

**Требования:** Python 3.13 или новее (только стандартная библиотека).

1. Склонируйте репозиторий:
   ```bash
   git clone https://github.com/boriskin35/LoomRoute.git
   cd LoomRoute
   ```
2. Проверьте, какие консольные агенты уже доступны на вашем компьютере (либо просто откройте папку в Cursor / Windsurf / Antigravity App):
   ```powershell
   # Windows PowerShell
   & .\skills\start.ps1 -List
   ```
   ```bash
   # macOS / Linux
   ./skills/start.sh --list
   ```
3. Запустите нужного агента или выведите универсальную стартовую строку для любого другого инструмента:
   ```powershell
   & .\skills\start.ps1 opencode
   # или для любого агента вне agents.json:
   & .\skills\start.ps1 -Print
   ```
4. Проверьте целостность рабочего пространства:
   ```powershell
   powershell.exe -NoProfile -File .\skills\lint.ps1 -Full
   ```

Чтобы подключить своего консольного агента, скопируйте `skills/agents.local.json.example` в `skills/agents.local.json` и добавьте 4 строки с его командой. Подробности — в [руководстве по работе](./docs/USAGE.RU.md).

---

## Структура рабочей области

- `AGENTS.md` / `CLAUDE.md` — единая точка входа и общие правила пространства.
- `.cursor/rules/loomroute.mdc` — автоматический переходник для Cursor.
- `registry.md` — корневая таблица сред и ключевых слов.
- `skills/` — Python-движок (`loomroute.py`, `loomroute_memory.py`, `loomroute_lint.py`), профили агентов (`agents.json`), скрипты запуска (`start.ps1` / `start.sh`), автопроверка (`lint.ps1` / `lint.sh`), тесты (`tests/`) и глобальные навыки.
- `templates/` — шаблоны рабочих пакетов (`brief`, `brief-lite`, `checks`).
- `work/` — базовая рабочая среда (проекты, код, деплой).
- `individual/` — базовая личная среда («Второй мозг»: входящие, заметки, журналы, предпочтения).
- `archive/` — архив завершённых задач.

---

## Подробная документация

- **Руководство по работе (начните отсюда):** [docs/USAGE.RU.md](./docs/USAGE.RU.md) (English: [docs/USAGE.md](./docs/USAGE.md)) — подключение агентов, регистрация проектов, передача задач, создание новых сред, переезд с v1.1.0.
- **Архитектура:** [docs/ARCHITECTURE.RU.md](./docs/ARCHITECTURE.RU.md) (English: [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md)) — принципы изоляции, протокол маршрутизации, устройство памяти и структура папок.
- **Метод Карпати:** [docs/METHOD_KARPATI.RU.md](./docs/METHOD_KARPATI.RU.md) (English: [docs/METHOD_KARPATI.md](./docs/METHOD_KARPATI.md)) — работа через бриф (`brief.md`) и чек-лист проверок (`checks.md`).
- **Спецификация памяти передачи дел:** [skills/memory.md](./skills/memory.md)
- **Каталог команд:** [skills/commands.md](./skills/commands.md)
- **История изменений:** [CHANGELOG.md](./CHANGELOG.md)

---

## Лицензия

Лицензия MIT — см. [LICENSE](./LICENSE).
