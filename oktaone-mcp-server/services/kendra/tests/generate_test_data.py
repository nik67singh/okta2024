"""
Script to generate sample test data files.
Run this script to create the Excel test files used in unit tests.
"""
import os
import sys

# Ensure pandas and openpyxl are available
try:
    import pandas as pd
except ImportError:
    print("Please install pandas: pip install pandas openpyxl")
    sys.exit(1)

def create_sample_pricing_excel():
    """Create a sample pricing Excel file."""
    data = {
        'Product': [
            'Auth0 Basic', 
            'Auth0 Professional', 
            'Auth0 Enterprise', 
            'Okta Starter', 
            'Okta Business', 
            'Okta Enterprise'
        ],
        'Monthly Price': ['$23', '$240', 'Custom', '$2', '$4', '$8'],
        'MAU Included': ['7,500', '1,000', 'Unlimited', '15,000', '15,000', '15,000'],
        'SSO': ['✔️', '✔️', '✔️', '✔️', '✔️', '✔️'],
        'MFA': ['❌', '✔️', '✔️', '❌', '✔️', '✔️'],
        'Custom Domains': ['❌', '✔️', '✔️', '❌', '❌', '✔️'],
        'Enterprise Connections': ['❌', '1', 'Unlimited', '❌', '1', 'Unlimited'],
        'Support Level': ['Community', 'Standard', 'Premium', 'Community', 'Standard', 'Premium']
    }
    
    df = pd.DataFrame(data)
    output_path = os.path.join(os.path.dirname(__file__), 'test_data', 'sample_pricing.xlsx')
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_excel(output_path, index=False, engine='openpyxl')
    print(f"Created: {output_path}")
    return output_path


def create_feature_matrix_excel():
    """Create a sample feature matrix Excel file."""
    data = {
        'Feature Category': [
            'Authentication', 'Authentication', 'Authentication',
            'Security', 'Security', 'Security',
            'Integration', 'Integration',
            'Support', 'Support'
        ],
        'Feature Name': [
            'Single Sign-On (SSO)', 'Social Login', 'Passwordless Auth',
            'Multi-Factor Auth (MFA)', 'Adaptive MFA', 'Breached Password Detection',
            'API Access', 'Custom Integrations',
            'Email Support', '24/7 Phone Support'
        ],
        'Auth0 Basic': ['✔️', '✔️', '❌', '❌', '❌', '❌', 'Limited', '❌', '✔️', '❌'],
        'Auth0 Professional': ['✔️', '✔️', '✔️', '✔️', '❌', '✔️', 'Full', '✔️', '✔️', '❌'],
        'Auth0 Enterprise': ['✔️', '✔️', '✔️', '✔️', '✔️', '✔️', 'Full', '✔️', '✔️', '✔️'],
        'Okta Workforce': ['✔️', '❌', '✔️', '✔️', '✔️', '✔️', 'Full', '✔️', '✔️', '✔️'],
        'Okta Customer Identity': ['✔️', '✔️', '✔️', '✔️', '✔️', '✔️', 'Full', '✔️', '✔️', '✔️']
    }
    
    df = pd.DataFrame(data)
    output_path = os.path.join(os.path.dirname(__file__), 'test_data', 'feature_matrix.xlsx')
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_excel(output_path, index=False, engine='openpyxl')
    print(f"Created: {output_path}")
    return output_path


def create_sample_csv():
    """Create a sample CSV file for testing."""
    csv_content = """Feature,Auth0 Basic,Auth0 Pro,Okta Starter,Okta Business
Universal Login,✔️,✔️,✔️,✔️
Social Connections,5,Unlimited,3,Unlimited
MFA,❌,✔️,❌,✔️
Passwordless,❌,✔️,❌,✔️
Custom Branding,❌,✔️,✔️,✔️
API Access,Limited,Full,Limited,Full
Max Users,1000,10000,5000,Unlimited
"""
    output_path = os.path.join(os.path.dirname(__file__), 'test_data', 'features.csv')
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(csv_content)
    print(f"Created: {output_path}")
    return output_path


if __name__ == '__main__':
    print("Generating sample test data files...")
    create_sample_pricing_excel()
    create_feature_matrix_excel()
    create_sample_csv()
    print("Done!")
