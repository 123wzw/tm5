import os
from dotenv import load_dotenv
from flask import Flask, request, jsonify
from prolog_engine import PrologProcessManager
from precompute import PrecomputeManager

load_dotenv()

app = Flask(__name__)

rules_dir = os.getenv("RULES_DIR", "../rules")
process_manager = PrologProcessManager(rules_dir=rules_dir)
process_manager.load_rules("v1")

precompute_manager = PrecomputeManager(process_manager, rules_dir=rules_dir)


@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        "status": "ok",
        "rules_version": process_manager.get_current_version(),
        "stats": process_manager.get_stats()
    })


@app.route('/reload', methods=['POST'])
def reload_rules():
    data = request.get_json() or {}
    version = data.get("version")
    hard_restart = data.get("hard_restart", False)
    
    if hard_restart:
        success = process_manager.restart_engine()
        if success and version:
            process_manager.load_rules(version)
    else:
        success = process_manager.reload_rules(version)
    
    if success:
        return jsonify({
            "status": "ok",
            "message": "Rules reloaded",
            "version": process_manager.get_current_version(),
            "hard_restart": hard_restart
        })
    return jsonify({
        "status": "error",
        "message": "Failed to reload rules"
    }), 500


@app.route('/restart', methods=['POST'])
def restart_engine():
    data = request.get_json() or {}
    version = data.get("version")
    
    success = process_manager.restart_engine()
    if success and version:
        process_manager.load_rules(version)
    
    if success:
        return jsonify({
            "status": "ok",
            "message": "Prolog engine restarted",
            "version": process_manager.get_current_version()
        })
    return jsonify({
        "status": "error",
        "message": "Failed to restart engine"
    }), 500


@app.route('/facts/load', methods=['POST'])
def load_facts():
    data = request.get_json()
    facts = data.get("facts", [])
    
    if not facts:
        return jsonify({"status": "error", "message": "No facts provided"}), 400
    
    success = process_manager.load_facts(facts)
    if success:
        return jsonify({"status": "ok", "message": f"Loaded {len(facts)} facts"})
    return jsonify({"status": "error", "message": "Failed to load facts"}), 500


@app.route('/facts/load/streaming', methods=['POST'])
def load_facts_streaming():
    data = request.get_json()
    facts = data.get("facts", [])
    
    if not facts:
        return jsonify({"status": "error", "message": "No facts provided"}), 400
    
    def facts_iterator():
        for fact in facts:
            yield fact
    
    success = process_manager.load_facts_streaming(facts_iterator())
    if success:
        return jsonify({"status": "ok", "message": f"Loaded facts via streaming"})
    return jsonify({"status": "error", "message": "Failed to load facts"}), 500


@app.route('/query', methods=['POST'])
def query():
    data = request.get_json()
    query_str = data.get("query")
    
    if not query_str:
        return jsonify({"status": "error", "message": "No query provided"}), 400
    
    results = process_manager.query(query_str)
    return jsonify({
        "status": "ok",
        "query": query_str,
        "results": results,
        "count": len(results),
        "rules_version": process_manager.get_current_version()
    })


@app.route('/version', methods=['GET'])
def get_version():
    return jsonify({
        "version": process_manager.get_current_version(),
        "stats": process_manager.get_stats()
    })


@app.route('/stats', methods=['GET'])
def get_stats():
    return jsonify({
        "stats": process_manager.get_stats()
    })


@app.route('/precompute/queries', methods=['GET'])
def list_precompute_queries():
    return jsonify({
        "status": "ok",
        "queries": precompute_manager.get_available_queries()
    })


@app.route('/precompute/run', methods=['POST'])
def run_precompute():
    data = request.get_json() or {}
    query_name = data.get("name")
    params = data.get("params", {})
    version = data.get("version")
    
    if not query_name:
        return jsonify({
            "status": "error",
            "message": "Query name is required"
        }), 400
    
    result = precompute_manager.precompute_query(query_name, params, version)
    if result is None:
        return jsonify({
            "status": "error",
            "message": f"Query '{query_name}' not found or disabled"
        }), 404
    
    return jsonify({
        "status": "ok",
        **result
    })


