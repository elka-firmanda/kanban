"""
Utility functions for converting SQLAlchemy models to dictionaries for templates
"""

from datetime import datetime
from typing import Any, Dict, List


def task_to_dict(task) -> Dict[str, Any]:
    """Convert a Task model to a dictionary for templates."""
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "task_type": task.task_type.value
        if hasattr(task.task_type, "value")
        else str(task.task_type),
        "status": task.status.value
        if hasattr(task.status, "value")
        else str(task.status),
        "priority": task.priority.value
        if hasattr(task.priority, "value")
        else str(task.priority),
        "parent_id": task.parent_id,
        "progress": task.progress,
        "estimated_hours": task.estimated_hours,
        "actual_hours": task.actual_hours,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
        "is_blocked": task.is_blocked if hasattr(task, "is_blocked") else False,
        "can_start": task.can_start if hasattr(task, "can_start") else False,
        "assignments": [
            assignment_to_dict(a)
            for a in (task.assignments if hasattr(task.assignments, "__iter__") else [])
        ],
        "comments": [
            comment_to_dict(c)
            for c in (task.comments if hasattr(task.comments, "__iter__") else [])
        ],
        "children": [
            task_to_dict(child)
            for child in (task.children if hasattr(task.children, "__iter__") else [])
        ],
        "depends_on": [
            t.id
            for t in (task.depends_on if hasattr(task.depends_on, "__iter__") else [])
        ],
        "blocking": [
            t.id for t in (task.blocking if hasattr(task.blocking, "__iter__") else [])
        ],
    }


def agent_to_dict(agent) -> Dict[str, Any]:
    """Convert an Agent model to a dictionary for templates."""
    return {
        "id": agent.id,
        "name": agent.name,
        "role": agent.role.value if hasattr(agent.role, "value") else str(agent.role),
        "model": agent.model,
        "description": agent.description,
        "status": agent.status.value
        if hasattr(agent.status, "value")
        else str(agent.status),
        "is_active": agent.is_active,
        "max_concurrent_tasks": agent.max_concurrent_tasks,
        "created_at": agent.created_at,
        "updated_at": agent.updated_at,
    }


def assignment_to_dict(assignment) -> Dict[str, Any]:
    """Convert a TaskAssignment model to a dictionary."""
    return {
        "id": assignment.id,
        "task_id": assignment.task_id,
        "agent_id": assignment.agent_id,
        "agent": agent_to_dict(assignment.agent)
        if hasattr(assignment, "agent") and assignment.agent
        else None,
        "role_in_task": assignment.role_in_task,
        "is_active": assignment.is_active,
        "assigned_at": assignment.assigned_at,
        "started_at": assignment.started_at,
        "completed_at": assignment.completed_at,
    }


def comment_to_dict(comment) -> Dict[str, Any]:
    """Convert a Comment model to a dictionary."""
    return {
        "id": comment.id,
        "task_id": comment.task_id,
        "agent_id": comment.agent_id,
        "agent": agent_to_dict(comment.agent)
        if hasattr(comment, "agent") and comment.agent
        else None,
        "content": comment.content,
        "is_agent_message": comment.is_agent_message,
        "created_at": comment.created_at,
        "parent_id": comment.parent_id,
        "replies": [
            comment_to_dict(r)
            for r in (comment.replies if hasattr(comment.replies, "__iter__") else [])
        ],
    }


def activity_to_dict(activity) -> Dict[str, Any]:
    """Convert an Activity model to a dictionary."""
    return {
        "id": activity.id,
        "task_id": activity.task_id,
        "agent_id": activity.agent_id,
        "agent": agent_to_dict(activity.agent)
        if hasattr(activity, "agent") and activity.agent
        else None,
        "activity_type": activity.activity_type.value
        if hasattr(activity.activity_type, "value")
        else str(activity.activity_type),
        "description": activity.description,
        "created_at": activity.created_at,
    }
