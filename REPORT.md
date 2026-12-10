# ДЗ 6. Статический анализ и CI. Отчет, аналитическая часть

Курс: «Обеспечение качества и тестирование», НИУ ВШЭ ФКН, осень 2026  
Студент: Ноговицын Айтал Евгеньевич, БПИ248  
Репозиторий: ссылка в `GitHubURL.txt`

Фактическую часть отчета собирает GitHub Actions. Она лежит в artifact `static-analysis-report` и в Job Summary запуска workflow `static-analysis.yml`.

Полный вывод всех инструментов лежит в `docs/analysis/`:

- `01_original/` - исходный проект
- `02_after_syntax_fix/` - код, в котором исправлен только отступ в `AccountManager` (раздел 2)
- `03_final/` - итоговый код, тот же вывод дает CI

---

## 1. Итог

| # | Инструмент | Команда | До | После |
|---|---|---|---|---|
| 1 | black | `black --check --diff src` | 7 файлов к переформатированию и 1 файл не разбирается, exit 123 | exit 0 |
| 2 | flake8 | `flake8 src --extend-ignore=CCR001` | 84 замечания, exit 1 | exit 0 |
| 3 | flake8-cognitive-complexity | `flake8 src --select=CCR001 --max-cognitive-complexity=7` | 4 метода сложнее 7, максимум 11, exit 1 | exit 0 |
| 4 | pyrefly | `pyrefly check` с `pyrefly.toml` из архива | 39 ошибок, после исправления синтаксиса 18, и 1 warning, exit 1 | 0 ошибок, exit 0 |
| 5 | vulture | `vulture src vulture_whitelist.py` | 38 находок, после исправления синтаксиса 34, exit 3 | exit 0 |
| 6 | bandit | `bandit -r src` | 16 находок: High 3, Medium 6, Low 7, exit 1 | exit 0 |
| 7 | pytest | `python -m pytest` | ошибки сбора, после исправления синтаксиса 60 failed и 11 passed | 71 passed |

В коде нет директив `# noqa`, `# type: ignore` и `# nosec`.

Анализаторы нашли такие ошибки в логике кода:

| Ошибка | Инструмент | Последствие |
|---|---|---|
| Неверный отступ у `def call_register` | flake8 E999, black, pyrefly, bandit | `IndentationError` при импорте, тесты не собираются |
| В `Account` нет импорта `random` | flake8 F821, pyrefly | `NameError` при создании любого `Account` |
| В `ApiClient.withdraw` не определена переменная `timeout` | flake8 F821, pyrefly | `withdraw` через HTTP всегда возвращал `UNDEFINED_ERROR` |
| `return sb()` в `OperationResponse.__str__` | pyrefly | `TypeError` при печати ответа с телом |
| `OperationException(code, body)` вместо `OperationException(OperationResponse(...))` в трех местах | pyrefly | `TypeError` вместо записи ошибки в список |
| `verify=False` и запросы без таймаута | bandit B501, B113 | подмена ответа сервера, зависание клиента |
| `Popen(f"ping ... {host}", shell=True)` | bandit B602 | выполнение команд ОС через параметр `host` |

---

## 2. Синтаксическая ошибка

В `AccountManager` метод `call_register` стоял без отступа класса, а следующие за ним методы с отступом. Python не разбирал файл, и инструменты выдавали такой вывод:

```text
$ flake8 src --extend-ignore=CCR001
src/ru/hse/client/AccountManager.py:117:75: E999 IndentationError: unindent does not match any outer indentation level

$ black --check --diff src tests
error: cannot format src/ru/hse/client/AccountManager.py: cannot use --safe with this file

$ bandit -r src
Files skipped (1):
	src/ru/hse/client/AccountManager.py (syntax error while parsing AST from file)

$ pytest
!!!!!!!!!!!!!!!!!!! Interrupted: 4 errors during collection !!!!!!!!!!!!!!!!!!!!
```

27 из 39 ошибок pyrefly вызвала эта же ошибка: 6 `parse-error`, 4 `bad-return` и 17 `missing-attribute`. Методы после `call_register` выпали из класса, и pyrefly не находил их.

Исправление: методу возвращен отступ класса.

