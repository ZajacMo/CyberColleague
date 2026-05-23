#!/bin/sh
set -e

# Default to running the server if no command provided
if [ "$#" -eq 0 ]; then
    set -- cybercolleague server
fi

exec "$@"
