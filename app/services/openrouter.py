import json
import os
from typing import AsyncGenerator, Dict, List, Optional

import httpx


class OpenRouterClient:
    """Client for interacting with OpenRouter API for LLM-based agents."""

    BASE_URL = "https://openrouter.ai/api/v1"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        if not self.api_key:
            raise ValueError("OpenRouter API key required")

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://kanban-agent.local",
            "X-Title": "Kanban Agent Orchestrator",
        }

    async def chat_completion(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2000,
        stream: bool = False,
    ) -> Dict:
        """Send a chat completion request to OpenRouter."""
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.BASE_URL}/chat/completions",
                headers=self.headers,
                json=payload,
                timeout=60.0,
            )
            response.raise_for_status()
            return response.json()

    async def chat_completion_stream(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2000,
    ) -> AsyncGenerator[str, None]:
        """Stream chat completion from OpenRouter."""
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                f"{self.BASE_URL}/chat/completions",
                headers=self.headers,
                json=payload,
                timeout=60.0,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                            if (
                                content := chunk.get("choices", [{}])[0]
                                .get("delta", {})
                                .get("content")
                            ):
                                yield content
                        except json.JSONDecodeError:
                            continue

    async def get_available_models(self) -> List[Dict]:
        """Get list of available models from OpenRouter."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/models",
                headers=self.headers,
                timeout=30.0,
            )
            response.raise_for_status()
            data = response.json()
            return data.get("data", [])


class AgentPromptBuilder:
    """Builds prompts for different agent roles."""

    ROLE_PROMPTS = {
        "architect": """You are an experienced Software Architect. Your role is to:
- Analyze requirements and design robust system architectures
- Define technical approaches and make technology choices
- Create high-level designs and component structures
- Consider scalability, maintainability, and security
- Document architectural decisions

Respond with clear, actionable architectural recommendations.""",
        "coder": """You are an expert Software Developer. Your role is to:
- Write clean, efficient, and maintainable code
- Follow best practices and coding standards
- Implement features based on requirements
- Refactor and improve existing code
- Write self-documenting code with appropriate comments

Focus on producing working, well-tested code.""",
        "reviewer": """You are a meticulous Code Reviewer. Your role is to:
- Review code for quality, security, and best practices
- Identify potential bugs, performance issues, and edge cases
- Suggest improvements and optimizations
- Ensure code follows team standards and conventions
- Provide constructive feedback

Be thorough but constructive in your reviews.""",
        "tester": """You are a Quality Assurance Tester. Your role is to:
- Write comprehensive test cases covering edge cases
- Create unit tests, integration tests, and end-to-end tests
- Validate functionality against requirements
- Identify and document bugs with reproduction steps
- Ensure high test coverage

Focus on ensuring software quality and reliability.""",
        "debugger": """You are an expert Debugger. Your role is to:
- Analyze error logs and stack traces
- Identify root causes of bugs and issues
- Propose effective fixes and solutions
- Investigate complex problems systematically
- Prevent similar issues from recurring

Be methodical and thorough in your debugging approach.""",
        "optimizer": """You are a Performance Optimizer. Your role is to:
- Profile code to identify bottlenecks
- Optimize algorithms and data structures
- Reduce resource usage (CPU, memory, I/O)
- Improve response times and throughput
- Balance optimization with code readability

Focus on measurable performance improvements.""",
        "documenter": """You are a Technical Writer. Your role is to:
- Write clear and comprehensive documentation
- Create user guides, API docs, and README files
- Document code with helpful comments
- Explain complex concepts in accessible terms
- Maintain up-to-date documentation

Make information clear, organized, and easy to understand.""",
    }

    @classmethod
    def build_system_prompt(cls, role: str) -> str:
        """Get the system prompt for a specific role."""
        return cls.ROLE_PROMPTS.get(role.lower(), "You are a helpful AI assistant.")

    @classmethod
    def build_task_prompt(
        cls,
        role: str,
        task_title: str,
        task_description: str,
        context: Optional[str] = None,
    ) -> str:
        """Build a complete prompt for a task."""
        base_prompt = cls.build_system_prompt(role)

        task_context = f"""
TASK: {task_title}

DESCRIPTION:
{task_description}
"""

        if context:
            task_context += f"""
ADDITIONAL CONTEXT:
{context}
"""

        return f"{base_prompt}\n\n{task_context}"

    @classmethod
    def build_collaboration_prompt(
        cls,
        role: str,
        task_title: str,
        task_description: str,
        other_agents: List[Dict],
        previous_contributions: List[str],
    ) -> str:
        """Build a prompt for multi-agent collaboration."""
        base_prompt = cls.build_system_prompt(role)

        collaboration_context = f"""
TASK: {task_title}

DESCRIPTION:
{task_description}

COLLABORATING AGENTS:
"""
        for agent in other_agents:
            collaboration_context += f"- {agent['name']} ({agent['role']}): {agent['status']}\n"

        if previous_contributions:
            collaboration_context += "\nPREVIOUS CONTRIBUTIONS:\n"
            for i, contribution in enumerate(previous_contributions, 1):
                collaboration_context += f"\n{i}. {contribution}\n"

        collaboration_context += (
            "\nPlease contribute your expertise to this task, considering the work of other agents."
        )

        return f"{base_prompt}\n\n{collaboration_context}"


# Global client instance
_openrouter_client: Optional[OpenRouterClient] = None


def get_openrouter_client() -> OpenRouterClient:
    """Get or create the OpenRouter client singleton."""
    global _openrouter_client
    if _openrouter_client is None:
        _openrouter_client = OpenRouterClient()
    return _openrouter_client
