import os
import re
import json
import hashlib
import copy
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass, asdict, field


@dataclass
class RulePatch:
    patch_id: str
    patch_version: str
    parent_version: str
    description: str
    operations: List[Dict]
    created_at: str
    checksum: str


@dataclass
class RuleVersion:
    version: str
    base_version: str
    description: str
    created_at: str
    rules_content: str
    checksum: str
    is_active: bool
    patch_history: List[RulePatch] = field(default_factory=list)
    is_prerelease: bool = False


def parse_semver(version: str) -> Optional[Tuple[int, int, int, str]]:
    semver_pattern = r'^v?(\d+)\.(\d+)\.(\d+)(?:-(.+))?$'
    match = re.match(semver_pattern, version)
    if match:
        major = int(match.group(1))
        minor = int(match.group(2))
        patch = int(match.group(3))
        prerelease = match.group(4) or ""
        return (major, minor, patch, prerelease)
    return None


def format_semver(major: int, minor: int, patch: int, prerelease: str = "") -> str:
    if prerelease:
        return f"v{major}.{minor}.{patch}-{prerelease}"
    return f"v{major}.{minor}.{patch}"


def compare_semver(v1: str, v2: str) -> int:
    p1 = parse_semver(v1)
    p2 = parse_semver(v2)
    
    if not p1 or not p2:
        return 0
    
    for i in range(3):
        if p1[i] < p2[i]:
            return -1
        if p1[i] > p2[i]:
            return 1
    
    if p1[3] and not p2[3]:
        return -1
    if not p1[3] and p2[3]:
        return 1
    if p1[3] < p2[3]:
        return -1
    if p1[3] > p2[3]:
        return 1
    
    return 0


def bump_semver(version: str, bump_type: str = "patch") -> Optional[str]:
    parsed = parse_semver(version)
    if not parsed:
        return None
    
    major, minor, patch, prerelease = parsed
    
    if bump_type == "major":
        major += 1
        minor = 0
        patch = 0
    elif bump_type == "minor":
        minor += 1
        patch = 0
    elif bump_type == "patch":
        patch += 1
    elif bump_type == "prerelease":
        if not prerelease:
            prerelease = "alpha.1"
        else:
            match = re.match(r'^(.+)\.(\d+)$', prerelease)
            if match:
                prefix = match.group(1)
                num = int(match.group(2))
                prerelease = f"{prefix}.{num + 1}"
            else:
                prerelease = f"{prerelease}.1"
    else:
        return None
    
    return format_semver(major, minor, patch, prerelease)


def parse_rules_to_dict(content: str) -> Dict[str, str]:
    rules = {}
    lines = content.split('\n')
    current_rule_name = None
    current_rule_lines = []
    in_comment = False
    
    for line in lines:
        stripped = line.strip()
        
        if stripped.startswith('%'):
            if current_rule_name:
                current_rule_lines.append(line)
            continue
        
        if not stripped:
            if current_rule_name:
                current_rule_lines.append(line)
            continue
        
        rule_match = re.match(r'^(\w+)\s*\(', stripped)
        if rule_match and (not current_rule_name or stripped.endswith('.')):
            if current_rule_name:
                rules[current_rule_name] = '\n'.join(current_rule_lines)
            
            current_rule_name = rule_match.group(1)
            current_rule_lines = [line]
            
            if stripped.endswith('.'):
                rules[current_rule_name] = '\n'.join(current_rule_lines)
                current_rule_name = None
                current_rule_lines = []
        elif current_rule_name:
            current_rule_lines.append(line)
            
            if stripped.endswith('.'):
                rules[current_rule_name] = '\n'.join(current_rule_lines)
                current_rule_name = None
                current_rule_lines = []
    
    if current_rule_name and current_rule_lines:
        rules[current_rule_name] = '\n'.join(current_rule_lines)
    
    return rules


def dict_to_rules(rules_dict: Dict[str, str]) -> str:
    return '\n'.join(rules_dict.values())


