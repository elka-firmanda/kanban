import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.database import (
    Activity,
    ActivityType,
    Agent,
    AgentRole,
    AgentStatus,
    Task,
    TaskAssignment,
    TaskStatus,
)
from app.models.schemas import TaskOrchestrateResponse


class SkillMatcher:
    """Matches task requirements to agent capabilities based on roles."""

    # Define which roles are best suited for different task types/statuses
    ROLE_CAPABILITIES = {
        TaskStatus.BACKLOG: [AgentRole.ARCHITECT],
        TaskStatus.READY: [AgentRole.ARCHITECT, AgentRole.CODER],
        TaskStatus.IN_PROGRESS: [
            AgentRole.CODER,
            AgentRole.DEBUGGER,
            AgentRole.OPTIMIZER,
        ],
        TaskStatus.REVIEW: [AgentRole.REVIEWER, AgentRole.TESTER],
        TaskStatus.BLOCKED: [AgentRole.DEBUGGER, AgentRole.ARCHITECT],
        TaskStatus.DONE: [AgentRole.DOCUMENTER],
    }

    # Keywords in task titles/descriptions that suggest certain roles
    KEYWORD_MAPPINGS = {
        AgentRole.ARCHITECT: [
            "design",
            "architecture",
            "structure",
            "pattern",
            "framework",
            "system",
            "plan",
            "approach",
            "blueprint",
        ],
        AgentRole.CODER: [
            "implement",
            "create",
            "build",
            "develop",
            "feature",
            "function",
            "class",
            "module",
            "component",
            "endpoint",
            "api",
        ],
        AgentRole.REVIEWER: [
            "review",
            "audit",
            "inspect",
            "assess",
            "evaluate",
            "check",
        ],
        AgentRole.TESTER: [
            "test",
            "spec",
            "verify",
            "validate",
            "quality",
            "qa",
            "coverage",
        ],
        AgentRole.DEBUGGER: [
            "debug",
            "fix",
            "bug",
            "error",
            "issue",
            "problem",
            "crash",
            "investigate",
            "troubleshoot",
        ],
        AgentRole.OPTIMIZER: [
            "optimize",
            "performance",
            "speed",
            "memory",
            "efficiency",
            "slow",
            "bottleneck",
            "scale",
            "improve",
        ],
        AgentRole.DOCUMENTER: [
            "document",
            "doc",
            "readme",
            "guide",
            "manual",
            "comment",
            "explain",
            "description",
            "writeup",
        ],
    }

    @classmethod
    def score_task_for_role(cls, task: Task, role: AgentRole) -> float:
        """Score how well a role matches a task (0-1 scale)."""
        score = 0.0
        text = f"{task.title} {task.description or ''}".lower()

        # Check keyword matches
        keywords = cls.KEYWORD_MAPPINGS.get(role, [])
        keyword_matches = sum(1 for kw in keywords if kw in text)
        score += min(keyword_matches * 0.2, 0.6)  # Max 0.6 from keywords

        # Check if role is in recommended for current status
        if task.status in cls.ROLE_CAPABILITIES:
            if role in cls.ROLE_CAPABILITIES[task.status]:
                score += 0.3

        # Role-specific bonuses
        if role == AgentRole.ARCHITECT and task.task_type.value == "epic":
            score += 0.2

        if role == AgentRole.DOCUMENTER and task.status == TaskStatus.DONE:
            score += 0.4

        return min(score, 1.0)

    @classmethod
    def find_best_agents_for_task(
        cls,
        task: Task,
        agents: List[Agent],
        max_agents: int = 4,
    ) -> List[Tuple[Agent, float]]:
        """Find the best matching agents for a task, scored by relevance."""
        scored_agents = []

        for agent in agents:
            if not agent.is_available:
                continue

            score = cls.score_task_for_role(task, agent.role)
            if score > 0.2:  # Minimum threshold
                scored_agents.append((agent, score))

        # Sort by score descending
        scored_agents.sort(key=lambda x: x[1], reverse=True)

        return scored_agents[:max_agents]


class ConflictResolver:
    """Resolves conflicts when multiple agents have differing opinions."""

    @staticmethod
    def resolve_by_confidence(
        contributions: List[Dict],
    ) -> Tuple[int, str]:
        """Choose the contribution with highest confidence/expertise match."""
        if not contributions:
            raise ValueError("No contributions to resolve")

        # Sort by confidence score
        sorted_contributions = sorted(
            contributions,
            key=lambda x: x.get("confidence", 0),
            reverse=True,
        )

        winner = sorted_contributions[0]
        return winner["agent_id"], winner["content"]

    @staticmethod
    def resolve_by_vote(
        contributions: List[Dict],
        participating_agents: List[int],
    ) -> Tuple[int, str]:
        """Use voting among agents to resolve conflicts."""
        # Count votes for each option
        votes = {}
        for contrib in contributions:
            content_hash = hash(contrib["content"])
            votes[content_hash] = votes.get(content_hash, 0) + 1

        # Find the most voted
        if votes:
            winner_hash = max(votes.items(), key=lambda x: x[1])[0]
            winner = next(c for c in contributions if hash(c["content"]) == winner_hash)
            return winner["agent_id"], winner["content"]

        # Fallback to first contribution
        return contributions[0]["agent_id"], contributions[0]["content"]