Эта ошибка скрывала остальные проблемы. Bandit пропускал файл, а pyrefly и vulture видели класс без половины методов. Поэтому все инструменты запущены заново на коде, где исправлен только отступ. Этот вывод лежит в `docs/analysis/02_after_syntax_fix/`. Дальше в отчете «до» означает именно его.

---

## 3. black

Black проверяет `src`, как и остальные шаги цепочки. Для flake8, cognitive complexity, vulture и bandit задание прямо указывает `src`. Тесты остались в исходном виде, кроме двух правок из раздела 9, поэтому black к ним не применялся.

До: black предлагал переформатировать 7 файлов, а `AccountManager.py` не разбирал (раздел 2). Полный diff лежит в `01_original/1_black.txt`. Основные отличия: нет перевода строки в конце файла, одинарные кавычки, `string[ind+1:]`, строки длиннее 88 символов, `class ApiClient (...)`, нет запятой после последнего элемента словаря.

Исправление: `black src`.

После:

```text
All done! ✨ 🍰 ✨
11 files would be left unchanged.
```

---

## 4. flake8

До: 84 замечания, полный вывод в `02_after_syntax_fix/2_flake8.txt`.

| Код | Кол-во | Суть | Исправление |
|---|---|---|---|
| E501 | 58 | строка длиннее 79 символов | black и `.flake8` |
| F401 | 11 | неиспользуемые импорты: `string`, `Optional`, `Union`, `javaobj`, `JavaInt`, `closing`, `urlencode`, `atexit`, `threading`, `collections`, `Dict` | удалены |
| W292 | 7 | нет перевода строки в конце файла | black |
| F821 | 2 | `undefined name 'random'`, `undefined name 'timeout'` | ошибки в логике, разбор ниже |
| F811 | 1 | повторный импорт `Lock` | дубли импортов удалены |
| E203 | 1 | пробел перед `:` в срезе | срез переписан, разбор ниже |
| E225, E303, E305, W293 | 4 | пробелы и пустые строки | black |

```text
src/ru/hse/Account.py:1:1: F401 'string' imported but unused
src/ru/hse/Account.py:15:13: F821 undefined name 'random'
src/ru/hse/client/AccountManager.py:14:1: F811 redefinition of unused 'Lock' from line 3
src/ru/hse/client/ApiClient.py:31:16: F821 undefined name 'timeout'
src/ru/hse/OperationResponse.py:69:82: E203 whitespace before ':'
```

F821 `random`. `Account.__init__` заполнял поле `_private_key` через `random.Random(hash(login))`, но модуль `random` не импортировал. Из-за этого создание любого `Account` падало. Код нигде не читает поле `_private_key`, ни в `src`, ни в тестах. Ключ из обычного генератора псевдослучайных чисел с зерном от логина легко подобрать, на это указывает bandit B311. Поэтому этот код удален целиком, без добавления импорта.

F821 `timeout`. В `withdraw` после запроса стоял код `if timeout == -999: time.sleep("5")`. Блок `except Exception` перехватывал `NameError`, и `withdraw` всегда возвращал `UNDEFINED_ERROR`. Отладочный код удален.

Файл `.flake8`:

```ini
[flake8]
max-line-length = 88
exclude = .git,__pycache__,.venv,venv,build,dist
```

Black переносит строки длиннее 88 символов, а flake8 по умолчанию требует 79. Без этой настройки flake8 находит ошибки в коде, который black уже отформатировал, и шаг 2 спорит с шагом 1. Значение 88 рекомендует документация black. Ни одно правило flake8 не отключено.

E203 возникает из-за формата среза: black пишет `string[ind + 1 :]`, а pycodestyle считает пробел перед `:` ошибкой. Индекс вынесен в отдельную переменную `body_start = ind + 1`, срез записан как `string[body_start:]`. Отключение E203 в `.flake8` к тому же не сработало бы. Параметр `--extend-ignore=CCR001` из команды задания заменяет `extend-ignore` из файла настроек.

После: пустой вывод, exit 0.

---

## 5. flake8-cognitive-complexity

До:

