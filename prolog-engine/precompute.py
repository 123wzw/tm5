import os
import json
import redis
import threading
import time
from typing import List, Dict, Any, Callable, Optional
from dataclasses import dataclass, asdict
from dotenv import load_dotenv

load_dotenv()


@dataclass
class PrecomputeQuery:
    name: str
    description: str
    query_template: str
    params: List[str]
    ttl_seconds: int = 3600
    enabled: bool = True


class PrecomputeManager:
    def __init__(self, prolog_engine, rules_dir: str = "../rules"):
        self.engine = prolog_engine
        self.precompute_queries = self._load_precompute_config()
        self.redis_client = self._init_redis()
        self.lock = threading.Lock()
        self.precompute_thread = None
        self.stop_event = threading.Event()
        self.refresh_interval = 300

    def _init_redis(self):
        try:
            return redis.Redis(
                host=os.getenv("REDIS_HOST", "localhost"),
                port=int(os.getenv("REDIS_PORT", 6379)),
                password=os.getenv("REDIS_PASSWORD", ""),
                db=int(os.getenv("REDIS_DB", 0)),
            )
        except Exception as e:
            print(f"Redis connection failed: {e}")
            return None

    def _load_precompute_config(self) -> Dict[str, PrecomputeQuery]:
        config_file = os.path.join(os.path.dirname(__file__), "precompute_config.json")
        
        default_queries = [
            PrecomputeQuery(
                name="service_direct_dependency",
                description="检查服务 A 是否直接依赖服务 B",
                query_template='depends_on("{A}", "{B}", _).',
                params=["A", "B"],
                ttl_seconds=3600,
                enabled=True,
            ),
            PrecomputeQuery(
                name="service_transitive_dependency",
                description="检查服务 A 是否传递依赖服务 B",
                query_template='transitive_call("{A}", "{B}").',
                params=["A", "B"],
                ttl_seconds=1800,
                enabled=True,
            ),
            PrecomputeQuery(
                name="service_violations",
                description="获取特定服务的所有违规",
                query_template='get_service_violations("{Service}", Violations).',
                params=["Service"],
                ttl_seconds=600,
                enabled=True,
            ),
            PrecomputeQuery(
                name="violations_by_type",
                description="按类型获取违规",
                query_template='get_violations_by_type("{Type}", Violations).',
                params=["Type"],
                ttl_seconds=600,
                enabled=True,
            ),
            PrecomputeQuery(
                name="all_violations",
                description="获取所有违规",
                query_template='get_all_violations(Violations).',
                params=[],
                ttl_seconds=300,
                enabled=True,
            ),
            PrecomputeQuery(
                name="compliance_check",
                description="整体合规性检查",
                query_template='compliant_check(Result).',
                params=[],
                ttl_seconds=300,
                enabled=True,
            ),
            PrecomputeQuery(
                name="frontend_calls_database",
                description="检查前端直接调用数据库的违规",
                query_template='violation(front_end_calls_database(C, D)).',
                params=[],
                ttl_seconds=600,
                enabled=True,
            ),
            PrecomputeQuery(
                name="direct_microservice_calls",
                description="检查微服务直接调用（非消息队列）的违规",
                query_template='violation(direct_microservice_call(A, B, P)).',
                params=[],
                ttl_seconds=600,
                enabled=True,
            ),
        ]
        
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    queries = {}
                    for item in data:
                        q = PrecomputeQuery(**item)
                        queries[q.name] = q
                    return queries
            except Exception as e:
                print(f"Error loading precompute config: {e}")
        
        return {q.name: q for q in default_queries}

    def _get_cache_key(self, version: str, query_name: str, params: Dict[str, str]) -> str:
        import hashlib
        param_str = json.dumps(params, sort_keys=True)
        h = hashlib.sha256()
        h.write(f"{version}:{query_name}:{param_str}".encode('utf-8'))
        return f"precompute:{h.hexdigest()}"

    def precompute_query(self, query_name: str, params: Dict[str, str], version: str = None) -> Optional[Dict[str, Any]]:
        if query_name not in self.precompute_queries:
            return None
        
        query_config = self.precompute_queries[query_name]
        if not query_config.enabled:
            return None
        
        version = version or self.engine.get_current_version()
        cache_key = self._get_cache_key(version, query_name, params)
        
        if self.redis_client:
            try:
                cached = self.redis_client.get(cache_key)
                if cached:
                    return {
                        "name": query_name,
                        "params": params,
                        "results": json.loads(cached),
                        "version": version,
                        "cached": True,
                    }
            except Exception as e:
                print(f"Redis get error: {e}")
        
        query_str = query_config.query_template.format(**params)
        results = self.engine.query(query_str)
        
        response = {
            "name": query_name,
            "description": query_config.description,
            "query": query_str,
            "params": params,
            "results": results,
            "count": len(results),
            "version": version,
            "cached": False,
        }
        
        if self.redis_client and len(results) > 0:
            try:
                self.redis_client.setex(
                    cache_key,
                    query_config.ttl_seconds,
                    json.dumps(results)
                )
            except Exception as e:
                print(f"Redis set error: {e}")
        
        return response

    def precompute_common_patterns(self, services: List[str] = None, version: str = None) -> int:
        version = version or self.engine.get_current_version()
        
        common_services = services or [
            "order-service", "user-service", "payment-service",
            "api-gateway", "web-frontend", "mobile-app"
        ]
        
        violation_types = [
            "front_end_calls_database",
            "direct_microservice_call",
            "circular_dependency",
            "frontend_calls_non_gateway",
        ]
        
        count = 0
        
        result = self.precompute_query("all_violations", {}, version)
        if result:
            count += 1
        
        result = self.precompute_query("compliance_check", {}, version)
        if result:
            count += 1
        
        for vtype in violation_types:
            result = self.precompute_query("violations_by_type", {"Type": vtype}, version)
            if result:
                count += 1
        
        for svc in common_services:
            result = self.precompute_query("service_violations", {"Service": svc}, version)
            if result:
                count += 1
        
        for i, a in enumerate(common_services):
            for b in common_services[i+1:]:
                result = self.precompute_query(
                    "service_direct_dependency",
                    {"A": a, "B": b},
                    version
                )
                if result:
                    count += 1
                
                result = self.precompute_query(
                    "service_transitive_dependency",
                    {"A": a, "B": b},
                    version
                )
                if result:
                    count += 1
        
        print(f"Precomputed {count} query patterns")
        return count

    def start_background_precompute(self, interval_seconds: int = 300):
        self.refresh_interval = interval_seconds
        self.stop_event.clear()
        self.precompute_thread = threading.Thread(target=self._background_loop, daemon=True)
        self.precompute_thread.start()
        print(f"Started background precompute with {interval_seconds}s interval")

    def stop_background_precompute(self):
        self.stop_event.set()
        if self.precompute_thread:
            self.precompute_thread.join()

    def _background_loop(self):
        while not self.stop_event.is_set():
            try:
                self.precompute_common_patterns()
            except Exception as e:
                print(f"Background precompute error: {e}")
            
            self.stop_event.wait(self.refresh_interval)

    def get_available_queries(self) -> List[Dict[str, Any]]:
        return [
            {
                "name": q.name,
                "description": q.description,
                "params": q.params,
                "ttl_seconds": q.ttl_seconds,
                "enabled": q.enabled,
            }
            for q in self.precompute_queries.values()
        ]

    def invalidate_cache(self, pattern: str = None):
        if not self.redis_client:
            return 0
        
        try:
            if pattern:
                keys = list(self.redis_client.scan_iter(match=f"precompute:{pattern}*"))
            else:
                keys = list(self.redis_client.scan_iter(match="precompute:*"))
            
            if keys:
                self.redis_client.delete(*keys)
            
            return len(keys)
        except Exception as e:
            print(f"Invalidate cache error: {e}")
            return 0
