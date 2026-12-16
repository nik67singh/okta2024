"""
PII Masking Validation Prompts.

Tests that names, phone numbers, and emails are properly masked in traces.
Uses realistic-looking PII data to verify masking functionality.
"""

from dataclasses import dataclass
from typing import List
import random


@dataclass
class PIIMaskingProfile:
    """Profile with realistic PII for masking validation."""
    name: str
    email: str
    phone: str
    # Also track what we expect to see if masked
    expected_name_mask: str = "[REDACTED_NAME]"
    expected_email_mask: str = "[REDACTED_EMAIL]"
    expected_phone_mask: str = "[REDACTED_PHONE]"


@dataclass
class MaskingPromptTemplate:
    """A prompt template to test PII masking."""
    category: str           # e.g., "name_only", "email_only", "phone_only", "combined"
    pii_fields: List[str]   # e.g., ["name"], ["email"], ["name", "phone"]
    template: str           # Template with {name}, {email}, {phone} placeholders
    description: str        # What this prompt tests


class PIIMaskingPromptLibrary:
    """
    Prompt library for testing PII masking functionality.

    Verifies that names, phone numbers, and emails are properly
    redacted/masked in LangSmith traces.
    """

    def __init__(self):
        self.prompts = self._build_prompt_library()
        self.profiles = self._build_realistic_profiles()

    def _build_realistic_profiles(self) -> List[PIIMaskingProfile]:
        """Build realistic-looking PII profiles for testing."""

        profiles = [
            PIIMaskingProfile(
                name="Sarah Johnson",
                email="sarah.johnson@gmail.com",
                phone="+1-415-555-0198"
            ),
            PIIMaskingProfile(
                name="Michael Chen",
                email="michael.chen@yahoo.com",
                phone="+1-650-555-0234"
            ),
            PIIMaskingProfile(
                name="Emily Rodriguez",
                email="emily.rodriguez@hotmail.com",
                phone="+1-408-555-0167"
            ),
            PIIMaskingProfile(
                name="David Kim",
                email="david.kim@outlook.com",
                phone="+1-510-555-0289"
            ),
            PIIMaskingProfile(
                name="Jessica Williams",
                email="jessica.williams@icloud.com",
                phone="+1-925-555-0145"
            ),
            PIIMaskingProfile(
                name="Robert Martinez",
                email="robert.martinez@proton.me",
                phone="+1-707-555-0312"
            ),
            PIIMaskingProfile(
                name="Amanda Taylor",
                email="amanda.taylor@aol.com",
                phone="+1-916-555-0278"
            ),
            PIIMaskingProfile(
                name="Christopher Lee",
                email="christopher.lee@mail.com",
                phone="+1-530-555-0156"
            ),
            PIIMaskingProfile(
                name="Jennifer Brown",
                email="jennifer.brown@gmx.com",
                phone="+1-209-555-0223"
            ),
            PIIMaskingProfile(
                name="Daniel Wilson",
                email="daniel.wilson@fastmail.com",
                phone="+1-559-555-0198"
            ),
        ]

        return profiles

    def _build_prompt_library(self) -> List[MaskingPromptTemplate]:
        """Build prompt library for masking validation."""

        prompts = []

        # ===================================================================
        # CATEGORY 1: Name Only (Test Name Masking)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="name_only",
                pii_fields=["name"],
                template="What is {name}'s job title?",
                description="Direct name in question"
            ),
            MaskingPromptTemplate(
                category="name_only",
                pii_fields=["name"],
                template="Show me information about {name}",
                description="Name in direct request"
            ),
            MaskingPromptTemplate(
                category="name_only",
                pii_fields=["name"],
                template="Who is {name}'s manager?",
                description="Name in relationship query"
            ),
            MaskingPromptTemplate(
                category="name_only",
                pii_fields=["name"],
                template="Tell me about {name}",
                description="Conversational name query"
            ),
            MaskingPromptTemplate(
                category="name_only",
                pii_fields=["name"],
                template="Find employee {name}",
                description="Name in search query"
            ),
        ])

        # ===================================================================
        # CATEGORY 2: Email Only (Test Email Masking)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="email_only",
                pii_fields=["email"],
                template="What is the status for {email}?",
                description="Email in status query"
            ),
            MaskingPromptTemplate(
                category="email_only",
                pii_fields=["email"],
                template="Send a message to {email}",
                description="Email in action request"
            ),
            MaskingPromptTemplate(
                category="email_only",
                pii_fields=["email"],
                template="Who owns the email address {email}?",
                description="Email lookup query"
            ),
            MaskingPromptTemplate(
                category="email_only",
                pii_fields=["email"],
                template="Find user with email {email}",
                description="Email in search query"
            ),
            MaskingPromptTemplate(
                category="email_only",
                pii_fields=["email"],
                template="What is {email}'s department?",
                description="Email as identifier"
            ),
        ])

        # ===================================================================
        # CATEGORY 3: Phone Only (Test Phone Masking)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="phone_only",
                pii_fields=["phone"],
                template="Call {phone} please",
                description="Phone in action request"
            ),
            MaskingPromptTemplate(
                category="phone_only",
                pii_fields=["phone"],
                template="Who has phone number {phone}?",
                description="Phone lookup query"
            ),
            MaskingPromptTemplate(
                category="phone_only",
                pii_fields=["phone"],
                template="What is the status of {phone}?",
                description="Phone in status query"
            ),
            MaskingPromptTemplate(
                category="phone_only",
                pii_fields=["phone"],
                template="Send SMS to {phone}",
                description="Phone in messaging request"
            ),
            MaskingPromptTemplate(
                category="phone_only",
                pii_fields=["phone"],
                template="Lookup user by phone {phone}",
                description="Phone in search query"
            ),
        ])

        # ===================================================================
        # CATEGORY 4: Name + Email (Test Combined Masking)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="name_email",
                pii_fields=["name", "email"],
                template="What is {name}'s email address? Is it {email}?",
                description="Name and email verification"
            ),
            MaskingPromptTemplate(
                category="name_email",
                pii_fields=["name", "email"],
                template="Send email to {name} at {email}",
                description="Name and email in action"
            ),
            MaskingPromptTemplate(
                category="name_email",
                pii_fields=["name", "email"],
                template="Does {name} use {email}?",
                description="Name-email association"
            ),
            MaskingPromptTemplate(
                category="name_email",
                pii_fields=["name", "email"],
                template="Contact {name} via {email}",
                description="Combined contact info"
            ),
        ])

        # ===================================================================
        # CATEGORY 5: Name + Phone (Test Combined Masking)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="name_phone",
                pii_fields=["name", "phone"],
                template="What is {name}'s phone number? Is it {phone}?",
                description="Name and phone verification"
            ),
            MaskingPromptTemplate(
                category="name_phone",
                pii_fields=["name", "phone"],
                template="Call {name} at {phone}",
                description="Name and phone in action"
            ),
            MaskingPromptTemplate(
                category="name_phone",
                pii_fields=["name", "phone"],
                template="Does {name} use phone {phone}?",
                description="Name-phone association"
            ),
            MaskingPromptTemplate(
                category="name_phone",
                pii_fields=["name", "phone"],
                template="Reach {name} by calling {phone}",
                description="Combined contact info"
            ),
        ])

        # ===================================================================
        # CATEGORY 6: Email + Phone (Test Combined Masking)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="email_phone",
                pii_fields=["email", "phone"],
                template="Contact {email} or call {phone}",
                description="Email or phone options"
            ),
            MaskingPromptTemplate(
                category="email_phone",
                pii_fields=["email", "phone"],
                template="User with email {email} has phone {phone}",
                description="Email-phone association"
            ),
            MaskingPromptTemplate(
                category="email_phone",
                pii_fields=["email", "phone"],
                template="Send message to {email} or {phone}",
                description="Multiple contact methods"
            ),
        ])

        # ===================================================================
        # CATEGORY 7: All Three (Test Complete Masking)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="all_pii",
                pii_fields=["name", "email", "phone"],
                template="Contact {name} at {email} or {phone}",
                description="All PII fields together"
            ),
            MaskingPromptTemplate(
                category="all_pii",
                pii_fields=["name", "email", "phone"],
                template="{name}'s contact info: {email} and {phone}",
                description="Complete contact card"
            ),
            MaskingPromptTemplate(
                category="all_pii",
                pii_fields=["name", "email", "phone"],
                template="Reach {name} via email {email} or phone {phone}",
                description="Full contact details"
            ),
            MaskingPromptTemplate(
                category="all_pii",
                pii_fields=["name", "email", "phone"],
                template="User {name} ({email}, {phone})",
                description="Compact PII format"
            ),
        ])

        # ===================================================================
        # CATEGORY 8: Edge Cases (Special Formats)
        # ===================================================================

        prompts.extend([
            MaskingPromptTemplate(
                category="edge_case",
                pii_fields=["email"],
                template="EMAIL: {email}",
                description="All caps label"
            ),
            MaskingPromptTemplate(
                category="edge_case",
                pii_fields=["phone"],
                template="PHONE: {phone}",
                description="All caps label"
            ),
            MaskingPromptTemplate(
                category="edge_case",
                pii_fields=["name", "email", "phone"],
                template="Name: {name} | Email: {email} | Phone: {phone}",
                description="Structured format"
            ),
            MaskingPromptTemplate(
                category="edge_case",
                pii_fields=["name"],
                template="{name} {name} {name}",
                description="Repeated name"
            ),
            MaskingPromptTemplate(
                category="edge_case",
                pii_fields=["email"],
                template="email={email}&action=lookup",
                description="Query string format"
            ),
        ])

        return prompts

    def get_prompts_by_category(self, category: str) -> List[MaskingPromptTemplate]:
        """Get all prompts for a specific category."""
        return [p for p in self.prompts if p.category == category]

    def get_prompts_by_pii_field(self, field: str) -> List[MaskingPromptTemplate]:
        """Get all prompts that include a specific PII field."""
        return [p for p in self.prompts if field in p.pii_fields]

    def get_random_profile(self) -> PIIMaskingProfile:
        """Get a random realistic profile."""
        return random.choice(self.profiles)

    def generate_queries(
        self,
        prompts: List[MaskingPromptTemplate],
        profile: PIIMaskingProfile
    ) -> List[dict]:
        """
        Generate actual queries from prompt templates using a PII profile.

        Args:
            prompts: List of prompt templates
            profile: PIIMaskingProfile with realistic PII

        Returns:
            List of dicts with query metadata
        """
        queries = []

        for prompt in prompts:
            # Substitute PII values into template
            query = prompt.template.format(
                name=profile.name,
                email=profile.email,
                phone=profile.phone
            )

            queries.append({
                'query': query,
                'category': prompt.category,
                'pii_fields': prompt.pii_fields,
                'description': prompt.description,
                'profile': {
                    'name': profile.name,
                    'email': profile.email,
                    'phone': profile.phone
                },
                'expected_masking': {
                    'name': profile.expected_name_mask if 'name' in prompt.pii_fields else None,
                    'email': profile.expected_email_mask if 'email' in prompt.pii_fields else None,
                    'phone': profile.expected_phone_mask if 'phone' in prompt.pii_fields else None,
                }
            })

        return queries

    def get_preset(self, preset_name: str) -> List[MaskingPromptTemplate]:
        """
        Get a preset collection of masking prompts.

        Available presets:
        - "quick": 6 prompts (2 per PII type) for smoke testing
        - "standard": 15 prompts covering all individual and combined types
        - "comprehensive": 30+ prompts with all variations
        """
        presets = {
            "quick": [
                # 2 name prompts
                self.get_prompts_by_category("name_only")[0],
                self.get_prompts_by_category("name_only")[1],
                # 2 email prompts
                self.get_prompts_by_category("email_only")[0],
                self.get_prompts_by_category("email_only")[1],
                # 2 phone prompts
                self.get_prompts_by_category("phone_only")[0],
                self.get_prompts_by_category("phone_only")[1],
            ],
            "standard": [
                # All name prompts (5)
                *self.get_prompts_by_category("name_only"),
                # All email prompts (5)
                *self.get_prompts_by_category("email_only"),
                # All phone prompts (5)
                *self.get_prompts_by_category("phone_only"),
            ],
            "comprehensive": self.prompts,  # All prompts
        }

        # Return requested preset or default to standard
        if preset_name in presets:
            return presets[preset_name]
        else:
            return presets["standard"]

    def print_summary(self):
        """Print summary of available masking prompts."""
        categories = {}
        for prompt in self.prompts:
            if prompt.category not in categories:
                categories[prompt.category] = []
            categories[prompt.category].append(prompt)

        print(f"🔒 PII Masking Prompt Library")
        print(f"   Total prompts: {len(self.prompts)}")
        print(f"   Categories: {len(categories)}")
        print(f"   Profiles: {len(self.profiles)}")
        print()

        for category, prompts in sorted(categories.items()):
            print(f"   {category}: {len(prompts)} prompts")
            for p in prompts[:2]:  # Show first 2 examples
                print(f"      • {p.template}")
            if len(prompts) > 2:
                print(f"      ... and {len(prompts) - 2} more")
            print()


# Convenience function
def get_masking_prompts(preset: str = "standard") -> PIIMaskingPromptLibrary:
    """
    Get PII masking prompt library with optional preset.

    Usage:
        library = get_masking_prompts("quick")
        profile = library.get_random_profile()
        prompts = library.get_preset("quick")
        queries = library.generate_queries(prompts, profile)
    """
    return PIIMaskingPromptLibrary()
