"""Sorts job titles into groups, following config/job_groups.yaml."""

import re
from functools import cached_property

from pydantic import model_validator

from baithak.config import Strict, read_settings


class JobGroup(Strict):
    key: str
    name: str
    words: tuple[str, ...]
    min_education: str | None = None


class JobGroups(Strict):
    hide_titles: tuple[str, ...]
    education_order: tuple[str, ...]
    groups: tuple[JobGroup, ...]

    @model_validator(mode="after")
    def _known_education(self) -> "JobGroups":
        for group in self.groups:
            if group.min_education and group.min_education not in self.education_order:
                raise ValueError(f"{group.key}: min_education is not in education_order")
        return self

    @cached_property
    def by_key(self) -> dict[str, JobGroup]:
        return {group.key: group for group in self.groups}

    @cached_property
    def _patterns(self) -> list[tuple[str, re.Pattern[str]]]:
        return [(group.key, _starts_a_word(group.words)) for group in self.groups]

    @cached_property
    def _hidden(self) -> re.Pattern[str]:
        return _starts_a_word(self.hide_titles)

    def group_of(self, title: str) -> str:
        lowered = title.lower()
        return next(key for key, pattern in self._patterns if pattern.search(lowered))

    def shown(self, title: str) -> str:
        """The job as we describe it to a model."""
        if self._hidden.search(title.lower()) or self.group_of(title) == "not_working":
            return self.by_key[self.group_of(title)].name
        return re.sub(r",?\s*others?$", "", title, flags=re.IGNORECASE)

    def schooled_enough(self, title: str, education: str) -> bool:
        needed = self.by_key[self.group_of(title)].min_education
        order = self.education_order
        return needed is None or order.index(education) >= order.index(needed)


def _starts_a_word(words: tuple[str, ...]) -> re.Pattern[str]:
    """Match any of the words at the start of a word. With * in front, it may be inside one; with $
    at the end, the title must stop there."""
    parts = []
    for word in words:
        start = r"\b" if word[:1].isalnum() else ""
        end = "$" if word.endswith("$") else ""
        parts.append(start + re.escape(word.removeprefix("*").removesuffix("$")) + end)
    return re.compile("|".join(parts))


def load_job_groups() -> JobGroups:
    return read_settings(JobGroups, "job_groups.yaml")
