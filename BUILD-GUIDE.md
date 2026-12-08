# PipelineGPT: How I Built It, Step by Step

PipelineGPT is an AI assistant that explains CI/CD pipeline failures and suggests a fix. Its answers come from a set of internal runbooks, and each answer lists the runbook it used. Every deploy goes through GitHub Actions, and the pipeline fails if an automated AI quality check doesn't pass.

This guide records how I built it, with a screenshot of each stage. You can follow it to rebuild the project from zero.

**Skills this project shows**

| Skill | Where it shows up |
|---|---|
| Building with Bedrock APIs | `Converse` API in `app/ask.py`, `RetrieveAndGenerate` API in `app/rag.py` (Python, boto3) |
| Retrieval-augmented generation (RAG) | Bedrock Knowledge Base over runbooks in S3, with Titan Text Embeddings V2 and an S3 Vectors store. Answers cite their source. |
| Deploying an inference workflow | AWS Lambda function with its own least-privilege IAM role, logs in CloudWatch |
| Plugging a foundation model into enterprise CI/CD | GitHub Actions logs in to AWS with OIDC (no stored keys), deploys the Lambda, then runs an LLM eval as a quality gate |

---

## Architecture

```
Runbooks (Markdown) -> S3 bucket -> Bedrock Knowledge Base (Titan Embeddings V2 + S3 Vectors)
                                              |
Question -> AWS Lambda (Python, boto3) -> RetrieveAndGenerate (Amazon Nova Lite) -> answer + cited sources
                                              ^
git push -> GitHub Actions (OIDC, no stored keys) -> deploy Lambda -> run eval -> fail build if quality drops
```

**What I used:** AWS (Bedrock, S3, Lambda, IAM, CloudWatch), Amazon Nova Lite, Titan Text Embeddings V2, Python 3.12 with boto3, GitHub Actions, and an Ubuntu Server VM with VS Code Remote-SSH. Region: `us-east-1`.

**Cost:** a few cents. Nova Lite and Titan embeddings cost very little at this scale, and I deleted every resource at the end (see step 8).

> In the commands below, replace `<ACCOUNT_ID>` with your 12-digit AWS account ID.

---

## Step 1: Set up AWS and the command line

1. Create an AWS account and set a **$5 monthly budget alert** (Billing, then Budgets, then the "Monthly cost budget" template).
2. In IAM, create a user called `pipelinegpt-admin` for the command line. Never use the root user. Bedrock Knowledge Bases can't be created by the root user anyway.
3. Create an access key for that user (choose "Command Line Interface").
4. On the Ubuntu VM, install AWS CLI v2 and connect it:

```bash
aws configure
```
Use region `us-east-1` and output `json`. Then check it:
```bash
aws sts get-caller-identity
```
It should print an ARN that ends in `user/pipelinegpt-admin`.

![01: IAM user for the CLI](screenshots/01-iam-user.png)
*01: The `pipelinegpt-admin` IAM user. Account ID and access key are hidden.*

---

## Step 2: Call a foundation model with the Bedrock Converse API

First, a quick test from the terminal:

```bash
aws bedrock-runtime converse --region us-east-1 \
  --model-id us.amazon.nova-lite-v1:0 \
  --messages '[{"role":"user","content":[{"text":"Say hello in five words"}]}]'
```

The reply is in `output.message.content`. The `usage` block shows the token count, which is what Bedrock bills by. The `us.` in the model ID is a cross-region inference profile, so AWS can serve the request from any US region with capacity.

![02: First Converse API call](screenshots/02-converse-call.png)
*02: Nova Lite replies in 450 ms using 23 tokens.*

Then the same call from Python, in [`app/ask.py`](../app/ask.py). It adds a system prompt that sets the assistant's role, and a low temperature so the answers stay consistent:

