"""
Unit tests for PII detection and anonymization infrastructure.

Requires the en_core_web_md spaCy model to be installed or available via SPACY_MODEL_PATH.
Tests are skipped automatically if the model is not available.
"""

import pytest

from agent_core.core.pii import PIIAnonymizer, PIIService
from agent_core.core.pii.patterns import SUPPORTED_ENTITIES


def _spacy_model_available() -> bool:
    """Check if the spaCy model can be loaded."""
    try:
        import spacy
        import os
        model_path = os.getenv("SPACY_MODEL_PATH", "en_core_web_md")
        spacy.load(model_path, disable=["tagger", "parser", "attribute_ruler", "lemmatizer"])
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(
    not _spacy_model_available(),
    reason="spaCy en_core_web_md model not available",
)


class TestPIIAnonymizer:
    """Tests for PIIAnonymizer core functionality."""

    @pytest.fixture
    def anonymizer(self):
        """Create a PIIAnonymizer instance for testing."""
        return PIIAnonymizer()

    def test_normalize_entities_all(self, anonymizer):
        """Test normalizing entity list with None (should return all supported)."""
        result = anonymizer.normalize_entities(None)
        assert result == SUPPORTED_ENTITIES

    def test_normalize_entities_specific(self, anonymizer):
        """Test normalizing specific entity list."""
        result = anonymizer.normalize_entities(["PERSON", "EMAIL_ADDRESS"])
        assert result == {"PERSON", "EMAIL_ADDRESS"}

    def test_normalize_entities_with_alias(self, anonymizer):
        """Test normalizing entity list with alias (NAME -> PERSON)."""
        result = anonymizer.normalize_entities(["NAME", "EMAIL_ADDRESS"])
        assert result == {"PERSON", "EMAIL_ADDRESS"}

    def test_normalize_entities_invalid(self, anonymizer):
        """Test that invalid entity types raise ValueError."""
        with pytest.raises(ValueError, match="Unsupported entity types"):
            anonymizer.normalize_entities(["INVALID_ENTITY"])

    def test_anonymize_email(self, anonymizer):
        """Test email address anonymization."""
        text = "Contact me at john.doe@example.com for more info."
        result = anonymizer.anonymize(text, entities=["EMAIL_ADDRESS"])
        assert "john.doe@example.com" not in result
        assert "<EMAIL_ADDRESS>" in result

    def test_anonymize_person(self, anonymizer):
        """Test person name anonymization using spaCy NER."""
        text = "John Smith works at Acme Corporation."
        result = anonymizer.anonymize(text, entities=["PERSON"])
        # spaCy should detect "John Smith" as PERSON
        assert "John Smith" not in result or "PERSON" in result

    def test_anonymize_phone(self, anonymizer):
        """Test phone number anonymization."""
        text = "Call me at 555-123-4567 or 555.987.6543"
        result = anonymizer.anonymize(text, entities=["PHONE_NUMBER"])
        assert "555-123-4567" not in result
        assert "<PHONE_NUMBER>" in result

    def test_anonymize_ip_address(self, anonymizer):
        """Test IP address anonymization."""
        text = "Server IP is 192.168.1.1"
        result = anonymizer.anonymize(text, entities=["IP_ADDRESS"])
        assert "192.168.1.1" not in result
        assert "<IP_ADDRESS>" in result

    def test_anonymize_token(self, anonymizer):
        """Test token/secret anonymization."""
        text = "JWT: eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
        result = anonymizer.anonymize(text, entities=["TOKEN"])
        assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in result
        assert "<TOKEN>" in result

    def test_anonymize_org_id(self, anonymizer):
        """Test Okta ORG_ID pattern anonymization."""
        text = "org_id: 00o1a2b3c4d5e6f7g8h9"
        result = anonymizer.anonymize(text, entities=["ORG_ID"])
        assert "00o1a2b3c4d5e6f7g8h9" not in result
        assert "<ORG_ID>" in result

    def test_anonymize_sku_id(self, anonymizer):
        """Test Okta SKU_ID pattern anonymization."""
        text = "skus: 12345, 67890, 11111"
        result = anonymizer.anonymize(text, entities=["SKU_ID"])
        assert "12345" not in result
        assert "67890" not in result
        assert "<SKU_ID>" in result

    def test_anonymize_external_email(self, anonymizer):
        """Test that EXTERNAL_EMAIL redacts external addresses but preserves Okta/ServiceNow ones."""
        text = "Contact user@example.com, user@okta.com, or user@service-now.com"
        result = anonymizer.anonymize(text, entities=["EXTERNAL_EMAIL"])

        # External email should be redacted
        assert "user@example.com" not in result
        assert "[REDACTED EMAIL]" in result

        # Internal/trusted domains should be preserved
        assert "user@okta.com" in result
        assert "user@service-now.com" in result

    def test_anonymize_external_email_preserves_trusted_domain(self, anonymizer):
        """Test that addresses on an explicitly trusted vendor domain (rego.co.in,
        Okta's India office travel booking vendor) are never redacted, while other
        external domains are — mirroring the okta.com/service-now.com allowlist."""
        text = (
            "Email booking@rego.co.in or jane.doe@rego.co.in. "
            "Contact john.doe@example.com or user@notrego.co.in."
        )
        result = anonymizer.anonymize(text, entities=["EXTERNAL_EMAIL"])

        # Trusted-domain addresses should be preserved
        assert "booking@rego.co.in" in result
        assert "jane.doe@rego.co.in" in result

        # Other external addresses — including a similarly-named domain — should be redacted
        assert "john.doe@example.com" not in result
        assert "user@notrego.co.in" not in result
        assert "[REDACTED EMAIL]" in result

    def test_anonymize_external_email_trusted_domain_must_be_whole_domain(self, anonymizer):
        """A trusted domain used as a prefix of a longer domain is still external."""
        spoofed = [
            "user@rego.co.in.attacker.com",
            "user@okta.com.attacker.com",
            "user@service-now.com.evil.io",
            "user@okta.com-evil.io",
            "user@oktaevil.com",
        ]
        result = anonymizer.anonymize(" ".join(spoofed), entities=["EXTERNAL_EMAIL"])
        for address in spoofed:
            assert address not in result

        # A sentence-ending period after a trusted address must not trigger redaction.
        text = "Write to booking@rego.co.in. Or user@okta.com."
        result = anonymizer.anonymize(text, entities=["EXTERNAL_EMAIL"])
        assert result == text

    def test_anonymize_multiple_entities(self, anonymizer):
        """Test anonymizing multiple entity types in one text."""
        text = "John Doe (john.doe@example.com) can be reached at 555-123-4567"
        result = anonymizer.anonymize(text, entities=["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER"])
        assert "john.doe@example.com" not in result
        assert "555-123-4567" not in result

    def test_anonymize_no_pii(self, anonymizer):
        """Test that text without PII is unchanged."""
        text = "This is a simple sentence with no sensitive information."
        result = anonymizer.anonymize(text, entities=["EMAIL_ADDRESS", "PHONE_NUMBER"])
        assert result == text


