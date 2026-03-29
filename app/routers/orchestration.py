from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.database import Activity, ActivityType, Agent, Task, get_engine
from app.models.schemas import TaskOrchestrateRequest, TaskOrchestrateResponse
from app.services.orchestrator import AgentOrchestrator
from app.services.openrouter import AgentPromptBuilder, get_openrouter_client
from sqlalchemy.orm import sessionmaker

router = APIRouter()


def get_db():
    engine = get_engine()
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/task/{task_id}", response_model=TaskOrchestrateResponse)
async def orchestrate_task(
    task_id: int,
    request: TaskOrchestrateRequest,
    db: Session = Depends(get_db),
):
    """Orchestrate agents for a task using skill-based matching."""
    orchestrator = AgentOrchestrator(db)

    try:
        result = await orchestrator.orchestrate_task(
            task_id=task_id,
            preferred_agents=request.preferred_agents,
            auto_assign=request.auto_assign,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/task/{task_id}/execute")
async def execute_task_with_agents(
    task_id: int,
    db: Session = Depends(get_db),
):
    """Execute a task by sending it to assigned agents via LLM."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if not task.assigned_agents:
        raise HTTPException(status_code=400, detail="No agents assigned to task")

    # Get the OpenRouter client
    try:
        client = get_openrouter_client()
    except ValueError:
        raise HTTPException(status_code=500, detail="OpenRouter API key not configured")

    results = []

    # Execute with each assigned agent
    for assignment in task.assignments:
        if not assignment.is_active:
            continue

        agent = assignment.agent

        # Build prompt for this agent's role
        prompt = AgentPromptBuilder.build_task_prompt(
            role=agent.role.value,
            task_title=task.title,
            task_description=task.description or "",
            context=f"You are working on this task as a {assignment.role_in_task}",
        )

        messages = [
            {"role": "system", "content": AgentPromptBuilder.build_system_prompt(agent.role.value)},
            {"role": "user", "content": prompt},
        ]

        try:
            response = await client.chat_completion(
                model=agent.model,
                messages=messages,
                temperature=0.7,
                max_tokens=2000,
            )

            content = response["choices"][0]["message"]["content"]

            results.append(
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "role": agent.role.value,
                    "response": content,
                }
            )

            # Log the agent's contribution as a comment
            from app.models.database import Comment

            comment = Comment(
                task_id=task_id,
                agent_id=agent.id,
                content=f"[{agent.name} - {agent.role.value}]\n\n{content[:500]}...",
                is_agent_message=True,
            )
            db.add(comment)

        except Exception as e:
            results.append(
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "role": agent.role.value,
                    "error": str(e),
                }
            )

    # Log activity
    activity = Activity(
        task_id=task_id,
        activity_type=ActivityType.TASK_UPDATED,
        description=f"Task executed with {len(results)} agents",
    )
    db.add(activity)
    db.commit()

    return {
        "task_id": task_id,
        "executed": len(results),
        "results": results,
    }


@router.post("/task/{task_id}/collaborate")
async def collaborate_on_task(
    task_id: int,
    db: Session = Depends(get_db),
):
    """Run multi-agent collaboration on a task."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    active_assignments = [a for a in task.assignments if a.is_active]
    if len(active_assignments) < 2:
        raise HTTPException(
            status_code=400, detail="Need at least 2 assigned agents for collaboration"
        )

    try:
        client = get_openrouter_client()
    except ValueError:
        raise HTTPException(status_code=500, detail="OpenRouter API key not configured")

    # Collect contributions from all agents
    contributions = []

    for assignment in active_assignments:
        agent = assignment.agent

        # Get info about other agents
        other_agents = [
            {
                "name": a.agent.name,
                "role": a.agent.role.value,
                "status": "contributing",
            }
            for a in active_assignments
            if a.agent.id != agent.id
        ]

        # Get previous contributions
        prev_contributions = [c["content"] for c in contributions]

        prompt = AgentPromptBuilder.build_collaboration_prompt(
            role=agent.role.value,
            task_title=task.title,
            task_description=task.description or "",
            other_agents=other_agents,
            previous_contributions=prev_contributions,
        )

        messages = [
            {"role": "system", "content": AgentPromptBuilder.build_system_prompt(agent.role.value)},
            {"role": "user", "content": prompt},
        ]

        try:
            response = await client.chat_completion(
                model=agent.model,
                messages=messages,
                temperature=0.7,
                max_tokens=1500,
            )

            content = response["choices"][0]["message"]["content"]

            contributions.append(
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "content": content,
                    "confidence": 0.8,  # Could be calculated based on model response
                }
            )

        except Exception as e:
            contributions.append(
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "content": f"Error: {str(e)}",
                    "confidence": 0.0,
                }
            )

    # Resolve conflicts if any
    orchestrator = AgentOrchestrator(db)
    winner_id, consensus = orchestrator.conflict_resolver.resolve_by_confidence(contributions)

    # Log collaboration result
    activity = Activity(
        task_id=task_id,
        activity_type=ActivityType.CONFLICT_RESOLVED,
        description=f"Multi-agent collaboration completed with {len(contributions)} contributors",
        metadata_json=f'{{"winner_id": {winner_id}, "consensus": "{consensus[:100]}..."}}',
    )
    db.add(activity)

    # Add summary comment
    from app.models.database import Comment

    summary = f"Multi-Agent Collaboration Summary:\n\n{consensus[:800]}..."
    comment = Comment(
        task_id=task_id,
        agent_id=winner_id,
        content=summary,
        is_agent_message=True,
    )
    db.add(comment)

    db.commit()

    return {
        "task_id": task_id,
        "contributions": len(contributions),
        "consensus_agent_id": winner_id,
        "consensus": consensus,
        "individual_responses": [
            {
                "agent_id": c["agent_id"],
                "agent_name": c["agent_name"],
                "content": c["content"][:200] + "...",
            }
            for c in contributions
        ],
    }


@router.get("/matches/{task_id}")
async def get_agent_matches(
    task_id: int,
    db: Session = Depends(get_db),
):
    """Get the best matching agents for a task without assigning."""
    from app.services.orchestrator import SkillMatcher

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    agents = db.query(Agent).filter(Agent.is_active == True).all()

    matcher = SkillMatcher()
    matches = matcher.find_best_agents_for_task(task, agents, max_agents=5)

    return {
        "task_id": task_id,
        "matches": [
            {
                "agent_id": agent.id,
                "agent_name": agent.name,
                "role": agent.role.value,
                "match_score": round(score, 2),
                "is_available": agent.is_available,
            }
            for agent, score in matches
        ],
    }