```text
src/ru/hse/Account.py:25:5: CCR001 Cognitive complexity is too high (11 > 7)
src/ru/hse/Account.py:49:5: CCR001 Cognitive complexity is too high (8 > 7)
src/ru/hse/Account.py:69:5: CCR001 Cognitive complexity is too high (9 > 7)
src/ru/hse/OperationResponse.py:56:5: CCR001 Cognitive complexity is too high (8 > 7)
```

Это методы `Account.withdraw`, `Account.deposit`, `Account.get_balance` и `OperationResponse.from_string`.

`Account.withdraw`, `deposit` и `get_balance` повторяли одну и ту же цепочку `if/elif` по кодам ответа с вложенными проверками `isinstance`. Общая часть вынесена в два метода:

- `_execute()` проверяет `storage` и `active_session` и вызывает хранилище
- `_translate()` разбирает ответ сервера

Различия операций заданы данными. Словари `_WITHDRAW_ERRORS`, `_DEPOSIT_ERRORS` и `_BALANCE_ERRORS` переводят код сервера в готовый ответ. Отдельное множество хранит коды, с которыми сервер присылает баланс: `SUCCEED`, а для `withdraw` еще `NO_MONEY`.

Правила разбора остались прежними:

- `UNDEFINED_ERROR` метод возвращает без изменений
- известные ошибки метод заменяет готовым ответом
- коды с балансом метод принимает только с телом типа `float`
- любой другой ответ метод превращает в `INCORRECT_RESPONSE(response)`

Заодно удален недостижимый `return 42` в `deposit`, его нашел vulture.

Разбор части `mode|body` вынесен из `OperationResponse.from_string` в метод `_parse_body()`. Порядок разбора и результат для любой входной строки не изменились. При неизвестном режиме метод продолжает разбор так же, как раньше. Еще удалена недостижимая ветка `elif False: return 42`, ее нашел vulture.

После: замечаний нет. Самая высокая сложность в `src` равна 7 у трех методов `Client`. Они и в исходном коде были ровно на пороге, поэтому остались без изменений.

---

## 6. pyrefly

Pyrefly работает с `pyrefly.toml` из архива, файл не изменялся.

До: 18 ошибок и 1 warning, полный вывод в `02_after_syntax_fix/4_pyrefly.txt`.

| # | Ошибка | Место | Причина и исправление |
|---|---|---|---|
| 1 | `Could not find name random` | Account.py:15 | неиспользуемый ключ удален (раздел 4) |
| 2 | `Cannot set item in list[None]` | Account.py:17 | тот же код |
| 3 | `Expected a callable, got str` | OperationResponse.py:103 | `return sb()` заменен на `return sb`. С ошибкой `str()` падал на любом ответе с телом, а `Client` печатает ошибки через `print(oe)` |
| 4 | `helper_function must accept the instance` | OperationResponse.py:114 | метод удален. У него нет `self`, его никто не вызывает, и после `return` стоит недостижимый `print` |
| 5, 6 | `str \| None` передается как `str` | AccountManager.py:52, 80 | `get_encoded_password` возвращал `Optional[str]`. Пустой пароль отсекает проверка `not password` до вызова, поэтому функция теперь всегда возвращает `str`. Еще убрано значение по умолчанию `password=""` (bandit B107) |
| 7, 8 | `Expected 1 positional argument, got 2` | AccountManager.py:65, 94 | вызов `OperationException(OperationResponse.INCORRECT_RESPONSE, response)` заменен на `OperationException(OperationResponse(INCORRECT_RESPONSE, response))` |
| 9 | `Unknown \| None` передается как `int` | AccountManager.py:142 | `call_logout` сохраняет сессию в переменную, проверяет ее на `None` и передает дальше как `int` |
| 10-12 | `Missing argument resp`, `Unexpected keyword code/body` | AccountManager.py:174 | та же ошибка в `logout`: `OperationException(code=..., body=...)`. Исправил так же |
| 13, 14 | `Could not find name timeout`, `Literal['5']` передается как `float` | ApiClient.py:31, 33 | отладочный код удален (раздел 4) |
| 15 | `deposit overrides parent class ... inconsistent` | ApiClient.py:41 | в интерфейсе параметр называется `balance`, в реализации `amount`. Параметр реализации переименован в `balance`. Поле JSON-запроса осталось `"amount"` |
| 16-18 | `Cannot index into Collection[OperationException]` | Client.py:23, 40, 58 | `get_exceptions()` возвращает `list`, и `Client` берет от него срез. Тип возврата исправлен на `list[OperationException]` |
| W | `Cannot find type stubs for module requests` | ApiClient.py:5 | `types-requests` добавлен в `requirements-dev.txt` |

