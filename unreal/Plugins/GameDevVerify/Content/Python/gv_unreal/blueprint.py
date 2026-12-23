"""Inspect authored K2 graphs through Unreal 5.9's Blueprint editor API, without compiling or saving."""
from dataclasses import dataclass

import unreal

from gv_unreal import common


@dataclass
class Node:
    kind: str
    reference: str
    has_input: bool
    outputs: dict  # exec pin name -> destination node paths
    bound: bool = False

    @property
    def custom(self):
        return self.reference.removeprefix("entry Custom|") if self.reference.startswith("entry Custom|") else ""

    def targets(self):
        return {key for links in self.outputs.values() for key in links}


def snapshot(bp):
    lib = unreal.BlueprintEditorLibrary
    nodes = {}
    graphs = lib.list_graphs(bp)

    def is_exec(pin):
        return lib.pin_type_to_text(pin.get_pin_type()).lower() == "exec"

    for graph in graphs:
        editor = unreal.BlueprintGraphEditor.get_graph_editor(graph)
        for obj in editor.list_all_nodes():
            inputs = any(is_exec(pin) for pin in lib.list_input_pins(obj))
            outputs, bound = {}, False
            for pin in lib.list_output_pins(obj):
                name = str(pin.get_pin_name())
                if is_exec(pin):
                    outputs[name] = [p.get_owning_node().get_path_name() for p in pin.list_connected_pins()]
                elif name == "OutputDelegate":
                    bound = bool(pin.list_connected_pins())
            if inputs or outputs or isinstance(obj, unreal.K2Node_FunctionEntry):
                nodes[obj.get_path_name()] = Node(obj.get_class().get_name(), lib.get_node_reference(obj),
                                                   inputs, outputs, bound)

    # Only direct Blueprint Interfaces have a contract here. Native defaults and inherited
    # implementations may live entirely outside the graphs being inspected.
    contracts = []
    for cls in lib.list_implemented_interfaces(bp):
        interface, is_bp = lib.get_blueprint_for_class(cls)
        if is_bp:
            for fn in lib.list_functions(interface):
                contracts.append((interface.get_path_name().split(".")[0], str(fn.name)))
    implemented = set()
    if contracts:
        implemented = {str(f.name) for f in [*lib.list_events(bp), *lib.list_functions(bp)] if f.is_implemented}
    return len(graphs), nodes, contracts, implemented


def walk(edges, starts):
    pending, seen = list(starts), set()
    while pending:
        key = pending.pop()
        if key not in seen:
            seen.add(key)
            pending.extend(edges.get(key, ()))
    return seen


def pin_order(name):
    return int(name.rsplit("_", 1)[-1]) if name.rsplit("_", 1)[-1].isdigit() else 0


def called_elsewhere(path, events, calls, referencers, names):
    """The custom events of the Blueprint at path that something else calls. calls: package -> the functions its
    nodes call. names(package, event): whether a referencer that wasn't inspected (a map, an animation, a Blueprint
    outside "files") has the event's name in it. A Blueprint's child calls its parent's events as its own."""
    found = set()
    for event in events:
        want = (path + "." + event).casefold()
        for package in referencers:
            if package == path:
                continue
            if package in calls:
                hit = want in calls[package] or ("self." + event).casefold() in calls[package]
            else:
                hit = names(package, event)
            if hit:
                found.add(event.casefold())
                break
    return found


