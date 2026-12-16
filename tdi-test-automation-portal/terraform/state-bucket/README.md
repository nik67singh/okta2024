# Terraform state bucket bootstrap

Creates `tdi-portal-terraform-state`, the S3 bucket `../main.tf`'s `backend
"s3"` block reads state from. Chicken-and-egg: this module's own state cannot
live in the bucket it creates, so it uses a local backend and is applied once,
by hand, ahead of everything else in `../`.

```bash
cd terraform/state-bucket
terraform init
terraform apply
```

After the bucket exists, initialize the parent module against it:

```bash
cd ../
terraform init \
  -backend-config="bucket=tdi-portal-terraform-state" \
  -backend-config="key=tdi-test-automation-portal/terraform.tfstate"
```

Keep this directory's own `terraform.tfstate` (local, gitignored) — it is the
only record of this bucket's Terraform-managed state. Losing it doesn't lose
the bucket (S3 versioning is on), but a future change here would need `import`
without it.
