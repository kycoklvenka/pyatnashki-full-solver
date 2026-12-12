# Журнал проверок

## TEST-20261212-02 — планирование и перепроверка улучшений

Код `5dc1a43d09627f513c4e2d8d70d886a36341324a` в `codex/frontier-improvements`. Подтверждена публикация PR №3 на `12b7061`, дерево совпало с `d3ca221`. Из чистой копии опубликованной версии выполнено 36 тестов. Среда Linux x86-64, Python 3.12.16 и GCC 14.2.0.

- После доработки пройдены все 39 тестов, включая сравнение обхода с полным перечислением на 4×4, проигрывание на узких полях и замену участка маршрута. `python3 scripts/records.py verify` подтвердил 15 сохранённых рекордов исходного режима. Нативный код собрался с `-std=c++17 -O3 -Wall -Wextra -Wpedantic -Werror`. Устранено предупреждение о возврате при переименовании точки входа в тесте.
- В предварительной и итоговой сериях AddressSanitizer и UndefinedBehaviorSanitizer проверили по 400 случайных полей. Проверка утечек отключена. Для пяти случаев на предварительной версии и одного на итоговой 60 мс было мало. После увеличения бюджета до 700 мс все пути подтверждены проигрыванием. Ошибок памяти и неопределённого поведения не обнаружено.
- На 22 исходных и 12 дополнительных полях пройдены проверка достижимости и строгое чтение каждого полученного ответа. На 33 решаемых полях 29 улучшений и 4 совпадения. На 90 секундах с двумя процессами цены 604 и 3 493 941 на публичных полях. [Полная таблица и ограничения](FRONTIER.md).
- При продолжении с предыдущих ORDER, двух процессах и бюджете 8 секунд на 5×4 сохранилась цена 62, на 10×10 получено 1504 вместо 1642, на 35×61 получено 560028 вместо 617502, на 89×98 получено 628 вместо 680. Везде проверены совпадение контрольной точки и файла ответа, цена и конечная доска.
- Испытания до корректировки описаны в [FAIL-20261212-02](FAILED_APPROACHES.md). Запуски на macOS, Windows и с полными 20 минутами на поле не проводились.

## TEST-20261212-01 — полная сборка с ускорением

Код `2a33e9c2d60fe6c7f74c74dc90d88a83515dbfa7` на ветке `codex/terrain-search`, база `b12148f`. Подтверждён серверный main `18f3d9f`. Проверки выполнялись в рабочем дереве при подготовке коммита, документация и протокол добавлены отдельно. Linux x86-64, Python 3.12.16, GCC 14.2.0. [Замеры и команды EXP-20261212-01](TURBO.md).

- `python -m unittest discover -s tests -v` — 28 исходных тестов и затем 36 с новыми сценариями, все прошли. `python scripts/records.py verify` — 15 маршрутов, F = 23 249, верх 23 322, 14 доказанных.
- `gcc -O3 scripts/native/threshold.c -o runs/bin/threshold`, `python scripts/test_native_threshold.py runs/bin/threshold` — 144 сверки с независимой Дейкстрой. `python scripts/native_proof.py runs/compare/turbo/task5x4.txt runs/p5 --exe runs/bin/threshold --seconds 12` — обе границы 62, прямой перебор 2 343 880 посещений, обратный 1 052 788. Файл результата 5×4 одинаков в обеих сериях.
- На 30 открытых файлах `sermer/tests/teacher` сравнивались статус и значение F для корректных входов. При строгом чтении всех файлов отклонена строчная буква в t09. При разделении режимов все 30 соответствуют ожидаемым результатам. Для файлов с ORDER используется обычная проверка, включая допустимый неполный t10, для файлов без ORDER — `--full --turbo --strict`. Подробные тексты чужих ошибок не сравнивались. В режиме `--full` неполный ответ по-прежнему отклоняется.
- Стресс-тест C++ с AddressSanitizer и UndefinedBehaviorSanitizer на 400 случайных полях пройден с повторным проигрыванием. LeakSanitizer не запустился под ptrace, проверка утечек исключена. В прогоне с жёстким лимитом 60 мс на генератор одна задача не дала кандидата. Повтор с резервом 700 мс для пустого ответа прошёл все 400, одна задача потребовала резерв. В полном решателе при отсутствии кандидата сохраняется первая проверенная сборка.
- Сначала проверены прототипы на 19 сгенерированных полях и трёх внешних. Устранена проблема входа в полосу 2×3, описанная в FAIL-20261212-01. После добавления поиска по активному углу на 100×96 цена улучшилась с 872 до 828. Основная серия на окончательном коде дала 19 улучшений и две ничьи, отдельно корректно отвергнут недостижимый вход. Контрольные точки в дополнительной 90-секундной серии совпали с результатом.
- `--full --turbo --improve --workers 2 --seconds 8 --checkpoint` на готовых ответах 5×4, 35×61 и 89×98 сохранил цены 62, 617 502 и 680 соответственно. Удорожаний не было. Проверены равенство файлов и полная сборка.
- На macOS и Windows, а также на всех полях при бюджете 20 минут запуск не проводился. Ускорение зависит от доступности компилятора и аппаратных ресурсов. [ISSUE-20261212-01](KNOWN_ISSUES.md).

