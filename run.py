#!/usr/bin/env python3
"""
Run script for Kanban Agent Orchestrator
"""

import sys
import uvicorn


def main():
    """Run the FastAPI application."""
    print("=" * 60)
    print("Kanban Agent Orchestrator")
    print("=" * 60)
    print("\nStarting server...")
    print("Web interface: http://localhost:8000")
    print("API docs: http://localhost:8000/docs")
    print("WebSocket: ws://localhost:8000/ws")
    print("\nPress Ctrl+C to stop\n")

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nShutting down...")
        sys.exit(0)
    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)
