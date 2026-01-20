"""
Test healing agent on all golden test cases
"""

import os
import json
from healing_agent import HealingAgent, FixStatus

def test_all_cases():
    agent = HealingAgent()
    results = []
    
    print("=" * 80)
    print("TESTING HEALING AGENT ON ALL GOLDEN CASES")
    print("=" * 80)
    
    # Find all test directories
    test_dirs = sorted([d for d in os.listdir("golden_tests") 
                       if os.path.isdir(f"golden_tests/{d}") and d.startswith("test_")])
    
    for test_dir_name in test_dirs:
        test_dir = f"golden_tests/{test_dir_name}"
        
        # Load metadata if exists
        metadata_path = f"{test_dir}/metadata.json"
        if os.path.exists(metadata_path):
            with open(metadata_path) as f:
                metadata = json.load(f)
        else:
            metadata = {"name": test_dir_name, "difficulty": "unknown", "bug_type": "unknown"}
        
        # Load buggy code
        buggy_path = f"{test_dir}/buggy.v"
        if not os.path.exists(buggy_path):
            print(f"⚠️  Skipping {test_dir_name}: No buggy.v found")
            continue
        
        with open(buggy_path) as f:
            buggy_code = f.read()
        
        print(f"\n{'='*80}")
        print(f"Test: {metadata['name']}")
        print('='*80)
        
        # Run healing agent
        result = agent.heal_code(buggy_code, max_iterations=5, verbose=True)
        
        success = result.status == FixStatus.SUCCESS
        results.append({
            "test": test_dir_name,
            "name": metadata['name'],
            "success": success,
            "iterations": result.iterations,
            "status": result.status.value
        })
    
    # Summary
    print("\n" + "=" * 80)
    print("FINAL SUMMARY")
    print("=" * 80)
    
    total = len(results)
    passed = len([r for r in results if r['success']])
    failed = total - passed
    
    print(f"\n✅ PASSED: {passed}/{total} ({100*passed//total if total > 0 else 0}%)")
    print(f"❌ FAILED: {failed}/{total}")
    
    print("\nDetailed Results:")
    for r in results:
        status_emoji = "✅" if r['success'] else "❌"
        print(f"{status_emoji} {r['name']}: {r['status']} ({r['iterations']} iterations)")
    
    # Save results
    with open("test_results.json", "w") as f:
        json.dump(results, f, indent=2)
    
    print("\n📊 Full results saved to: test_results.json")
    
    return passed, total

if __name__ == "__main__":
    passed, total = test_all_cases()
    
    # Exit code for CI/CD
    exit(0 if passed == total else 1)