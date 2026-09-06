"""ГОСТ Р 58049-2017 (УТР) reference: the ru rulepack vs the standard.

ГОСТ Р 58049-2017 «Перевод эксплуатационной документации на изделия
авиационной техники с/на иностранные языки. Общие положения» вводит
упрощённый технический русский язык (УТР) - российский аналог
ASD-STE100: систему ограничений лексики и грамматики для достижения
максимально возможной однозначности восприятия (п. 3.14 стандарта).
Инструментов проверки соответствия УТР в открытом доступе нет; этот
референс сопоставляет каждое правило ru-рулпака пунктам стандарта и
снабжает строку таблицы тестом, который исполняется юнит-тестами
(tests/test_gost_reference.py) - таблица полна и проверяема.

Право: текст стандарта принадлежит Стандартинформ. Здесь - номера
пунктов и краткие пересказы требований нашими словами, не
воспроизведение текста; примеры в колонке тестов - наши собственные.

Render the public page:
    python3 ru/gost_reference.py --out docs/gost-r-58049.md
"""

from __future__ import annotations

import argparse
import sys
from typing import NamedTuple

GOST = "ГОСТ Р 58049-2017"

DIRECT = "direct"
PARTIAL = "partial"
OUTSIDE = "outside"

CLEAN_TEXT = (
    "Открутите гайку ключом на 10. Установите кронштейн на шпильку. "
    "Затяните болт моментом 30 Нм. Проверьте момент затяжки. "
    "Установите защитный кожух. Подпишите карту работ."
)


class RuleMapping(NamedTuple):
    """One row: a ru rule, the GOST clauses it serves, and its test.

    NamedTuple, not dataclass: the repo loads rulepack modules by path
    without registering them in sys.modules, and dataclass creation
    looks its module up there.
    """

    rule: str
    clauses: tuple[str, ...]
    relation: str
    requirement: str
    test: str


MAPPINGS: tuple[RuleMapping, ...] = (
    RuleMapping(
        rule="passive_reflexive",
        clauses=("8.2.3.3", "8.2.3.13"),
        relation=DIRECT,
        requirement="Действительный залог; страдательный залог избегать.",
        test="Монтаж оборудования выполняется бригадой специалистов.",
    ),
    RuleMapping(
        rule="passive_short",
        clauses=("8.2.3.3", "8.2.3.13"),
        relation=DIRECT,
        requirement="Действительный залог; страдательный залог избегать.",
        test="Система была проверена бригадой.",
    ),
    RuleMapping(
        rule="participle",
        clauses=("8.2.3.11",),
        relation=DIRECT,
        requirement="Ограничивать причастия и составные сказуемые.",
        test="Детали, обработанные на станке, упаковывают в тару.",
    ),
    RuleMapping(
        rule="gerund",
        clauses=("8.2.3.11",),
        relation=DIRECT,
        requirement="Ограничивать деепричастия: обороты усложняют синтаксис.",
        test="Убедившись в исправности, оператор запустил систему.",
    ),
    RuleMapping(
        rule="nominalization",
        clauses=("8.2.3.10", "8.2.3.8"),
        relation=DIRECT,
        requirement="Глаголы вместо номинативных конструкций; короткий простой вариант.",
        test="Регулирование давления выполняется вручную.",
    ),
    RuleMapping(
        rule="noun_chain(3+)",
        clauses=("8.2.3.10",),
        relation=DIRECT,
        requirement="Не рекомендуются словосочетания из трёх и более существительных подряд.",
        test="Проверка мощности охлаждения механизмов выполнена.",
    ),
    RuleMapping(
        rule="long_sentence(>20w)",
        clauses=("8.2.5.1", "8.2.6.1"),
        relation=DIRECT,
        requirement="Предложения максимум 20 слов (инструкции и описательная часть).",
        test=(
            "Перед началом выполнения работ по монтажу оборудования необходимо "
            "убедиться в наличии всех требуемых инструментов и приспособлений, "
            "а также проверить исправность применяемого оборудования и его "
            "полное соответствие требованиям технической документации предприятия."
        ),
    ),
    RuleMapping(
        rule="long_paragraph(>6s)",
        clauses=("8.2.6.2",),
        relation=DIRECT,
        requirement="Абзац - одна тема, максимум шесть предложений.",
        test=(
            "Батарея поставляется сухой. Проверьте корпус. Осмотрите клеммы. "
            "Измерьте напряжение. Запишите значение. Сравните с нормой. "
            "Подпишите акт приёмки."
        ),
    ),
    RuleMapping(
        rule="marketing",
        clauses=("8.2.3.5", "8.2.4.3"),
        relation=DIRECT,
        requirement="Запрещены метафоры и сравнения; лексика соответствует регистру текста.",
        test="Компания предлагает инновационный продукт и уникальный сервис.",
    ),
    RuleMapping(
        rule="clerical",
        clauses=("8.2.3.1", "8.2.3.8"),
        relation=PARTIAL,
        requirement="Текст прост для восприятия; сокращать официальные термины.",
        test="В рамках осуществления деятельности по модернизации данный аспект имеет место.",
    ),
    RuleMapping(
        rule="hedge",
        clauses=("8.2.3.2", "8.2.5.4"),
        relation=PARTIAL,
        requirement="Смысловые единицы однозначны; конкретные описания.",
        test="Вероятно, система требует проверки.",
    ),
    RuleMapping(
        rule="semicolon",
        clauses=("8.2.3.14",),
        relation=PARTIAL,
        requirement="Сложные предложения заменять простыми.",
        test="Проверьте систему; запустите насос.",
    ),
    RuleMapping(
        rule="ai_slop",
        clauses=(),
        relation=OUTSIDE,
        requirement="LLM-слоп вне области стандарта (2017); дух - простота (8.2.3.1).",
        test="Давайте разберемся, как работает данная система.",
    ),
)

