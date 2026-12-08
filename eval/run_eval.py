import json
import sys
import boto3

client = boto3.client("lambda", region_name="us-east-1")
cases = json.load(open("eval/cases.json"))
passed = 0

for c in cases:
    resp = client.invoke(FunctionName="pipelinegpt",
                         Payload=json.dumps({"question": c["question"]}))
    result = json.loads(json.loads(resp["Payload"].read())["body"])
    ok_text = c["must_contain"].lower() in result["answer"].lower()
    ok_src = any(c["source"] in s for s in result["sources"])
    ok = ok_text and ok_src
    passed += ok
    print(f"{'PASS' if ok else 'FAIL'}: {c['question']} (text={ok_text}, source={ok_src})")

print(f"\n{passed}/{len(cases)} passed")
sys.exit(0 if passed == len(cases) else 1)