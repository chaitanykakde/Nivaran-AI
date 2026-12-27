"""Validate planner-selected department dependencies before creating any orders."""
from graphlib import CycleError, TopologicalSorter

from nivaran_contracts.agent_tools import DepartmentTask


def dependencies(tasks: list[DepartmentTask], eligible: set[str]) -> dict[str, set[str]]:
    departments = {task.department_id for task in tasks}
    if len(departments) != len(tasks) or not departments <= eligible or "D020" in departments:
        raise ValueError("Execution departments must be unique and eligible")
    graph = {task.department_id: set(task.depends_on_department_ids) for task in tasks}
    if any(not parents <= departments for parents in graph.values()):
        raise ValueError("A dependency references a department outside the joint order")
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("Department dependencies contain a cycle") from exc
    return graph
