from .checks import NEEDS_DATA, PlanRow


def scope_paragraph(plan: list[PlanRow], excluded: dict[str, str]) -> str:
    included = [
        f"  - {r.text} ({r.org.strip() or NEEDS_DATA}) [근거 {r.id}]"
        for r in plan if r.type == "실행"
    ]
    planned_out = [f"  - {r.text} [근거 {r.id}]" for r in plan if r.type == "제외"]
    required_out = [f"  - {reason} ({rid})" for rid, reason in excluded.items()]
    return "\n".join(["◦ 구축 범위", "- 포함", *included, "- 제외", *planned_out, *required_out])
