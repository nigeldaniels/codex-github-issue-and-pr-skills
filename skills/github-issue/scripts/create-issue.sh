#!/bin/sh
set -eu

# Let gh consume stdin directly so an interruption cannot strand an issue draft.
exec gh issue create "$@" --body-file -
