# Практическая работа №2, вариант 6 — EAN-8

Установка окружения и зависимостей выполняется из папки проекта.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

### Этап 1. Утилита

`.venv/bin/python -m src.ean8 examples/ean8/01.json examples/ean8/01.png`

Вход — JSON с полем `code`, строкой из семи или восьми ASCII-цифр.
Для семи цифр вычисляется восьмая контрольная цифра, для восьми проверяется.
Контрольную цифру и полосы рассчитывает `python-barcode`, а PNG создаёт
`ImageWriter` через Pillow. Размеры изображения и подпись цифр определяются
настройками библиотеки. Пять входов и PNG находятся в `examples/ean8`.

HTTP-клиент использует `requests.Session` для соединений, отправки JSON
и чтения ответов. Публичные методы клиента и формат файлов CLI сохранены.
Сервер использует обязательный по заданию `BaseHTTPRequestHandler`,
фоновая очередь — `ThreadPoolExecutor`, запуск CLI — `subprocess.run`.

### Этап 2. HTTP и файловое хранилище

`./run.sh --backend file --database data.json`

Скрипт запускает HTTP-сервер из папки проекта и передаёт ему аргументы.
Если есть `.venv`, используется её Python с установленными зависимостями.
Для выбора интерпретатора задайте `PYTHON`, например
`PYTHON=.venv/bin/python ./run.sh --test-mode`.

Задания выполняются последовательно в фоновом потоке через subprocess
с вызовом CLI. Запись Message возвращается сразу со стадией `queued`.
После выполнения стадия становится `done` или `failed`. Output.response
содержит PNG в Base64, Output.error — сообщение об ошибке.
`--test-mode` заменяет вычисление фиксированным ответом `test`.
При перезапуске сохранённые задания со стадией `queued` запускаются повторно.
Удаление Message удаляет связанные Output и исключает публикацию его
отложенного результата. Данные сохраняются после каждой операции.

Обязательные заголовки — `Content-Type: application/json` для POST/PUT/PATCH
и `Accept-Language: en` для всех методов. При нарушении возвращаются
415 и 406 в указанном порядке. Ошибки входных данных возвращают 400,
неизвестные маршруты — 404. Успешные ответы имеют код 200 и тело JSON.

| Метод | Маршрут | Тело |
| --- | --- | --- |
| POST | /private/api/user/make | `[key, timestamp, platform]` |
| DELETE | /private/api/user/pop/:key | — |
| POST | /private/api/user/all | объект фильтров по полям |
| POST | /private/api/message/make | `[key, timestamp, data, user, stage, enqueued]` |
| DELETE | /private/api/message/pop/:key | — |
| POST | /private/api/message/all/:user | объект фильтров |
| POST | /private/api/output/all/:message | объект фильтров |
| POST | /private/api/report/all | — |

Поле Message.data — строка JSON, например `{"code":"9638507"}`.
Имена методов `HTTPClient` соответствуют действию и таблице.

```python
import json
from time import time
from src.http_client import HTTPClient

client = HTTPClient("http://127.0.0.1:8000")
client.make_user((1, int(time()), "web"))
client.make_message((1, 0, json.dumps({"code": "9638507"}), 1, "new", 0))
print(client.all_output(1))  # Опросить повторно до появления результата.
```

Формула (6) сохраняет Message при правом внешнем соединении с User,
затем связывает Output по `Message.key = Output.message`. Фильтр использует
строго `User.timestamp > now - 300`. Сообщения без User исключаются этим
фильтром. Результат содержит уникальные `(data, response, platform)`.

### Проверка этапа 2

`PYTHON=.venv/bin/python sh run_http_tests.sh` запускает MBT для файлового
хранилища, проверку асинхронного выполнения и формулы. Все вызовы восьми
обработчиков выполняются сгенерированными Hypothesis тестами.
Покрытие ветвей сохраняется в `http_coverage_report.txt`.
Тесты генератора отдельно запускаются командой
`.venv/bin/python -m unittest discover -s tests -p test_ean8.py`.

### Этап 3. SQLite и SQLAlchemy ORM

```sh
./run.sh --backend sqlite --database data.sqlite
```

При запуске создаются таблицы User, Message и Output. SQLite проверяет
внешние ключи, а сервер сохраняет изменения в одной транзакции.
HTTP-маршруты, формат записей и формула (6) общие для обоих хранилищ.
По умолчанию используется `data.sqlite`. Путь с расширением `.json`
выбирает файловый режим, если `--backend` не указан явно.

`PYTHON=.venv/bin/python sh run_http_tests.sh` проверяет оба хранилища
одной моделью Hypothesis, выполняет реальные задания и проверяет данные
после повторного открытия. Отчёт включает покрытие SQLite ORM.
