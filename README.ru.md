# gitward

**Страж твоих локальных проектов: проверит, инициализирует, опубликует.**

![python](https://img.shields.io/badge/python-3.9%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![deps](https://img.shields.io/badge/dependencies-zero-9cf)
![files](https://img.shields.io/badge/size-one%20file-orange)

[English version](README.md)

У каждого со временем появляется папка `~/Projects` примерно такая: сорок
папок, треть без git, половина никуда не запушена, в трёх — незакоммиченные
изменения, которые никто не помнит. gitward обходит эту папку и ставит
каждому проекту **оценку 0-100** — репозиторий ли это, чисто ли в нём,
есть ли бэкап, README, LICENSE, тесты, CI — а потом предлагает починить
скучную часть:

```
~/Projects $ gitward
project                   stack     score  activity   issues
---------------------------------------------------------------
todo-cli                  python       15  2026-08-11  no-git, no-license, no-tests, no-ci
paint-tool                rust         45  2026-09-02  no-remote, no-license, no-tests, no-ci
blog                      web          65  2026-11-20  no-tests, no-ci
api                       go           80  2026-11-28  no-ci

audited 4 projects — 1 healthy · 1 warning · 2 critical
top issues: no-tests×3 · no-license×2 · no-ci×3 · no-git×1
fix next: todo-cli (gitward init/publish ~/Projects/todo-cli)
```

Дальше — по одной команде на проект:

```sh
gitward init ~/Projects/todo-cli               # git init + .gitignore + первый коммит
gitward publish ~/Projects/todo-cli --public   # репозиторий на GitHub + push
```

## Зачем

- **Бэкапы, которые реально делаются.** Проект без git и без push —
  это один `rm -rf` до исчезновения. gitward превращает скучную часть
  в однострочник.
- **Гигиена портфолио.** Оценка — это разница между «куча папок» и
  портфолио, которое не стыдно показать: README, LICENSE, тесты, CI.
- **Один файл, ноль зависимостей.** Чистый python3 + git. Весь инструмент
  читается за один присест; кладётся `curl`-ом на любую машину.
- **Безопасно по умолчанию.** `publish` создаёт **приватные** репозитории,
  пока не передан `--public`. Токены ищутся молча и никогда не печатаются.
  Сеть не трогается, пока ты не запустил `publish`.

## Установка

```sh
curl -fsSL https://raw.githubusercontent.com/tim4087/gitward/main/install.sh | bash
```

(или склонируй репозиторий и запусти `bash install.sh`; весь инструмент —
один файл `gitward`, его можно просто скопировать в `$PATH`)

Требуется: python3 ≥ 3.9, git. `gh` CLI и токен GitHub — опционально,
нужны только для `publish`.

## Оценка

| проверка | очки | что значит                                        |
|----------|-----:|---------------------------------------------------|
| git      |    25 | папка — самостоятельный git-репозиторий           |
| clean    |    10 | нет незакоммиченных и untracked-файлов            |
| remote   |    15 | задан `origin` — код где-то продублирован         |
| pushed   |    10 | апстрим настроен, локального опережения нет       |
| readme   |    10 | есть `README*`                                    |
| license  |    10 | есть `LICENSE`/`COPYING`                          |
| tests    |    10 | каталог `tests/`, `test_*.py`, `*.spec.ts`, скрипт `test`… |
| ci       |    10 | `.github/workflows/*.yml`, `.gitlab-ci.yml`, `Jenkinsfile`… |

80+ — healthy, 50–79 — warning, ниже 50 — critical. Колонка stack —
эвристика (маркерные файлы вроде `Cargo.toml`/`package.json`, затем ценз
доминирующего языка).

## Команды

### `gitward audit [пути]` *(по умолчанию)*

```sh
gitward                          # проверить текущую папку
gitward audit ~/Projects         # каждая видимая подпапка — кандидат
gitward audit ~/Projects --json  # машиночитаемый отчёт
gitward audit . --sort activity  # score (по умолчанию) | name | activity
gitward audit . --loc            # заодно посчитать строки кода (медленнее)
gitward audit . --fail-below 50  # код выхода 1, если что-то ниже 50 (гейт CI)
```

Если путь сам — git-репозиторий, проверяется только он; иначе проверяются
его подпапки. Скрытые и служебные каталоги (`.venv`, `__pycache__`,
`node_modules`…) пропускаются.

### `gitward init ПУТЬ`

Для обычной папки: `git init -b main`, **`.gitignore` под стек**
(11 шаблонов: python, node, rust, go, flutter, c/c++, web, shell…) и
первый коммит. Существующий `.gitignore` никогда не перезаписывается.
`--dry-run` показывает план.

### `gitward publish ПУТЬ`

Создаёт репозиторий на GitHub и пушит:

```sh
gitward publish ~/Projects/todo-cli               # приватный репозиторий
gitward publish ~/Projects/todo-cli --public      # публичный репозиторий
gitward publish ~/Projects/todo-cli --dry-run     # только показать план
gitward publish ~/Projects/todo-cli --remote git@gitlab.com:me/todo-cli.git
```

- **описание** — первая осмысленная строка README (или `-d`)
- **топики** — из стека проекта (или `--topics a b c`)
- грязное рабочее дерево — отказ, пока нет `--allow-dirty`
- имя репозитория чистится под правила GitHub
  (`"GumDash (1-я копия)"` → `GumDash-1`)

Порядок поиска токена (первый найденный; сам токен не печатается):

1. `--token`
2. переменные окружения `GITHUB_TOKEN` / `GH_TOKEN`
3. `gh auth token` (если установлен `gh`)
4. credential helper git'а для `github.com`

`--remote URL` полностью пропускает GitHub API и просто пушит в любой
git-remote — self-hosted git, GitLab или bare-репозиторий на NAS.

### `gitward doctor`

Проверяет git, идентичность git, `gh` и находится ли токен — чтобы
`publish` не преподносил сюрпризов.

## Коды выхода

| код | смысл                                                    |
|----:|----------------------------------------------------------|
|    0 | всё хорошо                                               |
|    1 | сработал `audit --fail-below N` или doctor нашёл проблемы |
|    2 | ошибка использования / отказ делать что-то рискованное   |

Удобно как гейт CI для собственных репозиториев:
`gitward audit . --fail-below 80` роняет сборку, когда гигиена просела.

## Тесты

98 герметичных тестов: без сети, без реального GitHub, без глобального
конфига git — все git-операции выполняются во временных репозиториях.

```sh
bash tests/run_tests.sh
```

## Лицензия

MIT — см. [LICENSE](LICENSE).
