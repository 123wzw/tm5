import os
import json
import time
import redis
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()


class TimeSeriesManager:
    def __init__(self):
        self.redis_client = self._init_redis()
        self.prefix = "ts:"

    def _init_redis(self):
        try:
            return redis.Redis(
                host=os.getenv("REDIS_HOST", "localhost"),
                port=int(os.getenv("REDIS_PORT", 6379)),
                password=os.getenv("REDIS_PASSWORD", ""),
                db=int(os.getenv("REDIS_DB", 0)),
            )
        except Exception as e:
            print(f"Redis connection failed for timeseries: {e}")
            return None

    def _get_key(self, event_type: str) -> str:
        return f"{self.prefix}{event_type}"

    def add_event(self, event_type: str, event_data: Dict[str, Any], timestamp: float = None) -> bool:
        if not self.redis_client:
            return False
        
        if timestamp is None:
            timestamp = time.time()
        
        key = self._get_key(event_type)
        value = json.dumps(event_data)
        
        try:
            self.redis_client.zadd(key, {value: timestamp})
            return True
        except Exception as e:
            print(f"Add event error: {e}")
            return False

    def add_violation_event(self, violation_type: str, details: Dict[str, Any]) -> bool:
        event_data = {
            "type": "violation",
            "violation_type": violation_type,
            "details": details,
            "timestamp": datetime.now().isoformat()
        }
        return self.add_event("violation", event_data)

    def add_call_event(self, caller: str, callee: str, protocol: str) -> bool:
        event_data = {
            "type": "call",
            "caller": caller,
            "callee": callee,
            "protocol": protocol,
            "timestamp": datetime.now().isoformat()
        }
        return self.add_event("call", event_data)

    def add_dependency_event(self, from_service: str, to_service: str, dep_type: str) -> bool:
        event_data = {
            "type": "dependency",
            "from": from_service,
            "to": to_service,
            "dependency_type": dep_type,
            "timestamp": datetime.now().isoformat()
        }
        return self.add_event("dependency", event_data)

    def get_events_within(self, event_type: str, window_seconds: int) -> List[Dict[str, Any]]:
        if not self.redis_client:
            return []
        
        key = self._get_key(event_type)
        now = time.time()
        cutoff = now - window_seconds
        
        try:
            results = self.redis_client.zrangebyscore(
                key,
                min=cutoff,
                max=now,
                withscores=True
            )
            
            events = []
            for value_str, score in results:
                try:
                    event = json.loads(value_str)
                    event["_timestamp"] = score
                    events.append(event)
                except Exception:
                    pass
            
            return events
        except Exception as e:
            print(f"Get events error: {e}")
            return []

    def count_events_within(self, event_type: str, window_seconds: int) -> int:
        return len(self.get_events_within(event_type, window_seconds))

    def has_event_within(self, event_type: str, window_seconds: int, 
                         filter_func: Callable[[Dict[str, Any]], bool] = None) -> bool:
        events = self.get_events_within(event_type, window_seconds)
        if filter_func is None:
            return len(events) > 0
        return any(filter_func(e) for e in events)

    def clear_old_events(self, event_type: str, max_age_seconds: int = 86400 * 30) -> int:
        if not self.redis_client:
            return 0
        
        key = self._get_key(event_type)
        cutoff = time.time() - max_age_seconds
        
        try:
            count = self.redis_client.zremrangebyscore(key, 0, cutoff)
            return count
        except Exception as e:
            print(f"Clear old events error: {e}")
            return 0

    def clear_all(self) -> int:
        if not self.redis_client:
            return 0
        
        try:
            keys = list(self.redis_client.scan_iter(match=f"{self.prefix}*"))
            if keys:
                self.redis_client.delete(*keys)
            return len(keys)
        except Exception as e:
            print(f"Clear all error: {e}")
            return 0


def parse_time_window(window_str: str) -> int:
    if not window_str:
        return 0
    
    window_str = window_str.strip().lower()
    
    units = {
        's': 1,
        'second': 1,
        'seconds': 1,
        'm': 60,
        'minute': 60,
        'minutes': 60,
        'min': 60,
        'h': 3600,
        'hour': 3600,
        'hours': 3600,
        'hr': 3600,
        'd': 86400,
        'day': 86400,
        'days': 86400,
        'w': 604800,
        'week': 604800,
        'weeks': 604800,
    }
    
    import re
    match = re.match(r'^(\d+)\s*([a-z]+)$', window_str)
    if match:
        value = int(match.group(1))
        unit = match.group(2)
        if unit in units:
            return value * units[unit]
    
    match = re.match(r'^(\d+)$', window_str)
    if match:
        return int(match.group(1))
    
    return 0


class WithinPredicateEvaluator:
    def __init__(self, timeseries_manager: TimeSeriesManager):
        self.ts = timeseries_manager

    def evaluate(self, window_str: str, goal_predicate: str, *args) -> List[Dict[str, Any]]:
        window_seconds = parse_time_window(window_str)
        if window_seconds <= 0:
            return []
        
        results = []
        
        if goal_predicate == "violation":
            events = self.ts.get_events_within("violation", window_seconds)
            for event in events:
                if event.get("type") == "violation":
                    vtype = event.get("violation_type", "")
                    details = event.get("details", {})
                    results.append({
                        "violation_type": vtype,
                        "details": details,
                        "event_timestamp": event.get("timestamp"),
                        "window": window_str
                    })
        
        elif goal_predicate == "call":
            events = self.ts.get_events_within("call", window_seconds)
            for event in events:
                if event.get("type") == "call":
                    results.append({
                        "caller": event.get("caller"),
                        "callee": event.get("callee"),
                        "protocol": event.get("protocol"),
                        "event_timestamp": event.get("timestamp"),
                        "window": window_str
                    })
        
        elif goal_predicate == "dependency":
            events = self.ts.get_events_within("dependency", window_seconds)
            for event in events:
                if event.get("type") == "dependency":
                    results.append({
                        "from": event.get("from"),
                        "to": event.get("to"),
                        "dependency_type": event.get("dependency_type"),
                        "event_timestamp": event.get("timestamp"),
                        "window": window_str
                    })
        
        elif goal_predicate == "violation_type":
            if len(args) >= 1:
                target_type = args[0]
                events = self.ts.get_events_within("violation", window_seconds)
                for event in events:
                    if event.get("violation_type") == target_type:
                        results.append({
                            "violation_type": target_type,
                            "details": event.get("details", {}),
                            "event_timestamp": event.get("timestamp"),
                            "window": window_str
                        })
        
        elif goal_predicate == "call_between":
            if len(args) >= 2:
                caller, callee = args[0], args[1]
                events = self.ts.get_events_within("call", window_seconds)
                for event in events:
                    if (event.get("caller") == caller and 
                        event.get("callee") == callee):
                        results.append({
                            "caller": caller,
                            "callee": callee,
                            "protocol": event.get("protocol"),
                            "event_timestamp": event.get("timestamp"),
                            "window": window_str
                        })
        
        return results

    def evaluate_goal(self, goal_str: str, window_str: str) -> List[Dict[str, Any]]:
        import re
        match = re.match(r'^(\w+)\((.*)\)$', goal_str.strip())
        if not match:
            return self.evaluate(window_str, goal_str)
        
        predicate = match.group(1)
        args_str = match.group(2)
        
        args = []
        if args_str.strip():
            import shlex
            try:
                args = [s.strip().strip('"').strip("'") for s in args_str.split(',')]
            except Exception:
                args = args_str.split(',')
        
        return self.evaluate(window_str, predicate, *args)