Еще два изменения нужны, чтобы pyrefly прошел без `# type: ignore`.

Готовые ответы вроде `OperationResponse.NOT_LOGGED_RESPONSE` класс объявлял как `= None` и заполнял после своего определения. Pyrefly видел у них тип `None`. После рефакторинга `Account` (раздел 5) эти константы попали в словари с типом `OperationResponse`, и pyrefly выдал бы ошибку. Константы объявлены аннотацией `ClassVar["OperationResponse"]`. Заполнение после класса осталось прежним.

Поля `server_auth_data` и `server_accounts_data` в `AccountManager` имели тип `Optional`, и перед каждым обращением стоял `assert ... is not None`. Bandit отмечает такие `assert` как B101. Теперь поля имеют обычный тип, а `init()` присваивает им значения только после проверки аргументов. Повторную инициализацию отслеживает флаг `_initialized`. Все `assert` удалены.

После: `INFO 0 errors`, exit 0.

---

## 7. vulture

До: 34 находки, полный вывод в `02_after_syntax_fix/5_vulture_src.txt`. Основные строки:

```text
src/ru/hse/Account.py:60: unreachable code after 'return' (100% confidence)
src/ru/hse/client/AccountManager.py:1: unused import 'atexit' (90% confidence)
src/ru/hse/client/ApiClient.py:93: unused method 'ping_server' (60% confidence)
src/ru/hse/client/ApiClient.py:96: unused method 'ping' (60% confidence)
src/ru/hse/client/ApiClient.py:96: unused variable 'retry_count' (100% confidence)
src/ru/hse/client/Client.py:7: unused class 'Client' (60% confidence)
src/ru/hse/client/Client.py:16: unused method 'get_account_manager' (60% confidence)
src/ru/hse/IAuthorizationSource.py:20: unused variable 'retry_count' (100% confidence)
src/ru/hse/OperationResponse.py:70: unsatisfiable 'if' condition (100% confidence)
src/ru/hse/OperationResponse.py:114: unused function 'helper_function' (60% confidence)
src/ru/hse/OperationResponse.py:117: unreachable code after 'return' (100% confidence)
```

Еще 16 строк касаются констант `OperationResponse` с суффиксом `_RESPONSE`.

Удаленный мертвый код:

| Находка | Решение |
|---|---|
| `return 42` после `return` в `Account.deposit` | удален |
| `elif False: return 42` в `from_string` | удален |
| `helper_function()` | удален |
| `ApiClient.ping_server()`. Метод никто не вызывает, в нем неверный флаг `ping -1` и `shell=True` | удален |
| `Client.get_account_manager()`. Комментарий говорит, что метод нужен для тестов, но ни один тест его не вызывает | удален |
| неиспользуемые импорты | удален |
| `retry_count` не используется в `ApiClient.ping` | параметр входит в контракт `IAuthorizationSource.ping`, поэтому он не удален. Теперь `ping` делает `retry_count + 1` попыток подключения (раздел 8). Вместе с этим пропала и находка в абстрактном методе |

Ложные срабатывания внесены в `vulture_whitelist.py`. Задание разрешает этот файл.

| Элемент | Причина |
|---|---|
| `Client` | точка входа клиентской библиотеки. Класс используют тесты и внешний код, а vulture анализирует только `src` |
| `IAuthorizationSource.ping`, `ApiClient.ping` | метод публичного интерфейса источника авторизации |
| 8 констант `OperationResponse` с суффиксами `_RESPONSE` и `_EXCEPTION` | готовые ответы протокола из публичного API. В эталонном Java-классе `OperationResponse` это поля `static final` |

Порог `--min-confidence` не изменялся. Без белого списка vulture выдает только эти элементы, вывод в `03_final/src_vulture_without_whitelist.txt`.

После: пустой вывод, exit 0.

---

## 8. bandit

Bandit проверяет `src` без фильтрации по уровню: `bandit -r src`.