## Обновление после закрытия порога 211

TEST-20261130-13. Ядро из ba11422 прошло 144 сверки с Дейкстрой. Три последовательных запуска continue_proof.py с параметрами (seconds, workers, slice) (195, 2, 7), (240, 3, 10), (195, 4, 7) закрыли порог 211. Счётчик вырос на 4 720 226 073 посещения, до 32 802 100 908. Все 15 маршрутов проиграны на полях исходного архива. Сумма 23 249, верхняя граница 23 322.

---

Время указано для Europe/Moscow, когда оно известно. Для новых записей укажите ID, дату, сессию, Git SHA, ветку, состояние рабочего дерева, окружение, точную команду, ожидаемый и фактический результат, число успешных и неуспешных проверок, предупреждения, метрики, сравнение, причину и дальнейшее действие. Пропущенные проверки отмечайте явно. Для серий допускается одна запись с отдельными строками на каждый прогон.

## TEST-20261130-01 — аудит до переноса

**30.11 · handover-20261130 · `main@f9ce2f6`, с незакоммиченными файлами.** macOS 27.2.1 arm64, Python 3.14.7, Node 24.22.3, Apple clang 21.0.0. Это же окружение использовали в TEST-02, 04 и 05, если отдельно не указано иное.

| Команда | Ожидание | Факт |
| --- | --- | --- |
| `python3 -m unittest discover -s tests -v` | Python и доступные тесты Node проходят | 15 прошли, 0 ошибок, 0 пропусков, 1,491 с |
| `python3 scripts/records.py verify` | 15 легальных маршрутов, F не выше сохранённых границ | 15 прошли, 0 ошибок. Сумма F 23 249, верх 23 324 до переноса более свежей очереди |
| `git diff --check` | Нет замечаний в отслеживаемых локальных патчах | Успех. В индексированных исходных файлах позже выявлены CRLF и пустая строка исторической заметки, см. TEST-06 |

Сохранённые маршруты уцелели. Локальная ссылка на общий репозиторий отставала. Первая проверка `git ls-remote --exit-code origin refs/heads/main` завершилась ошибкой DNS внутри песочницы. Повтор с разрешением на сеть показал `68c071c`. Последующая сверка выполнена на отдельной копии.

## TEST-20261130-02 — CLI и C/C++

**30.11 · handover-20261130 · `codex/session-handover@68c071c`, с локальными улучшениями до `1bd5e1f`.** Сборка в `runs/handover-bin`.

| Команда | Ожидание | Факт |
| --- | --- | --- |
| `cc -O3 scripts/native/threshold.c -o runs/handover-bin/threshold` | Сборка ядра C | Успех, видимых предупреждений нет |
| `python3 scripts/test_native_threshold.py runs/handover-bin/threshold` | Результаты ядра совпадают с независимым Дейкстрой | 96 совпали, 0 ошибок |
| `c++ -std=c++17 -O3 -Wall -Wextra -pedantic scripts/native/route_beam.cpp -o runs/handover-bin/route_beam` | Сборка C++ | Успех, предупреждений нет |
| `python3 solver.py records/ref10.txt --improve --seconds 0 --polish-seconds 2 --workers 2 --route-exe runs/handover-bin/route_beam -o runs/handover-bin/native-smoke.txt` и `python3 solver.py runs/handover-bin/native-smoke.txt` | Маршрут допустим, F ≥ 9615 | 1 прошёл, F 9615, P 99, цена 285, 230 ходов |
| `python3 solver.py examples/puzzle.txt -o runs/handover-bin/example.txt` и `python3 solver.py runs/handover-bin/example.txt` | F 56 после поиска и проверки | 1 прошёл, F 56, P 5, цена 4 |
| `python3 scripts/records.py verify` | После переноса сохраняются 15 маршрутов и новый потолок | 15 прошли, сумма F 23 249, верх 23 323, закрыто 14 |

Тест C подтверждает согласие на малых полях. Короткий запуск C++ проверяет интеграцию и сохранение исходного балла. Доказательство точного максимума из короткого запуска не следует.

## TEST-20261130-03 — перенос поиска

**30.11 · локальная серия поиска, затем handover-20261130.** При исходном прогоне `main@f9ce2f6` с правками, запись перенесена в `1bd5e1f`. Окружение Mac arm64, ядро `threshold.c` из `f9ce2f6` и Apple clang.

