#!/usr/bin/env sh
set -e

# Home Assistant Supervisor writes the add-on's configured options (from the
# "Configuration" tab in the UI) to /data/options.json. The bridge itself has
# no idea about Home Assistant - it only knows how to read plain environment
# variables (see aquacontrol_bridge/config.py::load_config_from_env). This
# script is the only HA-specific glue: translate options.json -> env vars,
# then hand off to the exact same headless entry point the standalone Docker
# image uses.
eval "$(python3 - <<'PY'
import json

with open('/data/options.json') as f:
    opts = json.load(f)


def esc(value):
    return str(value).replace("'", "'\\''")


print(f"export AQUACONTROL_EMAIL='{esc(opts.get('aquacontrol_email', ''))}'")
print(f"export AQUACONTROL_PASSWORD='{esc(opts.get('aquacontrol_password', ''))}'")
print(f"export EHEIM_HUB_HOST='{esc(opts.get('eheim_hub_host', 'eheimdigital.local'))}'")
print(f"export STATUS_POLL_SECONDS='{esc(opts.get('status_poll_seconds', 20))}'")
print(f"export COMMAND_POLL_SECONDS='{esc(opts.get('command_poll_seconds', 5))}'")
PY
)"

# Same AquaControl Supabase project as the web app and the Windows bridge -
# this is the public anon key (safe to ship, protected by Postgres RLS), not
# a secret.
export SUPABASE_URL="https://qqyofzzymgnvbsvcriaw.supabase.co"
export SUPABASE_ANON_KEY="sb_publishable_4RQYjCwlMohjKgfe8CrceQ_JYGBKy1U"

if [ -z "$AQUACONTROL_EMAIL" ] || [ -z "$AQUACONTROL_PASSWORD" ]; then
  echo "[aquacontrol-bridge] Vul eerst je AquaControl e-mail en wachtwoord in via het tabblad 'Configuratie' van deze add-on, en start daarna opnieuw."
  exit 1
fi

exec aquacontrol-bridge
