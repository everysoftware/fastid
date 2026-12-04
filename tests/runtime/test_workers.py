"""Standalone worker configuration tests without application/DB initialization."""
# ruff: noqa: PT009 -- Standalone unittest runner deliberately avoids application fixtures.
import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


class WorkerLoopTests(unittest.TestCase):
    def load_worker(self, value: str | None = None) -> type:
        base = types.ModuleType("uvicorn_worker")
        base.UvicornWorker = type("UvicornWorker", (), {})
        filename = Path(__file__).resolve().parents[2] / "fastid/core/workers.py"
        spec = importlib.util.spec_from_file_location("tested_fastid_workers", filename)
        module = importlib.util.module_from_spec(spec)
        env = {} if value is None else {"FASTID_UVICORN_LOOP": value}
        with patch.dict(sys.modules, {"uvicorn_worker": base}), patch.dict(os.environ, env, clear=True):
            spec.loader.exec_module(module)
        return module.MyUvicornWorker

    def test_default_loop_is_asyncio_for_stable_high_concurrency(self) -> None:
        self.assertEqual(self.load_worker().CONFIG_KWARGS["loop"], "asyncio")

    def test_explicit_uvloop_override_preserves_other_transport_settings(self) -> None:
        worker = self.load_worker("uvloop")
        self.assertEqual(worker.CONFIG_KWARGS["loop"], "uvloop")
        self.assertEqual(worker.CONFIG_KWARGS["http"], "httptools")
        self.assertTrue(worker.CONFIG_KWARGS["proxy_headers"])


if __name__ == "__main__":
    unittest.main()