class RuleManager:
    def __init__(self, rules_dir: str = "../rules"):
        self.rules_dir = rules_dir
        self.metadata_file = os.path.join(rules_dir, "metadata.json")
        self._ensure_dir()
        self._load_metadata()
    
    def _ensure_dir(self):
        if not os.path.exists(self.rules_dir):
            os.makedirs(self.rules_dir)
    
    def _load_metadata(self):
        if os.path.exists(self.metadata_file):
            with open(self.metadata_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self.metadata = {
                    "versions": [],
                    "current_version": None
                }
                for v in data.get("versions", []):
                    patches = [RulePatch(**p) for p in v.get("patch_history", [])]
                    v["patch_history"] = patches
                    self.metadata["versions"].append(RuleVersion(**v))
                self.metadata["current_version"] = data.get("current_version")
        else:
            self.metadata = {
                "versions": [],
                "current_version": None
            }
    
    def _save_metadata(self):
        data = {
            "versions": [],
            "current_version": self.metadata["current_version"]
        }
        for v in self.metadata["versions"]:
            v_dict = asdict(v)
            data["versions"].append(v_dict)
        
        with open(self.metadata_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    def _calculate_checksum(self, content: str) -> str:
        return hashlib.sha256(content.encode('utf-8')).hexdigest()
    
    def validate_version(self, version: str) -> bool:
        return parse_semver(version) is not None
    
    def create_version(self, version: str, rules_content: str, 
                      description: str = "", base_version: str = None) -> bool:
        if self._version_exists(version):
            return False
        
        if not self.validate_version(version):
            return False
        
        parsed = parse_semver(version)
        is_prerelease = parsed[3] != "" if parsed else False
        
        checksum = self._calculate_checksum(rules_content)
        rule_version = RuleVersion(
            version=version,
            base_version=base_version or version,
            description=description,
            created_at=datetime.now().isoformat(),
            rules_content=rules_content,
            checksum=checksum,
            is_active=False,
            patch_history=[],
            is_prerelease=is_prerelease
        )
        
        rules_file = os.path.join(self.rules_dir, f"rules_{version}.pl")
        with open(rules_file, 'w', encoding='utf-8') as f:
            f.write(rules_content)
        
        self.metadata["versions"].append(rule_version)
        self._save_metadata()
        return True
    
    def _version_exists(self, version: str) -> bool:
        return any(v.version == version for v in self.metadata["versions"])
    
    def get_version(self, version: str) -> Optional[RuleVersion]:
        for v in self.metadata["versions"]:
            if v.version == version:
                return v
        return None
    
    def list_versions(self) -> List[Dict]:
        versions = sorted(
            self.metadata["versions"],
            key=lambda v: parse_semver(v.version) or (0, 0, 0, ""),
            reverse=True
        )
        
        return [
            {
                "version": v.version,
                "description": v.description,
                "created_at": v.created_at,
                "is_active": v.is_active,
                "checksum": v.checksum,
                "patch_count": len(v.patch_history),
                "is_prerelease": v.is_prerelease
            }
            for v in versions
        ]
    
    def activate_version(self, version: str) -> bool:
        if not self._version_exists(version):
            return False
        
        for v in self.metadata["versions"]:
            v.is_active = (v.version == version)
        
        self.metadata["current_version"] = version
        self._save_metadata()
        return True
    
    def get_current_version(self) -> Optional[str]:
        return self.metadata.get("current_version")
    
    def update_version(self, version: str, rules_content: str, 
                      description: str = None) -> bool:
        for v in self.metadata["versions"]:
            if v.version == version:
                v.rules_content = rules_content
                v.checksum = self._calculate_checksum(rules_content)
                if description is not None:
                    v.description = description
                
                rules_file = os.path.join(self.rules_dir, f"rules_{version}.pl")
                with open(rules_file, 'w', encoding='utf-8') as f:
                    f.write(rules_content)
                
                self._save_metadata()
                return True
        return False
    
    def apply_patch(self, base_version: str, operations: List[Dict],
                   description: str = "",
                   bump_type: str = "patch") -> Optional[str]:
        base = self.get_version(base_version)
        if not base:
            return None
        
        new_version = bump_semver(base_version, bump_type)
        if not new_version:
            return None
        
        rules_dict = parse_rules_to_dict(base.rules_content)
        
        for op in operations:
            op_type = op.get("type")
            rule_name = op.get("rule_name")
            content = op.get("content", "")
            
            if op_type == "add":
                if rule_name and content:
                    rules_dict[rule_name] = content
            
            elif op_type == "update":
                if rule_name and rule_name in rules_dict and content:
                    rules_dict[rule_name] = content
            
            elif op_type == "delete":
                if rule_name and rule_name in rules_dict:
                    del rules_dict[rule_name]
            
            elif op_type == "replace":
                old_content = op.get("old_content", "")
                new_content = op.get("new_content", "")
                if old_content and new_content:
                    for name in list(rules_dict.keys()):
                        rules_dict[name] = rules_dict[name].replace(old_content, new_content)
        
        new_content = dict_to_rules(rules_dict)
        
        patch = RulePatch(
            patch_id=f"patch_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            patch_version=new_version,
            parent_version=base_version,
            description=description,
            operations=operations,
            created_at=datetime.now().isoformat(),
            checksum=self._calculate_checksum(new_content)
        )
        
        if self.create_version(new_version, new_content, description, base_version):
            new_ver = self.get_version(new_version)
            if new_ver:
                new_ver.patch_history = base.patch_history + [patch]
                self._save_metadata()
            return new_version
        
        return None
    
    def rollback_patch(self, version: str) -> Optional[str]:
        ver = self.get_version(version)
        if not ver or not ver.patch_history:
            return None
        
        if ver.is_active:
            return None
        
        last_patch = ver.patch_history[-1]
        parent_version = last_patch.parent_version
        
        parent = self.get_version(parent_version)
        if not parent:
            return None
        
        self.delete_version(version)
        return parent_version
    
    def diff_versions(self, version1: str, version2: str) -> Dict:
        v1 = self.get_version(version1)
        v2 = self.get_version(version2)
        
        if not v1 or not v2:
            return {}
        
        rules1 = parse_rules_to_dict(v1.rules_content)
        rules2 = parse_rules_to_dict(v2.rules_content)
        
        added = [name for name in rules2 if name not in rules1]
        removed = [name for name in rules1 if name not in rules2]
        modified = []
        
        for name in rules1:
            if name in rules2 and rules1[name] != rules2[name]:
                modified.append(name)
        
        return {
            "version1": version1,
            "version2": version2,
            "added": added,
            "removed": removed,
            "modified": modified,
            "added_count": len(added),
            "removed_count": len(removed),
            "modified_count": len(modified)
        }
    
    def delete_version(self, version: str) -> bool:
        if not self._version_exists(version):
            return False
        
        if self.metadata.get("current_version") == version:
            return False
        
        self.metadata["versions"] = [
            v for v in self.metadata["versions"] if v.version != version
        ]
        
        rules_file = os.path.join(self.rules_dir, f"rules_{version}.pl")
        if os.path.exists(rules_file):
            os.remove(rules_file)
        
        self._save_metadata()
        return True
    
    def get_rules_content(self, version: str) -> Optional[str]:
        rules_file = os.path.join(self.rules_dir, f"rules_{version}.pl")
        if os.path.exists(rules_file):
            with open(rules_file, 'r', encoding='utf-8') as f:
                return f.read()
        return None
    
    def get_rule(self, version: str, rule_name: str) -> Optional[str]:
        content = self.get_rules_content(version)
        if not content:
            return None
        
        rules = parse_rules_to_dict(content)
        return rules.get(rule_name)
    
    def validate_rules(self, rules_content: str) -> Dict:
        errors = []
        warnings = []
        
        lines = rules_content.split('\n')
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped and not stripped.startswith('%'):
                if not stripped.endswith('.') and not stripped.endswith(':-'):
                    if ':-' in stripped:
                        pass
                    else:
                        errors.append(f"Line {i}: Missing period at end")
        
        rules_dict = parse_rules_to_dict(rules_content)
        if not rules_dict:
            warnings.append("No rules parsed from content")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "rules_count": len(rules_dict)
        }
    
    def get_patch_history(self, version: str) -> List[Dict]:
        ver = self.get_version(version)
        if not ver:
            return []
        
        return [
            {
                "patch_id": p.patch_id,
                "patch_version": p.patch_version,
                "parent_version": p.parent_version,
                "description": p.description,
                "created_at": p.created_at,
                "operations_count": len(p.operations)
            }
            for p in ver.patch_history
        ]
