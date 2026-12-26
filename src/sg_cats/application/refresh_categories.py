import time
from dataclasses import fields
from sg_cats.domains.categories.ports import Index, Commons, Generations
from sg_cats.shared.records import Work, GraphWork


def pin_work(store: Generations, work: Work) -> GraphWork:
    if isinstance(work, GraphWork):
        return work
    inputs = {field.name: getattr(work, field.name) for field in fields(Work)}
    return GraphWork(**inputs, graph_generation=store.pin())


def refresh(index: Index, source: Commons, force=False):
    with index.writer():
        stamp = index.completed()
        if force or stamp is None or time.time() - stamp > 86400:
            index.rebuild(source.children, seed=False)


def build(index: Index, fetch, seed=False):
    with index.writer():
        index.rebuild(fetch, seed)
