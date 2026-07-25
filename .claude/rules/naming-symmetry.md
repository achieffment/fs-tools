---
paths:
  - "src/fs_tools/**/*.py"
  - "tests/**/*.py"
  - "tools/**/*.py"
---

# Именование переменных и симметрия режимов

Именуй по современному канону (PEP 8, Clean Code): имя должно сразу говорить, что
делает переменная.

- **Читаемость важнее визуальной «ровности».** Не подбирай имена под одинаковую
  длину и не выравнивай их пробелами/символами: и обрезанные формы (`usrCnt`
  вместо `user_count`), и искусственно растянутые ухудшают понимание.
- **Описательность и согласованность, а не длина.** `snake_case`, единый стиль;
  имя настолько длинное, насколько нужно для ясности, но без избыточности
  (ориентир — в разумных пределах, обычно до ~30 символов).
- **Без фиксированной длины.** Требование одинаковой длины ломает поддержку:
  добавление новой переменной вынуждало бы переправлять соседние.
- Короткие имена уместны там, где они общеприняты и однозначны: идиомы Python
  (`args`, `kwargs`, `exc` в `except ... as exc`), фикстура `tmp_path`, акронимы
  (`url`), контракты stdlib/протоколов (`os.walk` — `dirpath`/`filenames`,
  `CompletedProcess.returncode`, `argparse` `dest=`).

## Карта имён режимов

Единственная закреплённая симметрия — **параллельная структура режимов**: каждый
режим узнаётся по своему полному имени во всех слоях, где оно нужно, — в
файле-артефакте, env-префиксе веб-хука и имени инстанса/переменной в исходниках.
Это не «симметрия длин», а одинаковая роль в четырёх режимах.

| Режим | Файл-артефакт | Env-префикс (`shared/notify.py`) | Инстанс/переменная |
|---|---|---|---|
| normalizer | `.fs-normalizer` | — (без веб-хука) | `normalizer` (`FsNormalizer`) |
| checker | `.fs-checker` | `FSCHECKER` | `checker` (`FsChecker`) |
| syncher | `.fs-syncher.toml` | `FSSYNCHER` | — (только `cli.py`; `syncher` не заводит `Fs*`-класс) |
| schemer | `.fs-schemer.toml` | `FSSCHEMER` | `schemer` (`FsSchemer`) |

- Все четыре файла-артефакта — скрытые (ведущая точка): нормализатор и checker
  читают их из корня проверяемого каталога, syncher и schemer — аналогично
  (см. [`scheme-format.md`](scheme-format.md)).
- Инстанс движка в `runner.run` и в тестах называется полной ролью режима —
  `normalizer` / `checker` / `schemer` — по имени его `Fs*`-класса
  (`FsNormalizer` / `FsChecker` / `FsSchemer`).
- Env-префикс — заглавное имя режима целиком (`FSCHECKER` / `FSSYNCHER` /
  `FSSCHEMER`); ключи веб-хука — `<PREFIX>_WEBHOOK_URL` и `<PREFIX>_WEBHOOK_TOKEN`.
- Подпарсеры диспетчера и CLI-обёртки режимов держат ту же параллель по полному
  имени: `parser_normalize` / `parser_check` / `parser_sync` / `parser_scheme`;
  `normalizer_cli_args` / `add_normalizer_argument` / `normalizer_argv_from_namespace`
  и симметричные `syncher_cli_args` / `add_syncher_argument` /
  `syncher_argv_from_namespace`.
