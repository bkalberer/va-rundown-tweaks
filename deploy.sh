#!/bin/sh
# Copy the integration into Home Assistant's config (mounted at ../hamount).
# Python changes need a Home Assistant restart; www/ changes reach open
# screens after the restart too, since the version is a hash of www/.
set -e
cd "$(dirname "$0")"
python3 -m pytest -q -p no:cacheprovider
rsync -rt --inplace --delete --exclude __pycache__ custom_components/va_rundown_tweaks/ ../hamount/custom_components/va_rundown_tweaks/
echo "Deployed. Restart Home Assistant to load it."
