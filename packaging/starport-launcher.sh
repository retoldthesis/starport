#!/bin/sh
export PYTHONPATH="/usr/lib/starport${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m starport "$@"
