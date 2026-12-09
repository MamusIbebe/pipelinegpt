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

  # PipelineGPT

An automated Python framework for building, orchestrating, and evaluating LLM-driven data and CI/CD pipelines.

## Overview
PipelineGPT automates repetitive engineering and data-processing workflows by combining structured Python orchestration with Large Language Model (LLM) inference. It is designed for reproducibility, observability, and reliable execution in containerized environments.

## Key Features
- **Modular Pipeline Orchestration:** Chains preprocessing, LLM inference, validation, and post-processing steps in clean Python.
- **Structured Output & Validation:** Enforces deterministic schemas and retry handling for reliable downstream automation.
- **Container-Ready Execution:** Packaged with Docker for consistent local testing and Kubernetes deployment.
- **Telemetry & Logging:** Tracks execution latency, token usage, and failure modes across pipeline runs.

## Architecture
```text
[Input Data / Trigger] 
        │
        ▼
[Python Preprocessor & Context Builder]
        │
        ▼
[LLM Inference & Prompt Router] ──► [Retry / Schema Validator]
        │
        ▼
[Structured Output / Downstream Action]
```

## Quickstart

### Prerequisites
- Python 3.10+
- Docker (optional, for containerized runs)

### Installation
```bash
git clone https://github.com
cd pipelinegpt
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Usage
```bash
# Set your API key or model endpoint
export LLM_API_KEY="your-api-key"

# Run the pipeline
python main.py --config config.yaml
```

## Project Structure
```text
pipelinegpt/
├── src/                # Core pipeline modules, prompt builders, and validators
├── configs/            # Pipeline and model configuration files
├── tests/              # Unit and integration tests
├── Dockerfile          # Container definition
├── requirements.txt    # Python dependencies
└── README.md
```

## Roadmap & Evaluation
- [ ] Add automated latency and throughput benchmarking across open-source models
- [ ] Integrate Prometheus metrics exporter for pipeline observability
- [ ] Add deterministic evaluation harness for output accuracy

