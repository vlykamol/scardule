"""The exercise files the tester shows and saves."""

from pathlib import Path

from ..exercises import load_exercise_folder
from ..exercises.registry import BUILT_IN_FOLDER
from ..tracking.definition import DefinitionError, load_definition, load_definition_text


class ExerciseFiles:
    """The built-in files, which are never changed here, and your own in `folder`."""

    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        if self._files(folder):
            load_exercise_folder(folder)

    @staticmethod
    def _files(folder: Path) -> dict[str, Path]:
        """Exercise name -> file, leaving out files that have a mistake."""
        found = {}
        for path in sorted(folder.glob("*")):
            if path.suffix.lower() in (".yaml", ".yml"):
                try:
                    found[load_definition(path).name] = path
                except DefinitionError:
                    continue
        return found

    def read(self, name: str) -> str | None:
        """The text of an exercise's file, or None if there is none."""
        path = {**self._files(BUILT_IN_FOLDER), **self._files(self.folder)}.get(name)
        return None if path is None else path.read_text(encoding="utf-8")

    def save(self, text: str) -> str:
        """Check and save one of your own exercises. Returns its name.

        Raises:
            DefinitionError: If the file has a mistake or its name is already taken.
        """
        name = load_definition_text(text).name
        if name in self._files(BUILT_IN_FOLDER):
            raise DefinitionError(
                f"{name!r} is built in. Change the 'name:' line to save your own copy."
            )
        path = self._files(self.folder).get(name, self.folder / f"{name}.yaml")
        if path.exists() and self._files(self.folder).get(name) != path:
            raise DefinitionError(f"{path.name} already holds something else")
        path.write_text(text, encoding="utf-8")
        load_exercise_folder(self.folder)
        return name
