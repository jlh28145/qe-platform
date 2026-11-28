from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from qe_platform.catalog.models import Case, Plan
from qe_platform.contexts.models import EnvironmentProfile, TargetProfile


class UniqueSafeLoader(yaml.SafeLoader):
    def compose_node(self, parent: Any, index: Any) -> yaml.Node | None:
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML aliases are unsupported; use explicit definition values")
        return super().compose_node(parent, index)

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
    target_profiles: dict[str, TargetProfile] = field(default_factory=dict)


def validate_tree(root: Path) -> Catalog:
    if not root.is_dir():
        raise ValueError(f"{root}: expected a definition directory")
    paths = sorted(set(root.rglob("*.yaml")) | set(root.rglob("*.yml")))
    if not paths:
        raise ValueError(f"{root}: no YAML definitions found")
    documents = []
    for path in paths:
        try:
            with path.open("rb") as stream:
                documents.append((str(path), stream.read(1_000_001)))
        except OSError as exc:
            raise ValueError(f"{path}: cannot read definition") from exc
    return validate_documents(documents)


def validate_documents(documents: list[tuple[str, bytes]]) -> Catalog:
    if not documents:
        raise ValueError("no YAML definitions found")
    catalog = Catalog()
    errors: list[str] = []
    seen: dict[tuple[str, str], str] = {}
    plan_paths: dict[str, str] = {}
    for path, content in documents:
        try:
            if len(content) > 1_000_000:
                raise ValueError("definition exceeds 1 MB")
            data = yaml.load(content.decode("utf-8"), Loader=UniqueSafeLoader)
            if not isinstance(data, dict):
                raise ValueError("expected one YAML mapping")
            kind = data.get("kind")
            models: dict[
                str, type[Case] | type[Plan] | type[EnvironmentProfile] | type[TargetProfile]
            ] = {
                "case": Case,
                "plan": Plan,
                "environment_profile": EnvironmentProfile,
                "target_profile": TargetProfile,
            }
            model = models.get(kind) if isinstance(kind, str) else None
            if model is None:
                raise ValueError("kind: expected case, plan, environment_profile or target_profile")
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
            elif isinstance(definition, EnvironmentProfile):
                catalog.profiles[definition.id] = definition
            else:
                catalog.target_profiles[definition.id] = definition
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
        if len(set(plan.include_labels)) != len(plan.include_labels):
            errors.append(f"{plan_paths[plan.id]}: include_labels: duplicate label selection")
        selected = set(plan.case_ids)
        for label in plan.include_labels:
            matches = {case.id for case in catalog.cases.values() if label in case.labels}
            if not matches:
                errors.append(
                    f"{plan_paths[plan.id]}: include_labels: label {label} matches no cases"
                )
            selected.update(matches)
        if plan.include_labels:
            catalog.plans[plan.id] = plan.model_copy(update={"case_ids": sorted(selected)})
    if errors:
        raise ValueError("\n".join(errors))
    return catalog
