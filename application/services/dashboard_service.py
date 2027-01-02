"""Read-only graph projection for the local model explorer."""
from rdflib import RDF, URIRef
from application import store
from application.cim_profile.cim_profile import local_name


def state() -> dict:
    with store.lock:
        graph = store.graph
        cim = store.profile.cim
        typed = {s: t for s, t in graph.subject_objects(RDF.type)
                 if isinstance(s, URIRef) and str(t).startswith(str(cim))}
        nodes = [
            {"id": str(s), "uid": local_name(s), "type": local_name(t),
             "name": str(graph.value(s, cim["IdentifiedObject.name"]) or local_name(s))}
            for s, t in sorted(typed.items(), key=lambda item: (str(item[1]), str(item[0])))
        ]
        links = [
            {"source": str(s), "target": str(o), "property": local_name(p)}
            for s, p, o in sorted(graph, key=lambda triple: tuple(map(str, triple)))
            if s in typed and o in typed and p != RDF.type
        ]
        return {
            "version": store.version(),
            "triples": len(graph),
            "classes": len({n["type"] for n in nodes}),
            "resources": nodes,
            "links": links,
            "has_profile": bool(store.profile.classes()),
            "has_shapes": bool(len(store.shapes)),
            "history_count": len(store.history),
        }