```python
resp = client.converse(
    modelId="us.amazon.nova-lite-v1:0",
    system=[{"text": "You are a DevOps assistant. Explain CI/CD pipeline failures simply and suggest a fix."}],
    messages=[{"role": "user", "content": [{"text": question}]}],
    inferenceConfig={"maxTokens": 400, "temperature": 0.2},
)
```

```bash
python3 app/ask.py "My GitHub Actions job failed with 'npm ERR! code ENOENT'"
```

![02b: ask.py in VS Code](screenshots/02b-ask-py.png)
*02b (optional): `ask.py` running in VS Code. It prints the token counts, then the answer.*

---

## Step 3: Add RAG with a Bedrock Knowledge Base

Without RAG, the model gives generic advice. With RAG, it answers from your team's own runbooks and says which one it used.

**3a. Write the runbooks.** These are three short Markdown files in [`runbooks/`](../runbooks), each with a Symptom, a Cause and a Fix:
- `npm-enoent.md`
- `terraform-accessdenied.md`
- `docker-push-denied.md`

**3b. Upload them to S3.**
```bash
BUCKET=pipelinegpt-runbooks-$RANDOM
aws s3 mb s3://$BUCKET --region us-east-1
aws s3 cp runbooks/ s3://$BUCKET/runbooks/ --recursive
```
Run the copy from the repo's top folder, where the `runbooks/` folder is.

![03: Runbooks uploaded to S3](screenshots/03-s3-runbooks.png)
*03: The three runbooks uploaded to the S3 bucket.*

**3c. Create the Knowledge Base** (Bedrock console, then Knowledge Bases, then Create, then "Knowledge Base with vector store"):
- Name: `pipelinegpt-kb`
- Data source: Amazon S3, pointing at your bucket
- Embeddings model: **Titan Text Embeddings V2**
- Vector store: **Amazon S3 Vectors** (the cheapest choice for a small project)

When it's created, click **Sync** on the data source. Syncing splits the runbooks into chunks, turns each chunk into an embedding and stores it in the vector index.

![04: Knowledge Base overview](screenshots/04-kb-overview.png)
*04: `pipelinegpt-kb` shows Available, with the S3 data source synced.*

**3d. Test it in the console.** Click **Test**, choose "Standard retrieval with answer generation", pick **Nova Lite** and ask: *docker push says authorization token expired*. Turn on **Details** to see the source chunks the answer came from.

![05: Knowledge Base test with citations](screenshots/05-kb-test-citations.png)
*05: The answer comes with the source chunks it was built from.*

**3e. Call it from Python.** [`app/rag.py`](../app/rag.py) uses the `RetrieveAndGenerate` API. One call finds the matching runbook chunks, passes them to Nova Lite and returns the answer with citations:

```python
resp = client.retrieve_and_generate(
    input={"text": question},
    retrieveAndGenerateConfiguration={
        "type": "KNOWLEDGE_BASE",
        "knowledgeBaseConfiguration": {"knowledgeBaseId": KB_ID, "modelArn": MODEL_ARN},
    },
)
```
The script then reads the S3 address of each cited runbook from `resp["citations"]`.

```bash
python app/rag.py "terraform apply failed with AccessDenied"
```

![06: rag.py answer with sources](screenshots/06-rag-py.png)
*06: The answer follows the runbook's steps, and the source is `terraform-accessdenied.md`.*

---

## Step 4: Deploy the inference workflow to AWS Lambda

Now the RAG code runs in the cloud, so other tools (such as the pipeline) can call it.

**4a. Create the Lambda's IAM role.** It gets only what it needs: Bedrock retrieval and model calls, plus permission to write logs.
```bash
aws iam create-role --role-name pipelinegpt-lambda-role \
  --assume-role-policy-document file://infra/trust.json
aws iam put-role-policy --role-name pipelinegpt-lambda-role \
  --policy-name bedrock-access --policy-document file://infra/bedrock-policy.json
aws iam attach-role-policy --role-name pipelinegpt-lambda-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
```

