-- Migration 006: Streamlit UI admin access control
--
-- Stores the list of users who can access the full admin view in the Streamlit UI.
-- All other authenticated users see only the simplified Query + RAG Chat tabs.
-- Managed via the Admin tab in the Streamlit UI itself.

CREATE TABLE IF NOT EXISTS streamlit_admins (
    id         serial      PRIMARY KEY,
    email      text        NOT NULL UNIQUE,
    granted_by text        NOT NULL DEFAULT 'bootstrap',
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Seed: Aviral is the initial admin
INSERT INTO streamlit_admins (email, granted_by)
VALUES ('aviral.shukla@okta.com', 'bootstrap')
ON CONFLICT DO NOTHING;
