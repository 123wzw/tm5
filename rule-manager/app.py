import os
from dotenv import load_dotenv
from flask import Flask, request, jsonify
from rule_manager import RuleManager

load_dotenv()

app = Flask(__name__)

rules_dir = os.getenv("RULES_DIR", "../rules")
rule_manager = RuleManager(rules_dir=rules_dir)


@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok"})


@app.route('/rules', methods=['GET'])
def list_rules():
    versions = rule_manager.list_versions()
    return jsonify({
        "status": "ok",
        "versions": versions,
        "current_version": rule_manager.get_current_version()
    })


@app.route('/rules/<version>', methods=['GET'])
def get_rule(version):
    rule = rule_manager.get_version(version)
    if not rule:
        return jsonify({"status": "error", "message": "Version not found"}), 404
    
    content = rule_manager.get_rules_content(version)
    rule["content"] = content
    return jsonify({
        "status": "ok",
        "rule": rule
    })


@app.route('/rules', methods=['POST'])
def create_rule():
    data = request.get_json()
    version = data.get("version")
    content = data.get("content")
    description = data.get("description", "")
    
    if not version or not content:
        return jsonify({"status": "error", "message": "version and content are required"}), 400
    
    validation = rule_manager.validate_rules(content)
    if not validation["valid"]:
        return jsonify({
            "status": "error",
            "message": "Rule validation failed",
            "errors": validation["errors"]
        }), 400
    
    success = rule_manager.create_version(version, content, description)
    if success:
        return jsonify({
            "status": "ok",
            "message": "Rule version created",
            "version": version
        }), 201
    return jsonify({"status": "error", "message": "Version already exists"}), 409


@app.route('/rules/<version>', methods=['PUT'])
def update_rule(version):
    data = request.get_json()
    content = data.get("content")
    description = data.get("description")
    
    if content:
        validation = rule_manager.validate_rules(content)
        if not validation["valid"]:
            return jsonify({
                "status": "error",
                "message": "Rule validation failed",
                "errors": validation["errors"]
            }), 400
    
    success = rule_manager.update_version(version, content, description)
    if success:
        return jsonify({
            "status": "ok",
            "message": "Rule version updated"
        })
    return jsonify({"status": "error", "message": "Version not found"}), 404


@app.route('/rules/<version>/activate', methods=['POST'])
def activate_rule(version):
    success = rule_manager.activate_version(version)
    if success:
        return jsonify({
            "status": "ok",
            "message": "Rule version activated",
            "current_version": version
        })
    return jsonify({"status": "error", "message": "Version not found"}), 404


@app.route('/rules/<version>', methods=['DELETE'])
def delete_rule(version):
    success = rule_manager.delete_version(version)
    if success:
        return jsonify({
            "status": "ok",
            "message": "Rule version deleted"
        })
    return jsonify({"status": "error", "message": "Cannot delete version (not found or currently active)"}), 400


@app.route('/rules/validate', methods=['POST'])
def validate_rules():
    data = request.get_json()
    content = data.get("content", "")
    
    validation = rule_manager.validate_rules(content)
    return jsonify({
        "status": "ok",
        "validation": validation
    })


@app.route('/rules/version/validate', methods=['POST'])
def validate_version():
    from rule_manager import parse_semver
    data = request.get_json()
    version = data.get("version", "")
    
    is_valid = rule_manager.validate_version(version)
    parsed = parse_semver(version) if is_valid else None
    
    parsed_dict = None
    if parsed:
        parsed_dict = {
            "major": parsed[0],
            "minor": parsed[1],
            "patch": parsed[2],
            "prerelease": parsed[3]
        }
    
    return jsonify({
        "status": "ok",
        "valid": is_valid,
        "parsed": parsed_dict,
        "version": version
    })


@app.route('/rules/version/bump', methods=['POST'])
def bump_version():
    data = request.get_json()
    version = data.get("version", "")
    bump_type = data.get("bump_type", "patch")
    
    from rule_manager import bump_semver
    new_version = bump_semver(version, bump_type)
    
    if new_version:
        return jsonify({
            "status": "ok",
            "old_version": version,
            "new_version": new_version,
            "bump_type": bump_type
        })
    return jsonify({
        "status": "error",
        "message": "Invalid version or bump type"
    }), 400


@app.route('/rules/version/compare', methods=['POST'])
def compare_versions():
    data = request.get_json()
    v1 = data.get("version1", "")
    v2 = data.get("version2", "")
    
    from rule_manager import compare_semver
    result = compare_semver(v1, v2)
    
    if result < 0:
        relation = "less_than"
    elif result > 0:
        relation = "greater_than"
    else:
        relation = "equal"
    
    return jsonify({
        "status": "ok",
        "version1": v1,
        "version2": v2,
        "relation": relation,
        "comparison": result
    })


@app.route('/rules/patch', methods=['POST'])
def apply_patch():
    data = request.get_json()
    base_version = data.get("base_version", "")
    operations = data.get("operations", [])
    description = data.get("description", "")
    bump_type = data.get("bump_type", "patch")
    
    if not base_version or not operations:
        return jsonify({
            "status": "error",
            "message": "base_version and operations are required"
        }), 400
    
    new_version = rule_manager.apply_patch(
        base_version, operations, description, bump_type
    )
    
    if new_version:
        return jsonify({
            "status": "ok",
            "message": "Patch applied successfully",
            "new_version": new_version,
            "base_version": base_version,
            "operations_count": len(operations)
        }), 201
    return jsonify({
        "status": "error",
        "message": "Failed to apply patch"
    }), 500


@app.route('/rules/<version>/patch/rollback', methods=['POST'])
def rollback_patch(version):
    parent_version = rule_manager.rollback_patch(version)
    
    if parent_version:
        return jsonify({
            "status": "ok",
            "message": "Patch rolled back",
            "rolled_back_version": version,
            "parent_version": parent_version
        })
    return jsonify({
        "status": "error",
        "message": "Cannot rollback (not found, active, or no patch history)"
    }), 400


@app.route('/rules/<version>/patches', methods=['GET'])
def get_patch_history(version):
    history = rule_manager.get_patch_history(version)
    return jsonify({
        "status": "ok",
        "version": version,
        "patch_history": history
    })


@app.route('/rules/diff', methods=['POST'])
def diff_versions():
    data = request.get_json()
    v1 = data.get("version1", "")
    v2 = data.get("version2", "")
    
    if not v1 or not v2:
        return jsonify({
            "status": "error",
            "message": "version1 and version2 are required"
        }), 400
    
    diff = rule_manager.diff_versions(v1, v2)
    return jsonify({
        "status": "ok",
        "diff": diff
    })


@app.route('/rules/<version>/rules/<rule_name>', methods=['GET'])
def get_single_rule(version, rule_name):
    rule = rule_manager.get_rule(version, rule_name)
    if rule is not None:
        return jsonify({
            "status": "ok",
            "version": version,
            "rule_name": rule_name,
            "content": rule
        })
    return jsonify({
        "status": "error",
        "message": "Rule not found"
    }), 404


if __name__ == '__main__':
    app.run(host='localhost', port=5001, threaded=True)