До: 16 находок, полный вывод в `02_after_syntax_fix/6_bandit_src.txt`.

```text
[B311] Standard pseudo-random generators ...           Low     Account.py:15
[B403] Consider ... pickle module                      Low     OperationResponse.py:2
[B107] Possible hardcoded password: ''                 Low     AccountManager.py:29
[B101] Use of assert detected (3)                      Low     AccountManager.py:98, 118, 139
[B404] Consider ... subprocess module                  Low     ApiClient.py:4
[B113] Call to requests without timeout (6)            Medium  ApiClient.py:25, 49, 69, 81, 105, 125
[B501] Call to requests with verify=False              High    ApiClient.py:53
[B602] subprocess call with shell=True identified (2)  High    ApiClient.py:94, 97
```

| Правило | Исправление |
|---|---|
| B501, `verify=False` | параметр убран. Теперь `requests` проверяет TLS-сертификат сервера, и подменить баланс или номер сессии в ответе не получится |
| B602 (2) и B404 | `ping_server` удален как мертвый код. `ping` подставлял строку `host` в команду shell, и вызов `ping("x; rm -rf ~", 1)` выполнил бы произвольную команду. Теперь `ping` проверяет доступность хоста через `socket.create_connection` с таймаутом. Метод принимает адрес в виде `host` или `host:port`, порт по умолчанию 80. Внешние процессы `ping` не запускает, поэтому импорт `subprocess` больше не нужен |
| B113 (6) | `timeout=REQUEST_TIMEOUT_SECONDS` добавлен во все 6 вызовов `requests.post`, таймаут равен 10 секундам. Без таймаута зависший сервер блокирует клиента навсегда |
| B403, `pickle` | `_response_to_string` сериализовал тело ответа через `pickle`. Обратный разбор `pickle` выполняет произвольный код, а Java-сервер этот формат не понимает. `pickle` заменен на `base64(JSON)` через `json.dumps(obj, default=str)` |
| B311 | неиспользуемый ключ из `random` удален (раздел 4) |
| B107 | пустой пароль по умолчанию в `get_encoded_password` убран |
| B101 (3) | `assert` удалены. Python вырезает их при запуске с `-O`, и проверка пропадает. Теперь инвариант обеспечивает `init()` (раздел 6) |

После: `No issues identified`, все счетчики равны 0, `Files skipped (0)`, exit 0.

---

## 9. pytest

До: 4 ошибки сбора (раздел 2). После исправления синтаксиса 60 тестов падали и 11 проходили. Тесты падали на ошибках из разделов 4 и 6: `NameError: random`, `'str' object is not callable` и `TypeError` в `OperationException`.

После: 71 passed. Из них 69 тестов работают на моках и 2 системных теста работают с настоящим сервером.

В чистом окружении CI системные тесты падали еще по двум причинам. Анализаторы эти проблемы не находят, поэтому они исправлены отдельно и минимально.

Сессия с номером 0. На пустой базе сервер выдает первой регистрации сессию `0`. Клиент проверял сессию как логическое значение: `call_register` требовал `answer and isinstance(answer, int)`, а `call_logout` проверял `not session`. Эталонный Java-клиент из `server/HomeTask04Java.jar` проверяет `body != null && body instanceof Long` и `getActiveSession() == null`, это видно через `javap`. Python-код исправлен так же: `isinstance(..., int)` и `is None`. В двух системных тестах `assert account.active_session` заменен на `assert account.active_session is not None`.

Гонка при старте сервера. Javalin открывает порт раньше, чем регистрирует маршруты, это видно по байткоду `ApiServer`. Фикстура ждала только открытия порта, и первый тест часто получал HTTP 404. Добавлена функция `_wait_server_ready`. После открытия порта она ждет строку `Server is running`, которую сервер печатает после регистрации всех маршрутов.

Других изменений в тестах нет.

---

## 10. Анализ tests/

Задание требует проанализировать тесты инструментами vulture и bandit и отделить реальные проблемы от ложных срабатываний. Тесты по этим находкам не исправлялись. Полный вывод лежит в `01_original/5_vulture_tests.txt` и `01_original/6_bandit_tests.txt`.

### vulture

Vulture нашел 117 элементов, у всех уверенность 60%.

