import os
import re
import gc
import threading
import atexit
import subprocess
import sys
from typing import List, Dict, Any, Optional, Iterator, Tuple
from contextlib import contextmanager
from pyswip import Prolog
from timeseries import TimeSeriesManager, WithinPredicateEvaluator


class PrologEngine:
    def __init__(self, rules_dir: str = "../rules"):
        self.rules_dir = rules_dir
        self.prolog = Prolog()
        self.lock = threading.RLock()
        self.current_rules_version = "v1"
        self._facts_loaded = False
        self._query_count = 0
        self._last_gc = 0
        self._gc_threshold = 100
        self.timeseries = TimeSeriesManager()
        self.within_evaluator = WithinPredicateEvaluator(self.timeseries)
        
    @contextmanager
    def _query_context(self, query_str: str) -> Iterator[Any]:
        q = None
        try:
            q = self.prolog.query(query_str)
            yield q
        finally:
            if q is not None:
                try:
                    q.close()
                except Exception:
                    pass
                del q
    
    def query(self, query_str: str) -> List[Dict[str, Any]]:
        with self.lock:
            self._query_count += 1
            
            within_result = self._try_handle_within(query_str)
            if within_result is not None:
                return within_result
            
            try:
                with self._query_context(query_str) as q:
                    results = list(q)
                    return [self._convert_result(r) for r in results]
            except Exception as e:
                print(f"Query error: {e}")
                return []
            finally:
                if self._query_count - self._last_gc >= self._gc_threshold:
                    self._force_gc()
    
    def _try_handle_within(self, query_str: str) -> Optional[List[Dict[str, Any]]]:
        within_pattern = r'within\s*\(\s*["\']?([^"\'),]+)["\']?\s*,\s*(.+?)\s*\)'
        match = re.search(within_pattern, query_str)
        
        if not match:
            return None
        
        window_str = match.group(1).strip()
        goal_str = match.group(2).strip()
        
        return self.within_evaluator.evaluate_goal(goal_str, window_str)
    
    def _force_gc(self):
        try:
            gc.collect()
            self._last_gc = self._query_count
        except Exception:
            pass
    
    def load_rules(self, version: str = "v1") -> bool:
        rules_file = os.path.join(self.rules_dir, f"rules_{version}.pl")
        if not os.path.exists(rules_file):
            return False
        
        with self.lock:
            try:
                self._clear_all_facts()
                del self.prolog
                gc.collect()
                
                self.prolog = Prolog()
                self.prolog.consult(rules_file)
                self.current_rules_version = version
                self._facts_loaded = False
                return True
            except Exception as e:
                print(f"Error loading rules: {e}")
                return False
    
    def _clear_all_facts(self):
        try:
            predicates = ['service', 'component', 'calls', 'depends_on', 'layer']
            for pred in predicates:
                try:
                    self.prolog.retractall(f"{pred}(_)")
                except Exception:
                    pass
                try:
                    self.prolog.retractall(f"{pred}(_, _)")
                except Exception:
                    pass
                try:
                    self.prolog.retractall(f"{pred}(_, _, _)")
                except Exception:
                    pass
                try:
                    self.prolog.retractall(f"{pred}(_, _, _, _)")
                except Exception:
                    pass
        except Exception:
            pass
    
    def load_facts(self, facts: List[str]) -> bool:
        with self.lock:
            try:
                self._clear_all_facts()
                for fact in facts:
                    self.prolog.assertz(fact)
                self._facts_loaded = True
                return True
            except Exception as e:
                print(f"Error loading facts: {e}")
                return False
    
    def load_facts_streaming(self, facts_iterator) -> bool:
        with self.lock:
            try:
                self._clear_all_facts()
                count = 0
                for fact in facts_iterator:
                    self.prolog.assertz(fact)
                    count += 1
                    if count % 1000 == 0:
                        print(f"Loaded {count} facts...")
                self._facts_loaded = True
                return True
            except Exception as e:
                print(f"Error loading facts: {e}")
                return False
    
    def _convert_result(self, result: Any) -> Dict[str, Any]:
        if isinstance(result, dict):
            return {k: self._convert_value(v) for k, v in result.items()}
        return {"result": str(result)}
    
    def _convert_value(self, value: Any) -> Any:
        if isinstance(value, bytes):
            return value.decode('utf-8')
        return str(value)
    
    def reload_rules(self, version: Optional[str] = None) -> bool:
        target_version = version or self.current_rules_version
        return self.load_rules(target_version)
    
    def get_current_version(self) -> str:
        return self.current_rules_version
    
    def get_stats(self) -> Dict[str, Any]:
        return {
            "query_count": self._query_count,
            "current_version": self.current_rules_version,
            "facts_loaded": self._facts_loaded
        }
    
    def add_violation_event(self, violation_type: str, details: Dict[str, Any]) -> bool:
        return self.timeseries.add_violation_event(violation_type, details)
    
    def add_call_event(self, caller: str, callee: str, protocol: str) -> bool:
        return self.timeseries.add_call_event(caller, callee, protocol)
    
    def add_dependency_event(self, from_service: str, to_service: str, dep_type: str) -> bool:
        return self.timeseries.add_dependency_event(from_service, to_service, dep_type)
    
    def add_event(self, event_type: str, event_data: Dict[str, Any]) -> bool:
        return self.timeseries.add_event(event_type, event_data)


