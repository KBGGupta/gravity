import requests
import json
import re

class ModelClient:
    def __init__(self, config: dict):
        self.config = config

    def call_llm(self, messages: list, tools: list = None) -> dict:
        provider = self.config.get("provider", "ollama").lower()
        api_key = self.config.get("api_key", "").strip()
        model_name = self.config.get("model_name", "qwen2.5-coder")
        base_url = self.config.get("base_url", "http://localhost:11434/v1")

        if provider == "demo":
            return self._demo_response(messages)

        # Standard OpenAI-compatible format (works for Ollama, Groq, OpenRouter, DeepSeek, Gemini OpenAI endpoint)
        endpoint = base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Content-Type": "application/json"
        }

        if provider == "groq":
            endpoint = "https://api.groq.com/openai/v1/chat/completions"
            headers["Authorization"] = f"Bearer {api_key}"
            if not model_name or "qwen" in model_name:
                model_name = "llama-3.3-70b-versatile"
        elif provider == "openrouter":
            endpoint = "https://openrouter.ai/api/v1/chat/completions"
            headers["Authorization"] = f"Bearer {api_key}"
            if not model_name:
                model_name = "meta-llama/llama-3.3-70b-instruct:free"
        elif provider == "gemini":
            # Using Gemini's OpenAI-compatible endpoint directly with API key - NO Google login required!
            endpoint = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
            headers["Authorization"] = f"Bearer {api_key}"
            if not model_name or "qwen" in model_name:
                model_name = "gemini-1.5-flash"
        elif provider == "ollama":
            # Ollama requires no key, default endpoint is localhost
            if not base_url or base_url == "":
                endpoint = "http://localhost:11434/v1/chat/completions"
            else:
                endpoint = base_url.rstrip("/") + "/chat/completions"
        elif provider in ["copilot", "github_copilot"]:
            # GitHub Copilot & GitHub Models endpoint
            endpoint = (base_url or "https://models.inference.ai.azure.com").rstrip("/") + "/chat/completions"
            headers["Authorization"] = f"Bearer {api_key}"
            if not model_name or "qwen" in model_name:
                model_name = "gpt-4o"
        elif provider == "openai_compatible":
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

        payload = {
            "model": model_name,
            "messages": messages,
            "temperature": 0.2
        }

        # Some local/free providers prefer JSON prompting or tool calling in prompt
        # We also pass tools if supported
        if tools:
            payload["tools"] = [{"type": "function", "function": t} for t in tools]

        try:
            resp = requests.post(endpoint, headers=headers, json=payload, timeout=90)
            if resp.status_code != 200:
                # Return informative error message
                return {
                    "error": True,
                    "message": f"API Error (Status {resp.status_code}): {resp.text}"
                }
            
            data = resp.json()
            choice = data["choices"][0]["message"]
            return {
                "error": False,
                "content": choice.get("content", ""),
                "tool_calls": choice.get("tool_calls", None)
            }
        except requests.exceptions.ConnectionError:
            if provider == "ollama":
                # Auto fallback to Smart Local Engine so user is not blocked
                fallback = self._demo_response(messages)
                prefix = (
                    "⚠️ [Ollama Offline]: http://localhost:11434 par Ollama server nahi mila.\n"
                    "Devi Gravity ne aapke task ko Smart Built-in Engine se execute kar diya hai!\n"
                    "(Real LLM ke liye https://ollama.com se Ollama run karein ya Settings (Alt+5) se Copilot/Gemini select karein).\n\n"
                )
                fallback["content"] = prefix + fallback.get("content", "")
                return fallback
            return {
                "error": True,
                "message": f"Could not connect to {endpoint}. Please check your internet connection or URL in Settings."
            }
        except Exception as e:
            return {
                "error": True,
                "message": f"Request failed: {str(e)}"
            }

    def _demo_response(self, messages: list) -> dict:
        """
        Smart local heuristic engine for executing tools even without an active LLM or internet.
        """
        last_user_msg = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user_msg = m.get("content", "").strip()
                break

        msg_lower = last_user_msg.lower()

        # 1. Create / Write File pattern
        if any(w in msg_lower for w in ["create", "write", "make"]) and ("file" in msg_lower or ".py" in msg_lower or ".txt" in msg_lower or ".js" in msg_lower or ".html" in msg_lower or "script" in msg_lower):
            # Try to extract filename
            file_match = re.search(r'([a-zA-Z0-9_\-]+\.(?:py|txt|js|html|css|json|md|sql))', last_user_msg, re.IGNORECASE)
            filename = file_match.group(1) if file_match else "script.py"

            # Generate appropriate content based on user request
            content = "# Generated by Devi Gravity\nprint('Hello from Devi Gravity!')\n"
            if "hello" in msg_lower:
                content = "print('Hello World')\n"
            elif "prime" in msg_lower:
                content = (
                    "def is_prime(n):\n"
                    "    if n < 2: return False\n"
                    "    for i in range(2, int(n**0.5) + 1):\n"
                    "        if n % i == 0: return False\n"
                    "    return True\n\n"
                    "primes = [x for x in range(2, 50) if is_prime(x)]\n"
                    "print('Prime numbers up to 50:', primes)\n"
                )
            elif "calc" in msg_lower or "add" in msg_lower:
                content = (
                    "def add(a, b): return a + b\n"
                    "print('5 + 7 =', add(5, 7))\n"
                )

            return {
                "error": False,
                "content": f"Creating file '{filename}' for you...",
                "tool_calls": [{
                    "id": "call_write",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({"file_path": filename, "content": content})
                    }
                }]
            }

        # 2. Run / Execute command pattern
        elif any(w in msg_lower for w in ["run", "execute", "start", "test"]) and ("command" in msg_lower or "python" in msg_lower or "script" in msg_lower or ".py" in msg_lower):
            # Extract script name or command
            file_match = re.search(r'([a-zA-Z0-9_\-]+\.py)', last_user_msg, re.IGNORECASE)
            if file_match:
                cmd = f"python {file_match.group(1)}"
            else:
                cmd = "python --version"

            return {
                "error": False,
                "content": f"Executing command: '{cmd}'...",
                "tool_calls": [{
                    "id": "call_run",
                    "function": {
                        "name": "run_command",
                        "arguments": json.dumps({"command": cmd})
                    }
                }]
            }

        # 3. Read file pattern
        elif "read" in msg_lower or "show file" in msg_lower or "open file" in msg_lower:
            file_match = re.search(r'([a-zA-Z0-9_\-]+\.[a-zA-Z0-9]+)', last_user_msg)
            filename = file_match.group(1) if file_match else "README.md"
            return {
                "error": False,
                "content": f"Reading file '{filename}'...",
                "tool_calls": [{
                    "id": "call_read",
                    "function": {
                        "name": "read_file",
                        "arguments": json.dumps({"file_path": filename})
                    }
                }]
            }

        # 4. Web search pattern
        elif "search" in msg_lower or "google" in msg_lower or "find online" in msg_lower:
            query = re.sub(r'^(search|search web for|find|look up)\s*', '', last_user_msg, flags=re.IGNORECASE).strip()
            return {
                "error": False,
                "content": f"Searching technical docs for '{query}'...",
                "tool_calls": [{
                    "id": "call_search",
                    "function": {
                        "name": "search_web",
                        "arguments": json.dumps({"query": query or "python tutorial"})
                    }
                }]
            }

        # 5. List files pattern
        elif "list" in msg_lower or "files" in msg_lower or "folder" in msg_lower or "directory" in msg_lower:
            return {
                "error": False,
                "content": "Inspecting workspace directory files...",
                "tool_calls": [{
                    "id": "call_list",
                    "function": {
                        "name": "list_directory",
                        "arguments": json.dumps({"rel_path": "."})
                    }
                }]
            }

        # 6. Git status / log / diff
        elif "git" in msg_lower:
            if "diff" in msg_lower:
                fn_name = "git_diff"
            elif "log" in msg_lower or "commit" in msg_lower:
                fn_name = "git_log"
            else:
                fn_name = "git_status"

            return {
                "error": False,
                "content": f"Executing {fn_name}...",
                "tool_calls": [{
                    "id": "call_git",
                    "function": {
                        "name": fn_name,
                        "arguments": "{}"
                    }
                }]
            }

        # 7. Database tables / query
        elif "database" in msg_lower or "sqlite" in msg_lower or "table" in msg_lower:
            return {
                "error": False,
                "content": "Inspecting SQLite database tables...",
                "tool_calls": [{
                    "id": "call_db",
                    "function": {
                        "name": "sqlite_list_tables",
                        "arguments": json.dumps({"db_path": "test.db"})
                    }
                }]
            }

        # 8. Conversational / General response
        else:
            return {
                "error": False,
                "content": (
                    f"Namaste! You asked: \"{last_user_msg}\"\n\n"
                    "Main Devi Gravity hoon. Main files create/edit kar sakta hoon, terminal commands chala sakta hoon, "
                    "aur git/database inspect kar sakta hoon.\n\n"
                    "💡 Try these actions:\n"
                    "• 'List all files in this workspace'\n"
                    "• 'Create a python script hello.py that prints Hello World'\n"
                    "• 'Run hello.py'\n"
                    "• 'Check git status'\n"
                    "• 'Search web for python sqlite3'\n\n"
                    "To switch to Cloud Models (Gemini, Copilot, Groq), press Alt+5."
                ),
                "tool_calls": None
            }
