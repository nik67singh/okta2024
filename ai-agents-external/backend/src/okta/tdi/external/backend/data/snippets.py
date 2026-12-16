import os
from functools import lru_cache

import yaml

from okta.tdi.external.common.env import Env


class SnippetStorage:

    def get_snippet(self, category: str, name: str, lang: str = "en") -> str:
        """
        :param lang: ISO2 language code
        """
        raise NotImplementedError()


class SnippetFileStorage(SnippetStorage):

    def __init__(self, base_path: str):
        self.base_path = base_path
        self.lang_snippets = {}

    def get_snippet(self, category: str, name: str, lang: str = "en") -> str:
        if lang not in self.lang_snippets:
            path = os.path.join(self.base_path, f"{lang}.yaml")
            if not os.path.isfile(path):
                self.lang_snippets[lang] = {}
            else:
                with open(path, "r", encoding="utf-8") as f:
                    self.lang_snippets[lang] = yaml.safe_load(f)
        snippets = self.lang_snippets[lang]
        is_present = category in snippets and name in snippets[category]
        if lang != "en" and not is_present:
            return self.get_snippet(category, name, "en")
        return snippets[category][name] if is_present else ""


@lru_cache(maxsize=1)
def snippets_storage() -> SnippetStorage:
    if Env.current().snippet_storage == "file":
        return SnippetFileStorage("resources/snippets")
    raise Exception(f"Unsupported snippet storage: {Env.current().snippet_storage}")
