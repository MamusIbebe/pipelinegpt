# Docker push denied to ECR

## Symptom
`docker push` fails with "denied: Your authorization token has expired" or "no basic auth credentials".

## Cause
Docker isn't logged in to Amazon ECR, or the login token expired (it lasts 12 hours).

## Fix
1. Log in before pushing:
   `aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-east-1.amazonaws.com`
2. Check that the pipeline role has `ecr:GetAuthorizationToken` and `ecr:PutImage`.
3. Make sure the ECR repository exists and the image tag matches it.