**4b. Package and create the function.** [`app/handler.py`](../app/handler.py) is the entry point. It reads the question and calls `ask_kb()` from `rag.py`.
```bash
sudo apt install -y zip
ROLE_ARN=$(aws iam get-role --role-name pipelinegpt-lambda-role --query Role.Arn --output text)
cd app && zip ../function.zip rag.py handler.py && cd ..
aws lambda create-function --function-name pipelinegpt \
  --runtime python3.12 --handler handler.lambda_handler \
  --role $ROLE_ARN --zip-file fileb://function.zip \
  --timeout 30 --region us-east-1
```

![07: Lambda function](screenshots/07-lambda-function.png)
*07: The `pipelinegpt` Lambda function.*

![08: Lambda IAM role](screenshots/08-lambda-iam-role.png)
*08: The Lambda role has two policies: `AWSLambdaBasicExecutionRole` for logs and `bedrock-access` for Bedrock.*

**4c. Invoke it.**
```bash
aws lambda invoke --function-name pipelinegpt --region us-east-1 \
  --cli-binary-format raw-in-base64-out \
  --payload '{"question":"npm ci fails with ENOENT package.json"}' out.json
cat out.json
```

![09: Lambda invoke](screenshots/09-lambda-invoke.png)
*09: `statusCode 200`, with an answer and the cited runbook `npm-enoent.md`.*

![10: CloudWatch logs](screenshots/10-cloudwatch-logs.png)
*10: CloudWatch logs for each run (START, END and REPORT with the duration).*

---

## Step 5: Let GitHub Actions log in to AWS without stored keys (OIDC)

No AWS keys are stored in GitHub. Instead, GitHub gives each pipeline run a short-lived signed token. AWS checks it and gives the run temporary credentials for one role only.

**5a. Add GitHub as an identity provider in IAM.**
```bash
aws iam create-open-id-connect-provider \
  --url https://token.actions.githubusercontent.com \
  --client-id-list sts.amazonaws.com
```

![11: OIDC identity provider](screenshots/11-oidc-provider.png)
*11: `token.actions.githubusercontent.com` added as an OpenID Connect provider.*

**5b. Create the deploy role.** [`infra/github-trust.json`](../infra/github-trust.json) says who can use the role: only runs from this repo. [`infra/github-deploy-policy.json`](../infra/github-deploy-policy.json) says what they can do: update and invoke this one Lambda function, and nothing else.
```bash
aws iam create-role --role-name pipelinegpt-github-deploy \
  --assume-role-policy-document file://infra/github-trust.json
aws iam put-role-policy --role-name pipelinegpt-github-deploy \
  --policy-name deploy-lambda --policy-document file://infra/github-deploy-policy.json
```

The key part of the trust policy is the `sub` condition:
```json
"StringLike": {
  "token.actions.githubusercontent.com:sub": "repo:MamusIbebe@149246488/pipelinegpt@1487526444:*"
}
```

![12: GitHub deploy role trust policy](screenshots/12-github-role-trust-before-fix.png)
*12: The trust policy as I first wrote it, with `repo:MamusIbebe/pipelinegpt:*`. That version failed. The next section shows why and how I fixed it.*

### Debugging story: "Not authorized to perform sts:AssumeRoleWithWebIdentity"

The first pipeline runs failed at the AWS login step.

![15: Failed OIDC run](screenshots/15-failed-run.png)
*15: The run fails with `Could not assume role with OIDC`.*

**How I found the cause:** I added a temporary debug step to the workflow. It asks GitHub for the OIDC token and decodes its claims. It prints only the `sub` and `aud` claims, never the token itself.

![12b: Decoded OIDC claims](screenshots/12b-oidc-claims-debug.png)
*12b: The real `sub` claim is `repo:MamusIbebe@149246488/pipelinegpt@1487526444:ref:refs/heads/main`.*

The token's `sub` claim included GitHub's fixed numeric IDs for the owner and the repo (`owner@id/repo@id`). My trust policy expected the plain `owner/repo` name, so AWS refused the run.

