"""Stage the original ShippingCalc experiment in a fresh output directory."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
stage = Path(sys.argv[1]).resolve()
stage.mkdir(parents=True, exist_ok=False)
inputs = stage / 'inputs'
for version in ('v1', 'v2'):
    shutil.copytree(HERE / version, inputs / version)
hashes = {p.relative_to(inputs).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
          for p in inputs.rglob('*') if p.is_file()}
(inputs / 'input-sha256.json').write_text(json.dumps(hashes, indent=2), 'utf8')
lab = stage / 'lab'
for name in ('oracle_guard', 'fixtures/baselines'):
    shutil.copytree(ROOT / name, lab / name)
shutil.copyfile(ROOT / 'requirements.txt', lab / 'requirements.txt')
shutil.copytree(HERE / 'shipping_case', lab / 'shipping_case')
for script in ('run.py', 'summarize.py'):
    shutil.copyfile(HERE / script, stage / script)
    subprocess.run([sys.executable, str(stage / script)], cwd=stage, check=True)
