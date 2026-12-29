#!/bin/bash
# After every change in static/ (css, js, pictures, templates): copies the files for nginx and joins css and js. Run as root.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-/websites_dir/st_forums3/env-django52/bin/python}
umask 022
$PY manage.py check --deploy --fail-level ERROR 2>&1 | grep -v "^$" | tail -3
$PY manage.py collectstatic --noinput --ignore templates | tail -1
$PY manage.py compress --force | tail -1
echo "ready. Load new code with: systemctl restart forums-web"