- В исходных двусторонних проверках выполнялись `python3 scripts/native_proof.py fields/50.txt runs/proof50 --exe /tmp/puzzle-comparison.ZHoq0O/threshold --seconds 360` и `python3 scripts/native_proof.py fields/ref10.txt runs/proof10 --exe /tmp/puzzle-comparison.ZHoq0O/threshold --seconds 330`. Ожидалось сузить границы. Оба запуска завершились с сохранением логов. Для `50` оба направления доказали нижнюю границу 99, для `ref10` оба достигли 210 и остановились по бюджету. [Логи 50](../records/proofs/50/) · [Логи ref10](../records/proofs/ref10/).
- Продолжение в копии из предыдущего порога выполнялось командой `python3 scripts/continue_proof.py fields/ref10.txt --records runs/proof-next --exe /tmp/puzzle-comparison.ZHoq0O/threshold --seconds 220 --workers 4 --slice 10`. Ожидалось безопасно перенести работу через ограничение времени. Исчерпан 210. На 211 остались 17 префиксов. Все префиксы легальны в исходном поле, хеш совпал, цена полного маршрута 285. Ошибок в сохранённом снимке нет. [Снимок](../records/proofs/ref10/frontier.json).
- Один более ранний запуск завершился `FileNotFoundError`, когда `fields/` временно оказался пустым. Исходные файлы восстановлены владельцем. Сверка с опубликованным срезом подтверждает исходные раскладки и начальные маршруты. [TEST-04](#test-20261130-04--чистый-клон).
- Ранее параллельная серия `python3 scripts/records.py improve --field ref10 --seconds 45 --rounds 4 --workers 4 --route-exe /tmp/puzzle-comparison.ZHoq0O/align` подняла F с 9609 до 9615 и сохранила следующий раунд 4. Ожидалось не потерять достигнутый балл. 4 раунда завершились, 1 дал новый рекорд, остальные сохранили его. Отдельные прогоны с окнами и коридорами приведены в [FAIL-02](FAILED_APPROACHES.md#fail-02--повторы-окон-и-коридоров-от-маршрута-на-9600). Полные временные логи этой эвристической серии не заархивированы в общем хранилище.

Повтор полного перебора 210 в этой сессии не выполнялся. Продолжение из сохранённого порога проверено в TEST-04.

## TEST-20261130-04 — чистый клон

**30.11 · handover-20261130 · `codex/session-handover@1bd5e1f`, дерево чистое.** Временный клон из локальной ветки. Сборка в `runs/bin`, отдельные копии `records/` в `runs/test-proof` и `runs/test-improve`.

| Команда | Ожидание и фактический результат |
| --- | --- |
| `python3 -m unittest discover -s tests -v` | Ожидалось 15 проходов. Факт 15 прошли, 0 ошибок, 0 пропусков, 1,675 с. В наборе проверены 5760 малых перестановок и 100 полей с известной ценой |
| `python3 scripts/records.py verify` | Ожидался тот же набор и оценки. Факт 15 прошли, 0 ошибок, F 23 249, верх 23 323 |
| `python3 solver.py examples/puzzle.txt -o runs/example.txt` и `python3 solver.py runs/example.txt` | Ожидался и получен F 56. Ошибок нет |
| `cc -O3 scripts/native/threshold.c -o runs/bin/threshold` и `python3 scripts/test_native_threshold.py runs/bin/threshold` | Ожидалась сборка и совпадение с Дейкстрой. Факт 96 совпадений, 0 ошибок |
| `python3 scripts/continue_proof.py fields/ref10.txt --records runs/test-proof --exe runs/bin/threshold --seconds 1 --workers 2 --slice 1` и `python3 scripts/records.py verify --records runs/test-proof --field ref10` | Ожидалось продолжение от 211. Факт 211 сохранился, очередь на копии обновилась с 17 до 25 после разбиения, F 9615 и верх 9689. 1 прошёл, 0 ошибок |
| `c++ -std=c++17 -O3 -Wall -Wextra -pedantic scripts/native/route_beam.cpp -o runs/bin/route_beam`, затем `python3 scripts/records.py improve --records runs/test-improve --field ref10 --seconds 3 --rounds 1 --workers 2 --route-exe runs/bin/route_beam` и `python3 scripts/records.py verify --records runs/test-improve --field ref10` | Ожидались легальный маршрут и переход от раунда 4 к 5. Факт раунд 5, F 9615, верх 9689. 1 прошёл, 0 ошибок |

Дополнительно в клоне запущена сверка исходных файлов и CSV приведённым ниже скриптом. Все 15 полей и 30 маршрутов совпали с опубликованной таблицей. Итоги `original` 18 547 и `solutions` 23 234. Первая ручная сверка упала на неверной константе 14 651 для `original`. Ошибка была в ожидании. В повторе баллы проверены по каждой строке опубликованного CSV.

```sh
PYTHONPATH=src python3 - <<'PY'
import csv
from pathlib import Path
from pyatnashki.problem import parse, replay
from pyatnashki.checkpoint import identity
base = Path('benchmarks/reference')
with (base/'comparison.csv').open(encoding='utf-8-sig', newline='') as stream:
    expected = {r['case']: r for r in csv.DictReader(stream)}
totals = {'original': 0, 'solutions': 0}
files = sorted(Path('fields').glob('*.txt'))
assert len(files) == 15 and {f.stem for f in files} == set(expected)
for f in files:
    p = parse(f.read_bytes())
    q = parse((base/'inputs'/f.name).read_bytes())
    assert q.order is None and identity(p) == identity(q)
    for name, column in [('original','given_F'), ('solutions','fused_F')]:
        variant = parse((base/name/f.name).read_bytes())
        assert identity(variant) == identity(p)
        assert variant.order is not None
        result = replay(variant, variant.order)
        assert result.score == int(expected[f.stem][column])
        totals[name] += result.score
        if name == 'solutions':
            assert variant.order == p.order
print(len(files), totals)
PY
```

Windows и Python 3.11 отдельно не запускались. Пересборка RAR-отчётов пропущена, поскольку `rar` отсутствовал. Повторная проверка опубликованных ORDER выполнена напрямую из сохранённых `original/`.

## TEST-20261130-05 — сравнительный прогон

**30.11 · локальная серия поиска и handover-20261130.** macOS 27.2.1 arm64, Python 3.14.7, один процесс поиска на поле, бюджет 1 с, seeds 211, 307, 401, 503. По хешам совпали все 92 входа. Ожидались допустимые маршруты и улучшение F без крупных регрессий.

| Версия и состояние | Команда | Результат |
| --- | --- | --- |
| `f9ce2f6`, чистый экспорт | `python3 /tmp/puzzle-comparison.ZHoq0O/scripts/benchmark.py --split holdout --seeds 211 307 401 503 --seconds 1 --methods hybrid --out runs/comparison-old` | 92 проверено, 0 ошибок, 27 доказано, сумма 6 508 566 |
| `main@f9ce2f6`, промежуточные незакоммиченные правки, хеш кода `19c1e9a9f55ff104250c32d0e6fa78c9f2da7b7a6bbb238a4bb48b7806a96f31` | `python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --seconds 1 --methods hybrid --out runs/comparison-new` | 92 проверено, 0 ошибок, 24 доказано, сумма 5 283 493. Ожидание по F не выполнено |
| `codex/session-handover@68c071c` с кодом, сохранённым в `1bd5e1f` | `python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --seconds 1 --methods hybrid --out runs/handover-verified` | 92 проверено, 0 ошибок, 26 доказано, сумма 6 580 133. Относительно базы 52 лучше, 32 равны, 8 хуже |

Сырые файлы локальны в указанных `runs/`. В Git сохранены хеш каждого входа, F и границы трёх прогонов. Для набора повторите команду из корня нужной версии и укажите новый выходной каталог. Нагрузка при запусках различалась. Открытые регрессии и основание для повторного сравнения приведены в [TASK-02](BACKLOG.md#task-02--проверить-регрессии-портфеля). [CSV](experiments/holdout-2026-11-30.csv).

## TEST-20261130-06 — проверка передачи

**30.11 · handover-20261130.** Метаданные Git и документация проверены отдельно от алгоритма. При первом `git diff --cached --check` исторические CRLF отмечались как пробелы, обнаружена завершающая пустая строка старой заметки. Атрибуты сохранили исходные байты входов и доказательных логов. Историческая заметка дополнена ссылкой на действующую инструкцию. Повторная проверка индекса при сохранении `1bd5e1f` прошла.

После обновления ссылок в исторической справке локальная проверка Markdown прошла для 17 файлов и 158 ссылок, включая якоря. Проверялись пути и заголовки внутри репозитория. Ошибок 0. Отсутствие общей публикации проверяется по Git отдельно при передаче.

Ветка с документацией проверена на `f3e4e80` в отдельном клоне из `git bundle create runs/handover.bundle codex/session-handover`. Команды `git bundle verify runs/handover.bundle` и `git clone -b codex/session-handover runs/handover.bundle /private/tmp/pyatnashki-handover-bundle` подтвердили полную историю и правильный SHA. В чистом клоне повторены `python3 -m unittest discover -s tests -v` и `python3 scripts/records.py verify`. Получены 15/15 тестов и 15/15 маршрутов, ошибок и пропусков нет, результат совпадает с TEST-04. Проверка сохранности исходных правок подтвердила совпадение исходного патча кода и файлов из первоначального списка. Изменились только историческая справка, рекорд `ref10` и его очередь. Первый вариант сравнения файлов прервался на служебной записи `._388.txt` в архиве macOS. Повтор с исходным списком Git прошёл для всех 60 ранее неотслеживаемых файлов. Изменения после `f3e4e80` относятся к документации.

## TEST-20261130-07 — восстановление после тупика на борту

2026-11-30, `session-211`, ветка `codex/session-handover`, база `59fc7d1`. macOS arm64, Python 3.14.7, один процесс решателя, 1 с на поле. Варианты с правками запускались из рабочего дерева. Вторая базовая серия запущена на исходниках из `git archive 59fc7d1 src scripts solver.py`, извлечённых в `runs/session-211/baseline`. Ожидались законные ORDER, два улучшения и отсутствие новых потерь F на этих полях.

```sh
python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 19 --seconds 1 --methods hybrid --out runs/session-211/free-before
python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 19 --seconds 1 --methods hybrid --out runs/session-211/free-after
python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 19 --seconds 1 --methods hybrid --out runs/session-211/free-pair
python3 runs/session-211/baseline/scripts/benchmark.py --split holdout --seeds 73 137 617 1009 --cases 19 --seconds 1 --methods hybrid --out runs/session-211/free-base-holdout
python3 scripts/benchmark.py --split holdout --seeds 73 137 617 1009 --cases 19 --seconds 1 --methods hybrid --out runs/session-211/free-pair-holdout
python3 -m unittest discover -s tests -v
python3 scripts/records.py verify
git diff --check
```

- `free-before` — исходник. `free-after` — пробный лимит поиска одной фишки по числу свободных клеток, результат совпал с базой на 4/4. `free-pair` — итоговый поиск пары, прирост на двух полях, совпадение на двух.
- На свежих seed верхняя граница достигнута в 4/4 случаях обеими версиями. Для пяти серий 20/20 маршрутов прошли проигрывание. Ошибок 0. Прирост на проблемных полях составил 3360 и 3040 при совпадающем верхнем пределе. [Метрики и хеши входов](experiments/construct-free-2026-11-30.csv).
- 16/16 тестов Python за 2,456 с, 15/15 сохранённых маршрутов, проверка diff успешна. Контрольная сумма F = 23 249, верхняя граница суммы 23 323, доказано 14/15. Для платных полей проверка намечена в [TASK-04](BACKLOG.md#task-04--сравнить-восстановление-борта-на-платных-полях).

## TEST-20261130-08 — конструктор на платных полях

2026-11-30, `session-211`, ветка `codex/session-handover`. Сравнение двух сохранённых версий `59fc7d1` и `debfdd8`, macOS arm64, Python 3.14.7. Один процесс решателя, 0,6 с на поле. Ожидались законные маршруты и отсутствие потерь F на этой выборке.

```sh
python3 runs/session-211/baseline/scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 5 7 8 9 10 11 15 17 18 20 --seconds 0.6 --methods construct --out runs/session-211/weighted-base
python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 5 7 8 9 10 11 15 17 18 20 --seconds 0.6 --methods construct --out runs/session-211/weighted-pair
```

80/80 маршрутов прошли проигрывание, ошибок 0. В 7 случаях F вырос, в 33 совпал. Общий прирост 4832. Все семь улучшений пришлись на поля, где исходник остановился на блокировке борта. На двух полях 20×30 прирост составил 1661 и 1534. Нужен отдельный замер гипотезы о потерях при коротком бюджете всего гибрида. [Результаты по полям](experiments/construct-weighted-2026-11-30.csv).

## TEST-20261130-09 — ускорение точного ядра

2026-11-30, `session-211`, ветка `codex/session-handover`, база `debfdd8`, новые исходники C в рабочем дереве. macOS arm64, Apple Clang 21.0.0, Python 3.14.7. Ожидался идентичный поиск с меньшим временем. Точный поиск в другой копии репозитория выполнялся параллельно, поэтому абсолютные времена относятся к этой машине и нагрузке.

```sh
cc -O3 scripts/native/threshold.c -o runs/session-211/base-threshold
cc -O3 runs/session-211/fast-threshold.c -o runs/session-211/fast-threshold
cc -O3 runs/session-211/bit-threshold.c -o runs/session-211/bit-threshold
python3 scripts/test_native_threshold.py runs/session-211/base-threshold
python3 scripts/test_native_threshold.py runs/session-211/fast-threshold
python3 scripts/test_native_threshold.py runs/session-211/bit-threshold
PYTHONPATH=src python3 runs/session-211/time_threshold.py
PYTHONPATH=src python3 runs/session-211/time_bit.py
cc -O3 -Wall -Wextra -Werror scripts/native/threshold.c -o runs/session-211/final-threshold
python3 scripts/test_native_threshold.py runs/session-211/base-threshold
python3 scripts/test_native_threshold.py runs/session-211/final-threshold
python3 -m unittest discover -s tests -v
git diff --check
```

Первую команду выполняли до смены исходника, `fast-threshold.c` содержал только готовые индексы, `bit-threshold.c` совпадает с публикуемым исходником по коду. В первых трёх запусках проверки Дейкстрой по 96/96. После расширения на линии 1×65 и 65×1 обе основные версии прошли 144/144. Тесты Python прошли 16/16 за 2,342 с. Ошибок и предупреждений при финальной сборке 0.

Для воспроизведения замера соберите исходник из `debfdd8` и текущий коммит с `cc -O3`. Возьмите `fields/ref10.txt`, преобразуйте префикс через `directions_to_order` и проиграйте его. В `threshold --decision` подайте через пробел размеры, порог минус цена префикса, лимит 30, цены UDLR, полученную доску и цель `1..99,0`. Выполните по три запуска каждого варианта на ветвь с чередованием порядка. Все 72 запуска двух серий завершили ветви с кодом `-1` и совпавшим счётчиком.

| Префикс | Порог | Посещений | Медиана базы, с | Медиана нового ядра, с |
| --- | ---: | ---: | ---: | ---: |
| RDL | 206 | 14258431 | 1,901 | 1,587 |
| LDDD | 207 | 4490218 | 0,599 | 0,568 |
| LDDL | 207 | 3754225 | 0,481 | 0,439 |
| RDDD | 206 | 3048862 | 0,353 | 0,351 |
| RDDL | 207 | 41004094 | 5,054 | 4,121 |
| LDLU | 208 | 6604919 | 0,873 | 0,743 |

Сумма медиан уменьшилась на 15,7% в итоговой серии. Версия только с индексами дала выигрыш на четырёх ветвях из шести. Локальные таймеры `time_threshold.py` и `time_bit.py` не требуются для продолжения доказательства.

## TEST-20261130-10 — короткие прогоны гибрида на полях 20x30

2026-11-30, `session-211`, ветка `codex/session-handover`, база `ffca196`, кандидат в рабочем дереве. macOS arm64, Python 3.14.7, один процесс поиска, 1 с на поле. Для чистых экспортов использовался `git archive <SHA> src scripts solver.py`. В таблице журнала им соответствуют `historical` (`f9ce2f6`), `baseline` (`59fc7d1`) и `pre-detour` (`ffca196`).

```sh
python3 runs/session-211/baseline/scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 15 --seconds 1 --methods hybrid --out runs/session-211/walk-base
python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 15 --seconds 1 --methods hybrid --out runs/session-211/walk-new
python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 15 --seconds 1 --methods hybrid --out runs/session-211/walk-new-r2
python3 runs/session-211/baseline/scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 15 --seconds 1 --methods hybrid --out runs/session-211/walk-base-r2
python3 runs/session-211/historical/scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 15 --seconds 1 --methods hybrid --out runs/session-211/historical-walk
python3 runs/session-211/historical/scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 15 --seconds 1 --methods hybrid --out runs/session-211/historical-walk-r2
PYTHONPATH=scripts python3 runs/session-211/compare_detour.py
python3 scripts/benchmark.py --split holdout --seeds 211 307 401 503 --cases 15 --seconds 1 --methods hybrid --out runs/session-211/walk-both
python3 runs/session-211/baseline/scripts/benchmark.py --split holdout --seeds 73 137 617 1009 1223 1459 2027 2731 --cases 15 20 --seconds 1 --methods hybrid --out runs/session-211/walk-holdout-base
python3 runs/session-211/pre-detour/scripts/benchmark.py --split holdout --seeds 73 137 617 1009 1223 1459 2027 2731 --cases 15 20 --seconds 1 --methods hybrid --out runs/session-211/walk-holdout-pre-detour
python3 scripts/benchmark.py --split holdout --seeds 73 137 617 1009 1223 1459 2027 2731 --cases 15 20 --seconds 1 --methods hybrid --out runs/session-211/walk-holdout-both
python3 -m unittest discover -s tests -v
python3 scripts/records.py verify
git diff --check
```

- Первые шесть замеров выполнены до добавления второго варианта. По два повтора одной версии дали идентичный F на всех четырёх полях. В текущей после исправления борта версии `ffca196` три случая уступали `f9ce2f6`, хотя поиск заканчивался до лимита. Подмена только `Route.walk` методом из исторической версии дала 3 улучшения и 1 потерю.
- Кандидат сравнивает два способа. Из 20 полей по отношению к `ffca196` лучше 9, равны 11, суммарный прирост 6562. По отношению к `f9ce2f6` четыре исходных случая дали два совпадения и два улучшения. Верхние границы на сравниваемых полях совпали. В бенчмарках 76/76 маршрутов проиграны, ошибок 0. [Метрики](experiments/hybrid-detours-2026-11-30.csv).
- 17/17 тестов Python за 3,130 с, 15/15 сохранённых маршрутов, проверка diff успешна. Контрольная сумма F = 23 249, граница 23 323, доказано 14/15. Следующий класс для сравнения указан в [TASK-02](BACKLOG.md#task-02--проверить-регрессии-портфеля).

## TEST-20261130-11 — продолжение точного поиска ref10

2026-11-30, `session-211`, ветка `codex/session-handover`. Исходный снимок `59fc7d1`, macOS arm64, Python 3.14.7. Первые три запуска использовали исходное ядро из `runs/handover-bin/threshold`, SHA-256 `57ab0e99c9a9cc39c02500926d38cb3b5c3341a7d996023ac4c1e376d5d233da`. Для следующих запусков использовался исходник `ffca196`, собранный как `runs/session-211/final-threshold` в TEST-20261130-09. SHA-256 бинарника `7b986b7a2aad16c5e429c0206589567ae238b5fd703065346ef862c42b35e2c1`. Каждый запуск работал на отдельной незакоммиченной копии предыдущего снимка. Ожидалось возобновление без потери префиксов, подтверждённый рост порога либо прогресс при текущем пороге.

```sh
python3 scripts/continue_proof.py fields/ref10.txt --records runs/session-211/proof-records --exe runs/handover-bin/threshold --seconds 120 --workers 4 --slice 6
python3 scripts/continue_proof.py fields/ref10.txt --records runs/session-211/proof-records --exe runs/handover-bin/threshold --seconds 240 --workers 4 --slice 10
python3 scripts/continue_proof.py fields/ref10.txt --records runs/session-211/proof-followup --exe runs/handover-bin/threshold --seconds 180 --workers 6 --slice 12
python3 scripts/continue_proof.py fields/ref10.txt --records runs/session-211/proof-bit --exe runs/session-211/final-threshold --seconds 180 --workers 6 --slice 12
python3 scripts/records.py verify
cp -R records runs/session-211/smoke-final
python3 scripts/continue_proof.py fields/ref10.txt --records runs/session-211/smoke-final --exe runs/session-211/final-threshold --seconds 3 --workers 2 --slice 1
python3 scripts/records.py verify --records runs/session-211/smoke-final --field ref10
```

Перед первым запуском скопированы исходные `records/` в `proof-records`. Перед запуском на 180 с исходным ядром сделана копия `proof-followup` из `proof-records`. Перед запуском 180 с новым ядром сделана копия `proof-bit` из `proof-followup`.

| Срез | Закрыто | Разбито | Посещений всего | В очереди |
| --- | ---: | ---: | ---: | ---: |
| `59fc7d1` | 442 | 256 | 9 314 604 927 | 17 |
| После 120 с | 457 | 301 | 12 040 686 832 | 88 |
| После 240 с | 558 | 352 | 17 646 048 171 | 67 |
| После 180 с, исходное ядро | 632 | 386 | 22 578 238 251 | 57 |
| После 180 с, новое ядро | 703 | 417 | 28 081 874 835 | 46 |

Четыре продолжения завершились штатно. Во всех сохранены F = 9615 и граница 9689. Цель закрыть порог 211 пока не достигнута. При переносе подтверждены идентификатор поля, 46 уникальных законных префиксов без взаимного вложения, происхождение каждого из прежней очереди и рост счётчиков. Прогон короткого возобновления на окончательной копии завершился штатно и оставил 56 ветвей после дополнительных разбиений. Для передачи сохранён срез на 46 префиксах. Верификация прочитала 15/15 сохранённых маршрутов, затем 1/1 на копии, ошибок 0. [Обновлённая очередь](../records/proofs/ref10/frontier.json).

## TEST-20261130-12 — попытки сократить ORDER ref10

2026-11-30, `session-211`, ветка `codex/session-handover`, база `59fc7d1`. macOS arm64, Python 3.14.7. Состояние маршрута в копии коллекции. Две опытные реализации в рабочих копиях. Ожидался полный ORDER с ценой ниже 285.

```sh
python3 scripts/records.py improve --records runs/session-211/route-records --field ref10 --seconds 65 --rounds 1 --workers 2 --route-exe runs/handover-bin/route_beam
python3 scripts/edit_chain.py fields/ref10.txt --records runs/session-211/route-records --depth 4 --span 24 --width 64
python3 scripts/edit_chain.py fields/ref10.txt --records runs/session-211/input-chain --depth 4 --span 24 --width 64
c++ -O3 -std=c++17 runs/session-211/kick.cpp -o runs/session-211/kick
python3 scripts/records.py improve --records runs/session-211/route-records --field ref10 --seconds 120 --rounds 1 --workers 4 --route-exe runs/session-211/kick
```

- Штатный и изменённый воркеры завершились без ошибок. Первый начал с раунда 4 и передал 5, второй передал 6. Обе серии оставили F = 9615, цену 285 и длину 230.
- Одноразовый `edit_chain.py` перечислил 6299 возможных правок для рекорда и 6121 для маршрута из поля. Композиции с экономией не найдены, оба кандидата прошли проигрывание. Опытный `kick.cpp` возвращался к рекорду раз в 43 итерации и пытался заменить часть 12-ходового обхода квадрата. Оба опытных исходника оставлены в локальном `runs/session-211`.
- Отдельный вызов `fuse(puzzle, orders)` под `PYTHONPATH=src python3 -` использовал текущий и исходный ORDER и три локальных лога `align*.log` предыдущей серии. После исключения повторов проиграны 19 маршрутов, обработано 1972 раскладки. Результат 9615, цена 285, длина 230.
- Технически завершились пять проверок, целевое улучшение в 0/5. Условия нового опыта описаны в [FAIL-04](FAILED_APPROACHES.md#fail-04--локальные-правки-и-смешивание-маршрутов-ref10).

## TEST-20261211-01 — полная сборка

2026-12-11, Python 3.12.16 на Linux, ветка `codex/full-solve` от `b470690`. Исходная версия прошла 17 тестов.

- `python -m unittest discover -s tests -v` проверяет оба режима. Для полной цели независимый обратный поиск Дейкстры проверяет 2880 достижимых и 2880 недостижимых раскладок на 2×3 и 3×2 по четырём профилям цен. Отдельно проверены доказательство IDA*, остановка A* по лимиту, формы 1×N, проверка CLI и случай, где меньшая цена требует больше ходов.
- Прямой вызов `construct(..., full=True)` с ценами `0 3 8 1` через Python проверил все 20 160 достижимых раскладок 2×4 и все 20 160 раскладок 4×2. В дополнительных прогонах с seed 0–3 собраны поля 2×100, 100×2, 3×100, 100×3, 10×11, 20×30, 50×60 и 100×100. Генератор перемешивал `range(N*M)`, при несовпадении чётности менял местами фишки 1 и 2.
- `python solver.py large.txt --full --seconds 20 --workers 2 -o large-result.txt` и `python solver.py large-result.txt --full` подтвердили на поле 100×100 все 9999 фишек на местах, цену 4 938 701, 2 213 505 ходов, границу 1 492 490. Вход задан генератором выше, seed 0, цены `0 3 5 1`, `SCORE 0`. Стоимость первого маршрута с `--seconds 0` равна 7 319 372. Выполнение CLI заняло около 27 секунд, повторное чтение и проверка около 6 секунд.
- `python scripts/records.py verify` подтвердил 15 существующих ORDER. `cc -O3 scripts/native/threshold.c -o runs/bin/threshold` и `python scripts/test_native_threshold.py runs/bin/threshold` подтвердили 144 нативных проверки. Запуск с черновым тестовым полем 2×3 выявил неверную чётность входа для проверки лимита A*. Раскладка исправлена по независимому перебору. Для времени CLI использован встроенный `time`, поскольку `/usr/bin/time` отсутствовал.

## TEST-20261211-02 — оптимизация полных маршрутов

Python 3.12.16, Linux, `codex/contest-optimize` от `6fd4890`. У базовой версии 24 теста, у новой 28. В обоих случаях полные маршруты независимо проигрывались.

| Поле | Бюджет улучшения | Цена базы | Цена оптимизации |
|---|---:|---:|---:|
| ref08 | 3 с | 54 | 50 |
| ref10 без входного ORDER | 3 с | 880 | 529 |
| ref10 без входного ORDER | 15 с | 880 | 525 |
| ref10 от сохранённого ORDER | 10 с | 285 | 285 |
| 20×30, 700 ходов перемешивания | 3 с | 3188 | 3166 |
| 100×100, 800 ходов перемешивания | 3 с | 9498 | 8756 |
| 25×40, случайное seed 712 | 6 с, 2 воркера | 72802 | 69386 |
| 25×40, случайное seed 713 | 6 с, 2 воркера | 218619 | 210253 |
| 100×100, случайное seed 0 | 35 с, 2 воркера | 4938701 | 4797065 |
| 100×100, случайное seed 17 | 35 с, 2 воркера | 2158781 | 2068905 |

Ещё пять прогонов совпали по цене на `388`, `50`, `ref07`, 6×8 и 10×10. Поля с перемешиванием ходами строились генератором `scripts/benchmark.py` с seed 37. Случайные поля строились перемешиванием `range(N*M)` с указанными seed, а при несовпадении чётности менялись местами фишки 1 и 2. Цены для четырёх случайных полей соответственно `1 1 1 1`, `0 3 7 1`, `0 3 5 1` и `1 1 1 1`. Короткие замеры с бюджетами по стеновому времени зависят от загрузки.

- На `ref10` с чистым входом C++-серия с `--seconds 30 --workers 4 --width 700 --polish-seconds 45` дала цену 309. Продолжение с `--improve --seconds 12 --polish-seconds 120` дало 300. Объединение графа четырёх известных маршрутов на 833 состояниях вернуло сохранённый результат 285.
- На случайном поле 100×100 с seed 0 финальный CLI-прогон с `--seconds 100 --workers 4 --checkpoint best.txt` дал цену 4 723 832 при 2 117 049 ходах и 9999 фишках на местах. Сохранённый файл повторно проверен через CLI.
- Ручной тест прерывания завершил процесс после появления файла `--checkpoint`. Независимая проверка файла подтвердила 99 фишек на местах и цену первого маршрута 1082. Черновой запуск сравнительного скрипта завершился ошибкой из-за совпадения имени переменной цикла и функции обработчика. После исправления повтор завершился с данными выше.

## TEST-20261211-03 — проверка больших полей

Решатель из опубликованного `18f3d9f6c193b1a05bc6f6984bc7e5b6e0b80a7d` запускали через `python scripts/test_large_full.py --out runs/large-validation --workers 2 --seconds 6 --large-seconds 20`. Сначала строили первый маршрут с нулевым бюджетом улучшения, затем подавали его через `--improve`. Полнота и цена подтверждены независимым проигрыванием ORDER. Повтор стандартного набора подтвердил 28 тестов и 15 сохранённых маршрутов.

Первый тест «змейки» требовал от эвристики нахождения известного минимума уже при нулевом бюджете. Нулевой бюджет дал полный маршрут за 46 017, а минимум по точному эталону равен 33 057. Тест исправлен для проверки допустимости маршрута, границы и разрыва с известным минимумом. Повторный запуск с 6 секундами дал цену 45 657. Дополнительный поиск с бюджетом до 60 секунд и четырьмя воркерами снизил цену до 45 307. Эталонный ORDER цены 33 057 проверен независимо.

Итог включает 11 полных раскладок и ожидаемый отказ `FULL_UNREACHABLE` на одном поле 100×100. В 9 случаях повторный поиск снизил цену, а на бесплатном поле и линии первый маршрут уже совпал с доказанным минимумом. Цены для 100×100 снизились с 3 250 666 до 2 169 694 при единичных ценах и с 13 807 309 до 9 043 956 при асимметричных. Для 100×96 с локальным перемешиванием цена снизилась с 1612 до 880. Поле 100×99 прошло с направленными ценами выше диапазона знакового 64-битного числа. На двух достижимых 100×100 период улучшения в 20 секунд занял около 35 секунд стенового времени с чтением исходного ORDER, запуском процессов и записью результата.
