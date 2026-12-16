from lingua.lingua import Language

from okta.tdi.external.backend.lang.detector import chat_lang, lang_alpha2_to_name


def test_chat_lang():
    assert chat_lang("") == "en"
    assert chat_lang("I need help with MFA") == "en"
    assert chat_lang("12345 sfdfs wkrjerlwwj") == "en"
    assert chat_lang("お元気ですか？") == "ja"
    assert chat_lang("Wie geht es?") == "en"  # fallback to English for unsupported languages


def test_lang_alpha2_to_name():
    assert lang_alpha2_to_name("en") == Language.ENGLISH.name
    assert lang_alpha2_to_name("ja") == Language.JAPANESE.name
    assert lang_alpha2_to_name("xx") is None
    assert lang_alpha2_to_name("xx", default=Language.ENGLISH) == Language.ENGLISH.name
