"""End-to-end test: send LSP messages to the server via stdio."""

import json
import subprocess
import sys
import time
from pathlib import Path

SERVER_DIR = Path(__file__).parent.parent
VENV_PYTHON = SERVER_DIR / ".venv" / "bin" / "python3"


def send_lsp_message(proc, message: dict) -> None:
    """Send an LSP message with proper Content-Length header."""
    content = json.dumps(message).encode("utf-8")
    header = f"Content-Length: {len(content)}\r\n\r\n".encode("utf-8")
    proc.stdin.write(header + content)
    proc.stdin.flush()


def read_lsp_message(proc, timeout: float = 5.0) -> dict | None:
    """Read an LSP message from the server."""
    import select

    start = time.time()
    while time.time() - start < timeout:
        # Check if data is available
        if select.select([proc.stdout], [], [], 0.1)[0]:
            # Read headers
            headers = {}
            while True:
                line = proc.stdout.readline().decode("utf-8").strip()
                if not line:
                    break
                key, _, value = line.partition(": ")
                headers[key] = value

            if "Content-Length" in headers:
                length = int(headers["Content-Length"])
                content = proc.stdout.read(length).decode("utf-8")
                return json.loads(content)
    return None


def main():
    print("Starting LSP server...")
    proc = subprocess.Popen(
        [
            str(VENV_PYTHON),
            "-c",
            "import sys; sys.path.insert(0, '.'); from grammalecte_lsp.server import main; main()",
        ],
        cwd=str(SERVER_DIR),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    try:
        # 1. Initialize
        print("Sending initialize...")
        send_lsp_message(proc, {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "processId": None,
                "rootUri": None,
                "capabilities": {},
            },
        })
        resp = read_lsp_message(proc)
        print(f"Initialize response: {json.dumps(resp, indent=2)[:200]}...")

        # 2. Initialized notification
        send_lsp_message(proc, {
            "jsonrpc": "2.0",
            "method": "initialized",
            "params": {},
        })

        # 3. Open a Markdown document with errors
        md_text = """# Test Document

Ceci est un paragraphe: je veut du fromage.

```python
code = 'ne doit pas etre verifie'
```

Autre paragraphe: il est est compliquer.
"""
        print("Opening Markdown document...")
        send_lsp_message(proc, {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///tmp/test.md",
                    "languageId": "markdown",
                    "version": 1,
                    "text": md_text,
                },
            },
        })

        # 4. Read diagnostics
        print("Waiting for diagnostics...")
        resp = read_lsp_message(proc, timeout=10.0)
        if resp and resp.get("method") == "textDocument/publishDiagnostics":
            diagnostics = resp["params"]["diagnostics"]
            print(f"\nReceived {len(diagnostics)} diagnostics:")
            for d in diagnostics:
                rng = d["range"]
                print(f"  Line {rng['start']['line']}:{rng['start']['character']}-"
                      f"{rng['end']['line']}:{rng['end']['character']}")
                print(f"    [{d.get('code', '?')}] {d['message'][:100]}")
        else:
            print(f"Unexpected response: {resp}")

        # 5. Test plain text
        print("\nOpening plain text document...")
        send_lsp_message(proc, {
            "jsonrpc": "2.0",
            "method": "textDocument/didOpen",
            "params": {
                "textDocument": {
                    "uri": "file:///tmp/test.txt",
                    "languageId": "plaintext",
                    "version": 1,
                    "text": "Je veut du fromage. Il est est compliquer.",
                },
            },
        })

        resp = read_lsp_message(proc, timeout=10.0)
        if resp and resp.get("method") == "textDocument/publishDiagnostics":
            diagnostics = resp["params"]["diagnostics"]
            print(f"\nReceived {len(diagnostics)} diagnostics for plain text:")
            for d in diagnostics:
                rng = d["range"]
                print(f"  Line {rng['start']['line']}:{rng['start']['character']}-"
                      f"{rng['end']['line']}:{rng['end']['character']}")
                print(f"    [{d.get('code', '?')}] {d['message'][:100]}")

        # 6. Shutdown
        print("\nShutting down...")
        send_lsp_message(proc, {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "shutdown",
            "params": None,
        })
        read_lsp_message(proc, timeout=2.0)
        send_lsp_message(proc, {
            "jsonrpc": "2.0",
            "method": "exit",
            "params": None,
        })

    finally:
        proc.stdin.close()
        proc.wait(timeout=5)
        stderr = proc.stderr.read().decode("utf-8")
        if stderr:
            print(f"\nServer stderr:\n{stderr[-2000:]}")

    print("\nDone!")


if __name__ == "__main__":
    main()
