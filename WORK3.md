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
