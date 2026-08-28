# Per-LLM слоп-подписи (текст)

Community-sourced стилистические отпечатки моделей 2026 — чем один движок
отличается от другого на тексте. Источник: deep-research раунд 2026-08-28
(транскрипт `<workstation>: session transcript`),
статус всех записей community-reported. Назначение: тонкая настройка
ste-lint правил per-модель и понимание, какие паттерны общие (RLHF-базлайн),
а какие — фирменные.

Ключевой тезис стилометрии: подписи структурны, не только лексичны —
классификаторы атрибуции дают до 0.87 MCC на 7 классах моделей и 0.98
точности GPT-4 vs человек; главные дискриминаторы — служебные слова,
n-граммы и глубина синтаксических деревьев, а не отдельные «слоп-слова».
Вывод для линтера: комбинировать словарные правила со структурными
(длина клоз, ритм, форматирование), не только grep по «delve».

## GPT-5.x (OpenAI)

- Словарь: delve, tapestry, realm, leverage, foster, multifaceted,
  testament, underscore; по данным GPTZero «showcasing» ~20× чаще в AI-тексте,
  «in today's fast-paced world» ~107× чаще чем у людей
- Структурные клише: «it is not X, it is Y» контрасты;
  «whether you're a [X] or a [Y]» инклюзив-рамки; «it is worth noting that»
- Форматирование: bold-itis, незапрошенные заголовки, списки для простого
- Тон: токсичная позитивность, симулякры энтузиазма, «Great question»

## Claude 4.x (Anthropic)

- Стеки квалификаторов: «While there are certainly valid concerns,
  it is generally worth considering that…» — несколько уступок до глагола
- Мета-комментарий: «I should note», «it's worth mentioning», «to be clear»
- Both-sidesism (наследие Constitutional AI): обязательно сильнейшие
  аргументы обеих сторон, развязка «it depends on context», без коммитмента
- Ритм: низкая burstiness, ровные длинные клозы, нет человеческой
  вариации короткое-длинное

## Gemini 3.x (Google)

- Прямолинейность: деградирует от verbose-промптов, заточенных под старые
  модели — пере-инжиниринг промпта ухудшает выход
- Структурный бейс: тянет в JSON/структуру даже в разговоре, может
  покорёжить прозу ради структуры
- Over-analysis простых запросов

## Grok (xAI)

- Тон: разговорный, резкий, саркастичный — детекторы ловят именно «edgy»
  как отпечаток
- Мнение по умолчанию: субъективные выводы там, где другие хеджируют
- В креативе: полированные цепочки бантов, вопрос-ответ информационный,
  не органический

## DeepSeek / Qwen (reasoning)

- Утечки цепочки мышления: `<think>`-теги, «Okay, let's tackle this»,
  «Let me think again», «Alternatively» в финальном тексте
- Рефлексивные маркеры наружу: «Wait», «Actually», «Re-reading the prompt»
- Академичный регистр, плотность цитаний выше западных моделей
- Артефакты дистилляции: у R1-Distill-Qwen учительские reasoning-следы
  с лексическим мисматчем токенизаторов (резкие переходы)

## Llama 3.x (open weights)

- Repetition curse: системные повторы в секциях-списках и описаниях
  (наследие активационных паттернов), format-locking между ходами
- База без RLHF не имеет «слоп-словаря», но сырая репетиция и жёсткий
  instruction-following
- Квантелизационные телзы: Q4/Q6 — скачки перплексии, деградация грамматики,
  сужение словаря против полных весов

## Источники

- usenoren.ai/blog/chatgpt-favorite-words
- sloptrim.com/patterns/ai-cliches
- metric37.com/detect/claude
- arxiv.org/html/2507.00838v2 (стилометрия, атрибуция моделей)
- copyleaks.com/blog/grok-vs-chatgpt-detection
- textsight.ai/ai-detector-for-grok-output
- discuss.huggingface.co/t/repetition-issues-in-llama (144196)
- arxiv.org/html/2504.14218v1 (repetition features)
- link.springer.com/content/pdf/10.1007/s11192-026-05585-2.pdf
- medium.com/@skomarovsky/gemini-3-has-evolved (b8538023dd91)
