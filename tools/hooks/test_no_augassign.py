"""Барьер стиля: инкрементальное сложение не используется.

Вместо `name += value` в проектах пишется явная форма `name = name + value` —
она читается без домысливания предыдущего значения. Проверка держится здесь, а
не в правилах: формулировка короткая, а нарушение ловится автоматически.

Важно при настройке линтеров: у `ruff` есть preview-правило `PLR6104`,
требующее ровно обратного (заменять явную форму на `+=`). Включать preview-набор
`PL` в проекте с этим барьером нельзя — инструменты начнут спорить друг с другом.
"""
from __future__ import annotations

import ast

from tools.hooklib import ast_scan, hook_cli


def test_no_add_augassign_in_project() -> None:
    """Ни один Python-файл репозитория не использует `+=`."""
    root = hook_cli.project_root()
    violations: list[str] = []
    for path, tree in ast_scan.iter_project_trees(root):
        for node in ast.walk(tree):
            if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add):
                violations.append(f"{path.relative_to(root).as_posix()}:{node.lineno}")
    assert not violations, "Найдены запрещённые AugAssign/Add: " + ", ".join(violations)
