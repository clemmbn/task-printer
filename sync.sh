#!/bin/bash
PI_HOST="clemmbn@raspzero.local"
PI_PATH="~/Desktop/Printer/task-printer"

rsync -avz \
  --exclude-from='.syncignore' \
  ./ \
  $PI_HOST:$PI_PATH
