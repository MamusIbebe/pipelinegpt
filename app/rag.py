import sys
import boto3

KB_ID = "6FKZLM7RT2"
MODEL_ARN = "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-lite-v1:0"
client = boto3.client("bedrock-agent-runtime", region_name="us-east-1")

def ask_kb(question: str) -> dict:
    resp = client.retrieve_and_generate(
        input={"text": question},
        retrieveAndGenerateConfiguration={
            "type": "KNOWLEDGE_BASE",
            "knowledgeBaseConfiguration": {"knowledgeBaseId": KB_ID, "modelArn": MODEL_ARN},
        },
    )
    sources = {
        ref["location"]["s3Location"]["uri"]
        for c in resp.get("citations", [])
        for ref in c.get("retrievedReferences", [])
    }
    return {"answer": resp["output"]["text"], "sources": sorted(sources)}

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "My docker push says authorization token expired"
    result = ask_kb(q)
    print(result["answer"])
    print("\nSources:")
    for s in result["sources"]:
        print(" -", s)