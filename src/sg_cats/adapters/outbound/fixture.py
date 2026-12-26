from sg_cats.shared.records import FileSnapshot, Observation, Work

SAMPLE = Work(FileSnapshot(1, 1, "synthetic-image-v1"))


class FixtureAnalyser:
    def observe(self, request):
        if request != SAMPLE:
            raise ValueError("Only the synthetic fixture is available")
        return Observation("Fictional observation tower")