UNCOVERED: tuple[tuple[str, str], ...] = (
    ("8.2.3.4", "Прямой порядок слов; подлежащее не в конец предложения."),
    ("8.2.3.6", "Иностранные слова не применяются при равнозначных русских."),
    ("8.2.3.7", "Единообразная терминология без синонимов (нужен глоссарий)."),
    ("8.2.3.9", "Повелительное наклонение мн. ч., глагол на первом месте."),
    ("8.2.3.12", "Союзы для объединения последовательных действий."),
    ("8.2.3.15", "Запрет опущений и сокращений слов, искажающих смысл."),
    ("8.2.3.16", "Вертикальные маркированные списки для перечислений."),
    ("8.2.3.17", "Правила использования скобок."),
    ("8.2.3.18", "Не использовать слова «кнопка», «ссылка»."),
    ("8.2.5.2", "Одна команда на предложение."),
    ("8.2.7", "Предупреждения начинаются с простых понятных команд."),
    ("8.2.4.1-8.2.4.6", "Требования к переводу как процессу - вне линтера."),
)

_RELATION_LABEL = {
    DIRECT: "прямое",
    PARTIAL: "частичное",
    OUTSIDE: "вне стандарта",
}


def render_markdown() -> str:
    """The public reference page (docs/gost-r-58049.md)."""
    lines: list[str] = []
    lines.append(f"# {GOST} (УТР): соответствие ru-рулпака")
    lines.append("")
    lines.append("Mapping of the ru rulepack to GOST R 58049-2017 - the simplified")
    lines.append("technical Russian language (УТР), the Russian analog of ASD-STE100.")
    lines.append("")
    lines.append(f"{GOST} «Перевод эксплуатационной документации на изделия")
    lines.append("авиационной техники с/на иностранные языки. Общие положения» вводит")
    lines.append("упрощённый технический русский язык (УТР): систему ограничений")
    lines.append("лексики и грамматики для максимально возможной однозначности")
    lines.append("восприятия (п. 3.14). Инструментов проверки соответствия УТР в")
    lines.append("открытом доступе нет. Этот референс закрывает нишу: каждое правило")
    lines.append("ru-рулпака сопоставлено пунктам стандарта и снабжено тестом,")
    lines.append("который исполняется юнит-тестами кита - таблица полна и проверяема.")
    lines.append("")
    lines.append("Право: текст стандарта принадлежит Стандартинформ; здесь - номера")
    lines.append("пунктов и краткие пересказы нашими словами, не воспроизведение")
    lines.append("текста. Примеры в колонке тестов - наши собственные.")
    lines.append("")
    lines.append("## Правило - пункт ГОСТ - тест")
    lines.append("")
    lines.append(
        "| правило | пункты ГОСТ | соответствие | требование (пересказ) |"
        " тест (флагает правило) |"
    )
    lines.append("|---|---|---|---|---|")
    for m in MAPPINGS:
        clauses = ", ".join(m.clauses) if m.clauses else "-"
        test = m.test if len(m.test) <= 96 else m.test[:93] + "..."
        lines.append(
            f"| `{m.rule}` | {clauses} | {_RELATION_LABEL[m.relation]} |"
            f" {m.requirement} | {test} |"
        )
    lines.append("")
    lines.append("Пороги совпадают со стандартом: 20 слов на предложение")
    lines.append("(8.2.5.1, 8.2.6.1) = `long_sentence(>20w)`; шесть предложений на")
    lines.append("абзац (8.2.6.2) = `long_paragraph(>6s)`; три существительных")
    lines.append("подряд (8.2.3.10) = `noun_chain(3+)`.")
    lines.append("")
    lines.append("## Чистый УТР-текст")
    lines.append("")
    lines.append("> " + CLEAN_TEXT)
    lines.append("")
    lines.append("Ноль срабатываний рулпака - нормативная проза проходит чисто.")
    lines.append("")
    lines.append("## Пункты стандарта вне рулпака (roadmap)")
    lines.append("")
    lines.append("| пункт | требование (пересказ) |")
    lines.append("|---|---|")
    for clause, req in UNCOVERED:
        lines.append(f"| {clause} | {req} |")
    lines.append("")
    lines.append("## Проверяемость")
    lines.append("")
    lines.append("Каждая строка таблицы исполняется:")
    lines.append("")
    lines.append("```sh")
    lines.append("python3 -m pytest tests/test_gost_reference.py -q")
    lines.append("```")
    lines.append("")
    lines.append("Тесты проверяют: полноту (реестр правил рулпака = реестр строк")
    lines.append("таблицы), срабатывание каждого теста на своё правило, чистоту")
    lines.append("нормативного текста, формат номеров пунктов и совпадение этой")
    lines.append("страницы с данными модуля.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", help="write the page here (default: stdout)")
    args = parser.parse_args(argv)
    rendered = render_markdown()
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(rendered)
        print(f"written: {args.out}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