class TestPIIService:
    """Tests for PIIService wrapper."""

    @pytest.fixture
    def service(self):
        """Create a PIIService instance for testing."""
        return PIIService()

    def test_check_and_anonymize_with_pii(self, service):
        """Test check_and_anonymize with PII present."""
        text = "Email me at test@example.com"
        result = service.check_and_anonymize(text, entities=["EMAIL_ADDRESS"])
        assert result.has_pii is True
        assert "test@example.com" not in result.anonymized_text
        assert len(result.entities_detected) > 0

    def test_check_and_anonymize_no_pii(self, service):
        """Test check_and_anonymize with no PII."""
        text = "This is a clean sentence."
        result = service.check_and_anonymize(text, entities=["EMAIL_ADDRESS"])
        assert result.has_pii is False
        assert result.anonymized_text == text
        assert len(result.entities_detected) == 0

    def test_check_and_anonymize_empty_text(self, service):
        """Test check_and_anonymize with empty text."""
        result = service.check_and_anonymize("", entities=["EMAIL_ADDRESS"])
        assert result.has_pii is False
        assert result.anonymized_text == ""

    def test_anonymize_text_convenience(self, service):
        """Test anonymize_text convenience method."""
        text = "Contact: user@domain.com"
        result = service.anonymize_text(text, entities=["EMAIL_ADDRESS"])
        assert "user@domain.com" not in result
        assert result != text


