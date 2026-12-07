import sys
import boto3

MODEL_ID = "us.amazon.nova-lite-v1:0"
client = boto3.client("bedrock-runtime", region_name="us-east-1")

SYSTEM = ("You are a DevOps assistant. Explain CI/CD pipeline failures "
          "simply and suggest a fix.")

def ask(question: str) -> str:
    resp = client.converse(
        modelId=MODEL_ID,
        system=[{"text": SYSTEM}],
        messages=[{"role": "user", "content": [{"text": question}]}],
        inferenceConfig={"maxTokens": 400, "temperature": 0.2},
    )
    usage = resp["usage"]
    print(f"[tokens in={usage['inputTokens']} out={usage['outputTokens']}]")
    return resp["output"]["message"]["content"][0]["text"]

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "My GitHub Actions job failed with 'npm ERR! code ENOENT'. What does it mean?"
    print(ask(q))