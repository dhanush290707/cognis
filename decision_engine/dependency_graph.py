"""NetworkX production dependency graph builder and traversal helpers.

Models cascading operational relationships derived strictly from a
``PlantSnapshot`` without inventing unsupported inter-line links.

Node namespaces prevent identifier collisions across entity categories:
- ``machine:<machine_id>``
- ``material:<material_id>``
- ``shift:<shift_id>``
- ``quality:<production_line_id>``
- ``line:<production_line_id>``
- ``order:<order_id>``

Owned by: Member 3 — Decision Engine.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime
from enum import Enum
from typing import Any

import networkx as nx

from decision_engine.config import DEFAULT_DECISION_CONFIG, DecisionEngineConfig
from shared.enums import DisruptionType
from shared.schemas import (
    CustomerOrder,
    InventoryStatus,
    MachineReading,
    PlantSnapshot,
    ProductionLine,
    QualityReading,
    WorkforceStatus,
)

NODE_TYPE_MACHINE = "machine"
NODE_TYPE_LINE = "production_line"
NODE_TYPE_MATERIAL = "material"
NODE_TYPE_SHIFT = "workforce_shift"
NODE_TYPE_QUALITY = "quality_process"
NODE_TYPE_ORDER = "customer_order"

_PREFIX_BY_TYPE: dict[str, str] = {
    NODE_TYPE_MACHINE: "machine",
    NODE_TYPE_LINE: "line",
    NODE_TYPE_MATERIAL: "material",
    NODE_TYPE_SHIFT: "shift",
    NODE_TYPE_QUALITY: "quality",
    NODE_TYPE_ORDER: "order",
}


def make_node_id(node_type: str, entity_id: str) -> str:
    """Build a collision-safe namespaced node identifier."""
    prefix = _PREFIX_BY_TYPE[node_type]
    return f"{prefix}:{entity_id}"


def _json_safe(value: Any) -> Any:
    """Convert node/edge metadata into JSON-serializable primitives."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return value


def _deduplicate_lines(lines: list[ProductionLine]) -> dict[str, ProductionLine]:
    by_id: dict[str, ProductionLine] = {}
    for line in lines:
        by_id[line.production_line_id] = line
    return by_id


def _deduplicate_machines(machines: list[MachineReading]) -> dict[str, MachineReading]:
    by_id: dict[str, MachineReading] = {}
    for machine in machines:
        prev = by_id.get(machine.machine_id)
        if prev is None or machine.timestamp >= prev.timestamp:
            by_id[machine.machine_id] = machine
    return by_id


def _deduplicate_quality(readings: list[QualityReading]) -> dict[str, QualityReading]:
    by_line: dict[str, QualityReading] = {}
    for reading in readings:
        prev = by_line.get(reading.production_line_id)
        if prev is None or reading.timestamp >= prev.timestamp:
            by_line[reading.production_line_id] = reading
    return by_line


def _deduplicate_inventory(items: list[InventoryStatus]) -> list[InventoryStatus]:
    by_key: dict[tuple[str, str], InventoryStatus] = {}
    for item in items:
        by_key[(item.material_id, item.production_line_id)] = item
    return list(by_key.values())


def _deduplicate_workforce(items: list[WorkforceStatus]) -> list[WorkforceStatus]:
    by_key: dict[tuple[str, str], WorkforceStatus] = {}
    for item in items:
        by_key[(item.shift_id, item.production_line_id)] = item
    return list(by_key.values())


def _deduplicate_orders(orders: list[CustomerOrder]) -> dict[str, CustomerOrder]:
    by_id: dict[str, CustomerOrder] = {}
    for order in orders:
        by_id[order.order_id] = order
    return by_id


