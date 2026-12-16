"""
Performance test for Excel search functionality.
Simulates realistic workloads to measure optimization impact.
"""
import os
import sys
import time
import io
import random
import string

# Add app directory to path for imports
APP_DIR = os.path.join(os.path.dirname(__file__), '..', 'app')
sys.path.insert(0, APP_DIR)

import pandas as pd
from utils.excel_search import ExcelSearchService


def generate_large_excel(num_rows: int, num_cols: int = 10) -> bytes:
    """Generate a large Excel file for testing."""
    # Generate random data
    data = {}
    
    # Create column headers
    headers = ['Product Name', 'Category', 'Price', 'Description', 'Feature 1', 
               'Feature 2', 'Feature 3', 'Status', 'Region', 'Notes'][:num_cols]
    
    # Sample words for realistic content
    products = ['Auth0', 'Okta', 'Azure AD', 'OneLogin', 'Ping Identity', 'ForgeRock',
                'CyberArk', 'SailPoint', 'Saviynt', 'IBM Security']
    categories = ['Professional', 'Enterprise', 'Basic', 'Premium', 'Standard', 'Ultimate']
    features = ['SSO', 'MFA', 'RBAC', 'SCIM', 'SAML', 'OAuth', 'OpenID', 'LDAP', 
                'API Access', 'Audit Logs', 'Custom Domains', 'B2B', 'B2C']
    statuses = ['Active', 'Beta', 'Deprecated', 'Preview', 'GA']
    regions = ['US', 'EU', 'APAC', 'Global', 'US-Gov']
    
    for i, header in enumerate(headers):
        col_data = []
        for row_idx in range(num_rows):
            if header == 'Product Name':
                col_data.append(f"{random.choice(products)} {random.choice(categories)}")
            elif header == 'Category':
                col_data.append(random.choice(categories))
            elif header == 'Price':
                col_data.append(f"${random.randint(10, 10000)}/month")
            elif header == 'Description':
                col_data.append(f"Enterprise {random.choice(features)} solution with {random.choice(features)} support")
            elif 'Feature' in header:
                col_data.append(random.choice(features))
            elif header == 'Status':
                col_data.append(random.choice(statuses))
            elif header == 'Region':
                col_data.append(random.choice(regions))
            else:
                col_data.append(f"Note {row_idx}: {random.choice(features)} enabled")
        data[header] = col_data
    
    df = pd.DataFrame(data)
    buffer = io.BytesIO()
    df.to_excel(buffer, index=False)
    return buffer.getvalue()


def run_performance_test():
    """Run comprehensive performance tests."""
    print("=" * 60)
    print("Excel Search Performance Test")
    print("=" * 60)
    
    # Test queries
    test_queries = [
        "What is the price of Auth0 Professional?",
        "Show me SSO features for enterprise products",
        "MFA support in Okta",
        "Compare B2B and B2C offerings",
        "SAML integration with custom domains",
        "API Access audit logs enterprise",
    ]
    
    # Test different file sizes
    file_sizes = [
        (100, "Small (100 rows)"),
        (500, "Medium (500 rows)"),
        (1000, "Large (1000 rows)"),
        (2000, "Very Large (2000 rows)"),
    ]
    
    results = []
    
    for num_rows, size_label in file_sizes:
        print(f"\n{'='*60}")
        print(f"Testing {size_label}")
        print("=" * 60)
        
        # Generate test file
        print(f"Generating {num_rows}-row Excel file...", end=" ")
        start = time.time()
        excel_content = generate_large_excel(num_rows)
        gen_time = time.time() - start
        print(f"Done ({gen_time:.3f}s, {len(excel_content)/1024:.1f} KB)")
        
        # Parse file
        print("Parsing Excel file...", end=" ")
        start = time.time()
        headers, rows, error = ExcelSearchService.parse_excel_content(excel_content, 'test.xlsx')
        parse_time = time.time() - start
        print(f"Done ({parse_time:.3f}s)")
        
        if error:
            print(f"ERROR: {error}")
            continue
        
        # Run search for each query
        search_times = []
        for query in test_queries:
            start = time.time()
            result = ExcelSearchService.search_excel(
                headers=headers,
                rows=rows,
                query=query,
                max_rows=25,
                include_context=True
            )
            elapsed = time.time() - start
            search_times.append(elapsed)
            print(f"  Query: '{query[:40]}...' -> {result['matched_rows']} matches in {elapsed:.3f}s")
        
        avg_search = sum(search_times) / len(search_times)
        max_search = max(search_times)
        min_search = min(search_times)
        
        print(f"\nSummary for {size_label}:")
        print(f"  Parse time: {parse_time:.3f}s")
        print(f"  Avg search: {avg_search:.3f}s")
        print(f"  Min search: {min_search:.3f}s")
        print(f"  Max search: {max_search:.3f}s")
        print(f"  Total (parse + 6 queries): {parse_time + sum(search_times):.3f}s")
        
        results.append({
            'size': size_label,
            'rows': num_rows,
            'parse_time': parse_time,
            'avg_search': avg_search,
            'max_search': max_search,
            'total_time': parse_time + sum(search_times)
        })
    
    # Summary
    print("\n" + "=" * 60)
    print("OVERALL SUMMARY")
    print("=" * 60)
    print(f"{'Size':<25} {'Parse':<10} {'Avg Search':<12} {'Total':<10}")
    print("-" * 60)
    for r in results:
        print(f"{r['size']:<25} {r['parse_time']:.3f}s     {r['avg_search']:.3f}s       {r['total_time']:.3f}s")
    
    # Performance target check
    print("\n" + "=" * 60)
    print("PERFORMANCE CHECK")
    print("=" * 60)
    target_search_time = 2.0  # Target: under 2 seconds per search
    
    all_passed = True
    for r in results:
        status = "✓ PASS" if r['max_search'] < target_search_time else "✗ FAIL"
        if r['max_search'] >= target_search_time:
            all_passed = False
        print(f"{r['size']}: Max search {r['max_search']:.3f}s (target: <{target_search_time}s) {status}")
    
    if all_passed:
        print("\n🎉 All performance targets met!")
    else:
        print("\n⚠️  Some performance targets not met. Consider further optimization.")
    
    return results


def test_with_real_files():
    """Test with actual files in test_data directory."""
    print("\n" + "=" * 60)
    print("Testing with REAL files from test_data/")
    print("=" * 60)
    
    test_data_dir = os.path.join(os.path.dirname(__file__), 'test_data')
    
    test_queries = [
        "What features are available?",
        "SSO support",
        "MFA authentication",
    ]
    
    for filename in os.listdir(test_data_dir):
        if filename.endswith(('.xlsx', '.csv')):
            filepath = os.path.join(test_data_dir, filename)
            print(f"\nFile: {filename}")
            
            with open(filepath, 'rb') as f:
                content = f.read()
            
            # Parse
            start = time.time()
            headers, rows, error = ExcelSearchService.parse_excel_content(content, filename)
            parse_time = time.time() - start
            
            if error:
                print(f"  ERROR: {error}")
                continue
            
            print(f"  Rows: {len(rows)}, Columns: {len(headers)}, Parse: {parse_time:.3f}s")
            
            # Search
            for query in test_queries:
                start = time.time()
                result = ExcelSearchService.search_excel(headers, rows, query, max_rows=25)
                elapsed = time.time() - start
                print(f"  '{query}': {result['matched_rows']} matches in {elapsed:.3f}s")


if __name__ == '__main__':
    # Run real file tests first
    test_with_real_files()
    
    # Run synthetic performance tests
    run_performance_test()
