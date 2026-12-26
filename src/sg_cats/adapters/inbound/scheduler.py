from sg_cats.adapters.outbound.fixture import SAMPLE
from sg_cats.application.refresh_categories import refresh


def refresh_categories(index, source):
    refresh(index, source)


def tick(app):
    return app.workflow.run(SAMPLE)
