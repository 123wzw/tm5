import requests
import json
import sys

GATEWAY_URL = "http://localhost:8080/api/v1"
PROLOG_URL = "http://localhost:5000"

def test_health():
    print("=" * 50)
    print("Test 1: Health Check")
    try:
        response = requests.get(f"{GATEWAY_URL}/health")
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return True
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_load_facts():
    print("\n" + "=" * 50)
    print("Test 2: Load Facts")
    
    mock_facts = [
        'service("order-service", "microservice", "backend").',
        'service("user-service", "microservice", "backend").',
        'service("web-frontend", "frontend", "frontend").',
        'service("OrderDB", "database", "database").',
        'layer("order-service", "backend").',
        'layer("user-service", "backend").',
        'layer("web-frontend", "frontend").',
        'layer("OrderDB", "database").',
        'calls("web-frontend", "order-service", "http").',
        'calls("order-service", "user-service", "http").',
        'calls("web-frontend", "OrderDB", "jdbc").',
    ]
    
    try:
        response = requests.post(
            f"{GATEWAY_URL}/facts/load",
            json={"facts": mock_facts}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_query_violations():
    print("\n" + "=" * 50)
    print("Test 3: Query Violations")
    
    query = "violation(V)."
    
    try:
        response = requests.post(
            f"{GATEWAY_URL}/query",
            json={"query": query, "version": "v1"}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_compliance_check():
    print("\n" + "=" * 50)
    print("Test 4: Compliance Check")
    
    try:
        response = requests.get(f"{GATEWAY_URL}/compliance?version=v1")
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_transitive_call():
    print("\n" + "=" * 50)
    print("Test 5: Transitive Call Query (Recursion)")
    
    query = "transitive_call(A, B)."
    
    try:
        response = requests.post(
            f"{GATEWAY_URL}/query",
            json={"query": query, "version": "v1"}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_cache():
    print("\n" + "=" * 50)
    print("Test 6: Cache Test (same query twice)")
    
    query = "violation(V)."
    
    try:
        print("First request (should not be cached):")
        response1 = requests.post(
            f"{GATEWAY_URL}/query",
            json={"query": query, "version": "v1"}
        )
        print(f"  Cached: {response1.json().get('cached')}")
        
        print("Second request (should be cached):")
        response2 = requests.post(
            f"{GATEWAY_URL}/query",
            json={"query": query, "version": "v1"}
        )
        print(f"  Cached: {response2.json().get('cached')}")
        
        return True
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_clear_cache():
    print("\n" + "=" * 50)
    print("Test 7: Clear Cache")
    
    try:
        response = requests.post(f"{GATEWAY_URL}/cache/clear")
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_hard_restart():
    print("\n" + "=" * 50)
    print("Test 8: Hard Restart Prolog Engine")
    
    try:
        response = requests.post(
            f"{GATEWAY_URL}/engine/restart",
            json={"version": "v1"}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_reload_with_hard_restart():
    print("\n" + "=" * 50)
    print("Test 9: Reload Rules with Hard Restart")
    
    try:
        response = requests.post(
            f"{GATEWAY_URL}/rules/reload",
            json={"version": "v1", "hard_restart": True}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_precompute_queries():
    print("\n" + "=" * 50)
    print("Test 10: List Precompute Queries")
    
    try:
        response = requests.get(f"{PROLOG_URL}/precompute/queries")
        print(f"Status: {response.status_code}")
        data = response.json()
        print(f"Available queries: {len(data.get('queries', []))}")
        for q in data.get('queries', []):
            print(f"  - {q['name']}: {q['description']}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_precompute_run():
    print("\n" + "=" * 50)
    print("Test 11: Run Precompute Query")
    
    try:
        response = requests.post(
            f"{PROLOG_URL}/precompute/run",
            json={
                "name": "service_violations",
                "params": {"Service": "order-service"},
                "version": "v1"
            }
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_precompute_warmup():
    print("\n" + "=" * 50)
    print("Test 12: Precompute Warmup")
    
    try:
        response = requests.post(
            f"{PROLOG_URL}/precompute/warmup",
            json={"version": "v1"}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_timeseries_event():
    print("\n" + "=" * 50)
    print("Test 13: Add Time Series Event")
    
    try:
        response = requests.post(
            f"{PROLOG_URL}/timeseries/violation",
            json={
                "violation_type": "direct_microservice_call",
                "details": {
                    "caller": "order-service",
                    "callee": "user-service",
                    "protocol": "http"
                }
            }
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_within_query():
    print("\n" + "=" * 50)
    print("Test 14: Time Window Query (within)")
    
    try:
        response = requests.post(
            f"{PROLOG_URL}/timeseries/within",
            json={
                "window": "7d",
                "goal": 'violation_type("direct_microservice_call")'
            }
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_semver_version():
    print("\n" + "=" * 50)
    print("Test 15: SemVer Version Validation")
    
    RULE_MANAGER_URL = "http://localhost:5001"
    
    try:
        response = requests.post(
            f"{RULE_MANAGER_URL}/rules/version/validate",
            json={"version": "v2.1.0"}
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200 and response.json().get("valid")
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_patch_operation():
    print("\n" + "=" * 50)
    print("Test 16: Apply Incremental Patch")
    
    RULE_MANAGER_URL = "http://localhost:5001"
    
    try:
        response = requests.post(
            f"{RULE_MANAGER_URL}/rules/patch",
            json={
                "base_version": "v2.0.0",
                "bump_type": "patch",
                "description": "Update threshold for direct call check",
                "operations": [
                    {
                        "type": "update",
                        "rule_name": "violation",
                        "content": '''% 规则2: 微服务之间必须通过消息队列通信（更新）
violation(direct_microservice_call(Caller, Callee, Protocol)) :-
    calls(Caller, Callee, Protocol),
    service(Caller, "microservice", _),
    service(Callee, "microservice", _),
    Protocol \= "amqp",
    Protocol \= "grpc".'''
                    }
                ]
            }
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 201
    except Exception as e:
        print(f"Failed: {e}")
        return False

def test_version_diff():
    print("\n" + "=" * 50)
    print("Test 17: Version Diff")
    
    RULE_MANAGER_URL = "http://localhost:5001"
    
    try:
        response = requests.post(
            f"{RULE_MANAGER_URL}/rules/diff",
            json={
                "version1": "v1",
                "version2": "v2.0.0"
            }
        )
        print(f"Status: {response.status_code}")
        print(f"Response: {json.dumps(response.json(), indent=2)}")
        return response.status_code == 200
    except Exception as e:
        print(f"Failed: {e}")
        return False

def main():
    print("Rule Engine System Test Suite (with Optimizations)")
    print("=" * 50)
    
    tests = [
        test_health,
        test_load_facts,
        test_query_violations,
        test_compliance_check,
        test_transitive_call,
        test_cache,
        test_clear_cache,
        test_hard_restart,
        test_reload_with_hard_restart,
        test_precompute_queries,
        test_precompute_run,
        test_precompute_warmup,
        test_timeseries_event,
        test_within_query,
        test_semver_version,
        test_patch_operation,
        test_version_diff,
    ]
    
    passed = 0
    failed = 0
    
    for test in tests:
        if test():
            passed += 1
        else:
            failed += 1
    
    print("\n" + "=" * 50)
    print(f"Test Results: {passed} passed, {failed} failed")
    print("=" * 50)
    
    return failed == 0

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
