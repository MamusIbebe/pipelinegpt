import json
from rag import ask_kb

def lambda_handler(event, context):
    body = event.get("body") or event
    if isinstance(body, str):
        body = json.loads(body)
    question = body.get("question", "")
    if not question:
        return {"statusCode": 400, "body": json.dumps({"error": "question is required"})}
    return {"statusCode": 200, "body": json.dumps(ask_kb(question))}