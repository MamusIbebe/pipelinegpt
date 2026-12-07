# Terraform AccessDenied

## Symptom
`terraform apply` fails with "AccessDenied: User ... is not authorized to perform: s3:CreateBucket" (or another action).

## Cause
The IAM role the pipeline uses is missing the permission for that action.

## Fix
1. Read the error to find the exact action, such as `s3:CreateBucket`.
2. Add that action to the pipeline role's IAM policy (least privilege, scoped to the resource).
3. Re-run the pipeline. Check with `aws sts get-caller-identity` that the expected role is in use.