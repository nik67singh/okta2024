"""
Pytest configuration and shared fixtures for Kendra MCP tests.
"""
import pytest
import os
import sys

# ============================================================================
# TEST ENVIRONMENT SETUP - Disable AWS calls for faster tests
# ============================================================================
# Set these BEFORE any app imports to prevent AWS SDK initialization
os.environ.setdefault('AUTH0_ENABLED', 'false')  # Skip Auth0/Secrets Manager
os.environ.setdefault('AWS_REGION', 'us-west-2')
os.environ.setdefault('KENDRA_INDEX_ID', 'test-index')
os.environ.setdefault('MAX_CONCURRENT_RAG_REQUESTS', '3')

# RDS env vars (used by rds_service.py fallback path in tests)
os.environ.setdefault('RDS_HOST', 'localhost')
os.environ.setdefault('RDS_PORT', '5432')
os.environ.setdefault('RDS_DB', 'test')
os.environ.setdefault('RDS_USER', 'test')
os.environ.setdefault('RDS_PASSWORD', 'test')

# Add app directory to path for imports
APP_DIR = os.path.join(os.path.dirname(__file__), '..', 'app')
sys.path.insert(0, APP_DIR)


@pytest.fixture
def sample_kendra_response():
    """Mock Kendra search response with Excel file reference."""
    return {
        'ResultItems': [
            {
                'Id': 'result-1',
                'Type': 'DOCUMENT',
                'DocumentId': 'doc-excel-1',
                'DocumentTitle': {'Text': 'Product Pricing Matrix.xlsx'},
                'DocumentExcerpt': {'Text': 'Pricing information for various products...'},
                'DocumentURI': 's3://test-bucket/documents/Product Pricing Matrix.xlsx',
                'ScoreAttributes': {'ScoreConfidence': 'HIGH'},
                'DocumentAttributes': [
                    {'Key': '_source_uri', 'Value': {'StringValue': 's3://test-bucket/documents/Product Pricing Matrix.xlsx'}}
                ]
            },
            {
                'Id': 'result-2',
                'Type': 'DOCUMENT',
                'DocumentId': 'doc-pdf-1',
                'DocumentTitle': {'Text': 'Product Overview.pdf'},
                'DocumentExcerpt': {'Text': 'This document provides an overview of our product lineup...'},
                'DocumentURI': 's3://test-bucket/documents/Product Overview.pdf',
                'ScoreAttributes': {'ScoreConfidence': 'MEDIUM'},
                'DocumentAttributes': []
            },
            {
                'Id': 'result-3',
                'Type': 'DOCUMENT',
                'DocumentId': 'doc-excel-2',
                'DocumentTitle': {'Text': 'Feature Comparison.csv'},
                'DocumentExcerpt': {'Text': 'Feature comparison across products...'},
                'DocumentURI': 's3://test-bucket/documents/Feature Comparison.csv',
                'ScoreAttributes': {'ScoreConfidence': 'HIGH'},
                'DocumentAttributes': [
                    {'Key': '_source_uri', 'Value': {'StringValue': 's3://test-bucket/documents/Feature Comparison.csv'}}
                ]
            }
        ],
        'TotalNumberOfResults': 3
    }


@pytest.fixture
def sample_excel_content():
    """Sample Excel content as bytes for testing."""
    import io
    import pandas as pd
    
    # Create a sample pricing DataFrame
    data = {
        'Product': ['Auth0 Basic', 'Auth0 Professional', 'Auth0 Enterprise', 'Okta Starter', 'Okta Business', 'Okta Enterprise'],
        'Monthly Price': ['$23', '$240', 'Custom', '$2', '$4', '$8'],
        'MAU Included': ['7,500', '1,000', 'Unlimited', '15,000', '15,000', '15,000'],
        'SSO': ['✔️', '✔️', '✔️', '✔️', '✔️', '✔️'],
        'MFA': ['❌', '✔️', '✔️', '❌', '✔️', '✔️'],
        'Custom Domains': ['❌', '✔️', '✔️', '❌', '❌', '✔️'],
        'Enterprise Connections': ['❌', '1', 'Unlimited', '❌', '1', 'Unlimited'],
        'Support': ['Community', 'Standard', 'Premium', 'Community', 'Standard', 'Premium']
    }
    df = pd.DataFrame(data)
    
    # Write to bytes buffer
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False, engine='openpyxl')
    buffer.seek(0)
    return buffer.getvalue()


@pytest.fixture
def sample_csv_content():
    """Sample CSV content as bytes for testing."""
    csv_data = """Feature,Auth0 Basic,Auth0 Pro,Okta Starter,Okta Business
Universal Login,✔️,✔️,✔️,✔️
Social Connections,5,Unlimited,3,Unlimited
MFA,❌,✔️,❌,✔️
Passwordless,❌,✔️,❌,✔️
Custom Branding,❌,✔️,✔️,✔️
API Access,Limited,Full,Limited,Full
"""
    return csv_data.encode('utf-8')


@pytest.fixture
def sample_feature_matrix_excel():
    """Sample feature matrix Excel with multi-row headers."""
    import io
    import pandas as pd
    
    # Create a feature matrix with checkmarks
    data = {
        'Feature Category': ['Authentication', 'Authentication', 'Security', 'Security', 'Integration'],
        'Feature Name': ['SSO', 'Social Login', 'MFA', 'Passwordless', 'API Access'],
        'Auth0 Basic': ['✔️', '✔️', '❌', '❌', 'Limited'],
        'Auth0 Professional': ['✔️', '✔️', '✔️', '✔️', 'Full'],
        'Okta Workforce': ['✔️', '❌', '✔️', '✔️', 'Full'],
        'Okta Customer Identity': ['✔️', '✔️', '✔️', '✔️', 'Full']
    }
    df = pd.DataFrame(data)
    
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False, engine='openpyxl')
    buffer.seek(0)
    return buffer.getvalue()
