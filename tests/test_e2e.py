"""
End-to-End Tests for Kanban Agent Orchestrator
"""

import pytest
import json
from datetime import datetime

# Import models for direct database queries
from app.models.database import Agent, Task, TaskStatus, TaskAssignment


class TestHealthCheck:
    """Test basic health check endpoint."""

    def test_health_endpoint(self, test_client):
        """Test that health check returns healthy status."""
        response = test_client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert "websocket_connections" in data


class TestTaskCRUD:
    """Test Task CRUD operations."""

    def test_create_task(self, test_client):
        """Test creating a new task."""
        task_data = {
            "title": "Test Task",
            "description": "Test description",
            "task_type": "story",
            "priority": "high",
            "estimated_hours": 4.0,
            "parent_id": None,
        }

        response = test_client.post("/api/tasks/", json=task_data)
        assert response.status_code == 200

        data = response.json()
        assert data["title"] == task_data["title"]
        assert data["description"] == task_data["description"]
        assert data["status"] == "backlog"
        assert data["priority"] == "high"
        assert data["id"] is not None

    def test_list_tasks(self, test_client, sample_task):
        """Test listing all tasks."""
        response = test_client.get("/api/tasks/")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

        # Check the sample task is in the list
        task_ids = [t["id"] for t in data]
        assert sample_task.id in task_ids

    def test_get_task(self, test_client, sample_task):
        """Test getting a specific task."""
        response = test_client.get(f"/api/tasks/{sample_task.id}")
        assert response.status_code == 200

        data = response.json()
        assert data["id"] == sample_task.id
        assert data["title"] == sample_task.title

    def test_get_nonexistent_task(self, test_client):
        """Test getting a task that doesn't exist."""
        response = test_client.get("/api/tasks/99999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_update_task(self, test_client, sample_task):
        """Test updating a task."""
        update_data = {"title": "Updated Title", "progress": 50}

        response = test_client.patch(f"/api/tasks/{sample_task.id}", json=update_data)
        assert response.status_code == 200

        data = response.json()
        assert data["title"] == update_data["title"]
        assert data["progress"] == 50

    def test_update_task_status(self, test_client, sample_task):
        """Test updating task status."""
        response = test_client.patch(
            f"/api/tasks/{sample_task.id}/status", json={"status": "in_progress"}
        )
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "in_progress"

    def test_delete_task(self, test_client, sample_task):
        """Test deleting a task."""
        response = test_client.delete(f"/api/tasks/{sample_task.id}")
        assert response.status_code == 200
        assert "deleted" in response.json()["message"].lower()

        # Verify task is gone
        response = test_client.get(f"/api/tasks/{sample_task.id}")
        assert response.status_code == 404


class TestTaskHierarchy:
    """Test task hierarchy (epics, stories, subtasks)."""

    def test_create_epic_with_subtasks(self, test_client, sample_epic, db_session):
        """Test epic with subtasks structure."""
        # Refresh to get children
        db_session.refresh(sample_epic)

        # Get the epic
        response = test_client.get(f"/api/tasks/{sample_epic.id}")
        assert response.status_code == 200

        data = response.json()
        assert data["task_type"] == "epic"
        assert len(data["children"]) == 3

        # Check subtasks have correct parent
        for child in data["children"]:
            assert child["parent_id"] == sample_epic.id

    def test_task_dependencies(self, test_client, db_session, sample_task):
        """Test creating tasks with dependencies."""
        # Create a second task
        task2_data = {
            "title": "Dependent Task",
            "description": "Depends on first task",
            "task_type": "story",
            "priority": "medium",
            "depends_on_ids": [sample_task.id],
            "parent_id": None,
        }

        response = test_client.post("/api/tasks/", json=task2_data)
        assert response.status_code == 200

        data = response.json()
        assert sample_task.id in data["depends_on"]

        # Check the first task is blocking the second
        response = test_client.get(f"/api/tasks/{sample_task.id}")
        first_task = response.json()
        assert data["id"] in first_task["blocking"]


class TestAgentManagement:
    """Test agent management operations."""

    def test_list_agents(self, test_client):
        """Test listing all agents."""
        response = test_client.get("/api/agents/")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 7  # 7 pre-configured agents

        # Check expected agents exist
        roles = [a["role"] for a in data]
        assert "architect" in roles
        assert "coder" in roles
        assert "reviewer" in roles

    def test_get_agent(self, test_client, db_session):
        """Test getting a specific agent."""
        agent = db_session.query(Agent).first()

        response = test_client.get(f"/api/agents/{agent.id}")
        assert response.status_code == 200

        data = response.json()
        assert data["id"] == agent.id
        assert data["name"] == agent.name
        # Role is returned as string from API
        expected_role = agent.role.value if hasattr(agent.role, "value") else agent.role
        assert data["role"] == expected_role

    def test_update_agent_status(self, test_client, db_session):
        """Test updating agent status."""
        agent = db_session.query(Agent).first()

        response = test_client.patch(
            f"/api/agents/{agent.id}", json={"status": "working"}
        )
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "working"


class TestTaskAssignment:
    """Test task assignment operations."""

    def test_assign_agent_to_task(self, test_client, sample_task, db_session):
        """Test manually assigning an agent to a task."""
        agent = db_session.query(Agent).first()

        assignment_data = {"agent_id": agent.id, "role_in_task": "lead"}

        response = test_client.post(
            f"/api/tasks/{sample_task.id}/assign", json=assignment_data
        )
        assert response.status_code == 200

        data = response.json()
        assert "assigned" in data["message"].lower()

        # Verify task status changed
        response = test_client.get(f"/api/tasks/{sample_task.id}")
        task_data = response.json()
        assert len(task_data["assignments"]) == 1
        assert task_data["assignments"][0]["agent"]["id"] == agent.id

    def test_unassign_agent(self, test_client, assigned_task, db_session):
        """Test removing an agent from a task."""
        db_session.refresh(assigned_task)
        agent_id = assigned_task.assignments[0].agent_id

        response = test_client.delete(
            f"/api/tasks/{assigned_task.id}/assign/{agent_id}"
        )
        assert response.status_code == 200

        # Verify agent is unassigned
        response = test_client.get(f"/api/tasks/{assigned_task.id}")
        task_data = response.json()
        assert len([a for a in task_data["assignments"] if a["is_active"]]) == 0

    def test_get_agent_workload(self, test_client, assigned_task, db_session):
        """Test getting agent workload information."""
        db_session.refresh(assigned_task)
        agent_id = assigned_task.assignments[0].agent_id

        response = test_client.get(f"/api/agents/{agent_id}/workload")
        assert response.status_code == 200

        data = response.json()
        assert data["agent_id"] == agent_id


class TestOrchestration:
    """Test orchestration features."""

    def test_get_agent_matches(self, test_client, sample_task):
        """Test getting best agent matches for a task."""
        response = test_client.get(f"/api/orchestrate/matches/{sample_task.id}")
        assert response.status_code == 200

        data = response.json()
        assert data["task_id"] == sample_task.id
        assert "matches" in data
        assert isinstance(data["matches"], list)

        # Check match structure
        if len(data["matches"]) > 0:
            match = data["matches"][0]
            assert "agent_id" in match
            assert "agent_name" in match
            assert "match_score" in match

    def test_orchestrate_task(self, test_client, sample_task):
        """Test orchestrating a task (auto-assigning agents)."""
        orchestrate_data = {
            "task_id": sample_task.id,
            "auto_assign": True,
            "preferred_agents": [],
        }

        response = test_client.post(
            f"/api/orchestrate/task/{sample_task.id}", json=orchestrate_data
        )
        assert response.status_code == 200

        data = response.json()
        assert data["task_id"] == sample_task.id
        assert "assigned_agents" in data
        assert "message" in data

    def test_get_workload_dashboard(self, test_client, assigned_task):
        """Test getting workload dashboard."""
        response = test_client.get("/api/agents/dashboard/workload")
        assert response.status_code == 200

        data = response.json()
        assert "agents" in data
        assert "unassigned_tasks_count" in data
        assert "total_active_tasks" in data


class TestWebInterface:
    """Test web interface (HTML templates)."""

    def test_board_page_loads(self, test_client):
        """Test that the kanban board page loads."""
        response = test_client.get("/board/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        content = response.content.decode()
        assert "Kanban" in content or "kanban" in content.lower()

    def test_dashboard_page_loads(self, test_client):
        """Test that the dashboard page loads."""
        response = test_client.get("/board/dashboard")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        content = response.content.decode()
        assert (
            "Workload" in content
            or "Dashboard" in content
            or "dashboard" in content.lower()
        )

    def test_timeline_page_loads(self, test_client):
        """Test that the timeline page loads."""
        response = test_client.get("/board/timeline")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        content = response.content.decode()
        assert (
            "Timeline" in content or "Gantt" in content or "timeline" in content.lower()
        )

    def test_task_detail_page_loads(self, test_client, sample_task):
        """Test that task detail page loads."""
        response = test_client.get(f"/board/task/{sample_task.id}")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert sample_task.title.encode() in response.content

    def test_task_detail_not_found(self, test_client):
        """Test task detail page for non-existent task."""
        response = test_client.get("/board/task/99999")
        assert response.status_code == 404


class TestComments:
    """Test comment functionality."""

    def test_add_comment(self, test_client, sample_task, db_session):
        """Test adding a comment to a task."""
        agent = db_session.query(Agent).first()

        comment_data = {
            "agent_id": agent.id,
            "content": "This is a test comment",
            "parent_id": None,
        }

        response = test_client.post(
            f"/api/tasks/{sample_task.id}/comments", json=comment_data
        )
        assert response.status_code == 200

        data = response.json()
        assert data["content"] == comment_data["content"]
        assert data["agent"]["id"] == agent.id

    def test_list_comments(self, test_client, sample_task, db_session):
        """Test listing comments for a task."""
        # Add a comment first
        agent = db_session.query(Agent).first()
        comment_data = {"agent_id": agent.id, "content": "Test comment for listing"}
        test_client.post(f"/api/tasks/{sample_task.id}/comments", json=comment_data)

        # List comments
        response = test_client.get(f"/api/tasks/{sample_task.id}/comments")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1


class TestIntegration:
    """Integration tests combining multiple features."""

    def test_full_task_lifecycle(self, test_client, db_session):
        """Test a complete task lifecycle: create -> assign -> work -> complete."""
        # 1. Create a task
        task_data = {
            "title": "Integration Test Task",
            "description": "Complete lifecycle test",
            "task_type": "story",
            "priority": "high",
            "estimated_hours": 8.0,
            "parent_id": None,
        }

        response = test_client.post("/api/tasks/", json=task_data)
        assert response.status_code == 200
        task_id = response.json()["id"]

        # 2. Assign an agent
        agent = db_session.query(Agent).first()
        assignment_data = {"agent_id": agent.id, "role_in_task": "lead"}

        response = test_client.post(
            f"/api/tasks/{task_id}/assign", json=assignment_data
        )
        assert response.status_code == 200

        # 3. Update to in_progress
        response = test_client.patch(
            f"/api/tasks/{task_id}/status", json={"status": "in_progress"}
        )
        assert response.status_code == 200
        assert response.json()["status"] == "in_progress"

        # 4. Update progress
        response = test_client.patch(f"/api/tasks/{task_id}", json={"progress": 75})
        assert response.status_code == 200
        assert response.json()["progress"] == 75

        # 5. Complete the task
        response = test_client.patch(
            f"/api/tasks/{task_id}/status", json={"status": "done"}
        )
        assert response.status_code == 200

        data = response.json()
        assert data["status"] == "done"
        assert data["completed_at"] is not None

    def test_orchestrate_and_execute_flow(self, test_client, db_session):
        """Test orchestrating a task and then executing it."""
        # 1. Create a task
        task_data = {
            "title": "Orchestration Test Task",
            "description": "Test orchestration",
            "task_type": "story",
            "priority": "high",
            "parent_id": None,
        }
        response = test_client.post("/api/tasks/", json=task_data)
        assert response.status_code == 200
        task_id = response.json()["id"]

        # 2. Orchestrate (auto-assign)
        orchestrate_data = {
            "task_id": task_id,
            "auto_assign": True,
            "preferred_agents": [],
        }
        response = test_client.post(
            f"/api/orchestrate/task/{task_id}", json=orchestrate_data
        )
        assert response.status_code == 200

        orchestrate_data = response.json()
        assert len(orchestrate_data["assigned_agents"]) > 0

        # 3. Verify task has assignments
        response = test_client.get(f"/api/tasks/{task_id}")
        task_data = response.json()
        assert len(task_data["assignments"]) > 0