class AgentOrchestrator:
    """Central orchestrator that manages agent assignments and coordination."""

    def __init__(self, db: Session):
        self.db = db
        self.skill_matcher = SkillMatcher()
        self.conflict_resolver = ConflictResolver()
        self._lock = asyncio.Lock()

    async def orchestrate_task(
        self,
        task_id: int,
        preferred_agents: Optional[List[int]] = None,
        auto_assign: bool = True,
    ) -> TaskOrchestrateResponse:
        """Orchestrate agents for a task - find matches and optionally assign them."""
        task = self.db.query(Task).filter(Task.id == task_id).first()
        if not task:
            raise ValueError(f"Task {task_id} not found")

        # Get all active agents
        agents = self.db.query(Agent).filter(Agent.is_active == True).all()

        # If preferred agents specified, prioritize them
        if preferred_agents:
            preferred = [a for a in agents if a.id in preferred_agents]
            others = [a for a in agents if a.id not in preferred_agents]
            agents = preferred + others

        # Find best matching agents
        best_matches = self.skill_matcher.find_best_agents_for_task(task, agents, max_agents=4)

        if auto_assign and best_matches:
            assigned = await self._assign_agents_to_task(task, best_matches)

            # Log activity
            self._log_activity(
                task_id=task_id,
                activity_type=ActivityType.TASK_ASSIGNED,
                description=f"Auto-assigned {len(assigned)} agents to task",
            )

            return TaskOrchestrateResponse(
                task_id=task_id,
                assigned_agents=[{"id": a.id, "name": a.name, "role": a.role} for a in assigned],
                message=f"Successfully assigned {len(assigned)} agents based on skill matching",
            )

        return TaskOrchestrateResponse(
            task_id=task_id,
            assigned_agents=[],
            message=f"Found {len(best_matches)} suitable agents but auto-assign disabled",
        )

    async def _assign_agents_to_task(
        self,
        task: Task,
        agent_matches: List[Tuple[Agent, float]],
    ) -> List[Agent]:
        """Assign agents to a task with appropriate roles."""
        assigned = []

        async with self._lock:
            for agent, score in agent_matches:
                # Determine role in task based on score
                if score > 0.8:
                    role = "lead"
                elif score > 0.5:
                    role = "contributor"
                else:
                    role = "support"

                assignment = TaskAssignment(
                    task_id=task.id,
                    agent_id=agent.id,
                    role_in_task=role,
                    is_active=True,
                    assigned_at=datetime.utcnow(),
                )

                self.db.add(assignment)
                assigned.append(agent)

                # Update agent status
                agent.status = AgentStatus.WORKING

                # Log individual assignment
                self._log_activity(
                    task_id=task.id,
                    agent_id=agent.id,
                    activity_type=ActivityType.AGENT_JOINED,
                    description=f"{agent.name} joined as {role}",
                )

            # Update task status if moving from READY
            if task.status == TaskStatus.READY:
                task.status = TaskStatus.IN_PROGRESS
                task.started_at = datetime.utcnow()

            self.db.commit()

        return assigned

    async def unassign_agent(
        self,
        task_id: int,
        agent_id: int,
        reason: str = "",
    ) -> bool:
        """Remove an agent from a task."""
        assignment = (
            self.db.query(TaskAssignment)
            .filter(
                TaskAssignment.task_id == task_id,
                TaskAssignment.agent_id == agent_id,
                TaskAssignment.is_active == True,
            )
            .first()
        )

        if not assignment:
            return False

        async with self._lock:
            assignment.is_active = False
            assignment.completed_at = datetime.utcnow()

            agent = assignment.agent
            agent.status = AgentStatus.IDLE

            self._log_activity(
                task_id=task_id,
                agent_id=agent_id,
                activity_type=ActivityType.AGENT_LEFT,
                description=f"{agent.name} left task" + (f": {reason}" if reason else ""),
            )

            self.db.commit()

        return True

    def get_agent_workload(self, agent_id: int) -> Dict:
        """Get current workload information for an agent."""
        agent = self.db.query(Agent).filter(Agent.id == agent_id).first()
        if not agent:
            raise ValueError(f"Agent {agent_id} not found")

        active_assignments = [a for a in agent.assignments if a.is_active]

        return {
            "agent_id": agent.id,
            "name": agent.name,
            "status": agent.status.value,
            "total_capacity": agent.max_concurrent_tasks,
            "current_load": len(active_assignments),
            "available_capacity": agent.max_concurrent_tasks - len(active_assignments),
            "active_tasks": [
                {
                    "task_id": a.task.id,
                    "title": a.task.title,
                    "role": a.role_in_task,
                    "status": a.task.status.value,
                }
                for a in active_assignments
            ],
        }

    def _log_activity(
        self,
        activity_type: ActivityType,
        description: str,
        task_id: Optional[int] = None,
        agent_id: Optional[int] = None,
        metadata_json: Optional[Dict] = None,
    ):
        """Log an activity to the database."""
        import json

        activity = Activity(
            task_id=task_id,
            agent_id=agent_id,
            activity_type=activity_type,
            description=description,
            metadata_json=json.dumps(metadata_json) if metadata_json else None,
        )
        self.db.add(activity)
