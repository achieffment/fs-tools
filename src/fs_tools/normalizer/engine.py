"""Обход файловой системы и применение переименований."""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from .ignore import FsIgnore
from .name import NameNormalizer


class FsNormalizer:
    """Сбор путей (с обрезкой скрытых) и переименование deepest-first."""

    def __init__(
        self,
        normalizer: NameNormalizer,
        ignorer: FsIgnore | None = None,
    ):
        self.normalizer = normalizer
        self.ignorer = ignorer
        # Заполняются в apply() (сбрасываются на каждом вызове):
        # renames   — успешно выполненные переименования (относительно root);
        # planned   — планируемые пары для dry-run (относительно root);
        # actions   — последовательный журнал событий для .fs-log.log (успех/конфликт/ошибка);
        # errors   — пары, для которых os.rename упал с OSError (реальный сбой);
        # conflicts — число пропусков из-за занятого целевого имени (безопасно).
        self.renames: list[tuple[Path, Path]] = []
        self.planned: list[tuple[Path, Path]] = []
        self.actions: list[str] = []
        self.errors: list[tuple[Path, Path]] = []
        self.conflicts = 0

    @staticmethod
    def _hidden(name: str) -> bool:
        return name.startswith(".")

    def _skip(self, path: Path, root: Path, is_dir: bool) -> bool:
        """Пропустить ли объект: совпал ли его путь (ОТНОСИТЕЛЬНО root) с .fs-normalizer.

        Override-правила (`!`) учитываются движком pathspec по порядку строк
        (выигрывает последняя совпавшая), поэтому здесь достаточно одного вызова.
        """
        if self.ignorer is None:
            return False
        return self.ignorer.matches(path.relative_to(root), is_dir)

    def _collect(self, root: Path, config_path: Path | None = None) -> list[Path]:
        # При наличии override-правил (`!`) нельзя обрезать исключённые каталоги:
        # внутри могут быть возвращённые потомки, до которых надо дойти. Тогда
        # заходим во все нескрытые каталоги, а skip/normalize решаем по объекту.
        probe = self.ignorer is not None and self.ignorer.has_overrides()
        items: list[Path] = []
        for dirpath, folder_names, filenames in os.walk(root, topdown=True, followlinks=False):
            base = Path(dirpath)
            kept_folders: list[str] = []
            for name in folder_names:
                if self._hidden(name):
                    continue                          # скрытые не обходим
                skip = self._skip(base / name, root, is_dir=True)
                if skip and not probe:
                    continue                          # обрезаем исключённое поддерево
                kept_folders.append(name)               # заходим внутрь
                if not skip:
                    items.append(base / name)
            folder_names[:] = kept_folders
            for name in filenames:
                if self._hidden(name):
                    continue
                if config_path is not None and base / name == config_path:
                    continue                          # активный конфиг из --config не трогаем
                if not self._skip(base / name, root, is_dir=False):
                    items.append(base / name)
        # Корневой каталог не добавляется (берём только его содержимое) -> не переименовывается.
        # Сам .fs-normalizer лежит в корне (имя на `.`) -> отсекается `_hidden` выше: не
        # нормализуется и не попадает в матчинг, отдельной защиты не требует. Фильтр из
        # --config с видимым именем защищается отдельно (`config_path` выше).
        return items

    def apply(
        self, root: Path, *, dry_run: bool = False, config_path: Path | None = None
    ) -> tuple[int, int]:
        """Применить нормализацию ко всему содержимому root и вернуть (renamed, skipped).

        `config_path` (активный фильтр из `--config` с произвольным видимым именем)
        исключается из переименования — иначе нормализатор переименовал бы сам конфиг.
        """
        items = self._collect(root, config_path)
        # Самые вложенные — первыми: дети переименовываются раньше родителей.
        items.sort(key=lambda p: len(p.parts), reverse=True)
        # Списки/счётчики сбрасываются на каждом вызове. В renames — только успешные
        # os.rename (для журнала .fs-log.log); ошибки и конфликты туда не попадают, они
        # учитываются отдельно (errors/conflicts) и тоже входят в общий skipped.
        self.renames = []
        self.planned = []
        self.actions = []
        self.errors = []
        self.conflicts = 0
        renamed = 0
        skipped = 0
        for source_path in items:
            if not source_path.exists():
                skipped = skipped + 1
                continue
            name = self.normalizer.normalize(source_path.name, source_path.is_dir())
            if name == source_path.name:
                continue
            target = source_path.parent / name
            case = source_path.name.casefold() == target.name.casefold()
            source_rel = source_path.relative_to(root)
            target_rel = target.relative_to(root)
            try:
                # Конфликт — это занятость target ДРУГИМ объектом. При case-only
                # переименовании на регистронезависимой ФС target.exists() истинно,
                # но указывает на сам source_path (samefile), и конфликтом не является.
                if target.exists() and not source_path.samefile(target):
                    self.conflicts = self.conflicts + 1
                    self.actions.append(
                        f"(КОНФЛИКТ) {source_rel.as_posix()} -> {target_rel.as_posix()}"
                    )
                    skipped = skipped + 1
                    continue
                if dry_run:
                    self.planned.append((source_rel, target_rel))
                    self.actions.append(f"{source_rel.as_posix()} -> {target_rel.as_posix()}")
                    renamed = renamed + 1
                    continue
                if case:
                    # На регистронезависимых ФС (Windows) — через временное имя.
                    temp = target.parent / f".__normtmp_{uuid.uuid4().hex}"
                    os.rename(source_path, temp)
                    os.rename(temp, target)
                else:
                    os.rename(source_path, target)
                self.renames.append((source_rel, target_rel))
                self.actions.append(f"{source_rel.as_posix()} -> {target_rel.as_posix()}")
                renamed = renamed + 1
            except OSError as exc:
                self.errors.append((source_rel, target_rel))
                self.actions.append(
                    f"(ОШИБКА) {source_rel.as_posix()} -> {target_rel.as_posix()}: {exc}"
                )
                skipped = skipped + 1
        return renamed, skipped
