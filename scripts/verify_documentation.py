#!/usr/bin/env python3
"""
Verify Hajar Heritage Surveyor documentation consistency.
Checks that all references to site counts, categories, and countries match the database.
"""

import os
import re
import json
import sys
from pathlib import Path

# Import the database
sys.path.insert(0, str(Path(__file__).parent.parent))
try:
    from training_sites_database import SITES, CATEGORY_NAMES
except ImportError as e:
    print(f"❌ Cannot import training_sites_database: {e}")
    sys.exit(1)

def get_database_stats():
    """Calculate statistics from the live database."""
    total_sites = len(SITES)
    
    # Count by category
    category_counts = {}
    for site in SITES:
        cat = site[2]
        category_counts[cat] = category_counts.get(cat, 0) + 1
    
    # Count by country
    country_counts = {}
    for site in SITES:
        country = site[5]
        country_counts[country] = country_counts.get(country, 0) + 1
    
    # Count by accuracy
    accuracy_counts = {}
    for site in SITES:
        accuracy = site[6]
        accuracy_counts[accuracy] = accuracy_counts.get(accuracy, 0) + 1
    
    return {
        "total_sites": total_sites,
        "category_counts": category_counts,
        "country_counts": country_counts,
        "accuracy_counts": accuracy_counts,
        "unique_countries": len(country_counts),
        "unique_categories": len(category_counts),
    }

def check_file(filepath, stats):
    """Check a file for consistency with database stats."""
    issues = []
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        return [f"Cannot read file: {e}"]
    
    # Check for site count patterns
    count_patterns = [
        r'(\d+)\s+sites?',
        r'Total Sites:\s*(\d+)',
        r'total_sites:\s*(\d+)',
        r'contains\s+(\d+)\s+sites',
    ]
    
    for pattern in count_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            try:
                found_count = int(match)
                if found_count != stats["total_sites"]:
                    issues.append(f"Site count mismatch: Found {found_count}, expected {stats['total_sites']}")
            except ValueError:
                pass
    
    # Check for country count patterns
    country_patterns = [
        r'(\d+)\s+countries?',
        r'across\s+(\d+)\s+countries',
    ]
    
    for pattern in country_patterns:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            try:
                found_count = int(match)
                if found_count != stats["unique_countries"]:
                    issues.append(f"Country count mismatch: Found {found_count}, expected {stats['unique_countries']}")
            except ValueError:
                pass
    
    return issues

def check_config_yaml(stats):
    """Check config.yaml specifically."""
    issues = []
    config_path = Path(__file__).parent.parent / "config.yaml"
    
    if not config_path.exists():
        return ["config.yaml not found"]
    
    try:
        import yaml
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        
        # Check total_sites in config
        config_sites = config.get("training_data", {}).get("total_sites")
        if config_sites is not None and config_sites != stats["total_sites"]:
            issues.append(f"config.yaml total_sites mismatch: {config_sites} vs {stats['total_sites']}")
        
        # Check countries list
        config_countries = config.get("training_data", {}).get("countries", [])
        if config_countries:
            db_countries = sorted(stats["country_counts"].keys())
            config_countries_sorted = sorted(config_countries)
            if config_countries_sorted != db_countries:
                issues.append(f"config.yaml countries list doesn't match database")
        
    except ImportError:
        issues.append("PyYAML not installed, skipping config.yaml check")
    except Exception as e:
        issues.append(f"Error reading config.yaml: {e}")
    
    return issues

def check_stats_json(stats):
    """Verify training_sites_stats.json matches database."""
    issues = []
    stats_path = Path(__file__).parent.parent / "training_sites_stats.json"
    
    if not stats_path.exists():
        return ["training_sites_stats.json not found"]
    
    try:
        with open(stats_path, 'r') as f:
            saved_stats = json.load(f)
        
        if saved_stats.get("total_sites") != stats["total_sites"]:
            issues.append(f"stats.json total_sites mismatch: {saved_stats.get('total_sites')} vs {stats['total_sites']}")
        
        # Check category counts
        saved_cats = saved_stats.get("category_counts", {})
        db_cats = {CATEGORY_NAMES.get(k, f"unknown_{k}"): v for k, v in stats["category_counts"].items()}
        
        if saved_cats != db_cats:
            issues.append("stats.json category_counts don't match database")
        
        # Check country counts
        saved_countries = saved_stats.get("country_counts", {})
        if saved_countries != stats["country_counts"]:
            issues.append("stats.json country_counts don't match database")
            
    except Exception as e:
        issues.append(f"Error reading stats.json: {e}")
    
    return issues

def main():
    print("🔍 Hajar Heritage Surveyor Documentation Verification")
    print("=" * 60)
    
    # Get database stats
    stats = get_database_stats()
    print(f"\n📊 Database Statistics:")
    print(f"  Total sites: {stats['total_sites']}")
    print(f"  Countries: {stats['unique_countries']}")
    print(f"  Categories: {stats['unique_categories']}")
    
    # Check stats.json
    print(f"\n📄 Checking training_sites_stats.json...")
    stats_issues = check_stats_json(stats)
    if stats_issues:
        for issue in stats_issues:
            print(f"  ❌ {issue}")
    else:
        print(f"  ✅ Stats file matches database")
    
    # Check config.yaml
    print(f"\n⚙️  Checking config.yaml...")
    config_issues = check_config_yaml(stats)
    if config_issues:
        for issue in config_issues:
            print(f"  ❌ {issue}")
    else:
        print(f"  ✅ Config file matches database")
    
    # Check documentation files
    print(f"\n📖 Checking documentation files...")
    doc_files = [
        "README.md",
        "OPENCLAW_RUNBOOK.md", 
        "RESEARCH_NOTES.md",
        "PROJECT_ASSESSMENT_2026-03-22.md",
    ]
    
    all_issues = []
    for doc_file in doc_files:
        filepath = Path(__file__).parent.parent / doc_file
        if filepath.exists():
            issues = check_file(filepath, stats)
            if issues:
                print(f"  ❌ {doc_file}:")
                for issue in issues:
                    print(f"     - {issue}")
                all_issues.extend(issues)
            else:
                print(f"  ✅ {doc_file}")
        else:
            print(f"  ⚠️  {doc_file}: File not found")
    
    # Check database header
    print(f"\n🗃️  Checking training_sites_database.py header...")
    db_path = Path(__file__).parent.parent / "training_sites_database.py"
    if db_path.exists():
        with open(db_path, 'r') as f:
            header = f.read(2000)
        
        # Check header for site count
        header_match = re.search(r'Total Sites:\s*(\d+)', header)
        if header_match:
            header_count = int(header_match.group(1))
            if header_count == stats["total_sites"]:
                print(f"  ✅ Database header matches: {header_count} sites")
            else:
                print(f"  ❌ Database header mismatch: {header_count} vs {stats['total_sites']}")
                all_issues.append(f"Database header has wrong count: {header_count}")
        else:
            print(f"  ⚠️  No 'Total Sites:' found in database header")
    else:
        print(f"  ❌ Database file not found")
    
    # Summary
    print(f"\n" + "=" * 60)
    print(f"📋 Verification Summary:")
    print(f"  Files checked: {len(doc_files) + 3}")
    print(f"  Issues found: {len(all_issues) + len(stats_issues) + len(config_issues)}")
    
    if all_issues or stats_issues or config_issues:
        print(f"\n❌ Documentation inconsistencies found:")
        for issue in all_issues + stats_issues + config_issues:
            print(f"  - {issue}")
        return 1
    else:
        print(f"\n✅ All documentation is consistent with database!")
        return 0

if __name__ == "__main__":
    sys.exit(main())