def build_dependency_graph(
    snapshot: PlantSnapshot,
    *,
    config: DecisionEngineConfig = DEFAULT_DECISION_CONFIG,
) -> nx.DiGraph:
    """Build a directed dependency graph from machines/resources to customer orders.

    Nodes represent machines, raw materials, workforce shifts, quality inspection
    processes, production lines, and customer orders. Directed edges capture
    downstream operational dependencies derived strictly from ``snapshot`` fields.

    Args:
        snapshot: Current plant operational snapshot.
        config: Decision engine configuration controlling machine-to-line
            capacity share assumptions.

    Returns:
        NetworkX DiGraph modeling cascading production dependencies.
    """
    graph = nx.DiGraph(snapshot_timestamp=snapshot.timestamp.isoformat())

    lines_by_id = _deduplicate_lines(snapshot.production_lines)
    machines_by_id = _deduplicate_machines(snapshot.machine_readings)
    quality_by_line = _deduplicate_quality(snapshot.quality)
    inventory_items = _deduplicate_inventory(snapshot.inventory)
    workforce_items = _deduplicate_workforce(snapshot.workforce)
    orders_by_id = _deduplicate_orders(snapshot.customer_orders)

    # 1. Production line nodes
    for line_id, line in lines_by_id.items():
        graph.add_node(
            make_node_id(NODE_TYPE_LINE, line_id),
            entity_id=line_id,
            node_type=NODE_TYPE_LINE,
            label=line.name,
            target_units_per_hour=float(line.target_units_per_hour),
            actual_units_per_hour=float(line.actual_units_per_hour),
            cost_per_downtime_hour=float(line.cost_per_downtime_hour),
        )

    # Count machines per existing line for proportional machine capacity share
    machines_per_line: dict[str, int] = {}
    for machine in machines_by_id.values():
        if machine.production_line_id in lines_by_id:
            machines_per_line[machine.production_line_id] = (
                machines_per_line.get(machine.production_line_id, 0) + 1
            )

    # 2. Machine nodes & machine -> production_line edges
    for machine_id, machine in machines_by_id.items():
        machine_node = make_node_id(NODE_TYPE_MACHINE, machine_id)
        graph.add_node(
            machine_node,
            entity_id=machine_id,
            node_type=NODE_TYPE_MACHINE,
            label=machine_id,
            production_line_id=machine.production_line_id,
            temperature_c=float(machine.temperature_c),
            vibration_mm_s=float(machine.vibration_mm_s),
            operating_hours=float(machine.operating_hours),
            hours_since_maintenance=float(machine.hours_since_maintenance),
            cycle_time_seconds=float(machine.cycle_time_seconds),
            machine_status=machine.machine_status.value,
        )
        if machine.production_line_id in lines_by_id:
            line_node = make_node_id(NODE_TYPE_LINE, machine.production_line_id)
            line_machine_count = max(1, machines_per_line.get(machine.production_line_id, 1))
            if config.machine_line_impact_mode == "full_stop":
                capacity_share = 1.0
            else:
                capacity_share = 1.0 / line_machine_count
            graph.add_edge(
                machine_node,
                line_node,
                relationship="operates_on",
                capacity_share=capacity_share,
                machines_on_line=line_machine_count,
            )

    # 3. Raw material nodes & material -> production_line edges
    for item in inventory_items:
        mat_node = make_node_id(NODE_TYPE_MATERIAL, item.material_id)
        if not graph.has_node(mat_node):
            graph.add_node(
                mat_node,
                entity_id=item.material_id,
                node_type=NODE_TYPE_MATERIAL,
                label=item.material_id,
                available_quantity=float(item.available_quantity),
                hourly_consumption=float(item.hourly_consumption),
                replenishment_eta_hours=float(item.replenishment_eta_hours),
                minimum_stock_level=float(item.minimum_stock_level),
            )
        if item.production_line_id in lines_by_id:
            line_node = make_node_id(NODE_TYPE_LINE, item.production_line_id)
            graph.add_edge(
                mat_node,
                line_node,
                relationship="supplies",
                available_quantity=float(item.available_quantity),
                hourly_consumption=float(item.hourly_consumption),
                replenishment_eta_hours=float(item.replenishment_eta_hours),
                minimum_stock_level=float(item.minimum_stock_level),
            )

    # 4. Workforce shift nodes & shift -> production_line edges
    for wf in workforce_items:
        shift_node = make_node_id(NODE_TYPE_SHIFT, wf.shift_id)
        if not graph.has_node(shift_node):
            graph.add_node(
                shift_node,
                entity_id=wf.shift_id,
                node_type=NODE_TYPE_SHIFT,
                label=wf.shift_id,
                required_workers=int(wf.required_workers),
                available_workers=int(wf.available_workers),
            )
        if wf.production_line_id in lines_by_id:
            line_node = make_node_id(NODE_TYPE_LINE, wf.production_line_id)
            graph.add_edge(
                shift_node,
                line_node,
                relationship="staffs",
                required_workers=int(wf.required_workers),
                available_workers=int(wf.available_workers),
            )

    # 5. Quality inspection process nodes & quality -> production_line edges
    for line_id, quality in quality_by_line.items():
        quality_node = make_node_id(NODE_TYPE_QUALITY, line_id)
        graph.add_node(
            quality_node,
            entity_id=line_id,
            node_type=NODE_TYPE_QUALITY,
            label=f"Quality ({line_id})",
            production_line_id=line_id,
            inspected_units=int(quality.inspected_units),
            rejected_units=int(quality.rejected_units),
            defect_rate=float(quality.defect_rate),
        )
        if line_id in lines_by_id:
            line_node = make_node_id(NODE_TYPE_LINE, line_id)
            graph.add_edge(
                quality_node,
                line_node,
                relationship="inspects",
                defect_rate=float(quality.defect_rate),
                inspected_units=int(quality.inspected_units),
                rejected_units=int(quality.rejected_units),
            )

    # 6. Customer order nodes & production_line -> customer_order edges
    for order_id, order in orders_by_id.items():
        order_node = make_node_id(NODE_TYPE_ORDER, order_id)
        graph.add_node(
            order_node,
            entity_id=order_id,
            node_type=NODE_TYPE_ORDER,
            label=order_id,
            production_line_id=order.production_line_id,
            quantity=int(order.quantity),
            remaining_quantity=int(order.remaining_quantity),
            delivery_deadline=order.delivery_deadline.isoformat(),
            priority=order.priority.value,
            delay_penalty=float(order.delay_penalty),
        )
        if order.production_line_id in lines_by_id:
            line_node = make_node_id(NODE_TYPE_LINE, order.production_line_id)
            graph.add_edge(
                line_node,
                order_node,
                relationship="fulfills",
                remaining_quantity=int(order.remaining_quantity),
                priority=order.priority.value,
            )

    return graph


