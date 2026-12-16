"""
Core chunk cleaning pipeline.
"""

import re
from typing import List, Set, Dict, Any, Optional


class ChunkCleaner:
    """
    Cleans text chunks by removing boilerplate, navigation, and junk patterns.

    Pipeline:
    1. Markdown structural cleanup
    2. Phrase blocklist filtering
    3. Sentence-level heuristics
    4. Re-assemble and check quality
    """

    def __init__(self, blocklist: List[str], stop_words: Set[str], config: Dict[str, Any]):
        self.blocklist = [phrase.lower() for phrase in blocklist]
        self.stop_words = stop_words
        self.config = config

        self.stats = {
            "sentences_dropped": 0,
            "drop_reasons": {},
        }

    def clean_chunk(self, chunk_text: str) -> Optional[Dict[str, Any]]:
        """
        Main cleaning pipeline.

        Returns:
            Dict with cleaned_text, stats, or None if chunk should be dropped.
        """
        original_chars = len(chunk_text)
        self.stats = {"sentences_dropped": 0, "drop_reasons": {}}

        blocklist_only = self.config.get("BLOCKLIST_ONLY", False)

        # Stage 1: Markdown structural cleanup
        text = self._stage1_markdown_cleanup(chunk_text)

        # Stage 2: Phrase blocklist (line-level)
        text = self._stage2_blocklist_filter(text)

        if blocklist_only:
            text = text.strip()
            if len(text) < 1:
                return None

            return {
                "cleaned_text": text,
                "original_char_count": original_chars,
                "cleaned_char_count": len(text),
                "sentences_dropped": 0,
                "drop_reasons": {},
            }

        # Stage 3: Sentence-level filters
        text = self._stage3_sentence_filters(text)

        # Stage 4: Check if chunk should be dropped
        if self._should_drop_chunk(text):
            return None

        return {
            "cleaned_text": text,
            "original_char_count": original_chars,
            "cleaned_char_count": len(text),
            "sentences_dropped": self.stats["sentences_dropped"],
            "drop_reasons": self.stats["drop_reasons"],
        }

    def _stage1_markdown_cleanup(self, text: str) -> str:
        """Remove markdown structural artifacts."""
        lines = text.split('\n')
        cleaned = []

        for line in lines:
            stripped = line.strip()

            if stripped in ['---', '***', '___', '* * *', '*** ** * ** ***']:
                continue

            if stripped.startswith('![') and '](' in stripped:
                if stripped.count('![') == 1 and stripped.count('](') == 1:
                    continue

            if re.match(r'^\{#[\w-]+\}\s*$', stripped):
                continue

            if len(stripped) > 0:
                link_chars = sum(len(m.group()) for m in re.finditer(r'\[.*?\]\(.*?\)', stripped))
                if link_chars / len(stripped) > 0.7:
                    continue

            cleaned.append(line)

        text = '\n'.join(cleaned)
        text = re.sub(r'\n\n\n+', '\n\n', text)

        return text

    def _stage2_blocklist_filter(self, text: str) -> str:
        """
        Drop lines/sentences where blocklist phrases constitute a high ratio of content.

        Uses ratio-based filtering: a sentence is only dropped if blocklist phrases
        make up more than BLOCKLIST_NOISE_THRESHOLD of its character length.
        This prevents dropping long informative sentences that happen to contain
        a short blocklist phrase like "last updated".
        """
        lines = text.split('\n')

        if len(lines) == 1 and len(text) > 100:
            try:
                import nltk
                try:
                    sentences = nltk.sent_tokenize(text)
                except LookupError:
                    sentences = self._simple_sentence_split(text)
            except ImportError:
                sentences = self._simple_sentence_split(text)

            cleaned_sentences = []
            for sent in sentences:
                if not self._blocklist_exceeds_threshold(sent):
                    cleaned_sentences.append(sent)

            return ' '.join(cleaned_sentences)

        else:
            cleaned = []
            for line in lines:
                if not self._blocklist_exceeds_threshold(line):
                    cleaned.append(line)

            return '\n'.join(cleaned)

    def _simple_sentence_split(self, text: str) -> list:
        """Simple sentence splitting as fallback when NLTK is not available."""
        sentences = re.split(r'\.\s+(?=[A-Z])|\.(?=\s*$)', text)
        return [s.strip() + '.' if s.strip() and not s.strip().endswith('.') else s.strip()
                for s in sentences if s.strip()]

    def _blocklist_exceeds_threshold(self, text: str) -> bool:
        """Check if blocklist phrases make up more than the noise threshold of the text."""
        if not text.strip():
            return False

        text_lower = text.lower()
        matched_chars = 0
        for phrase in self.blocklist:
            if phrase in text_lower:
                matched_chars += len(phrase)

        noise_ratio = matched_chars / len(text.strip())
        return noise_ratio > self.config.get("BLOCKLIST_NOISE_THRESHOLD", 0.4)

    def _stage3_sentence_filters(self, text: str) -> str:
        """
        Sentence-level filtering using heuristics.

        Preserves code blocks, tables, headings, and list items.
        """
        lines = text.split('\n')
        cleaned_lines = []
        in_code_block = False

        for line in lines:
            stripped = line.strip()

            if stripped.startswith('```'):
                in_code_block = not in_code_block
                cleaned_lines.append(line)
                continue

            if in_code_block:
                cleaned_lines.append(line)
                continue

            if re.match(r'^#{1,6}\s+', stripped):
                cleaned_lines.append(line)
                continue

            if stripped.startswith('|') and stripped.endswith('|'):
                cleaned_lines.append(line)
                continue

            if self._should_keep_line(stripped):
                cleaned_lines.append(line)
            else:
                self.stats["sentences_dropped"] += 1

        return '\n'.join(cleaned_lines)

    def _should_keep_line(self, line: str) -> bool:
        """
        Per-line heuristics: only checks that make sense at individual line level.

        Drop if:
        - Very short with no content words
        - Too short and not technical
        """
        if not line or len(line) < 3:
            return True

        tokens = line.split()
        total_tokens = len(tokens)

        if total_tokens == 0:
            return True

        content_words = [t for t in tokens if t.lower() not in self.stop_words and t.isalpha()]

        if len(content_words) < self.config["MIN_CONTENT_WORDS"] and total_tokens < self.config["MIN_TOTAL_TOKENS"]:
            self._record_drop_reason("minimal_content")
            return False

        if len(line) < self.config["MIN_SENTENCE_LENGTH"] and not self._looks_technical(line):
            self._record_drop_reason("too_short")
            return False

        return True

    def _looks_technical(self, line: str) -> bool:
        """Check if line looks technical (code, API endpoint, etc.)"""
        technical_patterns = [
            r'^\s*\d+\.',
            r'^\s*[-*]\s',
            r'[{}\[\]()<>]',
            r'[A-Z_]{3,}',
            r'\w+\(\)',
            r'https?://',
            r'^\s*\w+:',
        ]
        return any(re.search(pattern, line) for pattern in technical_patterns)

    def _record_drop_reason(self, reason: str):
        """Record why a sentence was dropped."""
        if reason not in self.stats["drop_reasons"]:
            self.stats["drop_reasons"][reason] = 0
        self.stats["drop_reasons"][reason] += 1

    def _should_drop_chunk(self, text: str) -> bool:
        """
        Chunk-level quality checks. Statistical ratios are computed here over
        the entire chunk where they have enough context to be meaningful.
        """
        if len(text) < self.config["MIN_CHUNK_CHARS"]:
            return True

        tokens = text.split()
        total_tokens = len(tokens)

        if total_tokens == 0:
            return True

        content_words = [t for t in tokens if t.lower() not in self.stop_words and t.isalpha()]

        if len(content_words) < self.config["MIN_CHUNK_CONTENT_WORDS"]:
            return True

        # Stop word ratio: high ratio means chunk is mostly filler
        stop_word_ratio = (total_tokens - len(content_words)) / total_tokens
        if stop_word_ratio > self.config["STOP_WORD_RATIO_THRESHOLD"]:
            self._record_drop_reason("dense_junk")
            return True

        # Title case spam: navigation menus tend to be all Title Case
        if total_tokens >= 3:
            title_case_count = sum(1 for t in tokens if t and t[0].isupper())
            title_case_ratio = title_case_count / total_tokens
            if title_case_ratio > self.config["TITLE_CASE_RATIO_THRESHOLD"]:
                self._record_drop_reason("title_case_spam")
                return True

        # Alphanumeric ratio: low ratio means chunk is mostly special chars
        alphanum_chars = sum(1 for c in text if c.isalnum())
        alphanum_ratio = alphanum_chars / len(text)
        if alphanum_ratio < self.config["ALPHANUMERIC_RATIO_THRESHOLD"]:
            self._record_drop_reason("special_chars")
            return True

        # Average word length: very long words suggest URLs, hashes, encoded data
        avg_word_len = sum(len(t) for t in tokens) / total_tokens
        if avg_word_len > self.config["AVG_WORD_LENGTH_THRESHOLD"]:
            self._record_drop_reason("long_words")
            return True

        return False