| Находка | Кол-во | Вывод |
|---|---|---|
| `unused attribute 'return_value'` и `'side_effect'` | 83 | ложное срабатывание. Тест присваивает эти атрибуты объекту `unittest.mock`, а читает их сам `Mock` при вызове. Vulture этого чтения не видит |
| `unused method 'server_for_tests'` | 1 | ложное срабатывание. Это фикстура pytest с `autouse=True`. Ее вызывает pytest, поэтому в коде нет обращений к ней по имени |
| `unused variable 'encoded_password'` и `'encodedIncorrect'` | 31 | мертвый код. Тесты перенесли с Java, и эти переменные остались от переноса. Тест вычисляет значение и не использует его, моки пароль не проверяют. На результат тестов это не влияет |
| `unused variable 'manager'` | 1 | мертвый код: `manager = None` в `test_account_manager_init_null_argument_first` |
| `unused attribute 'activeSession'` | 1 | ошибка в тесте. В `test_client_logout_not_logged_local` стоит `a.activeSession = session_id`, это имя поля из Java. Строка создает новый атрибут, а `active_session` остается `None`. Тест проходит, но проверяет другой сценарий. Правильная строка: `a.active_session = session_id` |

### bandit

Bandit нашел 182 элемента, у всех уровень Low.

| Правило | Кол-во | Вывод |
|---|---|---|
| B101 `assert_used` | 142 | ложное срабатывание. Pytest проверяет результаты через `assert`, и тесты не запускают с `-O` |
| B105 `hardcoded_password_string` | 33 | ложное срабатывание. `'somePassword'` и `'wrongPassword'` служат тестовыми данными для моков и локального сервера |
| B311 `random.randint` | 2 | ложное срабатывание. Случайное число нужно только для уникального логина в системном тесте, криптостойкость здесь не нужна |
| B110 `try/except/pass` | 2 | ложное срабатывание. Teardown останавливает тестовый сервер, и ошибка при остановке не должна ронять тесты |
| B404, B603, B607 | 3 | ложное срабатывание. Системный тест запускает локальный тестовый сервер через `java -jar` с фиксированными аргументами и без shell. Внешних данных в команде нет |

В тестах нет уязвимостей.

---

## 11. Исключения и настройки инструментов

| Настройка | Что делает | Обоснование |
|---|---|---|
| black проверяет `src` | задает ту же область проверки, что у остальных шагов | раздел 3 |
| `.flake8`, `max-line-length = 88` | задает ту же длину строки, что у black | раздел 4 |
| `vulture_whitelist.py` | исключает 11 имен публичного API | раздел 7 |
| `types-requests` в `requirements-dev.txt` | дает pyrefly типы для `requests` | раздел 6 |
| `pyrefly.toml` | файл из архива, не изменялся | - |

---

## 12. Изменения поведения

Все 71 тест проходят. Исправления изменили поведение так:

1. `ApiClient.withdraw` снова работает через HTTP, раньше он всегда возвращал `UNDEFINED_ERROR`.
2. `str(OperationResponse)` больше не падает на ответе с телом.
3. Некорректный ответ сервера попадает в список ошибок как `OperationException` и больше не вызывает `TypeError`.
4. Клиент принимает сессию с номером `0`, как эталонный Java-клиент.
5. `ApiClient.ping` проверяет доступность хоста по TCP и не запускает `ping` через shell.
6. HTTP-запросы ждут ответа не дольше 10 секунд, клиент проверяет TLS-сертификат.
7. `to_result_string` в режиме 2 кодирует тело ответа как base64(JSON) вместо `pickle`.
8. Удалены неиспользуемые `Account._private_key`, `ApiClient.ping_server`, `Client.get_account_manager` и `OperationResponse.helper_function`.

---

## 13. Повторный прогон цепочки

После последнего изменения вся цепочка запущена заново: black, flake8, cognitive complexity, pyrefly, vulture, bandit и pytest. Все шаги вернули код 0 на Python 3.12 и 3.13 и на пустой базе тестового сервера. Правки поздних шагов не сломали ранние проверки, black и flake8 на итоговом коде проходят без замечаний. GitHub Actions выполняет ту же цепочку на каждый push и pull request без `|| true` и `continue-on-error`.