def resolve_entity_node(
    graph: nx.DiGraph,
    entity_id: str,
    disruption_type: DisruptionType | None = None,
) -> str | None:
    """Resolve an entity ID (namespaced or raw) to its graph node ID.

    When ``disruption_type`` is provided, the corresponding node namespace is
    checked first so shared identifiers (e.g., ``LINE-B`` for both a
    production line and its quality process) resolve deterministically.
    Returns ``None`` if no matching node exists in ``graph``.
    """
    if not entity_id:
        return None
    if graph.has_node(entity_id):
        return entity_id

    if disruption_type == DisruptionType.MACHINE_FAILURE:
        candidate = make_node_id(NODE_TYPE_MACHINE, entity_id)
        return candidate if graph.has_node(candidate) else None
    if disruption_type == DisruptionType.MATERIAL_SHORTAGE:
        candidate = make_node_id(NODE_TYPE_MATERIAL, entity_id)
        return candidate if graph.has_node(candidate) else None
    if disruption_type == DisruptionType.WORKFORCE_SHORTAGE:
        candidate = make_node_id(NODE_TYPE_SHIFT, entity_id)
        return candidate if graph.has_node(candidate) else None
    if disruption_type == DisruptionType.QUALITY_DEVIATION:
        quality_candidate = make_node_id(NODE_TYPE_QUALITY, entity_id)
        if graph.has_node(quality_candidate):
            return quality_candidate
        line_candidate = make_node_id(NODE_TYPE_LINE, entity_id)
        return line_candidate if graph.has_node(line_candidate) else None

    # Generic lookup order when disruption_type is omitted
    for node_type in (
        NODE_TYPE_MACHINE,
        NODE_TYPE_MATERIAL,
        NODE_TYPE_SHIFT,
        NODE_TYPE_LINE,
        NODE_TYPE_QUALITY,
        NODE_TYPE_ORDER,
    ):
        candidate = make_node_id(node_type, entity_id)
        if graph.has_node(candidate):
            return candidate
    return None


