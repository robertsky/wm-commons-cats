import os
from dataclasses import dataclass, field
from pathlib import Path
from sg_cats.adapters.outbound.benchmark_store import JsonBenchmarkStore
from sg_cats.adapters.outbound.catalogue import Catalogue
from sg_cats.adapters.outbound.database import Database
from sg_cats.adapters.outbound.discovery_store import DiscoveryStore
from sg_cats.adapters.outbound.filesystem import LocalStorage
from sg_cats.adapters.outbound.fixture import FixtureAnalyser
from sg_cats.adapters.outbound.graph_store import GraphStore
from sg_cats.application.observability.ports import Disabled
from sg_cats.application.workflows.image_analysis import PythonRunner
from sg_cats.application.workflows.ports import Workflow


@dataclass(frozen=True)
class Settings:
    profile: str = "sqlite"
    location: str = field(default="var/db/catalogue.sqlite", repr=False)
    var_dir: str = "var"

    @classmethod
    def environment(cls):
        profile = os.getenv("SG_CATS_PROFILE", "sqlite")
        var_dir = os.getenv("SG_CATS_VAR", cls.var_dir)
        if profile == "sqlite":
            return cls(profile, os.getenv("SG_CATS_DB", cls.location), var_dir)
        if profile == "postgresql" and os.getenv("SG_CATS_DSN"):
            return cls(profile, os.environ["SG_CATS_DSN"], var_dir)
        raise ValueError("Invalid storage profile or missing trial DSN")


@dataclass
class App:
    jobs: Catalogue
    workflow: Workflow
    graphs: GraphStore
    discovery: DiscoveryStore
    storage: LocalStorage
    benchmarks: JsonBenchmarkStore


def build(settings=None, clock=None):
    settings = settings or Settings.environment()
    jobs = Catalogue(Database(settings.profile, settings.location, clock))
    storage = LocalStorage(Path(settings.var_dir))
    benchmarks = JsonBenchmarkStore(Path(settings.var_dir) / "benchmarks" / "annotations.json")
    return App(
        jobs,
        PythonRunner(jobs, FixtureAnalyser(), Disabled()),
        GraphStore(jobs.db),
        DiscoveryStore(jobs.db),
        storage,
        benchmarks,
    )