class TestSelectivePIIDetection:
    """Tests for selective PII detection based on entity filtering."""

    @pytest.fixture
    def anonymizer(self):
        """Create a PIIAnonymizer instance for testing."""
        return PIIAnonymizer()

    def test_selective_email_only(self, anonymizer):
        """Test that only emails are masked when specified."""
        text = "Contact John Doe at john@example.com or call 555-123-4567. IP: 192.168.1.1"
        result = anonymizer.anonymize(text, entities=["EMAIL_ADDRESS"])

        # Email should be masked
        assert "john@example.com" not in result
        assert "<EMAIL_ADDRESS>" in result

        # Phone and IP should NOT be masked
        assert "555-123-4567" in result
        assert "192.168.1.1" in result
        # Person name should be preserved
        assert "John Doe" in result

    def test_selective_phone_only(self, anonymizer):
        """Test that only phones are masked when specified."""
        text = "Contact John at john@example.com or 555-123-4567"
        result = anonymizer.anonymize(text, entities=["PHONE_NUMBER"])

        # Phone should be masked
        assert "555-123-4567" not in result
        assert "<PHONE_NUMBER>" in result

        # Email should NOT be masked
        assert "john@example.com" in result

    def test_selective_multiple_types(self, anonymizer):
        """Test masking specific multiple types while preserving others."""
        text = "User: John Doe, Email: john@example.com, Phone: 555-1234, IP: 192.168.1.1, Token: sk_test_abc123"
        result = anonymizer.anonymize(text, entities=["EMAIL_ADDRESS", "PHONE_NUMBER"])

        # These should be masked
        assert "john@example.com" not in result
        assert "555-1234" not in result

        # These should NOT be masked
        assert "192.168.1.1" in result
        assert "sk_test_abc123" in result
        assert "John Doe" in result

    def test_selective_none_means_all(self, anonymizer):
        """Test that entities=None detects all types."""
        text = "Email: test@example.com, Phone: 555-1234, IP: 192.168.1.1"
        result = anonymizer.anonymize(text, entities=None)

        # All should be masked
        assert "test@example.com" not in result
        assert "555-1234" not in result
        assert "192.168.1.1" not in result

    def test_selective_empty_list_means_none(self, anonymizer):
        """Test that empty entity list results in no masking."""
        text = "Email: test@example.com, Phone: 555-1234"

        result = anonymizer.anonymize(text, entities=[])

        # Empty list = no entities to detect, text unchanged
        assert result == text

    def test_selective_token_only_preserves_emails(self, anonymizer):
        """Test that checking only tokens preserves emails."""
        text = "Use token sk_abc123def456ghi789jkl and email admin@example.com"
        result = anonymizer.anonymize(text, entities=["TOKEN"])

        # Token should be masked
        assert "sk_abc123def456ghi789jkl" not in result
        assert "<TOKEN>" in result

        # Email should be preserved
        assert "admin@example.com" in result

    def test_selective_ip_only_preserves_others(self, anonymizer):
        """Test that checking only IPs preserves other PII."""
        text = "Server 192.168.1.1, Admin: alice@company.com, Phone: 555-9999"
        result = anonymizer.anonymize(text, entities=["IP_ADDRESS"])

        # IP should be masked
        assert "192.168.1.1" not in result
        assert "<IP_ADDRESS>" in result

        # Email and phone should be preserved
        assert "alice@company.com" in result
        assert "555-9999" in result

    def test_selective_okta_entities_only(self, anonymizer):
        """Test masking only Okta-specific entities (ORG_ID, SKU_ID)."""
        text = "org_id: 00o1a2b3c4d5e6f7g8h9, skus: 12345, 67890, Contact: admin@okta.com"
        result = anonymizer.anonymize(text, entities=["ORG_ID", "SKU_ID"])

        # Okta entities should be masked
        assert "00o1a2b3c4d5e6f7g8h9" not in result
        assert "<ORG_ID>" in result
        assert "12345" not in result or "67890" not in result
        assert "<SKU_ID>" in result

        # Email should be preserved
        assert "admin@okta.com" in result

    def test_selective_invalid_entity_raises_error(self, anonymizer):
        """Test that invalid entity types raise ValueError."""
        text = "Test text"
        with pytest.raises(ValueError, match="Unsupported entity types"):
            anonymizer.anonymize(text, entities=["INVALID_TYPE", "ANOTHER_INVALID"])

    def test_selective_mix_valid_and_invalid_raises_error(self, anonymizer):
        """Test that mixing valid and invalid entities raises ValueError."""
        text = "Email: test@example.com"
        with pytest.raises(ValueError, match="Unsupported entity types"):
            anonymizer.anonymize(text, entities=["EMAIL_ADDRESS", "INVALID_TYPE"])
