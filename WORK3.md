# Практическая работа №3, вариант 6

## Этап 1. Очередь SQLite и отдельный процесс

Из папки проекта запустите API в первой вкладке Terminal.

```sh
./run.sh --port 8002 --database work3.sqlite --worker-queue
```

Для демонстрации отправьте задачи из второй вкладки до запуска работника.

```sh
.venv/bin/python - <<'PY'
import json
from time import time, time_ns
from src.http_client import HTTPClient

client = HTTPClient("http://127.0.0.1:8002")
key = time_ns()
client.make_user((key, int(time()), "web"))
for offset, code in enumerate(("1234567", "9638507", "5512345")):
    data = json.dumps({"code": code})
    row = (key + offset, int(time()), data, key, "new", 0)
    print(client.make_message(row))
    print(client.all_output(key + offset))
client.close()
PY
```

У всех трёх задач будет стадия `waiting`, списки Output будут пустыми.
В третьей вкладке запустите отдельный процесс с той же базой.

```sh
.venv/bin/python -m src.worker --database work3.sqlite --config work3.toml
```

После обработки проверьте результаты из второй вкладки.

```sh
sqlite3 work3.sqlite 'SELECT key, stage FROM message;'
sqlite3 work3.sqlite 'SELECT message, stage, length(response) FROM output;'
tail -15 journal.log
```

Работник восстанавливает задачи `executing` после остановки, сохраняет
результат и конечную стадию одной транзакцией. Интервал N задаётся полем
`worker.poll_interval` в TOML. На одном файле базы работает один работник.

## Этап 2. Асинхронный клиент и SSE

Установите зависимости в окружение проекта.

```sh
.venv/bin/python -m pip install -r requirements.txt
```

При работающих API и работнике запустите в Terminal из папки проекта.

```sh
.venv/bin/python - <<'PY'
import asyncio
from base64 import b64decode
from pathlib import Path
from time import time, time_ns

from src.async_client import AsyncHTTPClient


async def main():
    async with AsyncHTTPClient(base_url="http://127.0.0.1:8002") as api:
        key, now = time_ns(), int(time())
        response = await api.post(
            "/private/api/user/make", json=(key, now, "web"),
            headers={"Accept-Language": "en"},
        )
        response.raise_for_status()
        row = (key, now, '{"code":"9638507"}', key, "new", 0)
        output = await api.execute(row)
        print(output[3])
        if output[3] == "ok":
            Path("/tmp/work3-ean8.png").write_bytes(b64decode(output[2]))
        else:
            print(output[4])


asyncio.run(main())
PY
open /tmp/work3-ean8.png
```

`execute()` отправляет POST, открывает SSE по
`GET /private/api/message/events/<key>` и возвращает запись Output.
Успешная запись содержит PNG в Base64, ошибочная содержит текст ошибки.
Первое событие передаёт текущий снимок, даже если задача уже завершилась.

```sh
.venv/bin/python -m unittest discover -v -s tests -p 'test_worker.py'
.venv/bin/python -m unittest discover -v -s tests -p 'test_task_events.py'
```