def judge(path, nodes, contracts, implemented, cfg, called=()):
    found = []

    def issue(check, key, message, level="fail"):
        found.append(common.finding("blueprint_" + check, level, "code", key + " " + message, key))

    edges = {k: n.targets() for k, n in nodes.items()}
    incoming = {t for links in edges.values() for t in links}
    events = {n.custom.casefold(): k for k, n in nodes.items() if n.custom}
    external = {name.casefold() for name in cfg.get("external_events", [])} | set(called)
    roots = set()
    for key, node in nodes.items():
        if node.has_input and key not in incoming:
            issue("unconnected", key, "%s has no incoming execution wire" % node.reference)
        if node.kind in ("K2Node_ExecutionSequence", "K2Node_IfThenElse"):
            used = [pin_order(pin) for pin, links in node.outputs.items() if links]
            for pin, links in node.outputs.items():
                if not links:
                    # A one-sided branch and a Sequence's spare last pins are common and harmless. A gap before a
                    # Sequence pin that is used looks like a wire that came off.
                    spare = used and (node.kind == "K2Node_IfThenElse" or pin_order(pin) > max(used))
                    issue("unconnected", key, "leaves %s unconnected" % pin, "note" if spare else "warn" if used else "fail")
        if node.custom:
            if node.bound or node.custom.casefold() in external or (path + "." + node.custom).casefold() in external:
                roots.add(key)
            if not edges[key]:
                issue("unconnected", key, "custom event %s has no execution output connected" % node.custom)
        elif not node.has_input:
            roots.add(key)
            # Unreal adds empty, disabled native events to a fresh Event Graph.
            if node.kind in ("K2Node_EnhancedInputAction", "K2Node_InputAction", "K2Node_InputKey",
                              "K2Node_ComponentBoundEvent", "K2Node_ActorBoundEvent") and not edges[key]:
                issue("unconnected", key, "%s has no execution output connected" % node.reference)
        elif node.kind == "K2Node_CallFunction" and node.reference.startswith("self."):
            target = events.get(node.reference[5:].casefold())
            if target:
                edges[key].add(target)

    # A closed loop can have an incoming wire on every node and still have no entry.
    # Exclude chains already explained by a disconnected input or an uncalled event.
    starts = {key for key, node in nodes.items() if not node.has_input or key not in incoming}
    covered = walk(edges, starts)
    for key in nodes:
        if key not in covered:
            issue("unconnected", key, "belongs to an execution path with no entry")
            covered.update(walk(edges, [key]))

    reachable = walk(edges, roots)
    for key in events.values():
        if key not in reachable:
            issue("unreachable_event", key, "custom event %s has no reachable local caller or delegate binding" %
                  nodes[key].custom, "fail" if cfg.get("strict_events") else "warn")

    for interface, method in contracts:
        name = interface + "." + method
        handlers = [k for k, n in nodes.items() if n.reference == "entry " + name]
        if method not in implemented:
            # Unreal allows it: a call does nothing and returns defaults.
            issue("interface", path, "does not implement " + name, "fail" if cfg.get("strict_interfaces") else "note")
        elif not handlers:
            issue("interface", path, "does not implement " + name)
        elif not any(not nodes[k].outputs or edges[k] for k in handlers):
            issue("interface", handlers[0], "implements %s but its execution output is disconnected" % name)
        else:
            for key in handlers:
                if nodes[key].kind == "K2Node_FunctionEntry" and nodes[key].outputs:
                    graph = key.rsplit(".", 1)[0]
                    returns = {k for k, n in nodes.items() if n.kind == "K2Node_FunctionResult"
                               and k.rsplit(".", 1)[0] == graph}
                    if returns and not returns.intersection(walk(edges, [key])):
                        issue("interface", key, "cannot reach a return node for " + name)
    return found


def run(argv):
    cfg = common.config(argv)
    if not isinstance(cfg, dict) or any(not isinstance(cfg.get(k, False), bool) for k in ("strict_events", "strict_interfaces")):
        raise ValueError("blueprint expects a config object with optional booleans strict_events and strict_interfaces")
    for option in ("files", "external_events"):
        values = cfg.get(option, [])
        if not isinstance(values, list) or any(not isinstance(s, str) or not s.strip() for s in values):
            raise ValueError("%s must be a list of names" % option)
    found, lines = [], []
    total = 0
    read = {}
    for data in common.assets(cfg.get("files", []), ["Blueprint", "WidgetBlueprint", "AnimBlueprint"]):
        if data.get_tag_value("BlueprintType") == "BPTYPE_Interface":
            continue
        path = str(data.package_name)
        try:
            bp = data.get_asset()
            if not bp or not bp.generated_class():
                raise ValueError("no generated class, check load and compiler errors")
            graphs, nodes, contracts, implemented = read[path] = snapshot(bp)
            lines.append("%s  %d graph(s), %d execution node(s), %d interface method(s)" %
                         (path, graphs, len(nodes), len(contracts)))
            total += graphs
        except Exception as exc:  # Keep checking the other assets, and never pass partial coverage.
            found.append(common.finding("blueprint_inspection", "fail", "code", "%s: %s" % (path, exc), path))
    # Judged once every Blueprint is read: an event one leaves uncalled may be called by another.
    calls = {path: {n.reference.casefold() for n in nodes.values() if n.has_input} for path, (_, nodes, _, _) in read.items()}
    for path, (_, nodes, contracts, implemented) in read.items():
        events = [n.custom for n in nodes.values() if n.custom]
        called = called_elsewhere(path, events, calls, common.referencers(path), common.package_names) if events else ()
        found.extend(judge(path, nodes, contracts, implemented, cfg, called))
    looked = "Looked at %d graph(s) across %d Blueprint(s)." % (total, len(lines))
    common.finish("blueprint", {"count": total, "lines": lines, "findings": found, "looked_at": looked,
                                "data": {"lines": lines, "looked_at": looked}}, cfg)
