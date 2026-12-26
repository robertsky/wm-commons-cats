import os
from dataclasses import dataclass, field
from sg_cats.adapters.outbound.catalogue import Catalogue
from sg_cats.adapters.outbound.database import Database
from sg_cats.adapters.outbound.fixture import FixtureAnalyser
from sg_cats.adapters.outbound.graph_store import GraphStore
from sg_cats.application.observability.ports import Disabled
from sg_cats.application.workflows.image_analysis import PythonRunner
from sg_cats.application.workflows.ports import Workflow


@dataclass(frozen=True)
class Settings:
    profile: str = "sqlite"
    location: str = field(default="var/db/catalogue.sqlite", repr=False)

    @classmethod
    def environment(cls):
        profile = os.getenv("SG_CATS_PROFILE", "sqlite")
        if profile == "sqlite":
            return cls(profile, os.getenv("SG_CATS_DB", cls.location))
        if profile == "postgresql" and os.getenv("SG_CATS_DSN"):
            return cls(profile, os.environ["SG_CATS_DSN"])
        raise ValueError("Invalid storage profile or missing trial DSN")


@dataclass
class App:
    jobs: Catalogue
    workflow: Workflow
    graphs: GraphStore


def build(settings=None, clock=None):
    settings = settings or Settings.environment()
    jobs = Catalogue(Database(settings.profile, settings.location, clock))
    return App(jobs, PythonRunner(jobs, FixtureAnalyser(), Disabled()), GraphStore(jobs.db))