@app.route('/precompute/warmup', methods=['POST'])
def precompute_warmup():
    data = request.get_json() or {}
    services = data.get("services")
    version = data.get("version")
    
    count = precompute_manager.precompute_common_patterns(services, version)
    return jsonify({
        "status": "ok",
        "precomputed_count": count,
        "message": f"Precomputed {count} query patterns"
    })


@app.route('/precompute/cache/invalidate', methods=['POST'])
def invalidate_precompute_cache():
    data = request.get_json() or {}
    pattern = data.get("pattern")
    
    count = precompute_manager.invalidate_cache(pattern)
    return jsonify({
        "status": "ok",
        "invalidated_count": count,
        "message": f"Invalidated {count} cache entries"
    })


@app.route('/precompute/background/start', methods=['POST'])
def start_background_precompute():
    data = request.get_json() or {}
    interval = data.get("interval_seconds", 300)
    
    precompute_manager.start_background_precompute(interval)
    return jsonify({
        "status": "ok",
        "message": f"Background precompute started with {interval}s interval"
    })


@app.route('/precompute/background/stop', methods=['POST'])
def stop_background_precompute():
    precompute_manager.stop_background_precompute()
    return jsonify({
        "status": "ok",
        "message": "Background precompute stopped"
    })


@app.route('/timeseries/event', methods=['POST'])
def add_timeseries_event():
    data = request.get_json() or {}
    event_type = data.get("type")
    event_data = data.get("data", {})
    
    if not event_type:
        return jsonify({
            "status": "error",
            "message": "Event type is required"
        }), 400
    
    success = process_manager.add_event(event_type, event_data)
    if success:
        return jsonify({
            "status": "ok",
            "message": "Event added"
        })
    return jsonify({
        "status": "error",
        "message": "Failed to add event"
    }), 500


@app.route('/timeseries/violation', methods=['POST'])
def add_violation_event():
    data = request.get_json() or {}
    violation_type = data.get("violation_type")
    details = data.get("details", {})
    
    if not violation_type:
        return jsonify({
            "status": "error",
            "message": "Violation type is required"
        }), 400
    
    success = process_manager.add_violation_event(violation_type, details)
    if success:
        return jsonify({
            "status": "ok",
            "message": "Violation event added"
        })
    return jsonify({
        "status": "error",
        "message": "Failed to add event"
    }), 500


@app.route('/timeseries/call', methods=['POST'])
def add_call_event():
    data = request.get_json() or {}
    caller = data.get("caller")
    callee = data.get("callee")
    protocol = data.get("protocol", "http")
    
    if not caller or not callee:
        return jsonify({
            "status": "error",
            "message": "caller and callee are required"
        }), 400
    
    success = process_manager.add_call_event(caller, callee, protocol)
    if success:
        return jsonify({
            "status": "ok",
            "message": "Call event added"
        })
    return jsonify({
        "status": "error",
        "message": "Failed to add event"
    }), 500


@app.route('/timeseries/within', methods=['POST'])
def query_within():
    data = request.get_json() or {}
    window = data.get("window")
    goal = data.get("goal")
    
    if not window or not goal:
        return jsonify({
            "status": "error",
            "message": "window and goal are required"
        }), 400
    
    query_str = f'within("{window}", {goal}).'
    results = process_manager.query(query_str)
    
    return jsonify({
        "status": "ok",
        "query": query_str,
        "results": results,
        "count": len(results)
    })


if __name__ == '__main__':
    host = os.getenv("PROLOG_ENGINE_HOST", "localhost")
    port = int(os.getenv("PROLOG_ENGINE_PORT", 5000))
    app.run(host=host, port=port, threaded=True)
