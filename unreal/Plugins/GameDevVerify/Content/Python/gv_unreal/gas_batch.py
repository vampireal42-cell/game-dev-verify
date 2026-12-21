"""Run one simultaneous GAS batch in a listen-server PIE session."""
from pathlib import Path
import tempfile

import unreal

from gv_unreal import common, coop, play


class Batch(coop.Session):
    check = "gas_batch"

    def __init__(self, cfg):
        super().__init__(cfg)
        self.core = common.core("gas_batch")
        if not hasattr(unreal, "GVBatchProbe"):
            raise ValueError("run gv-unreal gas_batch to build and load the GAS module")
        self.temp = tempfile.TemporaryDirectory(prefix="gv-batch-")
        self.folder = Path(self.temp.name)
        self.core.prepare(cfg, self.folder)
        self.evidence = None

    def advance(self, worlds, now):
        if set(worlds) != set(self.labels):
            return self.end("peer disconnected during batch")
        for peer in self.labels:
            unreal.GVBatchProbe.pump(worlds[peer], str(self.folder))
        if self.core.complete(self.folder):
            self.evidence = self.core.read(self.folder)
            self.end(None)

    def report(self, code):
        self.temp.cleanup()
        if hasattr(self, "handle"):
            self.run.read_log()
        errors = play.errors_to_findings("gas_batch_peer", self.run, self.check)
        errors.extend(common.finding("gas_batch_peer", "fail", "network", p) for p in self.problems)
        common.finish(self.check, self.core.result(self.cfg, self.evidence, False, errors), self.cfg)
        common.done()


def run(argv):
    try:
        session = Batch(common.config(argv))
    except Exception as exc:
        error = common.finding("gas_batch_config", "fail", "code", str(exc))
        common.finish("gas_batch", {"count": 0, "findings": [error], "lines": [], "looked_at": str(exc)}, {})
        return common.done()
    try:
        session.start()
    except Exception as exc:
        session.end("could not start batch: %s" % exc)
