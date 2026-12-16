#!/bin/bash

if [ ! -f "local/prisma_certificates.pem" ]; then
  curl -fl https://okta-private-ca.s3.amazonaws.com/prisma_certificates.pem -o local/prisma_certificates.pem
fi