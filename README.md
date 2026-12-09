<img width="1200" height="750" alt="PipelineGPT-Network" src="https://github.com/user-attachments/assets/73de75ab-27eb-4700-9a93-ff8895561587" />
# PipelineGPT: Bedrock RAG assistant for CI/CD failures

An AI assistant that explains CI/CD pipeline failures and suggests fixes, grounded in internal runbooks, with every deploy gated by an automated quality eval.

## Architecture
```
Runbooks (Markdown) -> S3 -> Bedrock Knowledge Base (Titan Embeddings V2 + S3 Vectors)
                                          |
Question -> AWS Lambda (Python, boto3) -> RetrieveAndGenerate (Amazon Nova Lite) -> answer + cited sources
                                          ^
GitHub Actions (OIDC, no stored keys) -> deploy Lambda -> run eval -> fail build if quality drops
```

## What it demonstrates
- **Bedrock APIs:** `Converse` (bedrock-runtime) and `RetrieveAndGenerate` (bedrock-agent-runtime) via boto3
- **RAG:** Bedrock Knowledge Base over S3 runbooks, with source citations in every answer
- **Inference deployment:** serverless Lambda endpoint with a least-privilege IAM role
- **CI/CD:** GitHub Actions with OIDC federation to AWS, automated deploy, and an LLM eval quality gate

## Repo layout
| Path | Purpose |
|---|---|
| `app/ask.py` | Direct model call with the Converse API |
| `app/rag.py` | RAG query against the Knowledge Base |
| `app/handler.py` | Lambda entry point |
| `eval/` | Test cases and an eval script used as a deploy gate |
| `infra/` | IAM trust and permission policies |
| `runbooks/` | Source documents for the Knowledge Base |
| `.github/workflows/deploy.yml` | CI/CD pipeline |

## Try it
```bash
aws lambda invoke --function-name pipelinegpt --cli-binary-format raw-in-base64-out \
  --payload '{"question":"npm ci fails with ENOENT"}' out.json && cat out.json
```

## Lessons learned
- LLM output varies between runs, so eval checks test meaning (key terms and the cited source) rather than exact wording.
- Knowledge Bases can't be created by the root user, so all work uses a dedicated IAM identity.

