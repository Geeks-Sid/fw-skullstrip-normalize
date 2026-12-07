"""Fake the Flywheel SDK and gear context; nothing here talks to a server."""
import io
import json
import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import nibabel as nib
import numpy as np
import pytest

# main.py and run_level.py build flywheel.GearContext() at import time
sys.modules["flywheel"] = MagicMock(name="flywheel")
sys.modules["fw_core_client"] = MagicMock(name="fw_core_client")
sys.modules["flywheel_gear_toolkit"] = MagicMock(name="flywheel_gear_toolkit")

from fw_skullstrip_normalize import main as main_mod  # noqa: E402


@pytest.fixture
def gear(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "output").mkdir()

    # bright 'skull' shell around a dim 'brain', plus its mask
    data = np.full((8, 8, 8), 1000.0, dtype=np.float32)
    brain = (slice(2, 6),) * 3
    data[brain] = np.arange(1, 65, dtype=np.float32).reshape(4, 4, 4)
    mask = np.zeros((8, 8, 8), dtype=np.uint8)
    mask[brain] = 1
    affine = np.diag([2.0, 2.0, 2.0, 1.0])
    in_path = tmp_path / "sub-01_T1w.nii.gz"
    mask_path = tmp_path / "mask.nii.gz"
    nib.save(nib.Nifti1Image(data, affine), str(in_path))
    nib.save(nib.Nifti1Image(mask, affine), str(mask_path))

    # run() reads the hard-coded /flywheel/v0/config.json
    config = {"inputs": {"input-file": {"location": {"path": str(in_path)}},
                         "brain-mask": {"location": {"path": str(mask_path)}}}}
    real_open = open
    monkeypatch.setattr(
        main_mod, "open",
        lambda p, *a, **k: io.StringIO(json.dumps(config)) if p == "/flywheel/v0/config.json" else real_open(p, *a, **k),
        raising=False,
    )

    monkeypatch.setattr(main_mod, "get_analysis_run_level_and_hierarchy", lambda *a: {
        "acquisition_label": "acq", "subject_label": "sub", "session_label": "ses",
        "project_label": "proj", "group": "grp"})

    acq = MagicMock(name="processed_acquisition")
    acq.reload.return_value = acq
    acq.uploaded = {}

    def upload_file(path):  # strict: the real SDK takes no other arguments here
        acq.uploaded["name"] = os.path.basename(path)
        acq.uploaded["data"] = np.asarray(nib.load(path).dataobj)

    acq.upload_file.side_effect = upload_file
    monkeypatch.setattr(main_mod, "fw", SimpleNamespace(lookup=lambda path: acq))

    ctx = MagicMock(name="gear_context")
    ctx.destination = {"id": "dest"}
    return SimpleNamespace(ctx=ctx, acq=acq)
