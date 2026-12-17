# daas-mcp

Сервис Documentation as a Service на Python 3.12. Он отдаёт документацию наружу через MCP Streamable HTTP. Пакет `mcp` не ниже 1.9. Авторизации нет, инструменты только читают core.

Этап S0 задаёт CI: линтеры, unit-тесты с порогом 80 процентов строк пакета `daas_mcp`, сборка образа `linux/amd64` и `linux/arm64`, побайтная сверка схем с тегом спеки. Регистрация семи инструментов в SDK подключается следующими задачами.

## Слои

```text
handler (HTTP /healthz, /readyz, позже MCP tool)
  -> use case
    -> core client
```

Handler разбирает HTTP и вызывает клиент. Клиент не содержит правил инструментов. Схемы лежат рядом с пакетом и не импортируют транспорт. Доменной модели на этом этапе нет: ошибки клиента несут стабильный код и русскую фразу.

| Каталог | Роль |
| --- | --- |
| `src/daas_mcp/main.py` | HTTP: `/healthz`, `/readyz`, позже `/mcp` |
| `src/daas_mcp/core_client.py` | клиент core, только GET и POST `/api/v1/search` |
| `src/daas_mcp/tools` | имена инструментов, функции ещё не зарегистрированы |
| `src/daas_mcp/schemas` | JSON Schema, побайтно как `docs/contracts/mcp` |
| `src/daas_mcp/config.py` | переменные окружения |
| `src/daas_mcp/log.py` | структурный JSON-лог |

Сейчас процесс отвечает на `GET /healthz` телом `ok` и кодом 200. Этот путь не ходит в core. `GET /readyz` делает `GET {DAAS_MCP_CORE_BASE_URL}/healthz` и отдаёт `ok` либо `unavailable`. Другие пути, включая `/mcp`, получают 404, пока транспорт SDK не подключён.

## Переменные окружения

| Переменная | Дефолт | Смысл |
| --- | --- | --- |
| `DAAS_MCP_HTTP_ADDR` | `:8080` | адрес HTTP внутри контейнера |
| `DAAS_MCP_CORE_BASE_URL` | `http://core:8080` | core, который зовёт MCP |
| `DAAS_LOG_LEVEL` | `info` | `debug`, `info`, `warn`, `error` |

Пустое значение считается незаданным и заменяется дефолтом. Неразборчивое значение останавливает процесс с кодом 1 и одной строкой JSON `CONFIG_INVALID`. Значение переменной в лог не пишется. Файлов конфигурации нет. Пример имён без секретов: `.env.example`.

## Локальные проверки

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/pytest
bash scripts/check-contracts.sh
```

`pytest` считает покрытие пакета `daas_mcp` и падает ниже 80 процентов строк.

`scripts/check-contracts.sh` читает `spec.lock`. Если каталога `spec/docs/contracts/mcp` нет, скрипт клонирует тег `spec-v1.0` и проверяет, что HEAD равен коммиту из lock. Файлы `src/daas_mcp/schemas/*.json` сравниваются побайтно с `docs/contracts/mcp/*.json` тех же имён. Скрипт вызывает `diff` и `python3`.

Запуск процесса локально:

```bash
.venv/bin/python -m daas_mcp.main
```

`GET http://127.0.0.1:8080/healthz` возвращает `ok`.

## Образ

Dockerfile multi-stage, базовый образ `python:3.12-slim`. Сборка ставит зависимости из `requirements.lock`. Процесс слушает от пользователя `daas` с uid 10001. `HEALTHCHECK` запрашивает `http://127.0.0.1:<порт>/healthz`, порт берётся из `DAAS_MCP_HTTP_ADDR`.

```bash
docker buildx build --platform linux/amd64,linux/arm64 --output type=cacheonly .
```

Workflow `.github/workflows/ci.yml` не пушит образ в реестр: сборка идёт с `--output type=cacheonly` для платформ `linux/amd64` и `linux/arm64`.

## Контракт

Схемы сверены с `docs/contracts/mcp` репозитория `t1menar/daas-infra` на теге `spec-v1.0`, коммит `95d3278ab1b2dfa1509241699e6b233b986696ac`. Описание полей: `docs/contracts/mcp-tools.md` той же спеки. В этом репозитории закрепление записано в `spec.lock`.