class PrologProcessManager:
    def __init__(self, rules_dir: str = "../rules"):
        self.rules_dir = rules_dir
        self.engine = None
        self.lock = threading.Lock()
        self._init_engine()
        atexit.register(self._cleanup)
    
    def _init_engine(self):
        with self.lock:
            if self.engine is None:
                self.engine = PrologEngine(self.rules_dir)
    
    def _cleanup(self):
        with self.lock:
            if self.engine is not None:
                try:
                    del self.engine
                    gc.collect()
                except Exception:
                    pass
                self.engine = None
    
    def restart_engine(self) -> bool:
        with self.lock:
            try:
                old_version = self.engine.get_current_version() if self.engine else "v1"
                del self.engine
                gc.collect()
                
                self.engine = PrologEngine(self.rules_dir)
                self.engine.load_rules(old_version)
                return True
            except Exception as e:
                print(f"Error restarting engine: {e}")
                return False
    
    def query(self, query_str: str) -> List[Dict[str, Any]]:
        self._init_engine()
        return self.engine.query(query_str)
    
    def load_rules(self, version: str = "v1") -> bool:
        self._init_engine()
        return self.engine.load_rules(version)
    
    def load_facts(self, facts: List[str]) -> bool:
        self._init_engine()
        return self.engine.load_facts(facts)
    
    def load_facts_streaming(self, facts_iterator) -> bool:
        self._init_engine()
        return self.engine.load_facts_streaming(facts_iterator)
    
    def reload_rules(self, version: Optional[str] = None) -> bool:
        self._init_engine()
        return self.engine.reload_rules(version)
    
    def get_current_version(self) -> str:
        self._init_engine()
        return self.engine.get_current_version()
    
    def get_stats(self) -> Dict[str, Any]:
        self._init_engine()
        return self.engine.get_stats()
    
    def add_violation_event(self, violation_type: str, details: Dict[str, Any]) -> bool:
        self._init_engine()
        return self.engine.add_violation_event(violation_type, details)
    
    def add_call_event(self, caller: str, callee: str, protocol: str) -> bool:
        self._init_engine()
        return self.engine.add_call_event(caller, callee, protocol)
    
    def add_dependency_event(self, from_service: str, to_service: str, dep_type: str) -> bool:
        self._init_engine()
        return self.engine.add_dependency_event(from_service, to_service, dep_type)
    
    def add_event(self, event_type: str, event_data: Dict[str, Any]) -> bool:
        self._init_engine()
        return self.engine.add_event(event_type, event_data)
