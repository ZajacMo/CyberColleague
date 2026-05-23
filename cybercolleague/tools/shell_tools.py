"""Shell execution tool."""

import subprocess


def shell_exec(command: str, timeout: int = 30) -> str:
    """Execute a shell command safely."""
    # Block dangerous commands
    dangerous = ["rm -rf /", ":(){:|:&};:", "> /dev/sda"]
    for d in dangerous:
        if d in command:
            return f"Error: Dangerous command blocked: {command}"

    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout
        if result.stderr:
            output += f"\n[stderr] {result.stderr}"
        return output[:4000]  # Limit output
    except subprocess.TimeoutExpired:
        return f"Error: Command timed out after {timeout}s"
    except Exception as e:
        return f"Error: {e}"
