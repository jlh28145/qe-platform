from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from qe_platform.catalog.models import Case, Plan
from qe_platform.contexts.models import EnvironmentProfile


class UniqueSafeLoader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        result: dict[Any, Any] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ValueError("mapping keys must be strings")
            if key in result:
                raise ValueError(f"duplicate YAML key: {key}")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


@dataclass
class Catalog:
    cases: dict[str, Case] = field(default_factory=dict)
    plans: dict[str, Plan] = field(default_factory=dict)
    profiles: dict[str, EnvironmentProfile] = field(default_factory=dict)


def validate_tree(root: Path) -> Catalog:
    if not root.is_dir():
        raise ValueError(f"{root}: expected a definition directory")
    paths = sorted(set(root.rglob("*.yaml")) | set(root.rglob("*.yml")))
    if not paths:
        raise ValueError(f"{root}: no YAML definitions found")
    catalog = Catalog()
    errors: list[str] = []
    seen: dict[tuple[str, str], Path] = {}
    plan_paths: dict[str, Path] = {}
    for path in paths:
        try:
            if path.stat().st_size > 1_000_000:
                raise ValueError("definition exceeds 1 MB")
            data = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueSafeLoader)
            if not isinstance(data, dict):
                raise ValueError("expected one YAML mapping")
            kind = data.get("kind")
            models: dict[str, type[Case] | type[Plan] | type[EnvironmentProfile]] = {
                "case": Case,
                "plan": Plan,
                "environment_profile": EnvironmentProfile,
            }
            model = models.get(kind) if isinstance(kind, str) else None
            if model is None:
                raise ValueError("kind: expected case, plan or environment_profile")
            definition = model.model_validate(data)
            key = (str(kind), definition.id)
            if key in seen:
                raise ValueError(
                    f"duplicate {kind} ID {definition.id}; first defined in {seen[key]}"
                )
            seen[key] = path
            if isinstance(definition, Case):
                catalog.cases[definition.id] = definition
            elif isinstance(definition, Plan):
                catalog.plans[definition.id] = definition
                plan_paths[definition.id] = path
            else:
                catalog.profiles[definition.id] = definition
        except (
            ValueError,
            TypeError,
            yaml.YAMLError,
            ValidationError,
            OSError,
            RecursionError,
        ) as exc:
            errors.append(f"{path}: {exc}")
    for plan in catalog.plans.values():
        if len(set(plan.case_ids)) != len(plan.case_ids):
            errors.append(f"{plan_paths[plan.id]}: case_ids: duplicate selection")
        for case_id in plan.case_ids:
            if case_id not in catalog.cases:
                errors.append(f"{plan_paths[plan.id]}: case_ids: unknown case {case_id}")
    if errors:
        raise ValueError("\n".join(errors))
    return catalog
