"""dml_populate_skills

Revision ID: 202604020000
Revises: 202603300000
Create Date: 2026-04-02 18:16:14.039290

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '202604020000'
down_revision: Union[str, None] = '202603300000'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    schema_name = "cs_external"
    conn = op.get_bind()
    conn.execute(sa.text(f"""
    INSERT INTO {schema_name}.skill (skill_name, skill_description, skill_type, created_by, last_updated_by)
    VALUES 
    ('CS External Chat', 'Cybersecurity chatbot serves as an intelligent first line of defense, providing 24/7 automated assistance for technical troubleshooting and urgent incident triaging.', 'question', 'alembic_migration', 'alembic_migration'),
    ('CS External Agent', 'Autonomous security agent functions as a proactive orchestrator, capable of independently executing real-time actions—such as isolating compromised devices, rotating API keys, or updating firewall rules.', 'action', 'alembic_migration', 'alembic_migration');
    """))
    conn.execute(sa.text(f"""
    INSERT INTO {schema_name}.skill_category (category_name, category_description, created_by, last_updated_by)
    VALUES 
    ('VPN', 'A secure, encrypted tunnel that masks your IP address and protects your data from interception when using public or untrusted networks.', 'alembic_migration', 'alembic_migration'),
    ('SSO', 'A centralized authentication service that allows users to log in once with a single set of credentials to access multiple independent software systems.', 'alembic_migration', 'alembic_migration'),
    ('MFA', 'A multi-layered security protocol that requires users to provide two or more verification factors—such as a biometrics or a timed code—to gain account access.', 'alembic_migration', 'alembic_migration'),
    ('Phishing Awareness', 'The practice of identifying and avoiding fraudulent communications designed to trick users into revealing sensitive data or installing malware.', 'alembic_migration', 'alembic_migration'),
    ('Endpoint Security', 'The process of protecting individual devices like laptops and smartphones from malicious threats to prevent them from becoming entry points into a network.', 'alembic_migration', 'alembic_migration'),
    ('Zero Trust Architecture', 'A strategic security model based on the principle of "never trust, always verify," requiring continuous authentication for every access request.', 'alembic_migration', 'alembic_migration'),
    ('Ransomware Protection', 'A combination of backup strategies and real-time monitoring tools designed to prevent hackers from encrypting your files and demanding payment.', 'alembic_migration', 'alembic_migration'),
    ('Incident Response', 'A structured approach and set of procedures used by an organization to identify, contain, and eliminate cyberattacks as they occur.', 'alembic_migration', 'alembic_migration'),
    ('Password Management', 'The use of specialized software to generate, store, and protect complex, unique passwords for every digital account a user maintains.', 'alembic_migration', 'alembic_migration'),
    ('Data Encryption', 'The method of converting sensitive information into unreadable ciphertext that can only be unlocked with the correct decryption key.', 'alembic_migration', 'alembic_migration');
    """))


def downgrade() -> None:
    # DML migrations (data changes) typically cannot be reversed meaningfully.
    pass
