# Deploy Deploy.

Automatically runs by Github Actions
g
```TEXT
cd infra/automation-sandbox-DEV
terraform init
terraform refresh
terraform plan
terraform apply -auto-approve
```