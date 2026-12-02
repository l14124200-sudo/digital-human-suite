# DeepSeek

- `custom.deepseek` connects Muse to the DeepSeek API at `api.deepseek.com`. It authenticates with the registered `api_key` credential, placed as a bearer header.

- The helper is `~/workspace/custom-connectors/custom.deepseek/bin/deepseek_chat.py`. It sends one chat completion and prints the reply text.

## Connect

- The connection was registered with `credentials.request_api_access` and these details. Reuse them to reconnect:

```json
{
  "provider": "deepseek",
  "auth_scheme": "api_key",
  "placement": "bearer_header",
  "api_hosts": ["api.deepseek.com"]
}
```

- Before the first change in a conversation, prove access with a harmless read:

```text
echo "用一句中文回复：你好" | python3 ~/workspace/custom-connectors/custom.deepseek/bin/deepseek_chat.py
```

## Credentials

- The registered connection holds the credential. Helpers import `/opt/muse/skills/custom-connector-setup/bin/dynamic_credentials.py`, which returns an `hsurr:` surrogate and places it where the provider reads the key. Muse swaps in the real credential only on an approved request to a registered host.

- Never put a key, token, password or cookie in this doc, a helper, a command argument, an environment variable or a log. Never ask the user to paste one in chat.

- Keep redirects disabled on authenticated requests.

- On a 401 or 403, check the request first. Confirm that the helper attached the credential, that the host is registered and that the placement and scopes match.

- Only when a request that carried the credential is still rejected, call `credentials.request_api_access` with the details above and `"reconnect": true`.

## Chat completion

- Send a single-turn chat prompt and get the reply. Use it to dispatch writing, scripting, translation and analysis work to DeepSeek:

```text
python3 ~/workspace/custom-connectors/custom.deepseek/bin/deepseek_chat.py [model] < prompt.txt
```

- The prompt comes from stdin. The optional model argument defaults to `deepseek-chat`. The reply prints to stdout and the token usage prints to stderr.

- Verified on 2026-12-02 with a greeting call (44 tokens) and a full script-writing job (530 tokens).

## Recover from errors

- A 401 means the key is wrong or revoked. Ask the user to create a fresh key and reconnect.

- A 402 or an insufficient-balance error means the DeepSeek account balance is empty. The user tops up at platform.deepseek.com himself.

- After a failed or timed-out change, check the current state with a read before trying again, because the first request may have completed.

## Limits

- The helper does single-turn chat only. Multi-turn conversations, streaming and tool calls are untested.

- The credential cannot be read out of the connection, so tools that need a raw key in their own config file (such as MoneyPrinterTurbo or autoclip) cannot use this connection directly. Route their language-model work through this helper instead, or keep using `--video-script` with a script written through this connector.

## Related skills

- [Video Producer Agent](~/workspace/custom-skills/video_producer_agent/SKILL.md)

- Use `muse.skill_search` to find other skills and `muse.connector_search` to find other connectors.
