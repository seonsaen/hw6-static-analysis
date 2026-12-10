import os
import platform
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

EXPECTED_STEPS = [
    ("1_black", "black: форматирование"),
    ("2_flake8", "flake8: стиль и базовые ошибки"),
    ("3_cognitive", "flake8-cognitive-complexity: когнитивная сложность"),
    ("4_pyrefly", "pyrefly: статическая типизация"),
    ("5_vulture", "vulture: мертвый код (src)"),
    ("6_bandit", "bandit: уязвимости (src)"),
    ("7_pytest", "pytest: unit- и системные тесты"),
]

TOOLS = [
    "black",
    "flake8",
    "flake8-cognitive-complexity",
    "pyrefly",
    "vulture",
    "bandit",
    "pytest",
]

MAX_LOG_CHARS = 60_000


def read_meta(path: Path) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep:
            meta[key] = value
    return meta


def tool_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "не установлен"


def status_label(meta: dict[str, str] | None) -> str:
    if meta is None:
        return "⏭️ не запускалась"
    if meta.get("exit_code") == "0":
        return "✅ пройдена"
    return "❌ ошибка"


def render_header(lines: list[str]) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines.append("# Отчет статического анализа (фактическая часть)")
    lines.append("")
    lines.append(f"- Дата: {now}")
    lines.append(f"- Python: {platform.python_version()}")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if repo:
        server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
        run_id = os.environ.get("GITHUB_RUN_ID", "")
        sha = os.environ.get("GITHUB_SHA", "")[:7]
        lines.append(f"- Репозиторий: {server}/{repo}, коммит `{sha}`")
        lines.append(f"- Запуск: {server}/{repo}/actions/runs/{run_id}")
    versions = ", ".join(f"{tool} {tool_version(tool)}" for tool in TOOLS)
    lines.append(f"- Версии инструментов: {versions}")
    lines.append("")


def render_summary(lines: list[str], metas: dict[str, dict[str, str] | None]) -> None:
    lines.append("## Сводка")
    lines.append("")
    lines.append("| # | Проверка | Команда | Код возврата | Время, с | Статус |")
    lines.append("|---|---|---|---|---|---|")
    for number, (step_id, title) in enumerate(EXPECTED_STEPS, start=1):
        meta = metas[step_id]
        command = f"`{meta['command']}`" if meta else "-"
        code = meta["exit_code"] if meta else "-"
        duration = meta["duration"] if meta else "-"
        label = status_label(meta)
        lines.append(
            f"| {number} | {title} | {command} | {code} | {duration} | {label} |"
        )
    lines.append("")


def render_logs(
    lines: list[str], reports_dir: Path, metas: dict[str, dict[str, str] | None]
) -> None:
    lines.append("## Консольный вывод проверок")
    lines.append("")
    for number, (step_id, title) in enumerate(EXPECTED_STEPS, start=1):
        lines.append(f"### {number}. {title}")
        lines.append("")
        meta = metas[step_id]
        if meta is None:
            lines.append(
                "Проверка не запускалась, цепочка остановилась на предыдущем шаге"
            )
            lines.append("")
            continue
        lines.append(f"Команда: `{meta['command']}`, код возврата: {meta['exit_code']}")
        lines.append("")
        log = (reports_dir / f"{step_id}.log").read_text(encoding="utf-8").rstrip()
        if len(log) > MAX_LOG_CHARS:
            log = log[:MAX_LOG_CHARS] + "\n... (вывод обрезан, полный лог в artifact)"
        lines.append("```text")
        lines.append(log if log else "(пустой вывод, замечаний нет)")
        lines.append("```")
        lines.append("")


def build_report(reports_dir: Path) -> str:
    metas: dict[str, dict[str, str] | None] = {}
    for step_id, _title in EXPECTED_STEPS:
        meta_path = reports_dir / f"{step_id}.meta"
        metas[step_id] = read_meta(meta_path) if meta_path.exists() else None

    lines: list[str] = []
    render_header(lines)
    render_summary(lines, metas)
    render_logs(lines, reports_dir, metas)
    return "\n".join(lines) + "\n"


def main() -> int:
    if len(sys.argv) != 3:
        print(f"usage: {sys.argv[0]} <reports_dir> <output.md>", file=sys.stderr)
        return 2
    reports_dir, output = Path(sys.argv[1]), Path(sys.argv[2])
    output.write_text(build_report(reports_dir), encoding="utf-8")
    print(f"Report written to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