**Fix:** I pinned the trust policy to the exact format, `repo:MamusIbebe@149246488/pipelinegpt@1487526444:*`. This is also safer. The numeric IDs never change, so if the repo is renamed or deleted and someone makes a new one with the same name, it still can't use this role.

> **Rebuilding this yourself?** Run the debug step once and copy your own `sub` value. The format depends on your GitHub settings, so don't guess it.

---

## Step 6: The CI/CD pipeline with an LLM quality gate

[`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) runs on every push to `main`, and you can also start it by hand:

1. **Check out the code** and set up Python 3.12.
2. **Check the Python syntax** with `py_compile`. This is a quick check that fails early.
3. **Log in to AWS with OIDC** using `aws-actions/configure-aws-credentials@v4`. The workflow needs `permissions: id-token: write` for this.
4. **Package and deploy the Lambda** with `update-function-code`, then wait until the update has finished.
5. **Run the AI eval (the quality gate)** with `python eval/run_eval.py`.

**The eval gate.** [`eval/cases.json`](../eval/cases.json) has one test question for each runbook. [`eval/run_eval.py`](../eval/run_eval.py) sends each question to the deployed Lambda and checks two things:
- **Text:** the answer contains a key term, such as `get-login-password` for the Docker case.
- **Source:** the answer cites the right runbook.

If any case fails, the script exits with code 1 and the pipeline turns red. That way, a prompt change, a model change or a knowledge base change that makes the answers worse can't ship without anyone noticing.

### Lesson learned: LLM output isn't exactly the same every time

When I first ran the eval, it passed only 2 of 3 cases. The Docker answer was correct, but it didn't use the exact words my check looked for. I changed the checks to test meaning instead: one key term that any correct answer must contain, plus the cited source. After that, it passed 3 of 3 every time.

![14b: Eval locally, 2/3 then 3/3](screenshots/14b-eval-local.png)
*14b (optional): The eval run locally before and after tuning the checks.*

![13: Green Actions run](screenshots/13-actions-green-run.png)
*13: Run #4, "Fix OIDC trust to match GitHub immutable sub claim", passes. The earlier failed runs are below it.*

![14: Eval gate 3/3 passed in CI](screenshots/14-eval-3-of-3-passed.png)
*14: In GitHub Actions, the quality gate passes 3 of 3 cases against the live Lambda.*

---

## Step 7: Try it

```bash
aws lambda invoke --function-name pipelinegpt --cli-binary-format raw-in-base64-out \
  --payload '{"question":"npm ci fails with ENOENT"}' out.json && cat out.json
```

---

## Step 8: Tear everything down (avoid charges)

When I finished, I deleted these resources:
- The Lambda function `pipelinegpt` and its CloudWatch log group
- The Knowledge Base `pipelinegpt-kb`, its data source and its S3 Vectors index
- The S3 bucket with the runbooks
- The IAM roles `pipelinegpt-lambda-role` and `pipelinegpt-github-deploy`, and the GitHub OIDC provider
- The access key of `pipelinegpt-admin`, and then the user itself

---

## Repo layout

| Path | Purpose |
|---|---|
| `app/ask.py` | Direct model call with the Converse API |
| `app/rag.py` | RAG query against the Knowledge Base |
| `app/handler.py` | Lambda entry point |
| `eval/cases.json`, `eval/run_eval.py` | Test cases and the eval script used as the deploy gate |
| `infra/*.json` | IAM trust and permission policies |
| `runbooks/` | Source documents for the Knowledge Base |
| `.github/workflows/deploy.yml` | CI/CD pipeline |

## What I'd add next

- Terraform for all the infrastructure, so it can be created and deleted with one command
- A Lambda function URL or API Gateway, so a Slack bot or a failed pipeline step can call the assistant directly
- Model and prompt versions recorded with each eval run, so results can be compared over time
- Bedrock Guardrails on the answers
