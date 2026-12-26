from sg_cats.adapters.outbound.fixture import SAMPLE


def tick(app):
    return app.workflow.run(SAMPLE)
