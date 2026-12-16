from functools import lru_cache

from lingua.lingua import LanguageDetectorBuilder, Language, IsoCode639_1


@lru_cache(maxsize=1)
def lang_detector():
    """
    This lang detector is thread-safe
    see: https://github.com/pemistahl/lingua-py
    """
    return LanguageDetectorBuilder.from_languages(
        Language.ENGLISH, Language.JAPANESE
    ).build()


def chat_lang(text: str) -> str:
    """
    Detects language consistent with the existing chat constraints (currently English and Japanese),
    falling back to English if detection fails or is inconclusive.
    """
    detector = lang_detector()
    lang = detector.detect_language_of(text)
    return IsoCode639_1.EN.name.lower() if lang is None or lang != Language.JAPANESE else lang.iso_code_639_1.name.lower()


def lang_alpha2_to_name(alpha2_code: str, default: Language | None = None) -> str | None:
    """
    Converts ISO 639-1 language code to human-readable language name.
    """
    try:
        return Language.from_iso_code_639_1(IsoCode639_1.from_str(alpha2_code)).name
    except ValueError:
        return None if default is None else default.name

