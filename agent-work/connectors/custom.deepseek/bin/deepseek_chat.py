#!/usr/bin/env python3
"""DeepSeek chat helper. Usage: deepseek_chat.py [model] < prompt.txt
Reads the prompt from stdin, prints the assistant reply as plain text.
Credential comes from the registered custom.deepseek connection via surrogate."""
import json, sys, urllib.request
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")

def main():
    model = sys.argv[1] if len(sys.argv) > 1 else "deepseek-chat"
    prompt = sys.stdin.read().strip()
    if not prompt:
        print("ERROR: empty prompt on stdin", file=sys.stderr); return 2
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }).encode("utf-8")
    request = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=body, method="POST",
        headers={"Content-Type": "application/json"})
    add_surrogate_to_request(request, "custom.deepseek", allowed_hosts=["api.deepseek.com"])
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=120) as response:
        data = read_json_response(response)
    msg = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    print(msg)
    print(f"\n[usage: {usage}]", file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())
