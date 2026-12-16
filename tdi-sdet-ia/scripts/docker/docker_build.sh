#!/bin/bash

cd "$(dirname "$0")/../.." || exit 1
docker build -t tdi-sdet-ia .