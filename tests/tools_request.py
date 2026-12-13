"""Send an OpenAI tool definition and verify the server accepts the request."""
import json
from http.client import HTTPConnection

body = {
    "messages": [{"role": "user", "content": "Call ping if needed."}],
    "tools": [{"type": "function",
               "function": {"name": "ping", "description": "Test tool",
                            "parameters": {"type": "object", "properties": {}}}}],
    "tool_choice": "auto",
    "max_tokens": 8,
    "temperature": 0,
}
conn = HTTPConnection('127.0.0.1', 8080, timeout=120)
conn.request('POST', '/v1/chat/completions', json.dumps(body),
             {'Content-Type': 'application/json'})
response = conn.getresponse()
data = response.read()
conn.close()
assert response.status == 200, (response.status, data[:300])
reply = json.loads(data)
message = reply['choices'][0]['message']
assert message.get('role') == 'assistant' and ('content' in message or 'tool_calls' in message), reply
print('TOOLS_OK')
