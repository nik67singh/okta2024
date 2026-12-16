import os.path
import re
from functools import lru_cache

import yaml

from okta.tdi.external.common.env import Env
from okta.tdi.external.common.utils import check_true, logger, safe_len

log = logger(__name__)


class PromptStorage:

    def __init__(self):
        self.var_pattern = re.compile("\\{\\{(\\w+)}}")

    async def load_prompt(self, category: str, name: str, **kwargs) -> str:
        raise NotImplementedError()

    def _apply_vars(self, template: str, **kwargs) -> str:
        for key, value in kwargs.items():
            # Note: replacing values may contain sub-strings matching the variable pattern
            clean_value = str(value).replace("{{", "[[").replace("}}", "]]")
            template = template.replace("{{" + str(key) + "}}", clean_value)
        missed_vars = self.var_pattern.findall(template)
        check_true(len(missed_vars) == 0,
                   f"Missing prompt template variables {missed_vars}, provided vars: {kwargs.keys()}")
        return template


class FilePromptStorage(PromptStorage):
    """
    YAML file storage for prompts, with simple string formatting for dynamic values.
    """

    def __init__(self, base_path: str):
        super().__init__()
        self.base_path = base_path
        self.categories = {}

    async def load_prompt(self, category: str, name: str, **kwargs) -> str:
        if category not in self.categories:
            with open(os.path.join(self.base_path, f"{category}.yaml"), "r", encoding="utf-8") as f:
                self.categories[category] = yaml.safe_load(f)
        check_true(name in self.categories[category], f"Missing prompt template: {category}.{name}")
        return self._apply_vars(self.categories[category][name], **kwargs)


@lru_cache(maxsize=1)
def prompts_storage() -> PromptStorage:
    if Env.current().prompt_storage == "file":
        return FilePromptStorage("resources/prompts")
    raise Exception(f"Unsupported prompt storage: {Env.current().prompt_storage}")


def categories_for_prompt(categories: list[dict] | None = None) -> str:
    if safe_len(categories) == 0:
        return ""
    return "\n".join([f"{i + 1}. {row['category_name']}: {row['category_description']}" for i, row in enumerate(categories)])
