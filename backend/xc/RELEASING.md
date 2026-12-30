# XC release checklist

Build from the repository root in an isolated Python 3.11 environment. The
worker uses the sources under backend/xc at image build time. Its ONNX file,
site catalogue and weather schema come from the deployment, so workers never
need a Hub token or internet access for model loading.

```bash
python -m pip install -r backend/requirements-worker.txt backend/packages/*.whl ./backend/xc pytest build twine
PYTHONPATH=backend:backend/xc python -m pytest -q backend/xc/tests
python -m build backend/xc
python -m twine check backend/xc/dist/*.whl backend/xc/dist/*.tar.gz
python backend/xc/build_release.py backend/xc/dist/xc-model OWNER/xc
```

Replace OWNER/xc with the destination ID. The builder requires an unused
directory. It exports only inference files, a model card, an archived aggregate
evaluation and a reproducible example. The example uses GFS 2026-12-30 00 UTC
f009, f012 and f015 sampled at 50.5 N, 13.75 E. Refresh the evaluation when
changing weights. Check the training cutoff before claiming held-out metrics.

The MIT license covers the weights, site catalogue and Python package.
Include the root LICENSE and check the Hub model card for the MIT badge.
The Hub bundle includes the Python package source. PyPI publication is optional.
For a new repository, create it privately and review the uploaded files before
making it public. For subsequent releases, skip creation and use a new version tag.

```bash
hf repos create OWNER/xc --private
hf upload OWNER/xc backend/xc/dist/xc-model .
hf repos tag create OWNER/xc v1.0.0
```