def get_downstream_dependencies(
    graph: nx.DiGraph,
    entity_id: str,
    *,
    disruption_type: DisruptionType | None = None,
) -> list[str]:
    """Traverse downstream dependencies from ``entity_id`` in BFS order.

    Handles missing entities and cycles/duplicate paths safely without raising.
    Returns namespaced downstream node IDs excluding the starting node itself.
    """
    start_node = resolve_entity_node(graph, entity_id, disruption_type)
    if start_node is None:
        return []

    visited: set[str] = {start_node}
    queue: deque[str] = deque([start_node])
    downstream: list[str] = []

    while queue:
        current = queue.popleft()
        for neighbor in sorted(graph.successors(current)):
            if neighbor not in visited:
                visited.add(neighbor)
                downstream.append(neighbor)
                queue.append(neighbor)

    return downstream


def get_affected_production_lines(
    graph: nx.DiGraph,
    entity_id: str,
    *,
    disruption_type: DisruptionType | None = None,
) -> list[str]:
    """Return deduplicated production line IDs directly affected by ``entity_id``."""
    start_node = resolve_entity_node(graph, entity_id, disruption_type)
    if start_node is None:
        return []

    line_ids: list[str] = []
    seen: set[str] = set()

    nodes_to_inspect = [start_node, *get_downstream_dependencies(graph, start_node)]
    for node_id in nodes_to_inspect:
        attrs = graph.nodes[node_id]
        if attrs.get("node_type") == NODE_TYPE_LINE:
            raw_id = str(attrs["entity_id"])
            if raw_id not in seen:
                seen.add(raw_id)
                line_ids.append(raw_id)

    return line_ids


def get_affected_customer_orders(
    graph: nx.DiGraph,
    entity_id: str,
    *,
    disruption_type: DisruptionType | None = None,
    active_only: bool = False,
) -> list[str]:
    """Return deduplicated customer order IDs downstream of ``entity_id``.

    Args:
        graph: Dependency DiGraph returned by ``build_dependency_graph``.
        entity_id: Target entity identifier (raw or namespaced).
        disruption_type: Optional disruption category for namespace disambiguation.
        active_only: When True, exclude already fulfilled orders
            (``remaining_quantity == 0``).
    """
    start_node = resolve_entity_node(graph, entity_id, disruption_type)
    if start_node is None:
        return []

    order_ids: list[str] = []
    seen: set[str] = set()

    nodes_to_inspect = [start_node, *get_downstream_dependencies(graph, start_node)]
    for node_id in nodes_to_inspect:
        attrs = graph.nodes[node_id]
        if attrs.get("node_type") == NODE_TYPE_ORDER:
            if active_only and int(attrs.get("remaining_quantity", 0)) <= 0:
                continue
            raw_id = str(attrs["entity_id"])
            if raw_id not in seen:
                seen.add(raw_id)
                order_ids.append(raw_id)

    return order_ids


def get_dependency_path(
    graph: nx.DiGraph,
    entity_id: str,
    *,
    disruption_type: DisruptionType | None = None,
    active_orders_only: bool = False,
) -> list[str]:
    """Return an ordered, deduplicated propagation path from entity to orders."""
    start_node = resolve_entity_node(graph, entity_id, disruption_type)
    if start_node is None:
        return []

    lines = get_affected_production_lines(graph, start_node)
    orders = get_affected_customer_orders(
        graph,
        start_node,
        active_only=active_orders_only,
    )
    start_raw = str(graph.nodes[start_node].get("entity_id", entity_id))

    ordered: list[str] = []
    for item in [start_raw, *lines, *orders]:
        if item not in ordered:
            ordered.append(item)
    return ordered


def serialize_dependency_graph(graph: nx.DiGraph) -> dict[str, list[dict[str, Any]]]:
    """Return JSON-serializable nodes and edges for optional frontend visualization."""
    nodes: list[dict[str, Any]] = []
    for node_id, attrs in graph.nodes(data=True):
        entry = {"id": str(node_id)}
        for key, value in attrs.items():
            entry[str(key)] = _json_safe(value)
        nodes.append(entry)

    edges: list[dict[str, Any]] = []
    for source, target, attrs in graph.edges(data=True):
        entry = {
            "source": str(source),
            "target": str(target),
        }
        for key, value in attrs.items():
            entry[str(key)] = _json_safe(value)
        edges.append(entry)

    return {"nodes": nodes, "edges": edges}
